"""User/account bridge for QML."""

from __future__ import annotations

import threading

from PyQt6.QtCore import QUrl, QObject, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QApplication

from app.services.cloud_sync import CloudWorkspaceSync, SYNC_WORKSPACE_KEY
from app.services.server_client import (
    ServerClient,
    ServerClientError,
    clear_server_session,
    get_server_session,
    role_allows,
    save_server_session,
)
from app.storage.db import db_get_accounts, db_get_scenarios, db_get_setting, db_set_setting
from app.ui.team_words import activity, moment, people_of
from app.ui.bridge.models import DictListModel

ONBOARDING_COMPLETED_KEY = "onboarding_completed"


class UserBridge(QObject):
    changed = pyqtSignal()
    message = pyqtSignal(str)
    cloudRefreshFinished = pyqtSignal(object, str)
    cloudSyncFinished = pyqtSignal(object, str)
    uiCall = pyqtSignal(object)  # run a callable on the UI thread
    authChanged = pyqtSignal()
    loginSucceeded = pyqtSignal()
    sharedChanged = pyqtSignal()

    def __init__(self, app_state=None, parent=None) -> None:
        super().__init__(parent)
        self._app_state = app_state
        self._teams_model = DictListModel([
            "id", "name", "slug", "role", "invited_by",
            "invited_by_email", "selected", "profiles", "proxies", "scenarios",
        ], parent=self)
        self._invites_model = DictListModel([
            "id", "team_id", "team_name", "team_slug", "role", "invited_by_email", "expires_at",
        ], parent=self)
        self._members_model = DictListModel(["id", "email", "full_name", "role", "last_seen", "is_superadmin"], parent=self)
        self._sent_invites_model = DictListModel(["id", "email", "role", "expires_at", "status"], parent=self)
        self._audit_model = DictListModel(["time", "action", "entity", "details"], parent=self)
        self._conflicts_model = DictListModel(["resource", "key", "remote_id", "reason"], parent=self)
        self._email = ""
        self._name = ""
        self._is_superadmin = False
        self._server_role = ""
        self._status = "Local mode"
        self._last_invite_link = ""
        self._auth_busy = False
        self._auth_message = ""
        self._shared = {"state": "", "sessions": 0}  # sign-ins shared in the team, see team_sessions
        self._shared_busy = False
        self._shared_message = ""
        self._shared_key = ""  # shown only while its dialog is open
        self.cloudRefreshFinished.connect(self._apply_cloud_refresh)
        self.cloudSyncFinished.connect(self._apply_cloud_sync)
        self.uiCall.connect(lambda fn: fn())
        if app_state is not None:
            app_state.refreshRequested.connect(self.refresh)
        self.refresh()

    @pyqtProperty(QObject, constant=True)
    def teamsModel(self) -> QObject:  # noqa: N802
        return self._teams_model

    @pyqtProperty(bool, notify=authChanged)
    def authBusy(self) -> bool:  # noqa: N802
        return self._auth_busy

    @pyqtProperty(str, notify=authChanged)
    def authMessage(self) -> str:  # noqa: N802
        return self._auth_message

    @pyqtProperty(bool, notify=authChanged)
    def authFailed(self) -> bool:  # noqa: N802
        return getattr(self, "_auth_failed", False)

    def _set_auth_status(self, text: str, busy: bool = False, failed: bool = False) -> None:
        self._auth_message = text
        self._auth_failed = failed
        self._auth_busy = busy
        self.authChanged.emit()

    @pyqtProperty(QObject, constant=True)
    def invitesModel(self) -> QObject:  # noqa: N802
        return self._invites_model

    @pyqtProperty(QObject, constant=True)
    def membersModel(self) -> QObject:  # noqa: N802
        return self._members_model

    @pyqtProperty(QObject, constant=True)
    def auditModel(self) -> QObject:  # noqa: N802
        return self._audit_model

    @pyqtProperty(QObject, constant=True)
    def conflictModel(self) -> QObject:  # noqa: N802
        return self._conflicts_model

    @pyqtProperty(QObject, constant=True)
    def sentInvitesModel(self) -> QObject:  # noqa: N802
        return self._sent_invites_model

    @pyqtProperty(bool, notify=changed)
    def serverEnabled(self) -> bool:  # noqa: N802
        return get_server_session().enabled

    @pyqtProperty(str, notify=changed)
    def serverUrl(self) -> str:  # noqa: N802
        return get_server_session().url

    @pyqtProperty(str, notify=changed)
    def email(self) -> str:
        return self._email

    @pyqtProperty(str, notify=changed)
    def fullName(self) -> str:  # noqa: N802
        return self._name

    @pyqtProperty(bool, notify=changed)
    def isSuperadmin(self) -> bool:  # noqa: N802
        return self._is_superadmin

    @pyqtProperty(str, notify=changed)
    def status(self) -> str:
        return self._status

    @pyqtProperty(str, notify=changed)
    def selectedTeamId(self) -> str:  # noqa: N802
        return get_server_session().team_id

    @pyqtProperty(str, notify=changed)
    def serverRole(self) -> str:  # noqa: N802
        return self._server_role

    @pyqtProperty(bool, notify=changed)
    def canManageTeam(self) -> bool:  # noqa: N802
        return role_allows(self._server_role, "admin") or self._is_superadmin

    @pyqtProperty(bool, notify=changed)
    def canViewCloud(self) -> bool:  # noqa: N802
        return role_allows(self._server_role, "viewer")

    @pyqtProperty(bool, notify=changed)
    def canRunCloud(self) -> bool:  # noqa: N802
        return role_allows(self._server_role, "operator")

    @pyqtProperty(bool, notify=changed)
    def canManageCloud(self) -> bool:  # noqa: N802
        return role_allows(self._server_role, "manager")

    @pyqtProperty(bool, notify=changed)
    def canAdminCloud(self) -> bool:  # noqa: N802
        return role_allows(self._server_role, "admin")

    @pyqtProperty(str, notify=changed)
    def serverEmail(self) -> str:  # noqa: N802
        return get_server_session().email

    @pyqtProperty(str, notify=changed)
    def lastInviteLink(self) -> str:  # noqa: N802
        return self._last_invite_link

    @pyqtProperty(bool, notify=changed)
    def autoSyncEnabled(self) -> bool:  # noqa: N802
        return (db_get_setting("cloud_autosync") or "").strip().lower() in {"1", "true", "yes", "on"}

    @pyqtProperty(int, notify=changed)
    def conflictCount(self) -> int:  # noqa: N802
        return len(self._pending_conflicts())

    @pyqtProperty(str, notify=changed)
    def localLimitations(self) -> str:  # noqa: N802
        return (
            "No team list or invitations\n"
            "No shared profiles, proxies or scenarios\n"
            "No role-based access control\n"
            "No profile locks between teammates\n"
            "No audit log or cloud backup"
        )

    def _async(self, work, then=None, fail=None):
        """Run a cloud call off the UI thread; deliver results on the UI thread.

        Without this, any slow request (or a 20s timeout) freezes the whole
        QML interface while the slot blocks the event loop."""
        def runner() -> None:
            try:
                result = work()
            except ServerClientError as exc:
                # Bind eagerly: `as exc` is unbound when the except block
                # exits, but the lambda runs later on the UI thread.
                if fail is not None:
                    self.uiCall.emit(lambda error=exc: fail(error))
                return
            except Exception as exc:  # defensive: never hang the worker
                if fail is not None:
                    self.uiCall.emit(lambda error=exc: fail(error))
                return
            if then is not None:
                self.uiCall.emit(lambda value=result: then(value))

        threading.Thread(target=runner, daemon=True, name="camouflow-user-async").start()

    def _notify(self, text: str) -> None:
        self.message.emit(text)
        if self._app_state is not None:
            self._app_state.notify(text)

    # ── sign-ins shared in the team ──

    @pyqtProperty(str, notify=sharedChanged)
    def sharedState(self) -> str:  # noqa: N802
        return str(self._shared.get("state") or "")

    @pyqtProperty(int, notify=sharedChanged)
    def sharedSessions(self) -> int:  # noqa: N802
        return int(self._shared.get("sessions") or 0)

    @pyqtProperty(bool, notify=sharedChanged)
    def sharedBusy(self) -> bool:  # noqa: N802
        return self._shared_busy

    @pyqtProperty(str, notify=sharedChanged)
    def sharedMessage(self) -> str:  # noqa: N802
        return self._shared_message

    @pyqtProperty(str, notify=sharedChanged)
    def sharedKey(self) -> str:  # noqa: N802
        return self._shared_key

    @staticmethod
    def _shared_status(client: ServerClient) -> dict:
        """Never breaks the account page: sharing is an addition to the team."""
        if not client.configured:
            return {}
        try:
            from app.services import team_sessions
            return team_sessions.status(client)
        except Exception:
            return {}

    def _change_shared(self, action, done_text: str = "") -> None:
        if self._shared_busy:
            return
        client = ServerClient()
        if not client.configured:
            return
        self._shared_busy, self._shared_message = True, ""
        self.sharedChanged.emit()

        def work():
            from app.services import team_sessions
            key = action(team_sessions, client)
            return key or "", team_sessions.status(client)

        def same_team() -> bool:
            now = get_server_session()
            return (now.url, now.team_id) == (client.session.url, client.session.team_id)

        def done(result) -> None:
            self._shared_busy = False
            if same_team():
                self._shared_key, self._shared = result
                if done_text:
                    self._notify(done_text)
            self.sharedChanged.emit()

        def failed(exc) -> None:
            self._shared_busy = False
            if same_team():
                self._shared_message = str(exc)
            self.sharedChanged.emit()

        self._async(work, then=done, fail=failed)

    @pyqtSlot()
    def newTeamKey(self) -> None:  # noqa: N802
        self._change_shared(lambda sessions, client: sessions.turn_on(client))

    @pyqtSlot()
    def showTeamKey(self) -> None:  # noqa: N802
        self._change_shared(lambda sessions, client: sessions.key_text(client))

    @pyqtSlot()
    def hideTeamKey(self) -> None:  # noqa: N802
        self._shared_key = ""
        self.sharedChanged.emit()

    @pyqtSlot(str)
    def enterTeamKey(self, text: str) -> None:  # noqa: N802
        self._change_shared(lambda sessions, client: sessions.enter_key(client, text), "Team key saved. Profiles now open signed in")

    @pyqtSlot()
    def turnOffSharing(self) -> None:  # noqa: N802
        self._change_shared(lambda sessions, client: sessions.turn_off(client), "Sign-ins are no longer shared")

    def _pending_conflicts(self) -> list:
        return CloudWorkspaceSync(ServerClient()).pending_conflicts()

    @pyqtSlot(str)
    def copyToClipboard(self, text: str) -> None:  # noqa: N802
        clipboard = QApplication.clipboard()
        if clipboard is not None and text:
            clipboard.setText(str(text))
            self._notify("Copied to clipboard")

    @pyqtSlot(bool)
    def setAutoSyncEnabled(self, enabled: bool) -> None:  # noqa: N802
        try:
            db_set_setting("cloud_autosync", "true" if enabled else "false")
        except Exception as exc:
            self._notify(f"Cannot save automatic sync: {exc}")
            return
        self.changed.emit()

    @pyqtSlot()
    def maybeAutoSync(self) -> None:  # noqa: N802
        if self.autoSyncEnabled and get_server_session().enabled and db_get_setting(SYNC_WORKSPACE_KEY):
            self.syncCloudWorkspace()

    @pyqtSlot(str)
    def resolveConflict(self, spec: str) -> None:  # noqa: N802
        """spec = 'resource|key|local' or 'resource|key|remote'."""
        parts = str(spec or "").split("|")
        if len(parts) != 3:
            return
        resource, key, choice = parts
        client = ServerClient()
        if not client.configured:
            self._notify("Not connected to cloud")
            return

        def worker() -> None:
            try:
                error = CloudWorkspaceSync(client).resolve(resource, key, choice)
                self.cloudSyncFinished.emit({"resolved": 1, "error_text": error}, "")
            except Exception as exc:
                self.cloudSyncFinished.emit({}, str(exc))

        threading.Thread(target=worker, daemon=True, name="camouflow-conflict-resolve").start()

    def _reload_conflicts(self) -> None:
        self._conflicts_model.set_rows(self._pending_conflicts())

    @pyqtSlot()
    def refresh(self) -> None:
        self._reload_conflicts()
        session = get_server_session()
        self._email = session.email
        self._name = ""
        self._is_superadmin = False
        if not (session.enabled and session.url and session.token):
            self._status = "Local mode: this computer only"
            self._server_role = ""
            self._teams_model.set_rows([])
            self._invites_model.set_rows([])
            self._members_model.set_rows([])
            self._audit_model.set_rows([])
            self._sent_invites_model.set_rows([])
            self._shared, self._shared_message, self._shared_key = {}, "", ""
            self.sharedChanged.emit()
            self._sync_app_state(False)
            self.changed.emit()
            return
        self._status = f"Connecting to {session.url}…"
        self.changed.emit()

        def worker() -> None:
            try:
                client = ServerClient(session)
                self.cloudRefreshFinished.emit({**self._load_team(client), "shared": self._shared_status(client)}, "")
            except ServerClientError as exc:
                self.cloudRefreshFinished.emit({}, str(exc))

        threading.Thread(target=worker, daemon=True, name="camouflow-cloud-refresh").start()

    @staticmethod
    def _load_team(client: ServerClient) -> dict:
        """The account and what this role may see in the selected team.

        Only admins may read the history and invitations. Asking for them as anyone else is
        refused, and that refusal used to look like a broken server: every button was disabled.
        """
        context = client.request_async("GET", "/api/v1/auth/context").result() or {}
        role = next((str(team.get("role") or "") for team in context.get("teams") or [] if str(team.get("id") or "") == client.session.team_id), "")
        admin = role_allows(role, "admin") or bool((context.get("user") or {}).get("is_superadmin"))
        base = f"/api/v1/teams/{client.session.team_id}"

        def extra(path: str, allowed: bool) -> list:
            if not client.configured or not allowed:
                return []
            try:
                return client.request_async("GET", base + path).result() or []
            except ServerClientError:
                return []  # these lists only add detail; the team itself still works

        return {"context": context, "members": extra("/members", True), "audit": extra("/audit-log?limit=80", admin), "sent_invites": extra("/invites", admin)}

    @pyqtSlot(object, str)
    def _apply_cloud_refresh(self, payload: object, error: str) -> None:
        session = get_server_session()
        if error:
            self._status = f"Server unavailable: {error}"
            self._server_role = ""
            self._teams_model.set_rows([])
            self._invites_model.set_rows([])
            self._members_model.set_rows([])
            self._audit_model.set_rows([])
            self._sent_invites_model.set_rows([])
            self._shared, self._shared_message, self._shared_key = {}, "", ""
            self.sharedChanged.emit()
            self._sync_app_state(False)
            self.changed.emit()
            return
        data = payload if isinstance(payload, dict) else {}
        context = data.get("context") if isinstance(data.get("context"), dict) else {}
        self._shared = data.get("shared") or {}
        self.sharedChanged.emit()
        user = context.get("user") or {}
        self._email = str(user.get("email") or session.email)
        self._name = str(user.get("full_name") or "")
        self._is_superadmin = bool(user.get("is_superadmin"))
        teams = list(context.get("teams") or [])
        selected = session.team_id
        self._status = f"Connected to {session.url}"
        self._server_role = "owner" if self._is_superadmin else ""
        selected_team_name = ""
        for team in teams:
            if str(team.get("id") or "") == selected:
                self._server_role = str(team.get("role") or "")
                selected_team_name = str(team.get("name") or "")
                break
        if not selected and teams:
            selected = str(teams[0].get("id") or "")
            if selected:
                save_server_session(
                    enabled=session.enabled,
                    url=session.url,
                    token=session.token,
                    refresh_token=session.refresh_token,
                    team_id=selected,
                    email=session.email,
                )
                session = get_server_session()
                selected_team_name = str(teams[0].get("name") or "")
                self._server_role = str(teams[0].get("role") or self._server_role)
        self._teams_model.set_rows([
            {
                "id": str(team.get("id") or ""),
                "name": str(team.get("name") or ""),
                "slug": str(team.get("slug") or ""),
                "role": str(team.get("role") or ""),
                "invited_by": str(team.get("invited_by") or ""),
                "invited_by_email": str(team.get("invited_by_email") or ""),
                "selected": str(team.get("id") or "") == selected,
                "profiles": int(team.get("profiles") or 0),
                "proxies": int(team.get("proxies") or 0),
                "scenarios": int(team.get("scenarios") or 0),
            }
            for team in teams
        ])
        self._invites_model.set_rows([
            {
                "id": str(invite.get("id") or ""),
                "team_id": str(invite.get("team_id") or ""),
                "team_name": str(invite.get("team_name") or ""),
                "team_slug": str(invite.get("team_slug") or ""),
                "role": str(invite.get("role") or ""),
                "invited_by_email": str(invite.get("invited_by_email") or ""),
                "expires_at": moment(invite.get("expires_at")),
            }
            for invite in list(context.get("pending_invites") or [])
        ])
        members = data.get("members") if isinstance(data.get("members"), list) else []
        sent_invites = data.get("sent_invites") if isinstance(data.get("sent_invites"), list) else []
        self._sent_invites_model.set_rows([
            {
                "id": str(row.get("id") or ""),
                "email": str(row.get("email") or ""),
                "role": str(row.get("role") or ""),
                "expires_at": moment(row.get("expires_at")),
                "status": str(row.get("status") or "active"),
            }
            for row in sent_invites if isinstance(row, dict)
        ])
        self._members_model.set_rows([
            {
                "id": str(member.get("id") or ""),
                "email": str(member.get("email") or ""),
                "full_name": str(member.get("full_name") or ""),
                "role": str(member.get("role") or ""),
                "last_seen": moment(member.get("last_seen")),
                "is_superadmin": bool(member.get("is_superadmin")),
            }
            for member in members if isinstance(member, dict)
        ])
        audit_rows = data.get("audit") if isinstance(data.get("audit"), list) else []
        self._audit_model.set_rows([
            {
                "time": row["time"], "action": row["action"], "entity": row["who"], "details": row["subject"],
            }
            for row in activity(audit_rows, people_of(members))
        ])
        self._sync_app_state(bool(selected and self._server_role))
        self.changed.emit()

    def _sync_app_state(self, available: bool) -> None:
        if self._app_state is None:
            return
        session = get_server_session()
        team_name = ""
        try:
            for index in range(self._teams_model.rowCount()):
                item = self._teams_model.get(index)
                if str(item.get("id") or "") == session.team_id:
                    team_name = str(item.get("name") or "")
                    break
        except Exception:
            team_name = ""
        self._app_state.set_cloud_context(
            enabled=session.enabled,
            available=bool(available),
            email=self._email,
            team_id=session.team_id,
            team_name=team_name,
            role=self._server_role,
            status=self._status,
        )

    @pyqtSlot(str)
    def selectTeam(self, team_id: str) -> None:  # noqa: N802
        session = get_server_session()
        save_server_session(
            enabled=session.enabled,
            url=session.url,
            token=session.token,
            refresh_token=session.refresh_token,
            team_id=str(team_id or ""),
            email=session.email,
        )
        self._notify("Active team changed")
        self.refresh()
        if self._app_state is not None:
            self._app_state.refreshAll()

    @pyqtSlot(str)
    def acceptInvite(self, invite_id: str) -> None:  # noqa: N802
        def work():
            return ServerClient().accept_invite(str(invite_id or ""))

        def done(result) -> None:
            team_id = str(result.get("team_id") or "")
            session = get_server_session()
            if team_id:  # the person has just chosen this team
                save_server_session(
                    enabled=session.enabled,
                    url=session.url,
                    token=session.token,
                    refresh_token=session.refresh_token,
                    team_id=team_id,
                    email=session.email,
                )
            self._notify("Invite accepted")
            self.refresh()
            if self._app_state is not None:
                self._app_state.refreshAll()

        self._async(work, then=done, fail=lambda exc: self._notify(f"Cannot accept invite: {exc}"))
    @pyqtSlot()
    def leaveTeam(self) -> None:  # noqa: N802
        client = ServerClient()
        if not client.configured:
            self._notify("Not connected to cloud")
            return

        def work():
            client.request("POST", f"/api/v1/teams/{client.session.team_id}/leave", None)

        def done(_result) -> None:
            self._notify("You left the team")
            self.refresh()
            if self._app_state is not None:
                self._app_state.refreshAll()

        self._async(work, then=done, fail=lambda exc: self._notify(f"Leave failed: {exc}"))

    @pyqtSlot(str)
    def revokeInvite(self, invite_id: str) -> None:  # noqa: N802
        client = ServerClient()
        if not client.configured:
            return

        def work():
            client.request("DELETE", f"/api/v1/teams/{client.session.team_id}/invites/{invite_id}", None)

        def done(_result) -> None:
            self._notify("Invite revoked")
            self.refresh()

        self._async(work, then=done, fail=lambda exc: self._notify(f"Revoke failed: {exc}"))

    @pyqtSlot(str, str)
    def createInvite(self, email: str, role: str) -> None:  # noqa: N802
        client = ServerClient()
        if not client.configured:
            self._notify("Select a team first")
            return

        def work():
            return client.create_invite({"email": str(email or "").strip(), "role": str(role or "operator").strip().lower()})

        def done(invite) -> None:
            token = str(invite.get("token") or "")
            self._last_invite_link = f"{get_server_session().url}/invite?token={token}" if token else ""
            self._notify("Invite link created (see the link field below)")
            self.refresh()

        self._async(work, then=done, fail=lambda exc: self._notify(f"Cannot create invite: {exc}"))

    @pyqtSlot(str, str)
    def updateMemberRole(self, member_id: str, role: str) -> None:  # noqa: N802
        client = ServerClient()
        if not client.configured:
            return

        def work():
            client.update_member(str(member_id or ""), str(role or "viewer").strip().lower())

        def done(_result) -> None:
            self._notify("Member role updated")
            self.refresh()

        self._async(work, then=done, fail=lambda exc: self._notify(f"Cannot update member: {exc}"))

    @pyqtSlot(str)
    def deleteMember(self, member_id: str) -> None:  # noqa: N802
        client = ServerClient()
        if not client.configured:
            return

        def work():
            client.delete_member(str(member_id or ""))

        def done(_result) -> None:
            self._notify("Member removed")
            self.refresh()

        self._async(work, then=done, fail=lambda exc: self._notify(f"Cannot remove member: {exc}"))

    @pyqtSlot(str)
    def createPasswordReset(self, member_id: str) -> None:  # noqa: N802
        client = ServerClient()
        if not client.configured:
            return

        def work():
            return client.create_password_reset(str(member_id or ""))

        def done(reset) -> None:
            self._notify(f"Password reset token for {reset.get('email')}: {reset.get('token')}")

        self._async(work, then=done, fail=lambda exc: self._notify(f"Cannot create reset token: {exc}"))

    @pyqtSlot()
    def uploadLocalWorkspace(self) -> None:  # noqa: N802
        self.syncCloudWorkspace()

    @pyqtSlot()
    def syncCloudWorkspace(self) -> None:  # noqa: N802
        client = ServerClient()
        if not client.configured:
            self._notify("Select a cloud team first")
            return
        if not self.canManageCloud:
            self._notify("Cloud role 'manager' or higher required")
            return
        self._notify("Cloud sync started")

        def worker() -> None:
            try:
                result = CloudWorkspaceSync(client).sync()
                self.cloudSyncFinished.emit({"uploaded": result.uploaded, "downloaded": result.downloaded, "conflicts": result.conflicts, "conflict_items": result.conflict_items}, "")
            except Exception as exc:
                self.cloudSyncFinished.emit({}, str(exc))

        threading.Thread(target=worker, daemon=True, name="camouflow-cloud-sync").start()

    @pyqtSlot(object, str)
    def _apply_cloud_sync(self, payload: object, error: str) -> None:
        if error:
            self._notify(f"Cloud sync failed: {error}")
            return
        result = payload if isinstance(payload, dict) else {}
        if result.get("resolved"):
            if result.get("error_text"):
                self._notify(str(result["error_text"]))
            else:
                self._notify("Conflict resolved")
            self.changed.emit()
            if self._app_state is not None:
                self._app_state.refreshAll()
            return
        uploaded = int(result.get("uploaded") or 0)
        downloaded = int(result.get("downloaded") or 0)
        conflicts = result.get("conflicts") if isinstance(result.get("conflicts"), list) else []
        message = f"Cloud sync finished: {uploaded} uploaded, {downloaded} downloaded"
        if conflicts:
            message += f". Conflicts: {len(conflicts)} (open Conflict center to resolve)"
        self._notify(message)
        self._reload_conflicts()
        self.changed.emit()
        if self._app_state is not None:
            self._app_state.refreshAll()

    @pyqtSlot(str, str)
    def login(self, email: str, password: str) -> None:
        if self._auth_busy:
            return
        self._set_auth_status("Signing in…", busy=True)

        def work():
            return ServerClient().login(get_server_session().url, str(email or "").strip(), str(password or ""))

        self._async(work, then=self._after_login, fail=lambda exc: self._set_auth_status(f"Login failed: {exc}", failed=True))

    @pyqtSlot()
    def googleLogin(self) -> None:  # noqa: N802
        if self._auth_busy:
            return
        self._set_auth_status("Opening Google sign-in…", busy=True)

        def work():
            return ServerClient().google_login_url(app_pair=True)

        def done(url: str) -> None:
            if not QDesktopServices.openUrl(QUrl(url)):
                self._set_auth_status("Could not open the browser. Check your default browser in system settings and retry.", failed=True)
                return
            self._set_auth_status("Finish Google sign-in in your browser, then paste the pairing code below.")

        self._async(work, then=done, fail=lambda exc: self._set_auth_status(f"Google sign-in unavailable: {exc}", failed=True))

    @pyqtSlot(str)
    def loginWithPairCode(self, code: str) -> None:  # noqa: N802
        if self._auth_busy:
            return
        code = str(code or "").strip()
        if not code:
            self._set_auth_status("Paste the pairing code from the browser first")
            return
        self._set_auth_status("Connecting your account…", busy=True)
        self._async(
            lambda: ServerClient().login_with_pair_code(code),
            then=self._after_login,
            fail=lambda exc: self._set_auth_status(f"Pairing failed: {exc}", failed=True),
        )

    @pyqtSlot()
    def wantLogin(self) -> None:  # noqa: N802
        """Join my team was pressed: the page of the account opens the window to sign in as soon as it is there."""
        self._login_wanted = True

    @pyqtSlot(result=bool)
    def takeLoginWanted(self) -> bool:  # noqa: N802
        wanted = getattr(self, "_login_wanted", False) and not get_server_session().enabled
        self._login_wanted = False
        self._joining = wanted
        return wanted

    def _after_login(self, result: dict) -> None:
        self._set_auth_status("")
        self.loginSucceeded.emit()
        try:
            db_set_setting(ONBOARDING_COMPLETED_KEY, "true")
        except Exception as exc:
            self._notify(f"Cannot save onboarding preference: {exc}")
        team_id = str(result.get("team_id") or "")
        name = next((str(team.get("name") or "") for team in result.get("teams") or [] if str(team.get("id") or "") == team_id), "") or team_id[:8]
        self._notify(f"Cloud connected, team {name}" if team_id else "Cloud connected. Accept an invite below.")
        joining, self._joining = getattr(self, "_joining", False), False
        if joining and team_id and self._app_state is not None:
            self._app_state.setPage("Profiles")  # what they were invited for
        self.refresh()
        if self._app_state is not None:
            self._app_state.refreshAll()

    @staticmethod
    def _tell_logout(client) -> None:
        try:
            client.logout()
        except Exception:
            pass

    @pyqtSlot()
    def logout(self) -> None:
        client = ServerClient()
        if client.configured:  # the server hears of it later; without a connection the window waited for it
            threading.Thread(target=self._tell_logout, args=(client,), daemon=True, name="logout").start()
        try:
            clear_server_session()
        except Exception as exc:
            self._notify(f"Cannot clear the local cloud session: {exc}")
            return
        self._notify("Logged out")
        self.refresh()
        if self._app_state is not None:
            self._app_state.refreshAll()
