"""QML application bootstrap for CamouFlow."""

from __future__ import annotations

from PyQt6.QtWidgets import QApplication
from PyQt6 import sip

import logging
import os
import threading
import sys
from pathlib import Path
from typing import Dict

from PyQt6.QtCore import QTimer, QUrl
from PyQt6.QtGui import QFont, QIcon
from PyQt6.QtQml import QQmlApplicationEngine

from app.core.dead_proxy import step_around
from app.ui.language import LanguageBridge
from app.ui.bridge.move_in import MoveBridge
from app.ui.bridge.app_state import AppState
from app.ui.bridge.ai import AIBridge
from app.ui.bridge.ai_connect import AIConnectBridge
from app.ui.bridge.browser_settings import BrowserSettingsBridge
from app.ui.bridge.dashboard import DashboardBridge
from app.version import APP_VERSION
from app.ui.bridge.logs import LogsBridge
from app.ui.bridge.operations import OperationsBridge
from app.ui.news import News
from app.ui.window_size import fit
from app.ui.open_window import show_open_window
from app.ui.bridge.autostart import AutostartBridge
from app.ui.bridge.awake import AwakeBridge
from app.ui.bridge.telegram import TelegramBridge
from app.autostart import BACKGROUND
from app.ui.bridge.recorder import RecorderBridge
from app.ui.bridge.remote import RemoteBridge
from app.ui.bridge.assignments import AssignmentsBridge
from app.ui.bridge.api import ApiBridge
from app.ui.bridge.downloads import DownloadBridge
from app.ui.bridge.extensions import ExtensionsBridge
from app.ui.bridge.glint import GlintBridge
from app.ui.bridge.profiles import ProfilesBridge
from app.ui.bridge.computer_move import ComputerMoveBridge
from app.ui.bridge.history import HistoryBridge
from app.ui.bridge.ip_change import IpChangeBridge
from app.ui.bridge.picker import PickerBridge
from app.ui.bridge.proxy_trouble import ProxyTroubleBridge
from app.ui.bridge.shared_ip import SharedIpBridge
from app.ui.bridge.two_factor import TwoFactorBridge
from app.ui.bridge.typed_paste import TypedPasteBridge
from app.ui.bridge.proxies import ProxiesBridge
from app.ui.bridge.scenarios import ScenariosBridge
from app.ui.bridge.settings import SettingsBridge
from app.ui.bridge.tasks import TasksBridge
from app.ui.bridge.trash import TrashBridge
from app.ui.bridge.updates import UpdateBridge
from app.ui.bridge.user import UserBridge
from app.ui.bridge.window_sync import SyncBridge

LOGGER = logging.getLogger(__name__)


def _install_qt_logging_rules() -> None:
    rule = "qt.qpa.mime.warning=false"
    current = os.environ.get("QT_LOGGING_RULES", "")
    if rule not in current:
        os.environ["QT_LOGGING_RULES"] = f"{current};{rule}" if current else rule


class QmlApplication:
    """Owns the Qt/QML engine and long-lived bridge objects."""

    def __init__(self, argv: list[str]) -> None:
        os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
        _install_qt_logging_rules()
        self.app = QApplication(argv)
        self.app.setFont(QFont("Segoe UI", 10))
        from app.services.workspace_lock import acquire_workspace_lock
        self._workspace_lock = acquire_workspace_lock()
        step_around()  # before the first question to the network
        self.engine = QQmlApplicationEngine()
        self.root_dir = self._resource_path("app/qml")
        self.language = LanguageBridge(self.engine, self._resource_path("app/qml/i18n"))
        self.state = AppState()
        from app.storage.settings_care import put_aside
        lost = put_aside()  # before anything reads them
        from app.storage import files_care
        self._damaged = damaged = [self._damage(text) for text in files_care.told]
        if damaged:
            QTimer.singleShot(2500, lambda: self.state.notify("\n".join(damaged)))
        self.app.aboutToQuit.connect(files_care.keep)
        if lost:
            QTimer.singleShot(2000, lambda: self.state.notify(f"Saved data could not be read: {', '.join(self.language.message(name) for name in lost)}. CamouFlow has started without it. The damaged text is kept in settings.json"))
        self.profiles = ProfilesBridge(self.state)
        self.glint = GlintBridge(self.state)
        self.extensions = ExtensionsBridge(self.state)
        self.downloads = DownloadBridge()
        self.trash = TrashBridge(self.profiles)
        self.move_in = MoveBridge(self.profiles)
        self.downloads.changed.connect(self.profiles._render_accounts)
        self.scenarios = ScenariosBridge(self.profiles, self.state)
        self.operations = OperationsBridge(self.profiles, self.scenarios, self.state)
        self.operations.language = self.language
        self.recorder = RecorderBridge(self.operations, self.scenarios, self.state)
        self.tasks = TasksBridge(self.operations, self.scenarios, self.state)
        self.recorder.taskSaved.connect(self.tasks.select)
        self.profiles.recorder = self.recorder
        self.recorder.changed.connect(self.profiles._render_accounts)
        self.app.aboutToQuit.connect(self.recorder.shutdown)
        self.profiles.operations = self.operations
        self.scenarios.operations = self.operations
        self.app.aboutToQuit.connect(self.operations.shutdown)
        self.news = News(self.language, self.app.windowIcon, self._show_runs)
        self.operations.answerChanged.connect(lambda scenario, profile, answer: self.news.tell(scenario, profile, self.language.answer(scenario, answer, "")))
        self.operations.answerChanged.connect(self._blink)
        self.telegram = TelegramBridge(self.state, self.language.message)
        self.operations.answerChanged.connect(lambda scenario, profile, answer: self.telegram.tell(self.language.scenario(scenario, ""), f"{profile}: {self.language.answer(scenario, answer, '')}"))
        self.operations.repeatFailed.connect(lambda scenario, profile, error: self.telegram.tell(
            self.language.scenario(scenario, ""), f"{profile}: " + self.language.message("The run did not work") + (f". {self.language.message(error)}" if error else "")))
        self.app.aboutToQuit.connect(self.news.close)
        self.app.aboutToQuit.connect(self.scenarios.shutdown)
        self.proxies = ProxiesBridge(self.state)
        self.two_factor = TwoFactorBridge(self.state, self.profiles)
        self.shared_ip = self.profiles.shared_ip = SharedIpBridge(self.state, self.profiles)
        self.picker = PickerBridge(self.state, self.profiles)
        self.proxy_trouble = self.profiles.proxy_trouble = ProxyTroubleBridge(self.state, self.profiles, self.proxies)
        self.typed_paste = TypedPasteBridge(self.state, self.profiles)
        self.app.aboutToQuit.connect(self.typed_paste.shutdown)
        self.ip_change = IpChangeBridge(self.state, self.profiles, self.proxies)
        self.app.aboutToQuit.connect(self.ip_change.shutdown)
        self.profiles.proxies = self.proxies
        from app.ui.bridge.browser_defaults import BrowserDefaultsBridge
        self.browser_settings = BrowserDefaultsBridge(self.state)
        self.logs = LogsBridge(self.state)
        self.ai = AIBridge(self.operations, self.scenarios, self.state)
        self.ai.taskSaved.connect(self.tasks.select)
        self.ai_connect = AIConnectBridge()
        self.ai.message.connect(self.logs.report)
        self.app.aboutToQuit.connect(self.ai.shutdown)
        self.settings = SettingsBridge(self.state)
        self.settings.changed.connect(self.ai.refresh)
        self.state.cloudChanged.connect(self.ai.refresh)
        self.profiles.modelChanged.connect(self.ai.refresh)
        self.user = UserBridge(self.state)
        self.dashboard = DashboardBridge(self.profiles, self.state)
        self.api = ApiBridge(self.profiles, self.scenarios, self.operations, self.state)
        self.remote = RemoteBridge(self.operations, self.scenarios, self.state)
        self.assignments = AssignmentsBridge(self.remote, self.state)
        self.sync = SyncBridge(self.profiles, self.state)
        self.updates = UpdateBridge(self._work_in_progress, self.state)
        self.autostart = AutostartBridge(self.state)
        self.awake = AwakeBridge(self.operations)
        self._in_background = BACKGROUND in argv
        self._connect_messages()
        self._install_context()
        self._install_icon()
        QTimer.singleShot(4000, self.user.maybeAutoSync)
        self._proxy_look = QTimer(self.app)  # a VPN program may close or open later
        self._proxy_look.setInterval(15_000)
        self._proxy_look.timeout.connect(lambda: threading.Thread(target=step_around, daemon=True, name="computer-proxy").start())
        self._proxy_look.start()
        QTimer.singleShot(3000, self.glint.preload)
        self.app.aboutToQuit.connect(self.api.shutdown)
        self.app.aboutToQuit.connect(self.remote.shutdown)
        self.app.aboutToQuit.connect(self.assignments.shutdown)
        self.app.aboutToQuit.connect(self.updates.shutdown)
        self.app.aboutToQuit.connect(self.glint.shutdown)
        self.app.aboutToQuit.connect(self.sync.shutdown)
        self.app.aboutToQuit.connect(self.profiles.shutdown)
        self.app.aboutToQuit.connect(self._workspace_lock.unlock)

    def show_damage(self) -> None:
        """A line that goes away is not enough here: behind the first window nobody saw it, and the profiles seemed lost."""
        if not self._damaged:
            return
        from PyQt6.QtCore import Qt as Window
        from PyQt6.QtWidgets import QMessageBox

        box = self._damage_box = QMessageBox(QMessageBox.Icon.Warning, "CamouFlow", "\n\n".join(self._damaged), QMessageBox.StandardButton.Ok)
        box.setWindowFlag(Window.WindowType.WindowStaysOnTopHint)
        QTimer.singleShot(1500, box.show)  # above the window of the program, which opens first

    def _damage(self, text: str) -> str:
        """What is damaged is named in the middle of the sentence and has a translation of its own."""
        from app.storage.files_care import FILES

        said = self.language.message(text)
        for what in FILES.values():
            said = said.replace(what, self.language.message(what))
        return said

    def _blink(self) -> None:
        for window in self.engine.rootObjects()[:1]:
            window.alert(0)  # the taskbar button blinks until the window is opened

    def _show_runs(self) -> None:
        self.state.setPage("ScenarioRuns")
        for window in self.engine.rootObjects()[:1]:
            window.show()
            window.raise_()
            window.requestActivate()

    def _work_in_progress(self) -> str:
        """Why the application should not be restarted now, or an empty string."""
        if any(job.get("status") == "running" for job in self.operations.queue.snapshot()):
            return "A scenario is running. Wait for it to finish or cancel it, then update."
        if self.ai.busy or self.ai.active:
            return "An AI task is running. Finish or stop it, then update."
        if self.glint.running or self.extensions.busy:
            return "Something is still being installed. Try again in a minute."
        return ""

    def _resource_path(self, relative: str) -> Path:
        if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
            return Path(getattr(sys, "_MEIPASS")).resolve() / relative
        return Path(__file__).resolve().parents[2] / relative

    def _install_icon(self) -> None:
        icon_path = self._resource_path("logo.ico")
        if icon_path.exists():
            self.app.setWindowIcon(QIcon(str(icon_path)))

    def _connect_messages(self) -> None:
        for bridge in (
            self.profiles,
            self.scenarios,
            self.proxies,
            self.browser_settings,
            self.settings,
            self.user,
        ):
            bridge.message.connect(self.logs.report)
        # The others also show what they say; without this Save and Test connection seemed to do nothing.
        self.settings.message.connect(self.state.notify)

    def _install_context(self) -> None:
        context = self.engine.rootContext()
        context.setContextProperty("appVersion", APP_VERSION)
        context.setContextProperty("language", self.language)
        context.setContextProperty("operationsBridge", self.operations)
        context.setContextProperty("recorderBridge", self.recorder)
        context.setContextProperty("tasksBridge", self.tasks)
        context.setContextProperty("aiBridge", self.ai)
        context.setContextProperty("aiConnectBridge", self.ai_connect)
        context.setContextProperty("AppState", self.state)
        context.setContextProperty("appState", self.state)
        context.setContextProperty("DashboardBridge", self.dashboard)
        context.setContextProperty("dashboardBridge", self.dashboard)
        context.setContextProperty("ProfilesBridge", self.profiles)
        context.setContextProperty("profilesBridge", self.profiles)
        context.setContextProperty("ScenariosBridge", self.scenarios)
        context.setContextProperty("scenariosBridge", self.scenarios)
        context.setContextProperty("ProxiesBridge", self.proxies)
        context.setContextProperty("proxiesBridge", self.proxies)
        context.setContextProperty("ipChangeBridge", self.ip_change)
        self.history = HistoryBridge(self.profiles)
        context.setContextProperty("historyBridge", self.history)
        self.computer_move = ComputerMoveBridge(self.state, self.operations)
        context.setContextProperty("computerMoveBridge", self.computer_move)
        context.setContextProperty("twoFactorBridge", self.two_factor)
        context.setContextProperty("sharedIpBridge", self.shared_ip)
        context.setContextProperty("proxyTroubleBridge", self.proxy_trouble)
        context.setContextProperty("pickerBridge", self.picker)
        context.setContextProperty("typedPasteBridge", self.typed_paste)
        context.setContextProperty("BrowserSettingsBridge", self.browser_settings)
        context.setContextProperty("browserSettingsBridge", self.browser_settings)
        context.setContextProperty("LogsBridge", self.logs)
        context.setContextProperty("logsBridge", self.logs)
        context.setContextProperty("glintBridge", self.glint)
        context.setContextProperty("extensionsBridge", self.extensions)
        context.setContextProperty("apiBridge", self.api)
        context.setContextProperty("remoteBridge", self.remote)
        context.setContextProperty("assignmentsBridge", self.assignments)
        context.setContextProperty("updateBridge", self.updates)
        context.setContextProperty("autostartBridge", self.autostart)
        context.setContextProperty("awakeBridge", self.awake)
        context.setContextProperty("telegramBridge", self.telegram)
        context.setContextProperty("downloadBridge", self.downloads)
        context.setContextProperty("syncBridge", self.sync)
        context.setContextProperty("trashBridge", self.trash)
        context.setContextProperty("moveBridge", self.move_in)
        context.setContextProperty("SettingsBridge", self.settings)
        context.setContextProperty("settingsBridge", self.settings)
        context.setContextProperty("UserBridge", self.user)
        context.setContextProperty("userBridge", self.user)
        context.setContextProperty("AppRoot", str(self._resource_path(".")))
        self.engine.addImportPath(str(self.root_dir))

    def exec(self) -> int:
        qml_file = self.root_dir / "Main.qml"
        try:
            self.engine.load(QUrl.fromLocalFile(str(qml_file)))
            if not self.engine.rootObjects():
                LOGGER.error("Failed to load QML root: %s", qml_file)
                return 1
            fit(self.engine.rootObjects()[0])
            if self._in_background:
                self.engine.rootObjects()[0].showMinimized()
            return self.app.exec()
        finally:
            # QML bindings must be destroyed while their Python bridges are still alive.
            sip.delete(self.engine)


def run_qml_app(argv: list[str] | None = None) -> int:
    from PyQt6.QtWidgets import QMessageBox
    from app.services.workspace_lock import WorkspaceInUseError

    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    _install_qt_logging_rules()
    arguments = list(argv if argv is not None else sys.argv)
    try:
        app = QmlApplication(arguments)
    except WorkspaceInUseError as exc:
        if BACKGROUND in arguments or show_open_window():
            return 0
        QMessageBox.warning(None, "CamouFlow", str(exc))
        return 1
    from app.ui.survive import install
    install(lambda text: app.operations.uiCall.emit(lambda: app.state.notify(text)))
    app.show_damage()
    return app.exec()
