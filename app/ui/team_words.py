"""What happened in a team, in words, and times of the server in the time of this computer.

The words are those of the console on the site (server/web/src/console/people.tsx).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Mapping

ACTIONS = {
    "profile.lock": "opened a profile",
    "profile.unlock": "closed a profile",
    "profile.create": "created a profile",
    "profile.update": "changed a profile",
    "profile.delete": "deleted a profile",
    "profile.bulk": "changed several profiles",
    "profile.bulk_delete": "deleted several profiles",
    "profile.batch": "created several profiles",
    "profile.start": "started a profile",
    "profile.exit": "reached sites from an address",
    "profile.stop": "stopped a profile",
    "proxy.create": "added a proxy",
    "proxy.update": "changed a proxy",
    "proxy.delete": "deleted a proxy",
    "proxy.check": "checked a proxy",
    "scenario.create": "added a scenario",
    "scenario.update": "changed a scenario",
    "scenario.delete": "deleted a scenario",
    "scenario_run.create": "ran a scenario",
    "scenario_run.update": "a run finished",
    "invite.create": "invited a person",
    "invite.accept": "joined the team",
    "invite.auto_accept": "joined the team",
    "invite.revoke": "cancelled an invitation",
    "invite.regenerate": "renewed an invitation link",
    "invite_link.create": "made a team link",
    "invite_link.delete": "revoked a team link",
    "invite_link.join": "joined the team by link",
    "member.access": "changed access to profiles",
    "member.update": "changed a role",
    "member.remove": "removed a person",
    "member.leave": "left the team",
    "password_reset.create": "gave a password link",
    "team.create": "created the team",
    "team.update": "renamed the team",
    "team.transfer": "transferred the team",
    "team.delete": "deleted a team",
    "pool.create": "created a proxy group",
    "pool.update": "changed a proxy group",
    "pool.delete": "deleted a proxy group",
    "pool.share": "shared a proxy group",
    "pool.share.revoke": "stopped sharing a proxy group",
    "assignment.create": "created an assignment",
    "assignment.edit": "changed an assignment",
    "assignment.comment": "commented on an assignment",
    "assignment.start": "started an assignment",
    "assignment.run.link": "linked a run to an assignment",
    "auth.login": "signed in",
    "auth.google.login": "signed in with Google",
    "auth.google.pair": "signed in to the program with Google",
    "auth.logout": "signed out",
    "auth.register": "created an account",
    "auth.refresh": "renewed a session",
    "auth.password_change": "changed the password",
    "auth.password_reset": "set a new password",
    "auth.password_reset_request": "asked for a password link",
    "backup.export": "exported data",
    "admin.user.create": "created an account",
    "admin.user.update": "changed an account",
    "admin.team.update": "changed a team",
    "admin.resources.transfer": "moved data between teams",
    "market_scenario.publish": "published a scenario in the store",
    "market_scenario.unpublish": "removed a scenario from the store",
    "market_scenario.download": "downloaded a scenario from the store",
}
GROUPS = {"assignment.": "changed an assignment", "hosted": "worked with a cloud task", "admin.pool.": "changed a proxy group", "auth.password_reset": "asked for a new password"}


def action_text(action: Any) -> str:
    """An action that is not known yet is shown by its code."""
    action = str(action or "")
    return ACTIONS.get(action) or next((text for start, text in GROUPS.items() if action.startswith(start)), action)


def moment(value: Any, seconds: bool = False) -> str:
    """The server keeps UTC; an old row may have no zone."""
    try:
        time = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        time = time if time.tzinfo else time.replace(tzinfo=timezone.utc)
        return time.astimezone().strftime("%d.%m.%Y %H:%M:%S" if seconds else "%d.%m.%Y %H:%M")
    except (ValueError, OverflowError, OSError):
        return ""


def people_of(members: Iterable[Mapping[str, Any]]) -> Dict[str, str]:
    return {str(row.get("user_id") or ""): str(row.get("full_name") or row.get("email") or "") for row in members if isinstance(row, Mapping)}


def activity(rows: Iterable[Mapping[str, Any]], people: Mapping[str, str], names: Mapping[str, str] = {}) -> List[Dict[str, str]]:
    """`names` are those of profiles by id: the server writes only the id for most actions."""
    shown = []
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        payload = row.get("payload") if isinstance(row.get("payload"), Mapping) else {}
        subject = payload.get("name") or payload.get("scenario") or payload.get("email") or names.get(str(row.get("entity_id") or "")) or ""
        shown.append({"time": moment(row.get("created_at")), "action": action_text(row.get("action")), "who": people.get(str(row.get("user_id") or ""), ""),
                      "subject": subject if isinstance(subject, str) else ""})
    return shown
