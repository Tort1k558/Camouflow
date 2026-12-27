"""Memory and processor of an open browser in a few plain words."""

import math


def _number(value):
    try:
        return type(value) in {int, float} and math.isfinite(value) and value >= 0
    except OverflowError:
        return False


def resource_presentation(resource):
    """The text of the column and of its tooltip. A part of the browser is never shown as the whole of it."""
    if not isinstance(resource, dict):
        return "", ""
    root = resource.get("memory_mb")
    limit = resource.get("memory_limit_mb")
    limits = [f"Limit for the main process: {limit:g} MB"] if _number(limit) and limit else []
    tree = resource.get("process_tree")
    if not isinstance(tree, dict):
        return (f"{root} MB" if _number(root) else ""), "\n".join(limits)
    total, count = tree.get("working_set_sum_bytes"), tree.get("process_count")
    if tree.get("state") != "ready" or any(type(value) is not int or not _number(value) for value in (total, count)) or count <= 0:
        return "", "\n".join(["Memory is not measured yet"] + limits)
    details = [f"Processes of the browser: {count}. Memory they share is counted in each of them"]
    cpu = tree.get("cpu")
    if isinstance(cpu, dict) and cpu.get("state") == "ready" and _number(cpu.get("mean_cpu_cores")):
        details.append(f"Busy processor cores: {cpu['mean_cpu_cores']:.1f}")
    return f"Memory: {total / 1048576:.0f} MB", "\n".join(details + limits)
