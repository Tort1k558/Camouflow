import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional


class BrowserLifecycleManager:
    """Browser close/ready/process-exit callbacks and process watchdog."""

    def __init__(
        self,
        profile_name: str,
        user_data_dir_provider: Callable[[], Path],
        browser_provider: Callable[[], object],
        context_provider: Callable[[], object],
        page_provider: Callable[[], object],
        logger,
        resource_provider: Optional[Callable[[], Dict[str, Any]]] = None,
    ) -> None:
        self.profile_name = profile_name
        self._user_data_dir_provider = user_data_dir_provider
        self._browser_provider = browser_provider
        self._context_provider = context_provider
        self._page_provider = page_provider
        self.logger = logger
        self._resource_provider = resource_provider

        self._close_callbacks: List[Callable[[], None]] = []
        self._closed_notified = False
        self._process_exit_callbacks: List[Callable[[], None]] = []
        self._process_exited_notified = False
        self._close_listener_attached = False
        self._ready_callbacks: List[Callable[[], None]] = []
        self._ready_notified = False
        self._process_watchdog_started = False
        # One start may run several processes one after another: a hidden one for the language, a second try after
        # a failed one. The pause between them is not the end of the browser.
        self.starting = False
        self._resource_callbacks: List[Callable[[Dict[str, Any]], None]] = []
        try:
            self._memory_limit_mb = max(0, int(os.environ.get("CAMOUFLOW_PROFILE_MEMORY_LIMIT_MB", "1536") or 0))
        except ValueError:
            self._memory_limit_mb = 1536
        # The default only warns: stopping a heavy profile loses the user's work.
        self._memory_limit_enforced = "CAMOUFLOW_PROFILE_MEMORY_LIMIT_MB" in os.environ
        self._memory_warned = False
        self._memory_stop_at: Optional[float] = None

    def reset_for_start(self) -> None:
        self._closed_notified = False
        self._process_exited_notified = False
        self._close_listener_attached = False
        self._memory_warned = False
        self._memory_stop_at = None

    def reset_ready(self) -> None:
        self._ready_notified = False

    def has_process_exit_callbacks(self) -> bool:
        return bool(self._process_exit_callbacks)

    def add_process_exit_callback(self, callback: Callable[[], None]) -> None:
        if not callable(callback):
            return
        if self._process_exited_notified:
            try:
                callback()
            except Exception:
                pass
            return
        self._process_exit_callbacks.append(callback)
        if self._browser_provider() is not None or self._context_provider() is not None:
            self.start_process_watchdog()

    def add_close_callback(self, callback: Callable[[], None]) -> None:
        if not callable(callback):
            return
        if self._closed_notified:
            try:
                callback()
            except Exception:
                pass
            return
        self._close_callbacks.append(callback)

    def add_resource_callback(self, callback: Callable[[Dict[str, Any]], None]) -> None:
        if callable(callback):
            self._resource_callbacks.append(callback)
            self.start_process_watchdog()

    def notify_resource(self, resource: Dict[str, Any]) -> None:
        for callback in list(self._resource_callbacks):
            try:
                callback(resource)
            except Exception:
                continue

    def add_ready_callback(self, callback: Callable[[], None]) -> None:
        if callable(callback):
            if self._ready_notified:
                try:
                    callback()
                except Exception:
                    pass
            else:
                self._ready_callbacks.append(callback)

    def notify_browser_closed(self) -> None:
        if self._closed_notified:
            return
        self._closed_notified = True
        try:
            self.logger.info("Browser closed detected for %s", self.profile_name)
        except Exception:
            pass
        for callback in list(self._close_callbacks):
            try:
                callback()
            except Exception:
                continue

    def notify_process_exited(self) -> None:
        if self._process_exited_notified:
            return
        self._process_exited_notified = True
        for callback in list(self._process_exit_callbacks):
            try:
                callback()
            except Exception:
                continue

    def notify_browser_ready(self) -> None:
        if self._ready_notified:
            return
        self._ready_notified = True
        for callback in list(self._ready_callbacks):
            try:
                callback()
            except Exception:
                continue
        self._ready_callbacks.clear()

    def attach_close_listeners(self) -> None:
        if self._close_listener_attached:
            return

        def _safe_attach(target, event: str) -> None:
            if not target:
                return
            handler = getattr(target, "on", None)
            if callable(handler):
                try:
                    target.on(event, lambda *_args, **_kwargs: self.notify_browser_closed())
                except Exception:
                    pass

        _safe_attach(self._browser_provider(), "disconnected")
        _safe_attach(self._context_provider(), "close")
        context = self._context_provider()
        pages = getattr(context, "pages", None)
        if isinstance(pages, list):
            # The browser is closed when its last tab is closed, not the first one.
            def watch(page) -> None:
                try:
                    page.on("close", lambda *_args, **_kwargs: None if context.pages else self.notify_browser_closed())
                except Exception:
                    pass

            for page in list(pages):
                watch(page)
            try:
                context.on("page", watch)
            except Exception:
                pass
        else:
            _safe_attach(self._page_provider(), "close")
        self._close_listener_attached = True

    def _lookup_profile_processes(self) -> List[Dict[str, int]]:
        """Find browser processes whose command line references the profile dir, and their descendants.

        Windows-only best effort; returns a list of {'pid': int, 'memory': int} dicts.
        """
        if not sys.platform.startswith("win"):
            return []
        env = dict(os.environ)
        env["_CAMOUFLOW_PROFILE_DIR"] = str(self._user_data_dir_provider().resolve())
        query = (
            "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
            "$ErrorActionPreference='Stop'; "
            "$target=$env:_CAMOUFLOW_PROFILE_DIR; "
            "$rx=[regex]::Escape($target); "
            "$rx='(?:^|\\s)(?:--user-data-dir=|-{1,2}profile\\s+)(?:\"' + $rx + '\"|' + $rx + ')(?=\\s|$)'; "
            "$all=@(Get-CimInstance Win32_Process); "
            "$found=@{}; $queue=New-Object System.Collections.Queue; "
            "$all | Where-Object { "
            "  $_.CommandLine -and $_.CommandLine -match $rx -and "
            "  $_.Name -in @('firefox.exe','camoufox.exe','chrome.exe','chromium.exe') "
            "} | ForEach-Object { $found[$_.ProcessId]=$_; $queue.Enqueue($_) }; "
            # Firefox content processes do not name the profile. A child cannot be older than its
            # parent, which excludes unrelated processes after Windows reuses a process ID.
            "$children=$all | Group-Object ParentProcessId -AsHashTable; "
            "while ($queue.Count) { $parent=$queue.Dequeue(); foreach ($child in @($children[$parent.ProcessId])) { "
            "  if ($child -and -not $found.ContainsKey($child.ProcessId) -and $child.CreationDate -ge $parent.CreationDate) { "
            "    $found[$child.ProcessId]=$child; $queue.Enqueue($child) } } }; "
            "$found.Values | ForEach-Object { \"$($_.ProcessId)|$($_.WorkingSetSize)\" }"
        )
        try:
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", query],
                env=env,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=10,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except Exception:
            self.logger.warning("Cannot inspect browser processes for %s", self.profile_name, exc_info=True)
            raise
        found: List[Dict[str, int]] = []
        for line in (out or "").split():
            pid_text, _, memory_text = line.partition("|")
            try:
                found.append({"pid": int(pid_text or 0), "memory": int(memory_text or 0)})
            except ValueError:
                continue
        return found

    def kill_profile_processes(self) -> None:
        """Kill browser processes tied to this profile (teardown timeout fallback)."""
        try:
            processes = self._lookup_profile_processes()
        except Exception:
            return
        for entry in processes:
            pid = int(entry.get("pid") or 0)
            if pid <= 0:
                continue
            try:
                self.logger.warning(
                    "Killing browser PID %s for %s (teardown fallback)", pid, self.profile_name
                )
                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                    timeout=10,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            except Exception:
                continue

    MEMORY_STOP_GRACE_SECONDS = 20.0

    def _handle_memory_limit(self, memory_mb: float) -> None:
        """Warn by default; an explicit limit asks the owner to close first and kills only after a grace period."""
        if not self._memory_limit_enforced:
            if not self._memory_warned:
                self._memory_warned = True
                self.logger.warning("%s uses %.1f MB, above %s MB", self.profile_name, memory_mb, self._memory_limit_mb)
            return
        if self._memory_stop_at is None:
            self._memory_stop_at = time.monotonic() + self.MEMORY_STOP_GRACE_SECONDS
            self.logger.warning("Closing %s: %.1f MB exceeds %s MB", self.profile_name, memory_mb, self._memory_limit_mb)
            self.notify_browser_closed()
        elif time.monotonic() >= self._memory_stop_at:
            self.kill_profile_processes()

    def start_process_watchdog(self) -> None:
        """
        Best-effort watchdog that fires process-exit callbacks when the browser window/process exits.

        Uses a Windows process lookup by profile directory when possible. Falls back to no-op on other platforms.
        """
        if self._process_watchdog_started:
            return
        self._process_watchdog_started = True

        def worker() -> None:
            if not sys.platform.startswith("win"):
                return

            seen = False
            while not self._process_exited_notified:
                starting = self.starting  # before the slow look, which may show the pause after it is over
                try:
                    processes = self._lookup_profile_processes()
                except Exception:
                    time.sleep(1.0)
                    continue
                exists = bool(processes)
                if exists:
                    memory_mb = round(processes[0]["memory"] / (1024 * 1024), 1)
                    resource = {
                        "pid": int(processes[0]["pid"] or 0),
                        "memory_mb": memory_mb,
                        "memory_limit_mb": self._memory_limit_mb,
                        "over_limit": bool(self._memory_limit_mb and memory_mb > self._memory_limit_mb),
                        "profile_processes": len(processes),
                        "zombie_suspected": len(processes) > 1,
                    }
                    if self._resource_provider is not None:
                        try:
                            tree = self._resource_provider()
                            if not isinstance(tree, dict) or tree.get("state") not in {"ready", "warming", "unavailable"}:
                                raise ValueError("Invalid process-tree resource report")
                            resource["process_tree"] = tree
                        except Exception as error:
                            resource["process_tree"] = {"state": "unavailable", "error_type": type(error).__name__}
                    self.notify_resource(resource)
                    if resource["over_limit"]:
                        self._handle_memory_limit(memory_mb)

                if exists:
                    seen = True
                elif seen and not starting and not self.starting:
                    break

                time.sleep(1.0)

            if not seen:
                return
            self.notify_process_exited()
            self.notify_browser_closed()

        threading.Thread(target=worker, daemon=True).start()
