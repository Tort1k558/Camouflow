"""Input forms for recorded and AI-generated scenarios."""

import csv
import io
import re
from pathlib import Path

from app.services.ai_agent.to_steps import RESERVED_VARIABLES, compile_workflow, parameterize_steps


def input_fields(steps):
    if not steps or not isinstance(steps[0], dict):
        raise ValueError("Task has no start step")
    names = steps[0].get("_required_inputs", [])
    labels = steps[0].get("_input_labels", {})
    known = steps[0].get("_input_defaults", {})
    known = known if isinstance(known, dict) else {}
    if (not isinstance(names, list) or len(names) > 20 or not isinstance(labels, dict)
            or any(not isinstance(name, str) or name in RESERVED_VARIABLES
                   or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,49}", name) for name in names)
            or len(set(names)) != len(names)):
        raise ValueError("Invalid task input definition")
    fields = []
    for name in names:
        label = labels.get(name, name.replace("_", " ").capitalize())
        if not isinstance(label, str) or not label.strip() or len(label) > 100:
            raise ValueError("Invalid task input label")
        fields.append({"name": name, "label": label, "value": str(known.get(name) or "")[:10000]})
    return fields


def element_inputs(steps):
    """Inputs that stand for an element of a page: a person can point at it instead of writing a selector."""
    return {name for step in steps for name in re.findall(r"\{\{(\w+)\}\}", str(step.get("selector") or ""))}


def address_input(steps):
    """The input that is the whole address of the first page; a list of addresses can stand in its place."""
    step = next((step for step in steps if step.get("action") in ("goto", "new_tab")), {})
    found = re.fullmatch(r"\{\{(\w+)\}\}", str(step.get("url") or step.get("value") or "").strip())
    return found[1] if found and found[1] in (steps[0].get("_required_inputs") or []) else ""


def first_address(steps, values):
    """The page that the task opens first, with what is filled in; empty while something is missing."""
    step = next((step for step in steps if step.get("action") in ("goto", "new_tab")), {})
    address = re.sub(r"\{\{(\w+)\}\}", lambda found: str(values.get(found[1]) or found[0]), str(step.get("url") or step.get("value") or ""))
    return "" if "{{" in address else address.strip()


def validate_inputs(steps, values):
    fields = input_fields(steps)
    if not isinstance(values, dict) or set(values) != {field["name"] for field in fields}:
        raise ValueError("Fill all task inputs; unexpected inputs are not allowed")
    if any(not isinstance(value, str) or not value.strip() or len(value) > 10000 for value in values.values()):
        raise ValueError("Each task input needs a non-empty value (up to 10,000 characters)")
    return dict(values)


def csv_rows(steps, payload, delimiter=","):
    """Validate the whole import before any row can enter the queue."""
    names = [field["name"] for field in input_fields(steps)]
    if not names:
        raise ValueError("Choose a task with changing inputs")
    if delimiter not in {",", ";"}:
        raise ValueError("Choose comma or semicolon as the CSV separator")
    if not isinstance(payload, bytes) or len(payload) > 1024 * 1024:
        raise ValueError("CSV must be at most 1 MiB")
    try:
        reader = csv.reader(io.StringIO(payload.decode("utf-8-sig"), newline=""), delimiter=delimiter, strict=True)
        header = next(reader, [])
        if len(header) != len(names) or set(header) != set(names):
            raise ValueError("CSV headers must match: " + delimiter.join(names))
        rows, seen = [], {}
        for number, values in enumerate(reader, start=1):
            if number > 200:
                raise ValueError("CSV safety limit: 200 data rows")
            if len(values) != len(header):
                raise ValueError(f"Data row {number}: wrong number of columns")
            try:
                inputs = validate_inputs(steps, dict(zip(header, values)))
            except ValueError as exc:
                raise ValueError(f"Data row {number}: {exc}") from exc
            key = tuple(inputs[name] for name in names)
            rows.append({"row": number, "inputs": inputs, "duplicate_of": seen.get(key, 0)})
            seen.setdefault(key, number)
        if not rows:
            raise ValueError("CSV has no data rows")
        return rows
    except (UnicodeDecodeError, csv.Error) as exc:
        raise ValueError("Invalid UTF-8 CSV: " + str(exc)) from exc


def csv_template(steps, delimiter=","):
    names = [field["name"] for field in input_fields(steps)]
    if not names or delimiter not in {",", ";"}:
        raise ValueError("Choose a task with changing inputs and a valid separator")
    output = io.StringIO(newline="")
    csv.writer(output, delimiter=delimiter).writerow(names)
    return output.getvalue()


# Steps that leave nothing behind in the program: a list of pages with only these goes through one window.
_ONE_WINDOW = frozenset({"start", "end", "goto", "wait_for_load_state", "wait_element", "sleep", "click", "press", "type", "select_option", "set_checked",
                         "answer_dialog", "extract_text", "compare", "log", "write_file", "new_tab", "switch_tab", "close_tab"})


def one_window(job):
    return bool(job.get("launch_item")) and job.get("policy") == "unchanged" and not job.get("debug") and all(step.get("action") in _ONE_WINDOW for step in job["steps"])


def configure_task_run(runner, job, outputs):
    if "inputs" in job:
        runner._transient_inputs = validate_inputs(job["steps"], job["inputs"])
        runner.variables.update(runner._transient_inputs)
    if job.get("batch_id"):
        if any(not re.fullmatch(r"[a-f0-9]{32}", str(job.get(key, ""))) for key in ("batch_id", "id")):
            raise ValueError("Invalid batch run identity")
        runner._output_directory = Path(outputs) / "batches" / job["batch_id"] / job["id"]


def recording_candidates(steps):
    candidates = []
    seen = set()
    for step in steps:
        action = step.get("action")
        if action not in {"goto", "type", "select_option"} or step.get("required_variable"):
            continue
        value = step.get("url") or step.get("value") or step.get("text")
        if not isinstance(value, str) or not value or "{{" in value or value in seen:
            continue
        seen.add(value)
        label = step.get("field_label") or {"goto": "Website URL", "type": "Text field", "select_option": "Selection"}[action]
        candidates.append({"value": value, "label": label, "step": step.get("tag", ""), "own": not step.get("field_label")})
    return candidates


def with_page(step, name):
    cells = step.get("cells")
    if step.get("action") != "write_file" or not isinstance(cells, dict) or "{{%s}}" % name in cells.values():
        return step
    cells = {**cells, next(column for column in ("URL", "URL 2", "URL 3") if column not in cells): "{{%s}}" % name}
    return {**step, "cells": cells, "columns": ";".join(cells), "value": ";".join(cells.values())}


AI_ANSWERS = "answers.csv"


def prepare_ai(steps, parameters, outputs, words=None):
    """What the AI did, as a task like a recorded one: the page can be changed, and the answers of all runs come as one table."""
    words = {"time": "Time", "profile": "Profile", "page": "Page address", **(words or {})}
    compiled = compile_workflow(steps, parameters, outputs)
    result = compiled[:len(compiled) - len(outputs)]  # without the separate files of the check
    first = next((step for step in result if step.get("action") in ("goto", "new_tab")), {})
    address = str(first.get("url") or first.get("value") or "")
    name = next(name for name in ("page_url", "start_page_url", "first_page_url") if name not in outputs and name not in parameters)
    if re.match(r"https?://", address) and "{{" not in address and len(parameters) < 20:
        result = parameterize_steps(result, {name: address})
        result[0]["_input_labels"] = {**result[0].get("_input_labels", {}), name: words["page"]}
        result[0]["_input_defaults"] = {name: address}  # the first run repeats what has just been seen
    cells = {words["time"]: "{{timestamp}}", words["profile"]: "{{name}}"}
    for output, value in outputs.items():
        if isinstance(value, str):
            title = output.replace("_", " ").capitalize()
            cells[title if title not in cells else output] = "{{%s}}" % output
    if len(cells) > 2:
        result.append({"action": "write_file", "filename": AI_ANSWERS, "columns": ";".join(cells), "value": ";".join(cells.values()), "cells": cells, "tag": f"Step{len(result)}"})
    for output, value in outputs.items():
        if not isinstance(value, str):
            result.append({"action": "write_file", "filename": f"{output}.csv", "value": "{{%s}}" % output, "tag": f"Step{len(result)}"})
    page = address_input(result)
    if page:
        result = [with_page(step, page) for step in result]
    result[0]["_task"] = True
    input_fields(result)
    return result


def prepare_recording(steps, fields):
    if not steps or not isinstance(steps[0], dict) or steps[0].get("action") != "start":
        raise ValueError("Recording has no start step")
    if not isinstance(fields, list) or len(fields) > 20:
        raise ValueError("Choose up to 20 changing fields")
    parameters, labels = {}, {}
    for field in fields:
        if not isinstance(field, dict):
            raise TypeError("Invalid recorded input")
        name, label, value = field.get("name"), field.get("label"), field.get("value")
        if not isinstance(name, str) or name in parameters or value in parameters.values():
            raise ValueError("Use a unique variable name and recorded value for each input")
        if not isinstance(label, str) or not label.strip() or len(label.strip()) > 100:
            raise ValueError("Give each input a label (1-100 characters)")
        parameters[name] = value
        labels[name] = label.strip()
    result = parameterize_steps(steps, parameters)
    result[0]["_input_labels"] = labels
    result[0]["_task"] = True
    page = address_input(result)
    if page:  # with several pages it must be seen which answer is from which
        result = [with_page(step, page) for step in result]
    input_fields(result)
    return result
