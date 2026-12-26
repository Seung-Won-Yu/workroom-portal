#!/usr/bin/env python3
"""주소를 처리 함수에 연결한다. JSON API 주소는 web/api/base.py 에 있다."""
import secrets
import urllib.parse

from workroom.core.scopes import now_ts, verify_password
from workroom.core.urls import portal_url

SESSION_SECONDS = 60 * 60 * 12
MAX_LOGIN_BYTES = 16 * 1024

# 로그인한 사용자에게 파일이나 미리보기를 보내는 주소
FILE_ROUTES = {
    "/preview": "preview_file",
    "/pdf_page": "pdf_page",
    "/converted_page": "converted_page",
    "/raw": "raw_file",
    "/asset": "asset_file",
    "/thumbnail": "thumbnail",
    "/download": "download",
    "/admin/archive/view": "admin_archive_view",
    "/admin/archive/preview": "admin_archive_preview",
    "/admin/archive/download": "admin_archive_download",
    "/admin/archive/raw": "admin_archive_raw",
    "/admin/archive/pdf_page": "admin_archive_pdf_page",
    "/admin/archive/converted_page": "admin_archive_converted_page",
    "/admin/archive/thumbnail": "admin_archive_thumbnail",
}
# 짧은 주소로 들어온 관리자를 앱 화면으로 보낸다.
ADMIN_VIEWS = {
    "/admin": "admin-overview",
    "/admin/archive": "admin-archive",
    "/admin/activity": "admin-activity",
    "/admin/search": "admin-search",
    "/admin/user": "admin-user",
}
ADMIN_PARAMS = ("q", "type", "status", "owner", "team", "scope", "sort", "actor", "action", "username")
FOLDER_PARAMS = ("q", "type", "status", "date_from", "date_to", "sort")


class PortalRouterMixin:
    def redirect_to_app(self, query: dict, params: dict[str, str], kept: tuple[str, ...]):
        for key in kept:
            params[key] = query.get(key, [""])[0].strip()
        self.redirect(portal_url("/app", params))

    def redirect_to_workspace(self, query: dict, is_file: bool):
        path = query.get("path", [""])[0].strip()
        selected = query.get("selected", [""])[0].strip()
        target = {"file": selected or path} if is_file or selected else {"path": path}
        self.redirect_to_app(query, {"root": query.get("root", [""])[0].strip(), **target}, FOLDER_PARAMS)

    def require_admin_user(self) -> dict | None:
        user = self.require_user()
        if not user:
            return None
        if user.get("username") != "admin":
            self.send_html("접근 불가", "<div class='card'><h2>접근 불가</h2><p>관리자만 볼 수 있는 화면입니다.</p></div>", 403, user.get("name"))
            return None
        return user

    def send_not_found(self):
        self.send_html("찾을 수 없음", "<div class='card'><h2>404</h2><p>없는 경로입니다.</p></div>", 404)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        path = parsed.path
        if path.startswith("/api/"):
            self.handle_api_get(path, query)
        elif path.startswith("/static/"):
            self.send_static_asset(path)
        elif path == "/health":
            self.send_health()
        elif path in {"/", "/app"}:
            if self.require_user():
                self.send_react_app()
        elif path == "/login":
            self.login_page()
        elif path == "/logout":
            self.logout()
        elif path in ADMIN_VIEWS:
            if self.require_admin_user():
                self.redirect_to_app(query, {"view": ADMIN_VIEWS[path], "root": "all"}, ADMIN_PARAMS)
        elif path in {"/browse", "/view"}:
            if self.require_user():
                self.redirect_to_workspace(query, is_file=path == "/view")
        elif path in FILE_ROUTES:
            user = self.require_user()
            if user:
                getattr(self, FILE_ROUTES[path])(user, query)
        elif path.startswith("/asset_path/"):
            user = self.require_user()
            if user:
                self.asset_path_file(user, path)
        else:
            self.send_not_found()

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        if path.startswith("/api/"):
            self.handle_api_post(path)
        elif path == "/login":
            self.login()
        else:
            self.send_not_found()

    def login(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if not 0 <= length <= MAX_LOGIN_BYTES:
            self.send_html("잘못된 요청", "<div class='card'><h2>잘못된 요청</h2><p>요청 길이가 올바르지 않습니다.</p></div>", 400)
            return
        form = urllib.parse.parse_qs(self.rfile.read(length).decode("utf-8", errors="replace"))
        username = form.get("username", [""])[0].strip()
        password = form.get("password", [""])[0]
        audit_user = {"username": username or "-", "name": username or "-"}
        client_ip, _client_ip_source = self.request_client_ip()
        if self.portal.login_limited(client_ip, username):
            self.audit_event(audit_user, "login_rate_limited", status="denied", reason="too_many_failures")
            self.login_page("로그인 실패가 많아 10분간 보호 제한이 걸렸습니다. 10분 후 다시 시도하거나 관리자에게 비밀번호 초기화를 요청하세요.", status=429)
            return
        user = self.portal.user(username)
        if not user or user.get("disabled") or not verify_password(password, user.get("password_hash", "")):
            self.portal.record_login_failure(client_ip, username)
            self.audit_event(audit_user, "login_failed", status="denied", reason="bad_credentials")
            self.login_page("아이디 또는 비밀번호가 맞지 않습니다. 비밀번호가 기억나지 않으면 관리자에게 아이디와 현재 접속 주소를 보내 초기화를 요청하세요.")
            return
        self.portal.clear_login_failures(client_ip, username)
        token = self.portal.sign({"u": username, "exp": now_ts() + SESSION_SECONDS, "csrf": secrets.token_urlsafe(32)})
        self.audit_event(user, "login_success")
        self.redirect("/app", self.session_cookie_header(token, SESSION_SECONDS))

    def logout(self):
        user = self.current_user()
        if user:
            self.audit_event(user, "logout")
        self.redirect("/login", self.session_cookie_header("", 0))

    def do_HEAD(self):
        path = urllib.parse.urlparse(self.path).path
        if path.startswith("/static/"):
            self.send_static_asset(path, include_body=False)
        elif path == "/health":
            self.send_health(include_body=False)
        elif path in {"/", "/app"}:
            if self.current_user():
                self.send_react_app(include_body=False)
            else:
                self.redirect("/login")
        elif path == "/login":
            if self.current_user():
                self.redirect("/app")
            else:
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()
