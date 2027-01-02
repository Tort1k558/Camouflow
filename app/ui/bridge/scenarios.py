"""Scenarios bridge for QML."""

from __future__ import annotations

import copy
import json
import logging
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from PyQt6.QtCore import QThread, QObject, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtQuick import QQuickTextDocument

from app.services.python_script import from_outside
from app.services.market_search import matching, translated_query, useful_first
from app.services.server_client import ServerClient, ServerClientError, server_enabled
from app.storage.db import (
    Scenario,
    db_delete_scenario,
    db_get_accounts,
    db_get_setting,
    db_get_scenario,
    db_get_scenarios,
    db_save_scenario,
    init_db,
)
from app.ui.bridge.cloud_permissions import allows, deny_message
from app.services import step_form
from app.ui.bridge.models import DictListModel
from app.ui.bridge.background import BackgroundRead, later
from app.ui.bridge.scenario_saving import CHANGED, BackgroundSave
from app.services.server_client import get_server_session

LOGGER = logging.getLogger(__name__)

ACTION_OPTIONS: List[Tuple[str, str]] = [
    ("Python script", "python"),
    ("Start scenario", "start"),
    ("Open URL", "goto"),
    ("HTTP request", "http_request"),
    ("Wait for element", "wait_element"),
    ("Wait for page load", "wait_for_load_state"),
    ("Sleep", "sleep"),
    ("Click element", "click"),
    ("Type text", "type"),
    ("Select option", "select_option"),
    ("Set checkbox", "set_checked"),
    ("Press key", "press"),
    ("Answer the site's question", "answer_dialog"),
    ("Set variable", "set_var"),
    ("Parse variable", "parse_var"),
    ("Pop from shared", "pop_shared"),
    ("Extract text", "extract_text"),
    ("Write to file", "write_file"),
    ("Compare / if", "compare"),
    ("Open new tab", "new_tab"),
    ("Switch tab", "switch_tab"),
    ("Close tab", "close_tab"),
    ("Set tag", "set_tag"),
    ("Close browser", "end"),
    ("Run another scenario", "run_scenario"),
    ("Log / message", "log"),
]
ACTION_LABELS = {value: label for label, value in ACTION_OPTIONS}
ACTION_HINTS = {  # what it does, for a person who does not write code
    "python": "When steps are not enough",
    "start": "Every scenario has it",
    "goto": "Goes to a page",
    "http_request": "A request without a page",
    "wait_element": "Until it appears",
    "wait_for_load_state": "Until the page is ready",
    "sleep": "Waits some seconds",
    "click": "A button, a link, a picture",
    "type": "Fills in a field",
    "select_option": "In a drop-down list",
    "set_checked": "Turns it on or off",
    "press": "Enter, Tab, Escape",
    "answer_dialog": "OK or Cancel in its window",
    "set_var": "Keeps a value for later",
    "parse_var": "Splits a text into parts",
    "pop_shared": "A new line for every run",
    "extract_text": "Text or a table",
    "write_file": "A line or a table",
    "compare": "Two ways: yes and no",
    "new_tab": "With an address, if needed",
    "switch_tab": "Goes on in another tab",
    "close_tab": "The current one",
    "set_tag": "Marks the profile",
    "end": "Finishes the scenario",
    "run_scenario": "As a part of this one",
    "log": "A note to see in the log",
}
ACTION_CATEGORY_PRESETS: List[Tuple[str, List[str]]] = [
    ("Scripting", ["python"]),
    ("Navigation & interaction", ["goto", "wait_for_load_state", "wait_element", "sleep", "click", "type", "select_option", "set_checked", "press", "answer_dialog"]),
    ("Variables", ["set_var", "parse_var", "pop_shared", "extract_text", "write_file"]),
    ("Network", ["http_request"]),
    ("Browser tabs", ["new_tab", "switch_tab", "close_tab"]),
    ("Flow & logging", ["compare", "run_scenario", "log", "set_tag", "end", "start"]),
]
ACTION_TO_CATEGORY = {action: category for category, actions in ACTION_CATEGORY_PRESETS for action in actions}
MARKET_CATEGORIES = ["All", "Social", "Ads", "E-commerce", "Scraping", "Warm-up", "QA", "Utility"]


def _deepcopy_steps(steps: object) -> List[Dict[str, Any]]:
    if not isinstance(steps, list):
        return []
    try:
        return json.loads(json.dumps(steps, ensure_ascii=False))
    except Exception:
        return [dict(item) for item in steps if isinstance(item, dict)]


class ScenariosBridge(QObject):
    scenarioSaved = pyqtSignal()
    modelChanged = pyqtSignal()
    selectedChanged = pyqtSignal()
    categoryChanged = pyqtSignal()
    selectedStepChanged = pyqtSignal()
    stepDraftChanged = pyqtSignal()
    stepLoaded = pyqtSignal()
    runProfileChanged = pyqtSignal()
    runsChanged = pyqtSignal()
    marketChanged = pyqtSignal()
    marketLoadingChanged = pyqtSignal()
    marketLoaded = pyqtSignal(object, object, str)
    uiCall = pyqtSignal(object)
    message = pyqtSignal(str)

    def __init__(self, profiles_bridge=None, app_state=None, parent=None) -> None:
        super().__init__(parent)
        self._step_draft: Dict[str, Any] = {}
        self.selectedStepChanged.connect(self._reset_step_draft)
        self.uiCall.connect(self._invoke_ui)
        self._variable_names: Optional[List[str]] = None
        self._profiles_bridge = profiles_bridge
        self._app_state = app_state
        self._model = DictListModel(["name", "description", "steps"], parent=self)
        self._steps_model = DictListModel([
            "row", "index", "title", "subtitle", "action", "tag", "nextOk", "nextErr", "follows", "x", "y", "accent", "selected"
        ], parent=self)
        self._categories_model = DictListModel(["name", "count", "selected"], parent=self)
        self._templates_model = DictListModel(["title", "subtitle", "action", "category"], parent=self)
        self._actions_model = DictListModel(["label", "value", "category"], parent=self)
        self._runs_model = DictListModel([
            "id", "scenario", "profile", "status", "duration", "started", "error", "accent"
        ], parent=self)
        self._market_model = DictListModel([
            "id", "title", "description", "category", "tags", "downloads", "author", "steps", "selected"
        ], parent=self)
        self._market_categories_model = DictListModel(["name", "selected"], parent=self)
        self._saving = False
        self._scenario_cache = []
        self._scenario_cache_session = None
        self._read = BackgroundRead(self, self._apply_refresh, self._emit_message)
        self._team_saves = BackgroundSave(self, lambda: self._server_scenario_ids, self._emit_message, self.refresh, self._keep_both)
        self._server_revisions: Dict[str, str] = {}
        self._read.busyChanged.connect(self.modelChanged.emit)
        self._selected_name = ""
        self._selected_description = ""
        self._selected_category = "Navigation & interaction"
        self._selected_step_index = -1
        self._run_profile = ""
        self._market_loading = self._installing = False
        self._market_loaded_key = None
        self.marketLoaded.connect(self._finish_market_load)
        self._market_query = ""
        self._market_category = "All"
        self._market_sort = "popular"
        self._selected_market: Dict[str, Any] = {}
        self._market_rows: List[Dict[str, Any]] = []
        self._market_filled: set = set()  # categories that have something in them
        self._market_installed: Dict[tuple, str] = {}  # what was installed here since the start: where and which -> its name
        self._server_scenario_ids: Dict[str, str] = {}
        self._current_steps: List[Dict[str, Any]] = []
        self._run_cancel_event: Optional[threading.Event] = None
        if app_state is not None:
            app_state.refreshRequested.connect(self.refresh)
            app_state.cloudChanged.connect(self.refresh)
        self._refresh_static_models()
        self.refresh()

    @pyqtSlot(object)
    def _invoke_ui(self, callback):
        callback()

    @pyqtProperty(bool, notify=modelChanged)
    def saving(self):
        return self._saving

    @pyqtProperty(bool, notify=modelChanged)
    def loading(self):
        return self._read.busy

    @pyqtProperty(QObject, constant=True)
    def model(self) -> QObject:
        return self._model

    @pyqtProperty(QObject, constant=True)
    def stepsModel(self) -> QObject:  # noqa: N802
        return self._steps_model

    @pyqtProperty(QObject, constant=True)
    def categoriesModel(self) -> QObject:  # noqa: N802
        return self._categories_model

    @pyqtProperty(QObject, constant=True)
    def templatesModel(self) -> QObject:  # noqa: N802
        return self._templates_model

    @pyqtProperty(QObject, constant=True)
    def actionsModel(self) -> QObject:  # noqa: N802
        return self._actions_model

    @pyqtProperty(QObject, constant=True)
    def runsModel(self) -> QObject:  # noqa: N802
        return self._runs_model

    @pyqtProperty(QObject, constant=True)
    def marketModel(self) -> QObject:  # noqa: N802
        return self._market_model

    @pyqtProperty(QObject, constant=True)
    def marketCategoriesModel(self) -> QObject:  # noqa: N802
        return self._market_categories_model

    @pyqtProperty(QObject, constant=True)
    def profilesModel(self) -> QObject:  # noqa: N802
        return self._profiles_bridge.model if self._profiles_bridge is not None else DictListModel(["name"], parent=self)

    @pyqtProperty(str, notify=selectedChanged)
    def selectedName(self) -> str:  # noqa: N802
        return self._selected_name

    @pyqtProperty(str, notify=selectedChanged)
    def selectedDescription(self) -> str:  # noqa: N802
        return self._selected_description

    @pyqtProperty(str, notify=categoryChanged)
    def selectedCategory(self) -> str:  # noqa: N802
        return self._selected_category

    @pyqtProperty(int, notify=selectedStepChanged)
    def selectedStepIndex(self) -> int:  # noqa: N802
        return self._selected_step_index

    @pyqtProperty(str, notify=selectedStepChanged)
    def selectedStepJson(self) -> str:  # noqa: N802
        step = self._selected_step()
        return json.dumps(step or {}, ensure_ascii=False, indent=2)

    @pyqtProperty(str, notify=runProfileChanged)
    def runProfile(self) -> str:  # noqa: N802
        return self._run_profile

    @pyqtProperty(str, notify=marketChanged)
    def marketQuery(self) -> str:  # noqa: N802
        return self._market_query

    @pyqtProperty(str, notify=marketChanged)
    def marketCategory(self) -> str:  # noqa: N802
        return self._market_category

    @pyqtProperty(str, notify=marketChanged)
    def marketSort(self) -> str:  # noqa: N802
        return self._market_sort

    @pyqtProperty(str, notify=marketChanged)
    def selectedMarketTitle(self) -> str:  # noqa: N802
        return str(self._selected_market.get("title") or "")

    @pyqtProperty(str, notify=marketChanged)
    def selectedMarketDescription(self) -> str:  # noqa: N802
        return ("Contains Python code. Review before running.\n" if any(s.get("action") == "python" for s in self._market_steps(self._selected_market) if isinstance(s, dict)) else "") + str(self._selected_market.get("description") or "")

    @pyqtProperty(str, notify=marketChanged)
    def selectedMarketCategory(self) -> str:  # noqa: N802
        return str(self._selected_market.get("category") or "")

    @pyqtProperty(bool, notify=marketChanged)
    def marketInstalling(self) -> bool:  # noqa: N802
        return self._installing

    def _market_place(self, scenario_id: Any) -> tuple:
        session = get_server_session()
        return (session.team_id if session.enabled else "", str(scenario_id or ""))

    @pyqtProperty(str, notify=marketChanged)
    def selectedMarketInstalled(self) -> str:  # noqa: N802
        """The name under which the selected scenario was just installed, to open it at once."""
        return self._market_installed.get(self._market_place(self._selected_market.get("id")), "")

    @pyqtProperty(str, notify=marketChanged)
    def selectedMarketMeta(self) -> str:  # noqa: N802
        if not self._selected_market:
            return "Select scenario"
        downloads = int(self._selected_market.get("downloads") or 0)
        steps = len(self._market_steps(self._selected_market))
        return f"{self.selectedMarketCategory} · {steps} steps · {downloads} downloads"

    @pyqtProperty("QVariantList", notify=marketChanged)
    def selectedMarketSteps(self) -> list:  # noqa: N802
        """The steps in words, so that a scenario can be judged before it is installed."""
        rows = []
        for index, step in enumerate(self._market_steps(self._selected_market)):
            detail = str(step.get("code") or "") if step.get("action") == "python" else self._subtitle_for_step(step)
            rows.append({"number": index + 1, "title": self._title_for_step(step, index), "detail": detail[:400]})
        return rows

    @pyqtProperty("QVariantList", notify=marketChanged)
    def selectedMarketWarnings(self) -> list:  # noqa: N802
        actions = {step.get("action") for step in self._market_steps(self._selected_market)}
        texts = (("python", "Runs Python code on this computer"), ("http_request", "Sends requests to other servers"),
                 ("write_file", "Writes to the outputs folder"), ("run_scenario", "Starts another scenario"))
        return [text for action, text in texts if action in actions]

    @pyqtProperty(str, notify=marketChanged)
    def selectedMarketStepsJson(self) -> str:  # noqa: N802
        steps = self._market_steps(self._selected_market)
        return json.dumps(steps, ensure_ascii=False, indent=2)

    @pyqtProperty(int, notify=modelChanged)
    def total(self) -> int:
        return self._model.rowCount()

    @pyqtProperty(bool, notify=modelChanged)
    def canRun(self) -> bool:  # noqa: N802
        return allows(self._app_state, "operator")

    @pyqtProperty(bool, notify=modelChanged)
    def canManage(self) -> bool:  # noqa: N802
        return allows(self._app_state, "manager")

    @pyqtProperty(bool, notify=modelChanged)
    def canAdmin(self) -> bool:  # noqa: N802
        return allows(self._app_state, "admin")

    def _ensure_allowed(self, min_role: str) -> bool:
        if allows(self._app_state, min_role):
            return True
        self._emit_message(deny_message(min_role))
        return False

    def _emit_message(self, text: str) -> None:
        if QThread.currentThread() != self.thread():
            self.uiCall.emit(lambda: self._emit_message(text))
            return
        self.message.emit(text)
        if self._app_state is not None:
            self._app_state.notify(text)

    def _server_client(self):
        client = ServerClient()
        return client if client.configured else None

    def _public_client(self):
        return ServerClient()

    def _list_scenarios(self) -> List[Scenario]:
        if server_enabled() and QThread.currentThread() == self.thread():
            return copy.deepcopy(self._scenario_cache) if self._scenario_cache_session == get_server_session() else []
        client = self._server_client()
        if server_enabled() and client:
            try:
                rows = client.scenarios()
            except ServerClientError as exc:
                self._emit_message(f"Server scenarios error: {exc}")
                return []
            self._server_scenario_ids = {str(row.get("name") or ""): str(row.get("id") or "") for row in rows}
            return [
                Scenario(
                    name=str(row.get("name") or ""),
                    description=str(row.get("description") or ""),
                    steps=(row.get("definition") if isinstance(row.get("definition"), dict) else {}).get("steps") or [],
                )
                for row in rows
            ]
        return db_get_scenarios()

    def _get_scenario(self, name: str) -> Optional[Scenario]:
        if server_enabled() and self._server_client():
            return next((item for item in self._list_scenarios() if item.name == str(name or "")), None)
        return db_get_scenario(name)

    def _save_scenario(self, name: str, steps: List[Dict], description: str) -> None:
        client = self._server_client()
        if server_enabled() and client:
            session = get_server_session()
            self._team_saves.remember(session, name, steps, description)
            # It counts at once: a run started right after a change took the text from before it.
            self._scenario_cache_session = self._scenario_cache_session or session
            self._scenario_cache = self._team_saves.over(self._scenario_cache, session)
            self._show_list()
            return
        db_save_scenario(name, steps, description)

    def _delete_scenario(self, name: str) -> None:
        client = self._server_client()
        if server_enabled() and client:
            scenario_id = self._server_scenario_ids.get(name)
            if scenario_id:
                client.delete_scenario(scenario_id)
            return
        db_delete_scenario(name)

    def _refresh_static_models(self) -> None:
        self._categories_model.set_rows([
            {"name": name, "count": len([action for action in actions if action != "start"]), "selected": name == self._selected_category}
            for name, actions in ACTION_CATEGORY_PRESETS
        ])
        self._templates_model.set_rows([
            {
                "title": ACTION_LABELS.get(action, action),
                "subtitle": ACTION_HINTS.get(action, ""),
                "action": action,
                "category": self._selected_category,
            }
            for category, actions in ACTION_CATEGORY_PRESETS
            if category == self._selected_category
            for action in actions if action != "start"  # every scenario has one already
        ])
        self._actions_model.set_rows([
            {"label": label, "value": value, "category": ACTION_TO_CATEGORY.get(value, "Other")}
            for label, value in ACTION_OPTIONS
        ])
        self._refresh_market_categories_model()

    def _refresh_market_categories_model(self) -> None:
        self._market_categories_model.set_rows([
            {"name": name, "selected": name == self._market_category}
            for name in MARKET_CATEGORIES
            if name in ("All", self._market_category) or not self._market_filled or name in self._market_filled
        ])

    @pyqtSlot()
    def refresh(self) -> None:
        if QThread.currentThread() != self.thread():
            self.uiCall.emit(self.refresh)
            return
        if self._scenario_cache_session is not None and self._scenario_cache_session != get_server_session():
            self._scenario_cache = []
            self._server_scenario_ids = {}
            self._model.set_rows([])
            self._runs_model.set_rows([])
            self._selected_name = ""
            self._current_steps = []
            self._steps_model.set_rows([])
            self.selectedChanged.emit()
        self._read.submit(self._fetch_refresh)

    def _fetch_refresh(self, session):
        epoch = self._team_saves.epoch
        if not session.enabled:
            return db_get_scenarios(), {}, [], {}, epoch
        client = ServerClient(session)
        rows = client.scenarios()
        scenarios = [Scenario(name=row["name"], description=row.get("description") or "",
                              steps=(row.get("definition") or {}).get("steps") or []) for row in rows]
        return scenarios, {row["name"]: row["id"] for row in rows}, client.scenario_runs(limit=80), {row["name"]: str(row.get("revision") or "") for row in rows}, epoch

    def _apply_refresh(self, result):
        scenarios, ids, runs, revisions, epoch = result
        if server_enabled() and epoch != self._team_saves.epoch:
            self.refresh()  # it was read before the last change, which it would undo on the screen
            return
        self._server_scenario_ids, self._server_revisions = ids, revisions
        self._scenario_cache_session = get_server_session()
        scenarios = self._team_saves.over(scenarios, self._scenario_cache_session)
        self._scenario_cache = copy.deepcopy(scenarios)
        self._show_list()
        shown = next((item for item in scenarios if item.name == self._selected_name), None)
        if not self._selected_name and scenarios:
            self._set_selected(scenarios[0])
        elif shown is not None and self._team_saves.is_changed(shown.name, revisions.get(shown.name, "")):
            self._set_selected(shown)  # a colleague has changed what is shown here
        self._runs_model.set_rows([self._run_row(row) for row in runs])
        self.runsChanged.emit()
        self.modelChanged.emit()

    def _keep_both(self, change, who: str) -> None:
        """A colleague was faster: their version keeps the name, the one from here becomes a copy."""
        name = self._unique_scenario_name(f"{change.name} (my version)")
        shown = self._selected_name == change.name
        self._team_saves.remember(change.session, name, change.steps, change.description)
        if change.session == get_server_session():
            self._scenario_cache = self._team_saves.over(self._scenario_cache, change.session)
            if shown:
                self._selected_name = name
                self.selectedChanged.emit()
            self._show_list()
        self._emit_message(f"{who} changed {change.name} at the same time. Your version is saved as {name}")

    def _show_list(self) -> None:
        self._model.set_rows([
            {"name": s.name, "description": s.description or "", "steps": len(s.steps or [])}
            for s in self._scenario_cache
        ])

    @pyqtSlot()
    def shutdown(self) -> None:
        self._team_saves.flush()

    def _refresh_runs(self) -> None:
        client = self._server_client()
        if not (server_enabled() and client):
            self._runs_model.set_rows([])
            self.runsChanged.emit()
            return
        try:
            rows = client.scenario_runs(limit=80)
        except ServerClientError as exc:
            self._emit_message(f"Scenario runs error: {exc}")
            rows = []
        self._runs_model.set_rows([self._run_row(row) for row in rows])
        self.runsChanged.emit()

    @staticmethod
    def _run_row(row: Dict[str, Any]) -> Dict[str, Any]:
        status = str(row.get("status") or "running").lower()
        duration_ms = int(row.get("duration_ms") or 0)
        if duration_ms >= 1000:
            duration = f"{duration_ms / 1000:.1f}s"
        elif duration_ms > 0:
            duration = f"{duration_ms}ms"
        else:
            duration = "running"
        return {
            "id": str(row.get("id") or ""),
            "scenario": str(row.get("scenario_name") or "Scenario"),
            "profile": str(row.get("profile_name") or "Profile"),
            "status": status.title(),
            "duration": duration,
            "started": str(row.get("started_at") or "")[:19].replace("T", " "),
            "error": str(row.get("error") or ""),
            "accent": "#3f714a" if status == "success" else "#b33d47" if status == "failed" else "#94671c",
        }

    @staticmethod
    def _market_steps(row: Dict[str, Any]) -> List[Dict[str, Any]]:
        definition = row.get("definition") if isinstance(row, dict) else {}
        if not isinstance(definition, dict):
            return []
        steps = definition.get("steps")
        return steps if isinstance(steps, list) else []

    @staticmethod
    def _market_row(row: Dict[str, Any], selected_id: str = "") -> Dict[str, Any]:
        tags = row.get("tags") if isinstance(row.get("tags"), list) else []
        steps = ScenariosBridge._market_steps(row)
        item_id = str(row.get("id") or "")
        return {
            "id": item_id,
            "title": str(row.get("title") or "Scenario"),
            "description": ("[Python - requires local trust] " if any(s.get("action") == "python" for s in steps if isinstance(s, dict)) else "") + str(row.get("description") or ""),
            "category": str(row.get("category") or "Utility"),
            "tags": ", ".join(str(tag) for tag in tags if str(tag).strip()),
            "downloads": int(row.get("downloads") or 0),
            "author": "Team" if row.get("team_id") else "Community",
            "steps": len(steps),
            "selected": bool(selected_id and item_id == selected_id),
        }

    def _rebuild_market_model(self) -> None:
        selected_id = str(self._selected_market.get("id") or "")
        self._market_model.set_rows([self._market_row(row, selected_id) for row in self._market_rows])
        self._refresh_market_categories_model()
        self.marketChanged.emit()

    def _valid_market_definition(self, row: Dict[str, Any]) -> bool:
        definition = row.get("definition") if isinstance(row, dict) else {}
        return isinstance(definition, dict) and isinstance(definition.get("steps"), list)

    def _unique_scenario_name(self, base_name: str) -> str:
        return self._free_name(base_name, {str(s.name or "").lower() for s in self._list_scenarios()})

    @staticmethod
    def _free_name(base_name: str, existing: set) -> str:
        base = str(base_name or "Scenario").strip() or "Scenario"
        name = base
        index = 2
        while name.lower() in existing:
            name = f"{base} {index}"
            index += 1
        return name

    @staticmethod
    def _tags_from_text(text: str) -> List[str]:
        tags: List[str] = []
        seen: set[str] = set()
        for chunk in str(text or "").replace("\n", ",").split(","):
            tag = chunk.strip()
            key = tag.lower()
            if not tag or key in seen:
                continue
            tags.append(tag)
            seen.add(key)
            if len(tags) >= 10:
                break
        return tags

    def _set_selected(self, scenario: Scenario) -> None:
        self._selected_name = scenario.name
        self._team_saves.edited_from(scenario.name, self._server_revisions.get(scenario.name, ""))
        self._selected_description = scenario.description or ""
        self._current_steps = _deepcopy_steps(scenario.steps or [])
        self._ensure_start_step()
        self._ensure_step_tags()
        if self._selected_step_index >= len(self._current_steps):
            self._selected_step_index = len(self._current_steps) - 1
        if self._selected_step_index < 0 and self._current_steps:
            self._selected_step_index = 0
        self._rebuild_steps_model()
        self.selectedChanged.emit()
        self.selectedStepChanged.emit()

    def _ensure_start_step(self) -> None:
        if self._current_steps and str(self._current_steps[0].get("action") or "").lower() == "start":
            self._current_steps[0].setdefault("tag", "Start")
            return
        first_tag = str(self._current_steps[0].get("tag") or "") if self._current_steps else ""
        start: Dict[str, Any] = {"action": "start", "tag": "Start"}
        if first_tag:
            start["next_success_step"] = first_tag
        self._current_steps.insert(0, start)

    def _ensure_step_tags(self) -> None:
        seen: set[str] = set()
        counter = 1
        for index, step in enumerate(self._current_steps):
            tag = str(step.get("tag") or "").strip()
            if index == 0:
                tag = tag or "Start"
            if not tag or tag in seen:
                while f"Step{counter}" in seen:
                    counter += 1
                tag = f"Step{counter}"
            step["tag"] = tag
            seen.add(tag)

    def _rebuild_steps_model(self) -> None:
        rows = []
        for index, step in enumerate(self._current_steps):
            action = str(step.get("action") or "start")
            x, y = self._place(index)
            rows.append({
                "row": index,
                "index": index + 1,
                "title": self._title_for_step(step, index),
                "subtitle": self._subtitle_for_step(step),
                "action": action,
                "tag": str(step.get("tag") or ""),
                "nextOk": str(step.get("next_success_step") or ""),
                "nextErr": str(step.get("next_error_step") or ""),
                "follows": self._follows(index),
                "x": x,
                "y": y,
                "accent": "#3f714a" if index == 0 else "#b33d47" if self._is_error_target(index) else "#4c682b",
                "selected": index == self._selected_step_index,
            })
        self._steps_model.set_rows(rows)
        self.selectedStepChanged.emit()

    _columns = 3

    def _place(self, index: int) -> tuple[float, float]:
        """Where a card stands. Cards that nobody has moved stand in rows as wide as the window."""
        pos = self._current_steps[index].get("_pos")
        pos = pos if isinstance(pos, dict) else {}
        if any(isinstance(step.get("_pos"), dict) for step in self._current_steps):
            x, y = 48 + index * 290, 170 + (110 if self._is_error_target(index) else 0)
        else:
            x, y = 48 + index % self._columns * 290, 60 + index // self._columns * 150
        return self._float_or(pos.get("x"), x), self._float_or(pos.get("y"), y)

    @pyqtSlot(int)
    def setColumns(self, columns: int) -> None:  # noqa: N802
        columns = max(1, min(6, int(columns)))
        if columns != self._columns:
            self._columns = columns
            self._rebuild_steps_model()

    def _follows(self, index: int) -> str:
        """The step that comes next without a link of its own, by the rule of the engine."""
        step, tags = self._current_steps[index], {str(row.get("tag") or "") for row in self._current_steps}
        if step.get("action") == "end" or step.get("_no_default_links") or step.get("next_success_step") in tags - {""} or index + 1 >= len(self._current_steps):
            return ""
        return str(self._current_steps[index + 1].get("tag") or "")

    @staticmethod
    def _float_or(value: Any, default: float) -> float:
        try:
            return float(value)
        except Exception:
            return float(default)

    def _is_error_target(self, index: int) -> bool:
        tag = str(self._current_steps[index].get("tag") or "") if 0 <= index < len(self._current_steps) else ""
        return bool(tag and any(str(step.get("next_error_step") or "") == tag for step in self._current_steps))

    def _title_for_step(self, step: Dict[str, Any], index: int) -> str:
        action = str(step.get("action") or "start")
        return ACTION_LABELS.get(action, str(step.get("label") or step.get("description") or action.replace("_", " ").title() or f"Step {index + 1}"))

    def _subtitle_for_step(self, step: Dict[str, Any]) -> str:
        if step.get("action") == "compare":
            row = {field["key"]: field for field in step_form.describe(step)}
            condition = next((choice["label"] for choice in row["op"]["choices"] if choice["value"] == row["op"]["value"]), "")
            value = "" if row["op"]["value"] in row["value"]["hiddenValues"] else row["value"]["value"]
            return " ".join(part for part in (row["left_var"]["value"], condition, value) if part)
        if step.get("action") == "sleep":
            return f"{step.get('seconds') or 0} s"
        for key in ("url", "value", "selector", "text", "message", "name", "to_var", "scenario", "pattern"):
            value = step.get(key)
            if value not in (None, ""):
                return str(value)
        ok = step.get("next_success_step")
        err = step.get("next_error_step")
        if ok or err:
            return " / ".join(part for part in [f"ok?{ok}" if ok else "", f"err?{err}" if err else ""] if part)
        return ""

    def _selected_step(self) -> Optional[Dict[str, Any]]:
        if 0 <= self._selected_step_index < len(self._current_steps):
            return self._current_steps[self._selected_step_index]
        return None

    def _save_current(self) -> None:
        if not self._selected_name:
            return
        self._ensure_start_step()
        self._ensure_step_tags()
        self._save_scenario(self._selected_name, self._current_steps, self._selected_description)
        self._rebuild_steps_model()
        if not server_enabled():  # a team is read again when the change has reached it
            self.refresh()

    @pyqtSlot(str)
    def setCategory(self, name: str) -> None:  # noqa: N802
        name = str(name or "")
        if name not in {category for category, _ in ACTION_CATEGORY_PRESETS}:
            return
        self._selected_category = name
        self._refresh_static_models()
        self.categoryChanged.emit()

    @pyqtSlot(str)
    def selectScenario(self, name: str) -> None:  # noqa: N802
        scenario = self._get_scenario(str(name or ""))
        if scenario:
            self._selected_step_index = 0
            self._set_selected(scenario)

    @pyqtSlot()
    @pyqtSlot(str)
    def createScenario(self, title: str = "") -> None:  # noqa: N802
        if not self._ensure_allowed("manager"):
            return
        base = title.strip() or "New scenario"
        existing = {s.name.lower() for s in self._list_scenarios()}
        name = base
        index = 2
        while name.lower() in existing:
            name = f"{base} {index}"
            index += 1
        self._save_scenario(name, [{"action": "start", "tag": "Start"}], "")
        self.selectScenario(name)  # with its own steps: those of the one that was open went into it with the first change
        self.refresh()
        self._emit_message(f"Scenario {name} created")

    @pyqtSlot(str, str)
    def saveSelected(self, name: str, description: str) -> None:
        if self._saving or not self._ensure_allowed("manager"):
            return
        target = str(name or self._selected_name or "Scenario").strip() or "Scenario"
        old = self._selected_name
        self._ensure_start_step()
        self._ensure_step_tags()
        steps = _deepcopy_steps(self._current_steps)
        session = get_server_session()
        based_on = self._team_saves.base_of(old) if session.enabled else ""
        unsent = self._team_saves.forget(old) if session.enabled else None  # this save has all of it
        self._saving = True
        self.modelChanged.emit()
        def worker():
            scenario_id = revision = ""
            try:
                if session.enabled:
                    with self._team_saves.lock:
                        client = ServerClient(session)
                        rows = client.scenarios()
                        existing = next((row for row in rows if row["name"] == old), None)
                        if any(row["name"].casefold() == target.casefold() and row is not existing for row in rows):
                            raise ValueError("Another scenario already has this name")
                        payload = {"name": target, "description": description, "definition": {"steps": steps}}
                        if existing:
                            answer = client.update_scenario(existing["id"], {**payload, **({"based_on": based_on} if based_on else {})})
                            revision = str((answer or {}).get("revision") or "")
                            scenario_id = existing["id"]
                        else:
                            scenario_id = client.create_scenario(payload)["id"]
                else:
                    from app.storage import db
                    with db._STORAGE_LOCK:
                        if target != old and db.db_get_scenario(target) is not None:
                            raise ValueError("Another scenario already has this name")
                        db_save_scenario(target, steps, description)
                        if old and old != target:
                            db_delete_scenario(old)
                error = ""
            except Exception as exc:
                error = str(exc)
            def finish():
                self._saving = False
                self.modelChanged.emit()
                if error:
                    if session.enabled and old == self._selected_name and (unsent is not None or CHANGED in error):
                        self._team_saves.edited_from(old, based_on)
                        self._team_saves.remember(session, old, steps, description)  # tried again there, or kept as a copy
                        if CHANGED in error:
                            return
                    self._emit_message("Cannot save scenario: " + error)
                    return
                if session == get_server_session():
                    self._server_revisions[target] = revision
                    self._set_selected(Scenario(target, steps, description))
                    if scenario_id:
                        self._server_scenario_ids.pop(old, None)
                        self._server_scenario_ids[target] = scenario_id
                    self.refresh()
                    self.scenarioSaved.emit()
                self._emit_message(f"Scenario {target} saved")
            self.uiCall.emit(finish)
        threading.Thread(target=worker, daemon=True, name="scenario-save").start()

    @pyqtSlot()
    @pyqtSlot(str)
    def duplicateSelected(self, word: str = "copy") -> None:  # noqa: N802
        if not self._ensure_allowed("manager"):
            return
        if not self._selected_name:
            return
        base = f"{self._selected_name} {word}"
        existing = {s.name.lower() for s in self._list_scenarios()}
        name = base
        index = 2
        while name.lower() in existing:
            name = f"{base} {index}"
            index += 1
        self._save_scenario(name, _deepcopy_steps(self._current_steps), self._selected_description)
        self._selected_name = name
        self.refresh()
        self.selectScenario(name)
        self._emit_message(f"Scenario duplicated as {name}")

    @pyqtSlot()
    def deleteSelected(self) -> None:  # noqa: N802
        if not self._ensure_allowed("admin"):
            return
        if not self._selected_name:
            return
        old = self._selected_name
        if server_enabled():
            unsent = self._team_saves.forget(old)

            def delete() -> None:
                with self._team_saves.lock:
                    self._delete_scenario(old)

            def failed(text: str) -> None:
                if unsent is not None:
                    self._team_saves.remember(unsent.session, old, unsent.steps, unsent.description)
                self._emit_message(f"Cannot delete the scenario: {text}")
            later(self.uiCall.emit, delete, lambda _: self._deleted(old), failed)
            return
        self._delete_scenario(old)
        self._deleted(old)

    def _deleted(self, old: str) -> None:
        self._market_installed = {place: name for place, name in self._market_installed.items() if name != old}
        self._server_scenario_ids.pop(old, None)
        self._scenario_cache = [item for item in self._scenario_cache if item.name != old]
        if self._selected_name != old:  # another one was opened while the server was answering
            self.refresh()
            self._emit_message(f"Scenario {old} deleted")
            return
        self._selected_name = ""
        self._selected_description = ""
        self._selected_step_index = -1
        self._current_steps = []
        self._steps_model.set_rows([])
        self.refresh()
        self._emit_message(f"Scenario {old} deleted")

    @pyqtSlot(int)
    def selectStep(self, row: int) -> None:  # noqa: N802
        row = int(row)
        if 0 <= row < len(self._current_steps):
            self._selected_step_index = row
            self._rebuild_steps_model()

    @pyqtSlot(str)
    def addAction(self, action: str) -> None:  # noqa: N802
        if not self._ensure_allowed("manager"):
            return
        if not self._selected_name:
            self.createScenario()
        action = str(action or "sleep")
        insert_at = len(self._current_steps)
        step = self._default_step(action)
        self._current_steps.insert(insert_at, step)
        self._selected_step_index = insert_at
        self._save_current()

    @pyqtSlot()
    def duplicateStep(self) -> None:  # noqa: N802
        if not self._ensure_allowed("manager"):
            return
        step = self._selected_step()
        if not step:
            return
        clone = copy.deepcopy(step)
        clone.pop("tag", None)
        clone.pop("_pos", None)
        self._current_steps.insert(self._selected_step_index + 1, clone)
        self._selected_step_index += 1
        self._save_current()

    @pyqtSlot()
    def deleteStep(self) -> None:  # noqa: N802
        if not self._ensure_allowed("manager"):
            return
        idx = self._selected_step_index
        if idx <= 0 or idx >= len(self._current_steps):
            self._emit_message("Start step cannot be deleted")
            return
        removed_tag = str(self._current_steps[idx].get("tag") or "")
        self._current_steps.pop(idx)
        for step in self._current_steps:
            if step.get("next_success_step") == removed_tag:
                step.pop("next_success_step", None)
            if step.get("next_error_step") == removed_tag:
                step.pop("next_error_step", None)
        self._selected_step_index = min(idx, len(self._current_steps) - 1)
        self._save_current()

    @pyqtSlot(int)
    def moveStep(self, delta: int) -> None:  # noqa: N802
        if not self._ensure_allowed("manager"):
            return
        idx = self._selected_step_index
        target = idx + int(delta)
        if idx <= 0 or target <= 0 or idx >= len(self._current_steps) or target >= len(self._current_steps):
            return
        self._current_steps[idx], self._current_steps[target] = self._current_steps[target], self._current_steps[idx]
        self._selected_step_index = target
        self._save_current()

    @pyqtSlot(int, float, float)
    def setStepPosition(self, row: int, x: float, y: float) -> None:  # noqa: N802
        if not self._ensure_allowed("manager"):
            return
        row = int(row)
        if 0 <= row < len(self._current_steps):
            for step, (left, top) in zip(self._current_steps, [self._place(index) for index in range(len(self._current_steps))]):
                step.setdefault("_pos", {"x": left, "y": top})  # the others stay where the person sees them
            self._current_steps[row]["_pos"] = {"x": round(float(x), 2), "y": round(float(y), 2)}
            self._save_current()

    @pyqtSlot(int, int, str)
    def linkSteps(self, source_row: int, target_row: int, kind: str) -> None:  # noqa: N802
        if not self._ensure_allowed("manager"):
            return
        source_row = int(source_row)
        target_row = int(target_row)
        if not (0 <= source_row < len(self._current_steps) and 0 <= target_row < len(self._current_steps)):
            return
        target_tag = str(self._current_steps[target_row].get("tag") or "").strip()
        if not target_tag:
            self._ensure_step_tags()
            target_tag = str(self._current_steps[target_row].get("tag") or "").strip()
        key = "next_error_step" if str(kind).lower() == "err" else "next_success_step"
        self._current_steps[source_row][key] = target_tag
        self._selected_step_index = source_row
        self._save_current()
        self._emit_message(f"Linked {self._current_steps[source_row].get('tag')} -> {target_tag}")

    @pyqtSlot(int, int, str)
    def deleteLink(self, source_row: int, target_row: int, kind: str) -> None:  # noqa: N802
        if not self._ensure_allowed("manager"):
            return
        source_row = int(source_row)
        target_row = int(target_row)
        if not (0 <= source_row < len(self._current_steps) and 0 <= target_row < len(self._current_steps)):
            return
        key = "next_error_step" if str(kind).lower() == "err" else "next_success_step"
        target_tag = str(self._current_steps[target_row].get("tag") or "")
        if str(self._current_steps[source_row].get(key) or "") != target_tag:
            return
        self._current_steps[source_row].pop(key, None)
        self._selected_step_index = source_row
        self._save_current()
        self._emit_message("Link deleted")

    @pyqtSlot(str)
    def setRunProfile(self, name: str) -> None:  # noqa: N802
        self._run_profile = str(name or "").strip()
        self.runProfileChanged.emit()

    @pyqtProperty(bool, notify=marketLoadingChanged)
    def marketLoading(self) -> bool:  # noqa: N802
        return self._market_loading

    def _market_request_key(self, client) -> tuple:
        return (client.session.url, self._market_query,
                "" if self._market_category == "All" else self._market_category,
                self._market_sort)

    @pyqtSlot()
    def ensureMarketLoaded(self) -> None:  # noqa: N802
        if self._market_loaded_key != self._market_request_key(self._public_client()):
            self.refreshMarket()

    @pyqtSlot()
    def refreshMarket(self) -> None:  # noqa: N802
        if self._market_loading:
            return
        client = self._public_client()
        key = self._market_request_key(client)
        self._market_loading = True
        self.marketLoadingChanged.emit()
        self.marketChanged.emit()

        def load() -> None:
            rows, error = [], ""
            try:
                _, query, category, sort = key
                if translated_query(query):
                    rows = matching(client.market_scenarios("", category, sort), query)
                else:
                    rows = client.market_scenarios(query, category, sort)
            except Exception as exc:
                error = str(exc)
            self.marketLoaded.emit(key, rows, error)

        threading.Thread(target=load, name="camouflow-market", daemon=True).start()

    @pyqtSlot(object, object, str)
    def _finish_market_load(self, key, rows, error: str) -> None:
        self._market_loading = False
        self.marketLoadingChanged.emit()
        if key != self._market_request_key(self._public_client()):
            self.refreshMarket()
            return
        if error:
            self._market_loaded_key = None
            self._market_rows = []
            self._selected_market = {}
            self._rebuild_market_model()
            self._emit_message(f"Marketplace error: {error}")
            return
        self._market_loaded_key = key
        self._market_rows = [row for row in rows if isinstance(row, dict)]
        if key[3] == "popular" and not key[1]:
            self._market_rows = useful_first(self._market_rows)
        if not key[1] and not key[2]:
            self._market_filled = {str(row.get("category") or "") for row in self._market_rows}
        selected_id = str(self._selected_market.get("id") or "")
        self._selected_market = next((row for row in self._market_rows if str(row.get("id") or "") == selected_id), {})
        if not self._selected_market and self._market_rows:
            self._selected_market = self._market_rows[0]
        self._rebuild_market_model()

    @pyqtSlot(str)
    def searchMarket(self, query: str) -> None:  # noqa: N802
        self._market_query = str(query or "").strip()
        self.refreshMarket()

    @pyqtSlot(str)
    def setMarketCategory(self, category: str) -> None:  # noqa: N802
        value = str(category or "All").strip() or "All"
        if value not in MARKET_CATEGORIES:
            value = "All"
        self._market_category = value
        self.refreshMarket()

    @pyqtSlot(str)
    def setMarketSort(self, sort: str) -> None:  # noqa: N802
        value = str(sort or "popular").strip().lower()
        self._market_sort = "new" if value == "new" else "popular"
        self.refreshMarket()

    @pyqtSlot(str)
    def selectMarketScenario(self, scenario_id: str) -> None:  # noqa: N802
        scenario_id = str(scenario_id or "")
        selected = next((row for row in self._market_rows if str(row.get("id") or "") == scenario_id), None)
        if selected is None:
            try:
                selected = self._public_client().market_scenario(scenario_id)
            except ServerClientError as exc:
                self._emit_message(f"Marketplace error: {exc}")
                return
        if isinstance(selected, dict):
            self._selected_market = selected
            self._rebuild_market_model()

    @pyqtSlot(str)
    def installMarketScenario(self, scenario_id: str) -> None:  # noqa: N802
        scenario_id = str(scenario_id or self._selected_market.get("id") or "")
        if not scenario_id:
            self._emit_message("Select marketplace scenario first")
            return
        if self._installing:
            return  # the button was pressed twice
        self._installing = True
        self.marketChanged.emit()  # the button tells the rest: a message would lie on top of it
        client, public = self._server_client() if server_enabled() else None, self._public_client()
        taken = {str(item.name or "").lower() for item in self._list_scenarios()}

        def work() -> tuple:
            scenario = public.download_market_scenario(scenario_id)
            if not self._valid_market_definition(scenario):
                raise ValueError("Invalid marketplace scenario")
            name = self._free_name(str(scenario.get("title") or "Scenario"), taken)
            steps, description = from_outside(self._market_steps(scenario)), str(scenario.get("description") or "")
            if client:
                client.create_scenario({"name": name, "description": description, "definition": {"steps": steps}})
            else:
                init_db()
                db_save_scenario(name, steps, description)
            return name, steps, description

        place = self._market_place(scenario_id)

        def installed(result: tuple) -> None:
            self._installing = False
            self._set_selected(Scenario(*result))
            self._market_installed[place] = result[0]
            self.refresh()
            self.refreshMarket()

        def failed(text: str) -> None:
            self._installing = False
            self.marketChanged.emit()
            self._emit_message(f"Install failed: {text}")
        later(self.uiCall.emit, work, installed, failed)

    @pyqtSlot(result="QVariantList")
    def publishReview(self) -> list:  # noqa: N802
        """What everybody would read in this scenario, for the window before it is published."""
        from app.services.publish_review import review

        return [{"step": number + 1, "text": text, "stops": stops} for number, text, stops in review(self._current_steps)]

    @pyqtSlot(str, str, str, str)
    def publishSelectedToMarket(self, title: str, description: str, category: str, tags: str) -> None:  # noqa: N802
        if not self._ensure_allowed("manager"):
            return
        client = self._server_client()
        if not (server_enabled() and client):
            self._emit_message("Login to Cloud to publish")
            return
        if not self._selected_name:
            self._emit_message("Select scenario first")
            return
        self._ensure_start_step()
        self._ensure_step_tags()
        if any(row["stops"] for row in self.publishReview()):
            self._emit_message("Not published: a password, a key or a card number is written in the steps")
            return
        payload = {
            "title": str(title or self._selected_name).strip() or self._selected_name,
            "description": str(description or self._selected_description or "").strip(),
            "category": str(category or "Utility").strip() or "Utility",
            "tags": self._tags_from_text(tags),
            "version": 1,
            "source_scenario_id": self._server_scenario_ids.get(self._selected_name) or None,
            "definition": {"steps": _deepcopy_steps(self._current_steps)},
        }
        def published(_) -> None:
            self.refreshMarket()
            self._emit_message(f"Published to marketplace: {payload['title']}")
        later(self.uiCall.emit, lambda: client.publish_market_scenario(payload), published, lambda text: self._emit_message(f"Publish failed: {text}"))

    @pyqtSlot(str, result="QVariant")
    def selectedValue(self, key: str) -> Any:  # noqa: N802
        step = self._selected_step() or {}
        return step.get(str(key or ""), "")

    @pyqtSlot(result="QVariant")
    def selectedStep(self) -> Dict[str, Any]:  # noqa: N802
        return dict(self._selected_step() or {})

    def _names(self) -> List[str]:
        """Read once for a step: the fields ask at every letter."""
        if self._variable_names is None:
            from app.services import variable_names

            team = server_enabled() and self._profiles_bridge is not None
            accounts = list(getattr(self._profiles_bridge, "_accounts_index", {}).values()) if team else db_get_accounts()
            self._variable_names = variable_names.known(accounts, self._current_steps, self._shared_names())
        return self._variable_names

    @staticmethod
    def _shared_names() -> List[str]:
        try:
            return list(json.loads(db_get_setting("shared_variables") or "{}"))
        except (TypeError, ValueError):
            return []

    @pyqtSlot(str, bool, result="QVariantList")
    def offerVariables(self, before: str, empty: bool) -> list:  # noqa: N802
        from app.services.variable_names import offer

        return offer(before, self._names(), empty)

    @pyqtSlot(str, result=str)
    def unknownVariable(self, text: str) -> str:  # noqa: N802
        from app.services.variable_names import unknown

        return unknown(text, self._names())

    def _reset_step_draft(self) -> None:
        self._variable_names = None
        self._step_draft = dict(self._selected_step() or {})
        self.stepDraftChanged.emit()
        self.stepLoaded.emit()

    @pyqtProperty("QVariantList", notify=stepDraftChanged)
    def stepForm(self) -> list:  # noqa: N802
        return step_form.describe(self._step_draft)

    @pyqtSlot(result=str)
    def stepAddress(self) -> str:  # noqa: N802
        """The page where the selected step most likely works: the last address opened before it."""
        for step in reversed(self._current_steps[:max(0, self._selected_step_index)]):
            address = str(step.get("url") or step.get("value") or "") if step.get("action") in ("goto", "new_tab") else ""
            if address and "{{" not in address:
                return address
        return ""

    @pyqtProperty(str, notify=stepDraftChanged)
    def stepAction(self) -> str:  # noqa: N802
        return str(self._step_draft.get("action") or "")

    @pyqtProperty(str, notify=stepDraftChanged)
    def stepExtra(self) -> str:  # noqa: N802
        extra = step_form.extra(self._step_draft)
        return json.dumps(extra, ensure_ascii=False, indent=2) if extra else ""

    @pyqtProperty("QVariantList", notify=stepDraftChanged)
    def stepTargets(self) -> list:  # noqa: N802
        """Steps this one can continue with. Several steps may share an action, so the tag is shown too."""
        rows = [{"value": "", "label": "Next step in order"}]
        for index, step in enumerate(self._current_steps):
            tag = str(step.get("tag") or "")
            if tag and index and index != self._selected_step_index:
                title = self._title_for_step(step, index)
                rows.append({"value": tag, "label": tag if title.lower() == tag.lower() else f"{tag} ({title})"})
        known = {row["value"] for row in rows}
        for key in ("next_success_step", "next_error_step"):
            target = str(self._step_draft.get(key) or "")
            if target and target not in known:
                known.add(target)
                rows.append({"value": target, "label": f"{target} (missing step)"})
        return rows

    @pyqtSlot(str)
    def changeStepAction(self, action: str) -> None:  # noqa: N802
        """Turn the draft into another action, keeping what both actions understand."""
        if self._selected_step_index <= 0 or action not in step_form.FIELDS or action in {"start", self.stepAction}:
            return
        old, new = self._step_draft, self._default_step(action)
        shared = {row["key"]: row["value"] for row in step_form.describe(old) if row["value"] not in ("", None)}
        kept = {key: value for key, value in shared.items() if key in {"selector", "selector_type", "timeout_ms", "url"}
                and key in {row["key"] for row in step_form.describe(new)}}
        new = step_form.apply(new, kept) if kept else new
        new.update({key: old[key] for key in ("tag", "next_success_step", "next_error_step", "_pos") if key in old})
        self._step_draft = new
        self.stepDraftChanged.emit()

    @pyqtSlot(str, str, str, str, str, result=str)
    def saveStepForm(self, tag: str, values_json: str, next_success: str, next_error: str, extra_json: str) -> str:  # noqa: N802
        """Save the edited step; returns what to correct, or an empty string."""
        if not self._ensure_allowed("manager"):
            return "You cannot change this scenario"
        index = self._selected_step_index
        if not 0 <= index < len(self._current_steps):
            return "Select a step first"
        try:
            extra = json.loads(extra_json) if extra_json.strip() else {}
            if not isinstance(extra, dict):
                raise ValueError
        except ValueError:
            return "Other settings must be a JSON object"
        old = self._current_steps[index]
        old_tag = str(old.get("tag") or "")
        tag = tag.strip() or old_tag
        if index and any(str(step.get("tag") or "") == tag for position, step in enumerate(self._current_steps) if position != index):
            return f'Another step is already called "{tag}"'
        draft = dict(self._step_draft)
        try:
            if draft.get("action") == "python":
                step = {**draft, **extra}
            else:
                step = step_form.apply(draft, json.loads(values_json), extra)
            for key, target in (("next_success_step", next_success.strip()), ("next_error_step", next_error.strip())):
                step.pop(key, None)
                if target:
                    step[key] = target
            if tag:
                step["tag"] = tag
            if index == 0:
                step["action"], step["tag"] = "start", "Start"
            if step.get("action") == "python":
                from app.services.python_script import validate_script
                validate_script(step)
        except (ValueError, SyntaxError, TypeError) as exc:
            return str(exc)
        if index and old_tag and tag != old_tag:
            # Arrows point to steps by name, so a renamed step keeps its incoming arrows.
            for other in self._current_steps:
                for key in ("next_success_step", "next_error_step", "true_step", "false_step"):
                    if other.get(key) == old_tag:
                        other[key] = tag
        self._current_steps[index] = step
        self._save_current()
        self._emit_message("Step saved")
        return ""

    @pyqtSlot(QQuickTextDocument)
    def highlightPython(self, document):
        from app.ui.python_highlighter import PythonHighlighter
        if document is None:
            return
        text_document = document.textDocument()
        if not text_document.property("pythonHighlighted"):
            if not hasattr(self, "_python_highlighters"):
                self._python_highlighters = {}
            key = id(text_document)
            self._python_highlighters[key] = PythonHighlighter(text_document)
            text_document.destroyed.connect(lambda: self._python_highlighters.pop(key, None))
            text_document.setProperty("pythonHighlighted", True)

    @pyqtSlot(QQuickTextDocument, int, int, bool, result="QVariantMap")
    def indentPython(self, document, start, end, unindent):
        from PyQt6.QtGui import QTextCursor
        if document is None:
            return {}
        text_document = document.textDocument()
        start_block = text_document.findBlock(start)
        end_block = text_document.findBlock(max(start, end - 1))
        cursor = QTextCursor(text_document)
        begin = start_block.position()
        finish = end_block.position() + end_block.length() - 1
        cursor.setPosition(begin)
        cursor.setPosition(finish, QTextCursor.MoveMode.KeepAnchor)
        rows = cursor.selectedText().split("\u2029")
        if unindent:
            rows = [row[min(4, len(row) - len(row.lstrip(" "))):] for row in rows]
        else:
            rows = ["    " + row for row in rows]
        replacement = "\n".join(rows)
        cursor.beginEditBlock()
        cursor.insertText(replacement)
        cursor.endEditBlock()
        return {"start": begin, "end": cursor.position()}

    @pyqtSlot(str, result="QVariantMap")
    def checkPython(self, code):
        from app.services.python_script import validate_script
        try:
            validate_script({"script_api_version": 1, "code": code})
            return {"ok": True, "message": "Syntax valid. Code has not been executed.", "line": 0}
        except (ValueError, SyntaxError, TypeError) as exc:
            return {"ok": False, "message": str(exc), "line": getattr(exc, "lineno", 0) or 0}

    @pyqtSlot(str, str, str, int, result=bool)
    def savePythonStep(self, code, inputs_json, result_variable, timeout_ms):
        from app.services.python_script import validate_script
        if not self._ensure_allowed("manager") or self._selected_step_index <= 0:
            return False
        try:
            step = dict(self._current_steps[self._selected_step_index])
            if step.get("action") != "python":
                raise ValueError("Select a Python block first")
            step.update(code=code, inputs=json.loads(inputs_json), result_variable=result_variable.strip(),
                        timeout_ms=timeout_ms, script_api_version=1)
            validate_script(step)
            updated = _deepcopy_steps(self._current_steps)
            updated[self._selected_step_index] = step
            self._current_steps = updated
            self._rebuild_steps_model()
            self.selectedStepChanged.emit()
            self.saveSelected(self._selected_name, self._selected_description)
            return True
        except Exception as exc:
            self._emit_message(str(exc))
            return False

    def _default_step(self, action: str) -> Dict[str, Any]:
        if action == "python":
            from app.services.python_script import DEFAULT_CODE
            return {"action": "python", "script_api_version": 1, "code": DEFAULT_CODE,
                    "inputs": {}, "result_variable": "script_result", "timeout_ms": 60000}
        if action == "start":
            return {"action": "start", "tag": "Start"}
        if action == "goto":
            return {"action": "goto", "url": "https://example.com", "value": "https://example.com"}
        if action == "wait_for_load_state":
            return {"action": action, "state": "load", "timeout_ms": 60000}
        if action == "wait_element":
            return {"action": action, "selector": "body", "selector_type": "css", "timeout_ms": 10000}
        if action == "sleep":
            return {"action": action, "seconds": 1.0}
        if action == "click":
            return {"action": action, "selector": "button", "selector_type": "css"}
        if action == "type":
            return {"action": action, "selector": "input", "selector_type": "css", "text": "text", "value": "text", "clear": True}
        if action == "answer_dialog":
            return {"action": action, "answer": "accept", "scope": "next"}
        if action == "set_var":
            return {"action": action, "name": "variable", "value": "value"}
        if action == "parse_var":
            return {"action": action, "from_var": "variable", "pattern": "{{value}}", "targets_string": "{{value}}"}
        if action == "extract_text":
            return {"action": action, "selector": "body", "selector_type": "css", "to_var": "text"}
        if action == "http_request":
            return {"action": action, "method": "GET", "value": "https://example.com", "response_var": "response"}
        if action == "compare":
            return {"action": action, "left_var": "variable", "op": "equals", "value": "value"}
        if action == "new_tab":
            return {"action": action, "value": "https://example.com"}
        if action in {"switch_tab", "close_tab"}:
            return {"action": action, "tab_index": 0}
        if action == "set_tag":
            return {"action": action, "value": "tag"}
        if action == "run_scenario":
            return {"action": action, "scenario": ""}
        if action == "log":
            return {"action": action, "message": "message", "value": "message"}
        if action == "write_file":
            return {"action": action, "filename": "output.txt", "value": "{{variable}}"}
        return {"action": action}

    @pyqtSlot()
    def runSelected(self) -> None:  # noqa: N802
        if not self._ensure_allowed("operator"):
            return
        if not self._selected_name:
            self._emit_message("Select scenario first")
            return
        self._save_current()
        scenario = self._get_scenario(self._selected_name)
        if not scenario:
            self._emit_message("Select scenario first")
            return
        error = self._validate_scenario(scenario)
        if error:
            self._emit_message(error)
            return
        if self._run_cancel_event is not None:
            self._emit_message("A scenario run is already in progress")
            return
        if server_enabled() and self._profiles_bridge is not None and hasattr(self._profiles_bridge, "_server_accounts"):
            all_accounts = self._profiles_bridge._server_accounts()
        else:
            all_accounts = db_get_accounts()
        if self._run_profile:
            accounts = [acc for acc in all_accounts if str(acc.get("name") or "") == self._run_profile]
        else:
            accounts = all_accounts[:1]
        if not accounts:
            self._emit_message("Select profile to run")
            return

        if getattr(self, "operations", None):
            self.operations.enqueue("\n".join(a["name"] for a in accounts), scenario.name, "", "unchanged", "")
            self._app_state.setPage("ScenarioRuns")
        else:
            self._emit_message("Execution queue is not initialized")

    @pyqtSlot(str, str, int)
    def runForTag(self, tag: str, scenario_name: str, max_accounts: int) -> None:  # noqa: N802
        if not self._ensure_allowed("operator"):
            return
        tag = str(tag or "").strip()
        scenario_name = str(scenario_name or self._selected_name or "").strip()
        if tag == "All tags":
            tag = ""
        if not scenario_name:
            self._emit_message("Select scenario first")
            return
        scenario = self._get_scenario(scenario_name)
        if not scenario:
            self._emit_message("Scenario not found")
            return
        error = self._validate_scenario(scenario)
        if error:
            self._emit_message(error)
            return
        if self._run_cancel_event is not None:
            self._emit_message("A scenario run is already in progress")
            return
        try:
            limit = max(1, int(max_accounts or 1))
        except Exception:
            limit = 1
        if server_enabled() and self._profiles_bridge is not None and hasattr(self._profiles_bridge, "_server_accounts"):
            all_accounts = self._profiles_bridge._server_accounts()
        else:
            all_accounts = db_get_accounts()
        accounts = [
            acc for acc in all_accounts
            if not tag or str(acc.get("stage") or "No tag") == tag
        ]
        if not accounts:
            self._emit_message("No profiles for selected tag")
            return

        if getattr(self, "operations", None):
            self.operations.enqueue("\n".join(a["name"] for a in accounts[:limit]), scenario.name, "", "unchanged", "")
            self._app_state.setPage("ScenarioRuns")
        else:
            self._emit_message("Execution queue is not initialized")

    @pyqtSlot()
    def cancelRun(self) -> None:  # noqa: N802
        if getattr(self, "operations", None):
            jobs = [j for j in self.operations.queue.snapshot() if j["scenario"] == self._selected_name and j["status"] == "running"]
            for job in jobs:
                self.operations.cancel(job["id"])
            self._emit_message("Cancellation requested for active runs of this scenario" if jobs else "No active runs for this scenario")
            return
        if self._run_cancel_event is None:
            return
        self._run_cancel_event.set()
        self._emit_message("Cancel requested. The current step will finish first.")

    @staticmethod
    def _validate_scenario(scenario: Scenario) -> str:
        steps = scenario.steps or []
        if not steps:
            return "Scenario has no steps"
        for index, step in enumerate(steps, start=1):
            if not isinstance(step, dict):
                return f"Step {index} must be an object"
            action = str(step.get("action") or "").strip()
            if action not in ACTION_LABELS:
                return f"Step {index}: unsupported action '{action or 'empty'}'"
            if action == "python":
                from app.services.python_script import validate_script
                try:
                    validate_script(step)
                except (ValueError, SyntaxError, TypeError) as exc:
                    return f"Step {index}: {exc}"
            if action in {"goto", "new_tab", "http_request"} and not str(step.get("url") or step.get("value") or "").strip():
                return f"Step {index}: URL is required"
            if action in {"click", "type", "wait_element", "extract_text"} and not str(step.get("selector") or "").strip():
                return f"Step {index}: selector is required"
        return ""

    def _create_cloud_runs(self, scenario: Scenario, accounts: List[Dict[str, Any]]) -> Dict[str, str]:
        client = self._server_client()
        if not (server_enabled() and client):
            return {}
        scenario_id = self._server_scenario_ids.get(scenario.name, "")
        run_ids: Dict[str, str] = {}
        for acc in accounts:
            profile_name = str(acc.get("name") or "")
            try:
                run = client.create_scenario_run({
                    "scenario_id": scenario_id or None,
                    "profile_id": str(acc.get("id") or "") or None,
                    "scenario_name": scenario.name,
                    "profile_name": profile_name,
                    "logs": {"source": "desktop"},
                })
                run_ids[profile_name] = str(run.get("id") or "")
            except ServerClientError as exc:
                self._emit_message(f"Cannot create scenario run: {exc}")
        self._refresh_runs()
        return run_ids

    def _finish_cloud_runs(
        self,
        run_ids: Dict[str, str],
        accounts: List[Dict[str, Any]],
        processed: List[Dict[str, Any]],
        started: float,
        *,
        canceled: bool = False,
    ) -> None:
        if not run_ids:
            return
        processed_names = {str(acc.get("name") or "") for acc in processed}
        duration_ms = int((time.monotonic() - started) * 1000)
        client = self._server_client()
        if not client:
            return
        for acc in accounts:
            name = str(acc.get("name") or "")
            run_id = run_ids.get(name)
            if not run_id:
                continue
            status = "success" if name in processed_names else ("canceled" if canceled else "failed")
            error = "" if status == "success" else ("Canceled by user" if canceled else "Scenario returned unsuccessful result")
            try:
                client.update_scenario_run(run_id, {
                    "status": status,
                    "error": error,
                    "duration_ms": duration_ms,
                    "logs": {"processed": status == "success"},
                })
            except ServerClientError as exc:
                self._emit_message(f"Cannot update scenario run: {exc}")

    def _fail_cloud_runs(self, run_ids: Dict[str, str], started: float, exc: Exception) -> None:
        if not run_ids:
            return
        duration_ms = int((time.monotonic() - started) * 1000)
        client = self._server_client()
        if not client:
            return
        for run_id in run_ids.values():
            if not run_id:
                continue
            try:
                client.update_scenario_run(run_id, {
                    "status": "failed",
                    "error": str(exc),
                    "duration_ms": duration_ms,
                    "logs": {"exception": type(exc).__name__},
                })
            except ServerClientError:
                continue
