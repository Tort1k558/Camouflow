"""Saved scenarios presented as tasks, using the existing execution queue."""

import csv
import io
import copy
from pathlib import Path

from PyQt6.QtCore import QObject, QUrl, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QDesktopServices

from app.services import site_visits
from app.services.task_inputs import address_input, csv_rows, csv_template, element_inputs, first_address, input_fields
from app.storage import db
from app.ui.bridge.models import DictListModel


class TasksBridge(QObject):
    changed = pyqtSignal()

    def __init__(self, operations, scenarios, state, parent=None):
        super().__init__(parent)
        self.operations, self.scenarios, self.state = operations, scenarios, state
        self._model = DictListModel(["name", "description", "steps", "status", "profile", "job"], parent=self)
        self._selected = ""
        self._steps = []
        self._fields = []
        self._problem = ""
        self._latest = {}
        self._search_query = ""
        self._task_rows = []
        self._csv_rows, self._csv_name, self._batch_runs = [], "", []
        self._editing = {}  # the repeating task that is being changed
        self._workspace = operations._workspace()
        scenarios.modelChanged.connect(self.refresh)
        operations.changed.connect(self.refresh)
        state.cloudChanged.connect(self.refresh)
        self.refresh()

    @pyqtProperty(QObject, constant=True)
    def model(self):
        return self._model

    @pyqtProperty(str, notify=changed)
    def searchQuery(self):
        return self._search_query

    @pyqtSlot(str)
    def setSearch(self, query):
        query = str(query or "")
        if query == self._search_query:
            return
        self._search_query = query
        self._apply_search()
        self.changed.emit()

    def _apply_search(self):
        query = self._search_query.strip().casefold()
        rows = [
            row for row in self._task_rows
            if not query or query in " ".join(str(row.get(key) or "") for key in ("name", "description")).casefold()
        ]
        if rows != self._model.rows():
            self._model.set_rows(rows)

    @pyqtProperty(str, notify=changed)
    def selectedName(self):
        return self._selected

    @pyqtProperty("QVariantList", notify=changed)
    def inputFields(self):
        elements = element_inputs(self._steps)
        known = getattr(self, "_editing", {}).get("inputs", {})
        return [{**field, "element": field["name"] in elements, **({"value": str(known[field["name"]])} if field["name"] in known else {})} for field in self._fields]

    @pyqtProperty("QVariantMap", notify=changed)
    def editing(self):
        return {**{key: self._editing[key] for key in ("id", "profiles", "minutes")}, "addresses": "\n".join(self._editing.get("addresses") or [])} if self._editing else {}

    @pyqtSlot(str, result=bool)
    def editRepeat(self, repeat_id):  # noqa: N802
        row = next((row for row in self.operations.repeating.rows if row["id"] == repeat_id and row["workspace"] == self._workspace), None)
        if row is None:
            return False
        self.select(row["scenario"])
        if self._selected != row["scenario"]:
            return False
        self._editing = copy.deepcopy(row)
        self.changed.emit()
        return True

    @pyqtSlot()
    def stopEditing(self):  # noqa: N802
        self._editing = {}
        self.changed.emit()

    @pyqtSlot("QVariantMap", result=str)
    def firstAddress(self, inputs):
        return first_address(self._steps, inputs)

    @pyqtProperty(str, notify=changed)
    def problem(self):
        return self._problem

    @pyqtProperty("QVariantList", notify=changed)
    def csvRows(self):
        return [{"row": row["row"], "summary": " | ".join(row["inputs"].values()),
                 "duplicate": row["duplicate_of"]} for row in self._csv_rows]

    @pyqtProperty(str, notify=changed)
    def csvName(self):
        return self._csv_name

    @pyqtProperty("QVariantList", notify=changed)
    def batchRuns(self):
        return [{key: row.get(key, "") for key in ("id", "batch_row", "status", "error")}
                for row in self._batch_runs]

    @pyqtProperty("QVariantMap", notify=changed)
    def lastRun(self):
        job = self._latest.get(self._selected, {})
        return {key: job.get(key, "") for key in ("id", "status", "profile", "error")}

    @pyqtProperty(str, notify=changed)
    def review(self):
        warnings = self._steps[0].get("_recording_warnings", []) if self._steps else []
        notes = [str(warning) for warning in warnings] if isinstance(warnings, list) else ["Invalid recording warnings"]
        notes.append("The task may change something on the site: look at its steps before the first run. What you enter here stays in the queue on this computer, so no passwords.")
        return "\n".join(notes)

    @pyqtSlot()
    def refresh(self):
        workspace = self.operations._workspace()
        if workspace != self._workspace:
            self._workspace = workspace
            self._selected, self._steps, self._fields, self._problem = "", [], [], ""
            self._editing = {}
            self._csv_rows, self._csv_name = [], ""
        jobs = {job["id"]: job for job in self.operations.history.list(workspace, limit=500)}
        jobs.update({job["id"]: job for job in self.operations.queue.snapshot() if job.get("workspace") == workspace})
        batches = [job for job in jobs.values() if job.get("batch_id") and job.get("scenario") == self._selected]
        batch_id = max(batches, key=lambda job: job.get("created", 0)).get("batch_id") if batches else ""
        self._batch_runs = sorted([job for job in batches if job["batch_id"] == batch_id],
                                  key=lambda job: (job["batch_row"], job.get("created", 0)))
        latest = {}
        for job in reversed(self.operations.queue.snapshot()):
            if job.get("workspace") == workspace:
                latest.setdefault(job["scenario"], job)
        for job in self.operations.history.list(workspace, limit=500):
            latest.setdefault(job["scenario"], job)
        self._latest = latest
        scenarios = self.scenarios._list_scenarios()
        self._task_rows = [
            {"name": scenario.name, "description": scenario.description or "",
             "steps": max(0, len(scenario.steps) - 1),
             "status": latest.get(scenario.name, {}).get("status", "Not run yet"),
             "profile": latest.get(scenario.name, {}).get("profile", ""),
             "job": latest.get(scenario.name, {}).get("id", "")}
            for scenario in scenarios
        ]
        self._apply_search()
        if self._selected and not any(scenario.name == self._selected for scenario in scenarios):
            self._selected, self._steps, self._fields = "", [], []
            self._csv_rows, self._csv_name = [], ""
        if self._csv_rows:
            scenario = self.scenarios._get_scenario(self._selected)
            if scenario is None or scenario.steps != self._steps:
                self._csv_rows, self._csv_name = [], ""
        self.changed.emit()

    @pyqtSlot(str)
    def select(self, name):
        scenario = self.scenarios._get_scenario(name)
        if scenario is None:
            self.state.notify("Task no longer exists; refresh the task list")
            return
        self._selected, self._steps = scenario.name, copy.deepcopy(scenario.steps)
        self._editing = {}
        self._csv_rows, self._csv_name = [], ""
        try:
            self._fields = input_fields(self._steps)
            self._problem = self.scenarios._validate_scenario(scenario)
        except ValueError as exc:
            self._fields, self._problem = [], str(exc)
        self.refresh()

    @pyqtSlot(str, "QVariantMap", result=bool)
    def run(self, profile, inputs):
        if not self._ready():
            return False
        return self.operations.enqueueTask(profile, self._selected, inputs)

    @pyqtSlot("QVariantList", "QVariantMap", result=bool)
    def runOn(self, names, inputs):  # noqa: N802
        return self._ready() and self.operations.run_task([str(name) for name in names], self._selected, inputs)

    @pyqtProperty(str, notify=changed)
    def addressField(self):  # noqa: N802
        return address_input(self._steps) if self._steps and not self._problem else ""

    @pyqtSlot(str, result="QVariantMap")
    def addressesIn(self, text):  # noqa: N802
        """How many addresses are in the list, or what is wrong with it."""
        try:
            found = site_visits.addresses(text)
            return {"count": len(found), "first": found[0] if found else "", "error": ""}
        except ValueError as problem:
            return {"count": 0, "first": "", "error": str(problem)}

    @pyqtSlot("QVariantList", "QVariantMap", str, result=bool)
    def runAddresses(self, names, inputs, text):  # noqa: N802
        if not self._ready() or not self.addressField:
            return False
        try:
            addresses = site_visits.addresses(text)
        except ValueError as problem:
            self.state.notify(str(problem))
            return False
        return self.operations.run_addresses([str(name) for name in names], self._selected, dict(inputs), self.addressField, addresses)

    @pyqtSlot("QVariantList", "QVariantMap", int, result=bool)
    def repeatOn(self, names, inputs, minutes):  # noqa: N802
        if not self._ready():
            return False
        names = [str(name) for name in names]
        if not self._editing:
            return self.operations.add_repeat(names, self._selected, inputs, minutes)
        saved = self.operations.change_repeat(self._editing["id"], names, inputs, minutes)
        if saved:
            self.stopEditing()
        return saved

    @pyqtSlot("QVariantList", "QVariantMap", int, str, result=bool)
    def repeatAddresses(self, names, inputs, minutes, text):  # noqa: N802
        if not self._ready() or not self.addressField:
            return False
        try:
            addresses = site_visits.addresses(text)
        except ValueError as problem:
            self.state.notify(str(problem))
            return False
        names, what = [str(name) for name in names], (dict(inputs), minutes, self.addressField, addresses)
        if not self._editing:
            return self.operations.add_repeat(names, self._selected, *what)
        saved = self.operations.change_repeat(self._editing["id"], names, *what)
        if saved:
            self.stopEditing()
        return saved

    def _ready(self):
        if self._problem or not self._selected or self._workspace != self.operations._workspace():
            return False
        scenario = self.scenarios._get_scenario(self._selected)
        if scenario is None or scenario.steps != self._steps:
            self.state.notify("Task changed. Select it again and review the updated inputs before running.")
            return False
        return True

    @pyqtSlot(result=str)
    def excelDivider(self):  # noqa: N802
        """What Excel of this Windows divides cells of a CSV file with."""
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\International") as key:
                return ";" if winreg.QueryValueEx(key, "sList")[0].strip() == ";" else ","
        except (ImportError, OSError):
            return ","

    @pyqtSlot(str, str, result=bool)
    def importCsv(self, source, delimiter):
        self._csv_rows, self._csv_name = [], ""
        try:
            if not self._ready():
                return False
            path = Path(QUrl(source).toLocalFile() if source.startswith("file:") else source)
            unused = []
            if path.suffix.lower() in (".xlsx", ".xlsm"):
                from app.services.workbook_read import rows
                text = io.StringIO(newline="")
                csv.writer(text).writerows(rows(path))
                self._csv_rows = csv_rows(self._steps, text.getvalue().encode("utf-8"), ",", unused)
            else:
                with path.open("rb") as stream:
                    self._csv_rows = csv_rows(self._steps, stream.read(1024 * 1024 + 1), delimiter, unused)
            if unused:
                self.state.notify(f"Columns that this task does not use: {', '.join(unused)[:200]}")
            self._csv_name = path.name
            return True
        except (OSError, ValueError) as exc:
            self.state.notify(str(exc))
            return False
        finally:
            self.changed.emit()

    @pyqtSlot(str, str)
    def exportCsvTemplate(self, destination, delimiter):
        try:
            if not self._ready():
                return
            path = Path(QUrl(destination).toLocalFile() if destination.startswith("file:") else destination)
            if path.suffix.lower() != ".csv":
                raise ValueError("Choose a CSV file")
            path.write_text(csv_template(self._steps, delimiter), encoding="utf-8-sig", newline="")  # Excel reads Russian words only with the mark
        except (OSError, ValueError) as exc:
            self.state.notify(str(exc))

    @pyqtSlot(str, bool, result=bool)
    def runBatch(self, profile, skip_duplicates):
        if not self._ready() or not self._csv_rows:
            return False
        rows = [row for row in self._csv_rows if not skip_duplicates or not row["duplicate_of"]]
        if not self.operations.enqueue_batch(profile, self._selected, rows):
            return False
        self._csv_rows, self._csv_name = [], ""
        self.changed.emit()
        return True

    @pyqtSlot(str)
    def inspectBatchRun(self, job_id):
        if any(job["id"] == job_id for job in self._batch_runs):
            self.operations.selectJob(job_id)
            self.state.setPage("ScenarioRuns")

    @pyqtSlot()
    def openBatchOutputs(self):
        if not self._batch_runs:
            return
        path = (db.OUTPUTS_DIR / "batches" / self._batch_runs[0]["batch_id"]).resolve()
        if not path.is_relative_to(db.OUTPUTS_DIR.resolve()) or not path.is_dir():
            self.state.notify("No Write file results yet. Browser artifacts are in run details.")
        elif not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            self.state.notify("Could not open batch results")

    @pyqtSlot()
    def edit(self):
        if self._selected:
            self.scenarios.selectScenario(self._selected)
            self.state.setPage("Scenarios")

    @pyqtSlot()
    def inspect(self):
        job = self._latest.get(self._selected)
        if job:
            self.operations.selectJob(job["id"])
            self.state.setPage("ScenarioRuns")
