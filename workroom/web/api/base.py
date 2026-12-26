"""JSON 응답, 로그인·CSRF 확인, 짧은 캐시, 주소 연결."""
import hmac
import json
import time
from pathlib import Path

from workroom.core.scopes import is_private_client

API_CACHE_SECONDS = 5
API_CACHE_PATHS = {"/api/session", "/api/folder", "/api/admin/summary", "/api/admin/search", "/api/admin/activity"}
MAX_JSON_BYTES = 1024 * 1024

GET_ROUTES = {
    "/api/session": "api_session",
    "/api/folder": "api_folder",
    "/api/file": "api_file",
    "/api/agent/jobs": "api_agent_jobs",
    "/api/admin/summary": "api_admin_summary",
    "/api/admin/search": "api_admin_search",
    "/api/admin/activity": "api_admin_activity",
    "/api/admin/archive": "api_admin_archive",
    "/api/admin/user": "api_admin_user",
}
POST_ROUTES = {
    "/api/actions/status": "api_action_status",
    "/api/actions/rename": "api_action_rename",
    "/api/actions/share": "api_action_share",
    "/api/actions/copy-to-personal": "api_action_copy_to_personal",
    "/api/actions/archive": "api_action_archive",
    "/api/actions/restore": "api_action_restore",
    "/api/actions/purge-archive": "api_action_purge_archive",
    "/api/agent/jobs": "api_agent_job_create",
    "/api/agent/jobs/cancel": "api_agent_job_cancel",
    "/api/agent/sessions/hide": "api_agent_session_hide",
    "/api/account/password": "api_account_password",
    "/api/admin/users/create": "api_admin_user_create",
    "/api/admin/users/reset-password": "api_admin_user_reset_password",
    "/api/admin/users/status": "api_admin_user_status",
    "/api/admin/activity/cleanup": "api_admin_activity_cleanup",
    "/api/admin/archive/purge-old": "api_admin_archive_purge_old",
}


class ApiBaseMixin:
    def send_json(self, payload: dict, status: int = 200):
        cache_key = getattr(self, "_api_cache_key", None)
        if status == 200 and cache_key:
            self.api_cache_set(cache_key, payload)
        data = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            return

    def api_cache_key(self, path: str, query: dict, user: dict) -> tuple | None:
        if path not in API_CACHE_PATHS:
            return None
        query_key = tuple(sorted((key, tuple(values)) for key, values in query.items()))
        return (str(user.get("username", "")), path, query_key)

    def api_cache_get(self, key: tuple) -> dict | None:
        cache = getattr(self.server, "api_cache", None)
        if not isinstance(cache, dict):
            self.server.api_cache = {}
            return None
        cached = cache.get(key)
        if not cached:
            return None
        expires_at, payload = cached
        if expires_at < time.time():
            cache.pop(key, None)
            return None
        return payload

    def api_cache_set(self, key: tuple, payload: dict):
        cache = getattr(self.server, "api_cache", None)
        if not isinstance(cache, dict):
            cache = {}
            self.server.api_cache = cache
        cache[key] = (time.time() + API_CACHE_SECONDS, payload)

    def clear_api_cache(self):
        self.server.api_cache = {}

    def api_user(self) -> dict | None:
        if not is_private_client(self.peer_ip()):
            self.send_json({"error": "forbidden", "message": "내부 네트워크에서만 접속할 수 있습니다."}, 403)
            return None
        user = self.current_user()
        if not user:
            self.send_json({"error": "unauthorized", "login_url": "/login"}, 401)
            return None
        return user

    def handle_api_get(self, path: str, query: dict):
        user = self.api_user()
        if not user:
            return
        cache_key = self.api_cache_key(path, query, user)
        if cache_key:
            cached = self.api_cache_get(cache_key)
            if cached is not None:
                self.send_json(cached)
                return
            self._api_cache_key = cache_key
        handler = GET_ROUTES.get(path)
        if handler:
            getattr(self, handler)(user, query)
        else:
            self.send_json({"error": "not_found"}, 404)
        if hasattr(self, "_api_cache_key"):
            delattr(self, "_api_cache_key")

    def handle_api_post(self, path: str):
        user = self.api_user()
        if not user:
            return
        self.clear_api_cache()
        if path == "/api/upload":
            self.api_upload(user)
            return
        payload = self.read_api_json_body()
        if payload is None:
            return
        if not self.verify_api_csrf(user, str(payload.get("csrf_token") or "")):
            return
        handler = POST_ROUTES.get(path)
        if handler:
            getattr(self, handler)(user, payload)
        else:
            self.send_json({"error": "not_found"}, 404)

    def read_api_json_body(self) -> dict | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_json({"error": "bad_request", "message": "요청 길이가 올바르지 않습니다."}, 400)
            return None
        if length < 0:
            self.send_json({"error": "bad_request", "message": "요청 길이가 올바르지 않습니다."}, 400)
            return None
        if length == 0:
            return {}
        if length > MAX_JSON_BYTES:
            self.send_json({"error": "too_large", "message": "요청 내용이 너무 큽니다."}, 413)
            return None
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self.send_json({"error": "bad_json", "message": "요청 형식이 올바르지 않습니다."}, 400)
            return None
        if not isinstance(payload, dict):
            self.send_json({"error": "bad_json", "message": "요청 형식이 올바르지 않습니다."}, 400)
            return None
        return payload

    def verify_api_csrf(self, user: dict, token: str = "") -> bool:
        payload = self.current_session() or {}
        expected = str(payload.get("csrf", ""))
        candidate = token or self.headers.get("X-CSRF-Token", "") or self.headers.get("X-Portal-CSRF", "")
        if expected and candidate and hmac.compare_digest(expected, str(candidate)):
            return True
        self.audit_event(user, "csrf_denied", status="denied", reason="bad_csrf_api")
        self.send_json({"error": "csrf_denied", "message": "로그인 정보가 바뀌었습니다. 페이지를 새로고침한 뒤 다시 시도하세요."}, 403)
        return False

    def require_admin_api(self, user: dict) -> bool:
        if user.get("username") == "admin":
            return True
        self.audit_event(user, "permission_denied", status="denied", reason="admin_only")
        self.send_json({"error": "forbidden", "message": "관리자만 사용할 수 있습니다."}, 403)
        return False

    def api_action_error(self, user: dict, reason: str, root: dict | None, rel_path: str, target: Path | None, message: str, status: int = 403, **extra):
        self.audit_event(user, "permission_denied", root, rel_path, target, status="denied", reason=reason, **extra)
        self.send_json({"error": reason, "message": message}, status)
