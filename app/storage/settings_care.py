"""One saved value that cannot be read must not keep the whole program from starting.

It is put aside under another name, so that nothing is lost in silence, and the program starts without it.
"""
import json
import logging
from typing import Dict, List

from . import db

LOGGER = logging.getLogger(__name__)
# Only what is surely written as JSON of this kind: a wrong line here would put good data aside at every start.
# The team's settings are not here: one of them is a plain number of the team.
KINDS: Dict[str, type] = {
    "proxy_pools": dict, "shared_variables": dict, "remote_reports": dict, "python_script_approvals": dict, "stages_json": list,
}
NAMES = {"proxy_pools": "proxies", "shared_variables": "variables", "stages_json": "tags"}  # what a person has entered


def put_aside() -> List[str]:
    """Names of what the person has lost from sight; the rest the program fills in again by itself."""
    changes, lost = {}, []
    for key, kind in KINDS.items():
        raw = db.db_get_setting(key)
        if not raw:
            continue
        try:
            good = isinstance(json.loads(raw), kind)
        except ValueError:
            good = False
        if not good:
            changes.update({key: "", f"{key}_damaged": raw})
            LOGGER.error("The setting %s could not be read and was put aside", key)
            if key in NAMES:
                lost.append(NAMES[key])
    if changes:
        db.db_set_settings(changes)
    return lost
