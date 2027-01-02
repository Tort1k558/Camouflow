import json
import math
import re
from pathlib import Path
from typing import Dict, Optional, Tuple

from app.storage.db import OUTPUTS_DIR, db_update_account

from . import tables
from .base import StepResult


def keep_run_result(run, name: Path, payload: str, columns: Optional[list] = None) -> None:
    """The file in outputs is shared by all runs; keep next to the run only what this run wrote."""
    directory = getattr(run, "_run_artifact_dir", None)
    if not directory:
        return
    try:
        copy = Path(directory) / "results" / name
        copy.parent.mkdir(parents=True, exist_ok=True)
        fresh, rows = not copy.exists(), tables.rows_of(name.name, payload)
        if rows is not None:
            payload = tables.as_lines(name.name, rows, None if fresh else copy)
        elif columns and fresh:
            payload = tables.heading(name.name, columns) + "\n" + payload
        if columns and fresh:
            known = {**tables.columns_of(Path(directory)), name.as_posix(): columns}
            (Path(directory) / tables.COLUMNS).write_text(json.dumps(known, ensure_ascii=False), encoding="utf-8")
        if copy.suffix.lower() in tables.SPREADSHEETS:
            payload = tables.readable(payload)  # the file in outputs stays as it was: scripts may read it
        with copy.open("a", encoding="utf-8", newline="") as stream:
            # The person opens this one; the file in outputs has no mark, because programs read it.
            stream.write((tables.MARK if fresh and copy.suffix.lower() in tables.SPREADSHEETS else "") + payload + "\n")
    except OSError as exc:
        run.logger.warning("The result of this run was not kept separately: %s", type(exc).__name__)


class DataSteps:
    async def _action_log(self, step: Dict) -> StepResult:
        message = self._apply_template(step.get("value") or step.get("message") or step.get("text") or "")
        self.logger.info("SCENARIO LOG: %s", message)
        return StepResult.next()

    async def _action_http_request(self, step: Dict) -> StepResult:
        if not getattr(self, "context", None):
            return StepResult.stop("Browser context is not initialized for http_request")
        lacking = self._lacking(step)  # the address, the headers and the body
        if lacking:
            return StepResult.stop(lacking)

        url = self._apply_template(step.get("value") or step.get("url") or "") or ""
        url = url.strip()
        if not url:
            return StepResult.stop("URL is required for http_request")

        options_from_json = self._parse_json_object(step.get("options_json") or step.get("options"), expected_type=dict) or {}
        merged_step = dict(options_from_json)
        merged_step.update({k: v for k, v in (step or {}).items() if v is not None})

        method = self._apply_template(merged_step.get("method") or merged_step.get("http_method") or "GET") or "GET"
        method = method.strip().upper() or "GET"

        headers = merged_step.get("headers")
        headers = self._parse_json_object(headers, expected_type=dict) or headers
        headers = self._apply_template_recursive(headers) if headers is not None else None
        if isinstance(headers, dict):
            headers = {str(k): "" if v is None else str(v) for k, v in headers.items()}
        else:
            headers = None

        params = merged_step.get("params") or merged_step.get("query") or merged_step.get("query_params")
        params = self._parse_json_object(params, expected_type=dict) or params
        params = self._apply_template_recursive(params) if params is not None else None
        if isinstance(params, dict):
            params = {str(k): "" if v is None else str(v) for k, v in params.items()}
        elif isinstance(params, str):
            params = self._apply_template(params)
        else:
            params = None

        data = merged_step.get("data")
        if data is None:
            data = merged_step.get("json")
        if data is None:
            data = merged_step.get("body")
        data = self._apply_template_recursive(data)
        if isinstance(data, str):
            data = self._apply_template(data)
            data = (data or "")

        form = merged_step.get("form")
        form = self._parse_json_object(form, expected_type=dict) or form
        form = self._apply_template_recursive(form) if form is not None else None
        if isinstance(form, dict):
            form = {str(k): "" if v is None else str(v) for k, v in form.items()}
        else:
            form = None

        multipart = merged_step.get("multipart")
        multipart = self._parse_json_object(multipart, expected_type=dict) or multipart
        multipart = self._apply_template_recursive(multipart) if multipart is not None else None
        if isinstance(multipart, dict):
            multipart = {str(k): v for k, v in multipart.items()}
        else:
            multipart = None

        timeout_ms = merged_step.get("timeout_ms")
        request_timeout: Optional[float] = None
        if timeout_ms is not None:
            try:
                if isinstance(timeout_ms, bool):
                    raise ValueError
                request_timeout = float(timeout_ms)
                if not math.isfinite(request_timeout) or request_timeout < 0:
                    raise ValueError
            except (TypeError, ValueError, OverflowError):
                return StepResult.stop("timeout_ms must be a finite non-negative number for http_request")

        fail_on_status_code = merged_step.get("fail_on_status_code")
        ignore_https_errors = merged_step.get("ignore_https_errors")
        max_redirects = merged_step.get("max_redirects")
        max_retries = merged_step.get("max_retries")

        response = await self.context.request.fetch(
            url,
            params=params,
            method=method,
            headers=headers,
            data=data,
            form=form,
            multipart=multipart,
            timeout=request_timeout,
            fail_on_status_code=fail_on_status_code,
            ignore_https_errors=ignore_https_errors,
            max_redirects=max_redirects,
            max_retries=max_retries,
        )

        try:
            status = int(response.status)
            ok = 200 <= status <= 299
            response_headers = dict(response.headers or {})

            body_text = ""
            body_bytes: Optional[bytes] = None
            try:
                body_text = await response.text()
            except Exception:
                try:
                    body_bytes = await response.body()
                    body_text = body_bytes.decode("utf-8", errors="replace")
                except Exception:
                    body_text = ""

            parsed_json: Optional[object] = None
            try:
                parsed_json = await response.json()
            except Exception:
                parsed_json = None
        finally:
            await response.dispose()

        save_as = self._apply_template(
            merged_step.get("save_as")
            or merged_step.get("result_prefix")
            or merged_step.get("prefix")
            or merged_step.get("var_prefix")
            or "http"
        )
        save_as = (save_as or "").strip()
        if save_as:
            self.variables[f"{save_as}_url"] = url
            self.variables[f"{save_as}_status"] = str(status)
            self.variables[f"{save_as}_ok"] = "true" if ok else "false"
            self.variables[f"{save_as}_headers"] = json.dumps(response_headers, ensure_ascii=False)
            self.variables[f"{save_as}_body"] = body_text
            if parsed_json is not None:
                try:
                    self.variables[f"{save_as}_json"] = json.dumps(parsed_json, ensure_ascii=False)
                except Exception:
                    self.variables[f"{save_as}_json"] = ""
            else:
                self.variables[f"{save_as}_json"] = ""

        response_var = self._apply_template(merged_step.get("response_var") or merged_step.get("to_var") or "")
        response_var = (response_var or "").strip()
        if response_var:
            payload = {
                "url": url,
                "status": status,
                "ok": ok,
                "headers": response_headers,
                "body": body_text,
            }
            if parsed_json is not None:
                payload["json"] = parsed_json
            self.variables[response_var] = json.dumps(payload, ensure_ascii=False)

        extract_json = merged_step.get("extract_json") or merged_step.get("json_extract")
        extract_json = self._parse_json_object(extract_json, expected_type=dict) or extract_json
        if isinstance(extract_json, dict) and parsed_json is not None:
            for var_name, path in extract_json.items():
                if not var_name:
                    continue
                resolved_path = self._apply_template(str(path)) if path is not None else ""
                value = self._json_path_get(parsed_json, str(resolved_path or ""))
                if value is None:
                    self.variables[str(var_name)] = ""
                elif isinstance(value, (dict, list)):
                    self.variables[str(var_name)] = json.dumps(value, ensure_ascii=False)
                else:
                    self.variables[str(var_name)] = str(value)

        require_success = bool(merged_step.get("require_success"))
        if require_success and not ok:
            return StepResult.stop(f"http_request failed with status {status}")

        await self._persist_profile_vars()
        self.logger.info("HTTP %s -> %s", method, status)
        return StepResult.next()

    async def _action_write_file(self, step: Dict) -> StepResult:
        filename = self._apply_template(step.get("filename") or step.get("file") or "")
        content = self._apply_template(step.get("value") or step.get("text") or step.get("message") or "")

        if isinstance(step.get("cells"), dict) and step["cells"]:  # texts of a site may have the separator or a new line in them
            content = json.dumps([{str(column): self._apply_template(str(value)) or "" for column, value in step["cells"].items()}], ensure_ascii=False)

        filename = (filename or "").strip()
        if not filename:
            return StepResult.stop("File name is required for write_file action")
        candidate = Path(filename)
        if candidate.is_absolute():
            return StepResult.stop("Absolute file paths are not allowed for write_file action")

        output_directory = Path(getattr(self, "_output_directory", OUTPUTS_DIR)).resolve()
        file_path = (output_directory / candidate).resolve()
        if not output_directory.is_relative_to(OUTPUTS_DIR.resolve()) or not file_path.is_relative_to(output_directory):
            return StepResult.stop("File path must stay inside outputs")

        try:
            file_path.parent.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            return StepResult.stop(f"Cannot create folder for file {file_path}: {exc}")

        original = payload = str(content or "")
        rows = tables.rows_of(file_path.name, payload)
        if rows is not None:
            payload = tables.as_lines(file_path.name, rows, file_path if file_path.exists() else None)
        columns = tables.names_of(file_path.name, self._apply_template(step.get("columns") or "") or "", rows)
        if columns and rows is None and not (file_path.exists() and file_path.stat().st_size):
            payload = tables.heading(file_path.name, columns) + "\n" + payload  # a file that is there already stays as it is
        try:
            if file_path.exists():
                prefix = ""
                try:
                    if file_path.stat().st_size > 0:
                        with file_path.open("rb") as fh:
                            fh.seek(-1, 2)
                            last = fh.read(1)
                        if last not in (b"\n", b"\r"):
                            prefix = "\n"
                        else:
                            prefix = ""
                except Exception:
                    prefix = "\n"
                with file_path.open("a", encoding="utf-8", newline="") as fh:
                    fh.write(prefix + payload + "\n")
            else:
                with file_path.open("w", encoding="utf-8", newline="") as fh:
                    fh.write(payload + "\n")
        except Exception as exc:
            return StepResult.stop(f"Failed to write file {file_path}: {exc}")

        keep_run_result(self, file_path.relative_to(output_directory), original, columns)
        return StepResult.next()

    async def _action_set_var(self, step: Dict) -> StepResult:
        name = step.get("name") or step.get("variable") or step.get("var")
        value = self._apply_template(step.get("value") or step.get("text") or "")
        scope = (step.get("scope") or "profile").lower()
        if name:
            self.variables[name] = value or ""
            if scope in {"shared", "both"}:
                self.shared_manager.set(name, value or "")
                self.shared_vars = self.shared_manager.all()
                self.logger.info("Shared variable %s set", name)
            else:
                self.logger.info("Scenario variable %s set", name)
            await self._persist_profile_vars()
        return StepResult.next()

    async def _action_parse_var(self, step: Dict) -> StepResult:
        """
        Parse a source string (usually from a variable) using a template pattern like '{{a}};{{b}}'
        and write extracted parts to variables.
        """
        from_var = (step.get("from_var") or step.get("var") or step.get("name") or "").strip()
        if from_var:
            source = str(self.variables.get(from_var, "") or "")
        else:
            source = self._apply_template(step.get("value") or step.get("text") or "") or ""

        pattern = str(step.get("pattern") or step.get("targets_string") or "").strip()
        if not pattern:
            return StepResult.stop("Pattern is required for parse_var")

        names_from_pattern, compiled = self._compile_targets_pattern(pattern)
        if not names_from_pattern or compiled is None:
            return StepResult.stop("Pattern must contain placeholders like {{name}}")

        match = compiled.match(str(source or "").strip())
        if not match:
            return StepResult.stop("Pattern did not match source for parse_var")

        groups = match.groups()
        extracted: Dict[str, str] = {}
        for idx, name in enumerate(names_from_pattern):
            normalized = self._normalize_placeholder_name(name)
            if not normalized:
                continue
            value = groups[idx] if idx < len(groups) else ""
            clean = (value or "").strip()
            extracted[normalized] = clean
            self.variables[normalized] = clean

        update_account_raw = step.get("update_account")
        update_account = True if update_account_raw is None else bool(update_account_raw)
        if update_account and extracted:
            try:
                updater = getattr(self, "_account_updater", None)
                if updater:
                    updater(extracted)
                else:
                    db_update_account(self.profile_name, extracted)
                self.account_payload.update(extracted)
            except Exception as exc:
                self.logger.warning("Failed to save account data for %s: %s", self.profile_name, exc)

        await self._persist_profile_vars()
        self.logger.info("Parsed %s -> %s", from_var or "value", ", ".join(sorted(extracted.keys())))
        return StepResult.next()

    async def _action_compare(self, step: Dict) -> StepResult:
        """
        Compare variables and/or literals and branch to tags.

        True branch: next_success_step (or true_step).
        False branch: next_error_step (or false_step).
        """
        op = str(step.get("op") or step.get("operator") or "equals").strip().lower()
        case_sensitive = bool(step.get("case_sensitive", False))
        numeric = bool(step.get("numeric", False))

        left_var = (step.get("left_var") or step.get("from_var") or step.get("var") or step.get("name") or "").strip()
        if left_var:
            left = str(self.variables.get(left_var, "") or "")
        else:
            left = self._apply_template(step.get("left") or step.get("a") or "") or ""

        right_var = (step.get("right_var") or step.get("b_var") or "").strip()
        if right_var:
            right = str(self.variables.get(right_var, "") or "")
        else:
            right = self._apply_template(step.get("right") or step.get("b") or step.get("value") or "") or ""

        def _cmp_str(a: str, b: str) -> Tuple[str, str]:
            if case_sensitive:
                return a, b
            return a.lower(), b.lower()

        result: Optional[bool] = None
        try:
            if op in {"is_empty", "empty"}:
                result = (left.strip() == "")
            elif op in {"not_empty", "has_value"}:
                result = (left.strip() != "")
            elif op in {"equals", "eq", "=="}:
                a, b = _cmp_str(left, right)
                result = (a == b)
            elif op in {"not_equals", "ne", "!="}:
                a, b = _cmp_str(left, right)
                result = (a != b)
            elif op in {"contains"}:
                a, b = _cmp_str(left, right)
                result = (b in a)
            elif op in {"not_contains"}:
                a, b = _cmp_str(left, right)
                result = (b not in a)
            elif op in {"startswith"}:
                a, b = _cmp_str(left, right)
                result = a.startswith(b)
            elif op in {"endswith"}:
                a, b = _cmp_str(left, right)
                result = a.endswith(b)
            elif op in {"regex", "re", "match"}:
                flags = 0 if case_sensitive else re.IGNORECASE
                result = re.search(str(right or ""), str(left or ""), flags) is not None
            elif op in {"gt", ">", "gte", ">=", "lt", "<", "lte", "<="}:
                from .numbers import read_number

                a_num = read_number(left)
                b_num = read_number(right)
                if op in {"gt", ">"}:
                    result = a_num > b_num
                elif op in {"gte", ">="}:
                    result = a_num >= b_num
                elif op in {"lt", "<"}:
                    result = a_num < b_num
                else:
                    result = a_num <= b_num
            else:
                return StepResult.stop(f"Unknown compare operator {op}")
        except Exception as exc:
            return StepResult.stop(f"Compare failed: {exc}")

        out_var = (step.get("result_var") or step.get("to_var") or "").strip()
        if out_var:
            self.variables[out_var] = "true" if result else "false"
            await self._persist_profile_vars()

        true_target = step.get("true_step") or step.get("next_success_step")
        false_target = step.get("false_step") or step.get("next_error_step")

        if result:
            if true_target:
                return StepResult.jump(str(true_target))
            return StepResult.next()

        if false_target:
            return StepResult.jump(str(false_target))
        if true_target:
            return StepResult.stop("Compare is false but false branch is not configured")
        return StepResult.next()

    async def _action_extract(self, step: Dict) -> StepResult:
        try:
            element = await self._locate_element(step, wait=True)
        except Exception as error:
            if "strict mode violation" not in str(error) or step.get("attribute") or step.get("format") == "table":
                raise
            element = await self._shown_twice(step)
            if element is None:
                raise
        if element is None:
            return StepResult.stop("Element not found for extract_text")
        attribute = step.get("attribute")
        if step.get("format") == "table":
            from app.services.ai_agent.extraction import extract_table
            content = json.dumps(await extract_table(element), ensure_ascii=False)
        elif step.get("exclude_editable"):
            content = await element.evaluate("el => { if (el.matches('input,textarea,[contenteditable]')) throw new Error('Editable extraction is forbidden'); const copy = el.cloneNode(true); copy.querySelectorAll('input,textarea,[contenteditable],script,style').forEach(e => e.remove()); return (copy.textContent || '').trim(); }")
        elif attribute:
            content = await element.get_attribute(attribute)
        elif step.get("format") == "visible":
            content = await element.inner_text()
        else:
            # A page body also contains program code and styles, which nobody means by its text.
            content = await element.evaluate("""el => {
                if (!el.querySelector('script,style,template,noscript')) return el.textContent;
                const copy = el.cloneNode(true);
                copy.querySelectorAll('script,style,template,noscript').forEach(e => e.remove());
                return copy.textContent; }""")
        if step.get("require_nonempty") and not str(content or "").strip():
            return StepResult.stop("Required extraction result is empty")
        if content is None:
            content = ""
        if step.get("strip", True):
            content = content.strip()
        target = step.get("to_var") or step.get("var") or step.get("name") or "last_value"
        self.variables[target] = content
        self.logger.info("Saved content to var %s", target)
        return StepResult.next()
