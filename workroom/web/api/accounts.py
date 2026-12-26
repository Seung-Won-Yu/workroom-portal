"""계정 만들기, 비밀번호, 사용 중지."""
import datetime as dt
import json
import re
import secrets
import tempfile
from pathlib import Path

from workroom.core.scopes import (
    hash_password,
    user_team_key,
    verify_password,
)
from workroom.core.settings import (
    SHARED_MOVE_TARGETS,
    WORKROOM_HOME,
)

PORTAL_PASSWORDS_PATH = WORKROOM_HOME / "admin" / "portal_initial_passwords.txt"
USERNAME_RE = re.compile(r"^[a-z][a-z0-9_]{1,15}$")
TEAM_KEY_RE = re.compile(r"^[a-z][a-z0-9_-]{1,31}$")
RESERVED_NAMES = {"admin", "server", "portal"}
DEFAULT_PERSONAL_DIRS = ("dev", "research", "summary")


class AccountsApiMixin:
    def write_portal_config(self) -> None:
        self.portal.config_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self.portal.config_path.parent, delete=False) as tmp:
            tmp.write(json.dumps(self.portal.config, ensure_ascii=False, indent=2) + "\n")
            tmp_path = Path(tmp.name)
        tmp_path.chmod(0o600)
        tmp_path.replace(self.portal.config_path)

    def update_portal_passwords_file(self, username: str, name: str, password: str) -> None:
        lines = []
        replaced = False
        if PORTAL_PASSWORDS_PATH.exists():
            lines = PORTAL_PASSWORDS_PATH.read_text(encoding="utf-8").splitlines()
        if not lines:
            lines = [
                "Workroom Portal initial passwords",
                "Change these after rollout if needed.",
                "",
            ]
        updated = []
        for line in lines:
            parts = line.split("\t")
            if len(parts) == 3 and parts[0] == username:
                updated.append(f"{username}\t{name}\t{password}")
                replaced = True
            else:
                updated.append(line)
        if not replaced:
            if updated and updated[-1].strip():
                updated.append("")
            updated.append(f"{username}\t{name}\t{password}")
        PORTAL_PASSWORDS_PATH.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=PORTAL_PASSWORDS_PATH.parent, delete=False) as tmp:
            tmp.write("\n".join(updated).rstrip() + "\n")
            tmp_path = Path(tmp.name)
        tmp_path.chmod(0o600)
        tmp_path.replace(PORTAL_PASSWORDS_PATH)

    def portal_password_record(self, username: str) -> dict:
        if not PORTAL_PASSWORDS_PATH.exists():
            return {}
        try:
            lines = PORTAL_PASSWORDS_PATH.read_text(encoding="utf-8").splitlines()
        except OSError:
            return {}
        for line in lines:
            parts = line.split("\t")
            if len(parts) == 3 and parts[0] == username:
                return {"username": parts[0], "name": parts[1], "password": parts[2]}
        return {}

    def admin_user_option_payload(self, member: dict) -> dict:
        return {
            "username": member.get("username", ""),
            "name": member.get("name", member.get("username", "")),
            "team": user_team_key(member),
            "disabled": bool(member.get("disabled")),
        }

    def api_admin_user_create(self, user: dict, payload: dict):
        if not self.require_admin_api(user):
            return
        username = str(payload.get("username") or "").strip().lower()
        name = str(payload.get("name") or "").strip()
        team = str(payload.get("team") or "").strip().lower()
        if not USERNAME_RE.match(username):
            self.send_json({"error": "invalid_username", "message": "아이디는 소문자 영문으로 시작하고 소문자/숫자/_만 2~16자로 입력하세요."}, 400)
            return
        if username in RESERVED_NAMES:
            self.send_json({"error": "reserved_username", "message": "예약된 아이디는 사용할 수 없습니다."}, 400)
            return
        if not name:
            self.send_json({"error": "invalid_name", "message": "이름을 입력하세요."}, 400)
            return
        if team in RESERVED_NAMES or not TEAM_KEY_RE.match(team):
            self.send_json({"error": "invalid_team", "message": "팀명은 소문자 영문으로 시작하고 소문자/숫자/_/-만 2~32자로 입력하세요."}, 400)
            return

        personal_root = (WORKROOM_HOME / team / username).resolve()
        team_shared = (WORKROOM_HOME / team / "shared").resolve()
        if WORKROOM_HOME.resolve() not in personal_root.parents:
            self.send_json({"error": "invalid_workspace", "message": "개인 작업공간 경로가 허용되지 않습니다."}, 400)
            return

        password = secrets.token_urlsafe(9)
        with self.portal.config_lock:
            if username in self.portal.config.get("users", {}):
                self.send_json({"error": "user_exists", "message": "이미 있는 아이디입니다."}, 409)
                return
            personal_root.mkdir(parents=True, exist_ok=True)
            for folder_name in SHARED_MOVE_TARGETS:
                (team_shared / folder_name).mkdir(parents=True, exist_ok=True)
            for folder_name in DEFAULT_PERSONAL_DIRS:
                (personal_root / folder_name).mkdir(parents=True, exist_ok=True)
            self.portal.config.setdefault("users", {})[username] = {
                "name": name,
                "password_hash": hash_password(password),
                "must_change_password": True,
                "password_issued_at": dt.datetime.now().isoformat(timespec="seconds"),
                "roots": [
                    {"id": "personal", "label": f"{name} 개인 작업공간", "path": str(personal_root)},
                    {"id": "team_shared", "label": f"{team} 팀 공유", "path": str(team_shared)},
                ],
            }
            self.write_portal_config()
            self.update_portal_passwords_file(username, name, password)

        created_user = self.portal.user(username) or {"username": username, "name": name}
        self.audit_event(user, "portal_user_created", status="ok", owner=username, owner_name=name, team=team, reason="admin_created_user")
        self.send_json(
            {
                "ok": True,
                "action": "portal_user_created",
                "user": self.admin_user_option_payload(created_user),
                "password": password,
            },
            201,
        )

    def api_admin_user_reset_password(self, user: dict, payload: dict):
        if not self.require_admin_api(user):
            return
        username = str(payload.get("username") or "").strip()
        if username == "admin":
            self.send_json({"error": "protected_user", "message": "관리자 계정은 이 화면에서 초기화하지 않습니다."}, 403)
            return
        with self.portal.config_lock:
            target = self.portal.config.get("users", {}).get(username)
            if not target:
                self.send_json({"error": "not_found", "message": "사용자를 찾을 수 없습니다."}, 404)
                return
            password = secrets.token_urlsafe(9)
            name = str(target.get("name") or username)
            target["password_hash"] = hash_password(password)
            target["must_change_password"] = True
            target["password_issued_at"] = dt.datetime.now().isoformat(timespec="seconds")
            target.pop("password_changed_at", None)
            self.write_portal_config()
            self.update_portal_passwords_file(username, name, password)
        self.audit_event(user, "portal_password_reset", status="ok", owner=username, owner_name=name, reason="admin_reset_password")
        self.send_json({"ok": True, "action": "portal_password_reset", "username": username, "password": password})

    def api_account_password(self, user: dict, payload: dict):
        username = str(user.get("username") or "").strip()
        current_password = str(payload.get("current_password") or "")
        new_password = str(payload.get("new_password") or "")
        confirm_password = str(payload.get("confirm_password") or "")
        if len(new_password) < 10:
            self.send_json({"error": "weak_password", "message": "새 비밀번호는 10자 이상으로 입력하세요."}, 400)
            return
        if new_password != confirm_password:
            self.send_json({"error": "password_mismatch", "message": "새 비밀번호 확인이 일치하지 않습니다."}, 400)
            return
        with self.portal.config_lock:
            target = self.portal.config.get("users", {}).get(username)
            if not target:
                self.send_json({"error": "not_found", "message": "사용자를 찾을 수 없습니다."}, 404)
                return
            stored_hash = str(target.get("password_hash") or "")
            if not verify_password(current_password, stored_hash):
                self.send_json({"error": "bad_password", "message": "현재 비밀번호가 맞지 않습니다."}, 403)
                return
            if verify_password(new_password, stored_hash):
                self.send_json({"error": "same_password", "message": "현재 비밀번호와 다른 새 비밀번호를 입력하세요."}, 400)
                return
            target["password_hash"] = hash_password(new_password)
            target.pop("must_change_password", None)
            target["password_changed_at"] = dt.datetime.now().isoformat(timespec="seconds")
            self.write_portal_config()
        self.audit_event(user, "portal_password_changed", status="ok", owner=username, owner_name=str(user.get("name") or username))
        self.send_json({"ok": True, "action": "portal_password_changed"})

    def api_admin_user_status(self, user: dict, payload: dict):
        if not self.require_admin_api(user):
            return
        username = str(payload.get("username") or "").strip()
        disabled = str(payload.get("disabled") or "") == "1"
        if username == "admin":
            self.send_json({"error": "protected_user", "message": "관리자 계정은 비활성화할 수 없습니다."}, 403)
            return
        with self.portal.config_lock:
            target = self.portal.config.get("users", {}).get(username)
            if not target:
                self.send_json({"error": "not_found", "message": "사용자를 찾을 수 없습니다."}, 404)
                return
            name = str(target.get("name") or username)
            if disabled:
                target["disabled"] = True
            else:
                target.pop("disabled", None)
            self.write_portal_config()
        action = "portal_user_disabled" if disabled else "portal_user_enabled"
        self.audit_event(user, action, status="ok", owner=username, owner_name=name, reason="admin_user_status")
        updated_user = self.portal.user(username) or {"username": username, "name": name}
        self.send_json({"ok": True, "action": action, "user": self.admin_user_option_payload(updated_user)})
