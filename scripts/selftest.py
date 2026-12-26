#!/usr/bin/env python3
import base64
import http.client
import http.cookiejar
import io
import json
import os
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zipfile

from workroom.core.settings import WORKROOM_HOME

BASE = os.environ.get("PORTAL_BASE_URL", "http://127.0.0.1:8787").rstrip("/")
AUDIT_LOG = WORKROOM_HOME / "admin/portal/audit_events.jsonl"
RESEARCH_DIR = WORKROOM_HOME / "team-alpha/user1/research"
SAMPLES = [
    "sample-pdf.pdf",
    "sample-docx.docx",
    "sample-xlsx.xlsx",
    "sample-pptx.pptx",
    "sample-markdown.md",
    "sample-page.html",
    "sample-code.py",
    "sample-style.css",
]

Opener = urllib.request.OpenerDirector


def require(label: str, condition: bool) -> None:
    if not condition:
        raise AssertionError(label)
    print(label, "ok")


def portal_password(username: str) -> str:
    password_file = (WORKROOM_HOME / "admin/portal_initial_passwords.txt")
    for line in password_file.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) == 3 and parts[0] == username:
            return parts[2]
    raise RuntimeError(f"{username} password not found")


def login(username: str = "admin") -> Opener:
    cookies = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookies))
    opener.portal_cookies = cookies
    data = urllib.parse.urlencode({"username": username, "password": portal_password(username)}).encode()
    opener.open(f"{BASE}/login", data=data, timeout=10)
    return opener


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def response_status(request: urllib.request.Request) -> tuple[int, urllib.response.addinfourl]:
    try:
        response = urllib.request.urlopen(request, timeout=10)
        return response.status, response
    except urllib.error.HTTPError as exc:
        return exc.code, exc


def csrf_token(opener: Opener) -> str:
    for cookie in getattr(opener, "portal_cookies", []):
        if cookie.name == "portal_session":
            raw = cookie.value.split(".", 1)[0]
            raw += "=" * (-len(raw) % 4)
            payload = json.loads(base64.urlsafe_b64decode(raw.encode("ascii")).decode("utf-8"))
            return str(payload.get("csrf", ""))
    raise RuntimeError("csrf token not found")


def cookie_header(opener: Opener) -> str:
    return "; ".join(f"{cookie.name}={cookie.value}" for cookie in getattr(opener, "portal_cookies", []))


def post_json(opener: Opener, route: str, payload: dict):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        f"{BASE}{route}",
        data=data,
        headers={
            "Content-Type": "application/json",
            "X-CSRF-Token": csrf_token(opener),
        },
        method="POST",
    )
    return json.loads(opener.open(request, timeout=30).read().decode("utf-8"))


def get_json(opener: Opener, route: str) -> dict:
    return json.loads(opener.open(f"{BASE}{route}", timeout=30).read().decode("utf-8"))


def denied(call, *args) -> tuple[int, str]:
    """막혀야 하는 요청을 보내고 상태 코드와 본문을 돌려준다."""
    try:
        call(*args)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")
    return 200, ""


def open_page(opener: Opener, route: str):
    return opener.open(f"{BASE}{route}", timeout=30)


def read_text_response(response) -> str:
    return response.read().decode("utf-8", "replace")


def is_react_shell(body: str) -> bool:
    return '<div id="root"></div>' in body and "/static/app/assets/" in body


def require_react_shell(label: str, response, body: str, **expected_params: str) -> None:
    parsed = urllib.parse.urlparse(response.geturl())
    query = urllib.parse.parse_qs(parsed.query)
    require(f"{label}-react-shell", parsed.path == "/app" and is_react_shell(body))
    for key, value in expected_params.items():
        require(f"{label}-param-{key}", query.get(key, [""])[0] == value)


def sample_path(filename: str) -> str:
    return urllib.parse.quote(f"admin/portal_preview_tests/{filename}")


def ensure_samples() -> None:
    note = WORKROOM_HOME / "team-alpha" / "user1" / "summary" / "weekly-note.md"
    if not note.exists():
        note.write_text("# 주간 메모\n\n자체 점검이 만든 예시 문서입니다.\n", encoding="utf-8")
    sample_dir = (WORKROOM_HOME / "admin/portal_preview_tests")
    if all((sample_dir / filename).exists() for filename in SAMPLES):
        return
    subprocess.run([sys.executable, "-m", "scripts.create_samples"], check=True)


def upload_file(
    opener: Opener,
    fields: dict[str, str],
    filename: str,
    content: bytes,
    content_type: str = "text/plain",
):
    boundary = f"----portal-selftest-{int(time.time() * 1000000)}"
    parts: list[bytes] = []
    for name, value in fields.items():
        parts.append(f"--{boundary}\r\n".encode("ascii"))
        parts.append(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("ascii"))
        parts.append(value.encode("utf-8"))
        parts.append(b"\r\n")
    parts.append(f"--{boundary}\r\n".encode("ascii"))
    parts.append(
        (
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode("utf-8")
    )
    parts.append(content)
    parts.append(b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode("ascii"))
    body = b"".join(parts)
    request = urllib.request.Request(
        f"{BASE}/api/upload",
        data=body,
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Content-Length": str(len(body)),
            "X-CSRF-Token": csrf_token(opener),
        },
        method="POST",
    )
    return json.loads(opener.open(request, timeout=30).read().decode("utf-8"))


def oversized_upload_response(opener: Opener) -> tuple[int, str]:
    conn = http.client.HTTPConnection(urllib.parse.urlparse(BASE).netloc, timeout=10)
    try:
        conn.putrequest("POST", "/api/upload")
        conn.putheader("Cookie", cookie_header(opener))
        conn.putheader("Content-Type", "multipart/form-data; boundary=oversized")
        conn.putheader("Content-Length", str(210 * 1024 * 1024))
        conn.endheaders()
        response = conn.getresponse()
        body = response.read().decode("utf-8", "replace")
        return response.status, body
    finally:
        conn.close()


def check_login() -> None:
    health_body = urllib.request.urlopen(f"{BASE}/health", timeout=10).read().decode("utf-8")
    require("health-endpoint-ok", health_body == "ok\n")
    health_head = urllib.request.Request(f"{BASE}/health", method="HEAD")
    health_status, health_response = response_status(health_head)
    require("health-head-ok", health_status == 200 and health_response.headers.get("Cache-Control") == "no-store")

    login_body = urllib.request.urlopen(f"{BASE}/login", timeout=10).read().decode("utf-8", "replace")
    login_rendered = login_body.split("</style>", 1)[-1]
    require("login-page-copy", "관리자에게 받은 아이디와 비밀번호" in login_rendered)
    require("login-page-help-copy", "로그인이 안 되나요?" in login_rendered and "현재 접속 주소" in login_rendered and "10분간 로그인이 제한" in login_rendered)

    bad_guidance_username = f"selftest-bad-login-{int(time.time() * 1000)}"
    bad_guidance_body = urllib.request.urlopen(
        f"{BASE}/login",
        data=urllib.parse.urlencode({"username": bad_guidance_username, "password": "bad-password"}).encode(),
        timeout=10,
    ).read().decode("utf-8", "replace")
    bad_guidance_rendered = bad_guidance_body.split("</style>", 1)[-1]
    require("login-bad-credentials-recovery-copy", "비밀번호가 기억나지 않으면" in bad_guidance_rendered and "초기화를 요청" in bad_guidance_rendered)

    secure_login = urllib.request.build_opener(NoRedirect)
    secure_request = urllib.request.Request(
        f"{BASE}/login",
        data=urllib.parse.urlencode({"username": "admin", "password": portal_password("admin")}).encode(),
        headers={"X-Forwarded-Proto": "https"},
    )
    try:
        secure_login.open(secure_request, timeout=10)
        secure_cookie = ""
    except urllib.error.HTTPError as exc:
        secure_cookie = exc.headers.get("Set-Cookie", "")
    require("secure-cookie-behind-https-proxy", "Secure" in secure_cookie and "HttpOnly" in secure_cookie)


def check_session(opener: Opener) -> None:
    logged_in_login = urllib.request.build_opener(NoRedirect)
    logged_in_login_request = urllib.request.Request(f"{BASE}/login", headers={"Cookie": cookie_header(opener)})
    try:
        logged_in_login.open(logged_in_login_request, timeout=10)
        logged_in_login_status = "allowed"
        logged_in_login_location = ""
    except urllib.error.HTTPError as exc:
        logged_in_login_status = str(exc.code)
        logged_in_login_location = exc.headers.get("Location", "")
    require("logged-in-login-redirects-to-app", logged_in_login_status == "303" and logged_in_login_location == "/app")
    logged_in_login_head = urllib.request.Request(f"{BASE}/login", headers={"Cookie": cookie_header(opener)}, method="HEAD")
    try:
        logged_in_login.open(logged_in_login_head, timeout=10)
        logged_in_login_head_status = "allowed"
        logged_in_login_head_location = ""
    except urllib.error.HTTPError as exc:
        logged_in_login_head_status = str(exc.code)
        logged_in_login_head_location = exc.headers.get("Location", "")
    require("logged-in-login-head-redirects-to-app", logged_in_login_head_status == "303" and logged_in_login_head_location == "/app")
    api_unauth_status, api_unauth_response = response_status(urllib.request.Request(f"{BASE}/api/session"))
    api_unauth = json.loads(api_unauth_response.read().decode("utf-8"))
    require("api-session-unauth-json", api_unauth_status == 401 and api_unauth.get("error") == "unauthorized")
    api_session = get_json(opener, "/api/session")
    require(
        "api-session-user-roots",
        api_session["user"]["username"] == "admin"
        and api_session["user"]["is_admin"] is True
        and api_session["csrf_token"]
        and any(root["id"] == "all" for root in api_session["roots"]),
    )
    react_root_body = opener.open(BASE, timeout=10).read().decode("utf-8", "replace")
    require("react-root-route", '<div id="root"></div>' in react_root_body and "/static/app/assets/" in react_root_body)
    react_app_body = opener.open(f"{BASE}/app", timeout=10).read().decode("utf-8", "replace")
    require("react-app-route", '<div id="root"></div>' in react_app_body and "/static/app/assets/" in react_app_body)
    react_app_static = urllib.request.urlopen(f"{BASE}/static/app/index.html", timeout=10).read().decode("utf-8", "replace")
    require("react-app-static-index", "Workroom Portal App" in react_app_static and "/static/app/assets/" in react_app_static)
    api_admin_folder = get_json(opener, "/api/folder?root=all&path=admin/portal_preview_tests&type=code&sort=type")
    require(
        "api-folder-listing",
        api_admin_folder["root"]["id"] == "all"
        and api_admin_folder["path"] == "admin/portal_preview_tests"
        and api_admin_folder["filters"]["type"] == "code"
        and any(entry["name"] == "sample-code.py" and entry["url"].startswith("/app?") and "file=admin%2Fportal_preview_tests%2Fsample-code.py" in entry["url"] for entry in api_admin_folder["entries"]),
    )
    require("api-folder-hides-server-paths", str(WORKROOM_HOME) not in json.dumps(api_admin_folder, ensure_ascii=False))
    api_file = get_json(opener, f"/api/file?root=all&path={sample_path('sample-code.py')}")
    require(
        "api-file-detail",
        api_file["name"] == "sample-code.py"
        and api_file["kind"] == "code"
        and api_file["download_url"].startswith("/download?")
        and api_file["context"]["scope"] == "관리자 전체",
    )
    require("api-file-hides-server-paths", str(WORKROOM_HOME) not in json.dumps(api_file, ensure_ascii=False))
    api_admin_summary = get_json(opener, "/api/admin/summary")
    require(
        "api-admin-summary",
        api_admin_summary["member_count"] >= 7
        and "team-alpha" in api_admin_summary["teams"]
        and "maintenance" in api_admin_summary,
    )


def check_file_api(opener: Opener, user1: Opener) -> None:
    api_upload_name = f"portal-api-upload-{int(time.time() * 1000)}.txt"
    api_upload = upload_file(
        user1,
        {"root": "personal", "path": "research"},
        api_upload_name,
        b"api upload selftest",
    )
    api_upload_path = f"research/{api_upload_name}"
    api_upload_target = RESEARCH_DIR / api_upload_name
    require(
        "api-upload-json",
        api_upload["ok"] is True
        and api_upload["action"] == "upload"
        and api_upload["path"] == api_upload_path
        and api_upload_target.exists(),
    )
    api_status = post_json(
        user1,
        "/api/actions/status",
        {"root": "personal", "path": api_upload_path, "file_status": "revision_needed"},
    )
    require(
        "api-status-json",
        api_status["ok"] is True
        and api_status["status"] == "revision_needed"
        and api_status["status_label"] == "수정 필요",
    )
    api_missing_csrf_request = urllib.request.Request(
        f"{BASE}/api/actions/status",
        data=json.dumps({"root": "personal", "path": api_upload_path, "file_status": "review_needed"}).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Cookie": cookie_header(user1),
        },
        method="POST",
    )
    api_missing_csrf_status, api_missing_csrf_response = response_status(api_missing_csrf_request)
    api_missing_csrf = json.loads(api_missing_csrf_response.read().decode("utf-8"))
    require("api-action-csrf-required", api_missing_csrf_status == 403 and api_missing_csrf.get("error") == "csrf_denied")
    api_renamed_name = f"portal-api-renamed-{int(time.time() * 1000)}.txt"
    api_rename = post_json(
        user1,
        "/api/actions/rename",
        {"root": "personal", "path": api_upload_path, "new_name": api_renamed_name},
    )
    api_renamed_path = f"research/{api_renamed_name}"
    api_renamed_target = api_upload_target.with_name(api_renamed_name)
    require(
        "api-rename-json",
        api_rename["ok"] is True
        and api_rename["path"] == api_renamed_path
        and not api_upload_target.exists()
        and api_renamed_target.exists(),
    )
    api_share = post_json(
        user1,
        "/api/actions/share",
        {"root": "personal", "path": api_renamed_path, "shared_target": "research"},
    )
    api_shared_target = (WORKROOM_HOME / "team-alpha/shared/research") / api_renamed_name
    require(
        "api-share-json",
        api_share["ok"] is True
        and api_share["root"] == "team_shared"
        and api_share["path"].startswith("research/")
        and not api_renamed_target.exists()
        and api_shared_target.exists(),
    )
    api_shared_file = get_json(user1, f"/api/file?root=team_shared&path={urllib.parse.quote(api_share['path'])}")
    require("api-shared-owner-can-archive", api_shared_file["can_archive"] is True)
    user2 = login("user2")
    api_shared_peer_file = get_json(user2, f"/api/file?root=team_shared&path={urllib.parse.quote(api_share['path'])}")
    require("api-shared-peer-cannot-archive", api_shared_peer_file["can_archive"] is False)
    peer_archive_request = urllib.request.Request(
        f"{BASE}/api/actions/archive",
        data=json.dumps({"root": "team_shared", "path": api_share["path"], "csrf_token": csrf_token(user2)}).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "X-CSRF-Token": csrf_token(user2),
            "Cookie": cookie_header(user2),
        },
        method="POST",
    )
    peer_archive_status, peer_archive_response = response_status(peer_archive_request)
    peer_archive_payload = json.loads(peer_archive_response.read().decode("utf-8"))
    require("api-shared-peer-archive-blocked", peer_archive_status == 403 and peer_archive_payload.get("error") == "archive_delete")
    api_shared_archive = post_json(
        user1,
        "/api/actions/archive",
        {"root": "team_shared", "path": api_share["path"]},
    )
    api_shared_archive_destination = (WORKROOM_HOME / "team-alpha/user1") / api_shared_archive["archive_path"]
    require(
        "api-shared-owner-archive-json",
        api_shared_archive["ok"] is True
        and api_shared_archive["action"] == "archive"
        and not api_shared_target.exists()
        and api_shared_archive_destination.exists(),
    )
    api_shared_restore = post_json(opener, "/api/actions/restore", {"owner": "user1", "archive_path": api_shared_archive["archive_path"]})
    require(
        "api-shared-owner-archive-managed",
        api_shared_restore["ok"] is True
        and api_renamed_target.exists()
        and not api_shared_archive_destination.exists(),
    )
    api_renamed_target.unlink(missing_ok=True)


def check_archive_api(opener: Opener, user1: Opener) -> None:
    api_archive_name = f"portal-api-archive-{int(time.time() * 1000)}.txt"
    api_archive_target = RESEARCH_DIR / api_archive_name
    api_archive_target.write_text("api archive selftest", encoding="utf-8")
    api_archive = post_json(
        user1,
        "/api/actions/archive",
        {"root": "personal", "path": f"research/{api_archive_name}"},
    )
    api_archive_destination = (WORKROOM_HOME / "team-alpha/user1") / api_archive["archive_path"]
    require(
        "api-archive-json",
        api_archive["ok"] is True
        and api_archive["action"] == "archive"
        and not api_archive_target.exists()
        and api_archive_destination.exists(),
    )
    api_admin_archive = get_json(opener, "/api/admin/archive")
    require(
        "api-admin-archive",
        api_admin_archive["total"] >= 1
        and any(entry["owner"] == "user1" and entry["archive_path"] == api_archive["archive_path"] for entry in api_admin_archive["entries"]),
    )
    api_archive_entry = next(entry for entry in api_admin_archive["entries"] if entry["owner"] == "user1" and entry["archive_path"] == api_archive["archive_path"])
    require(
        "api-admin-archive-actions",
        api_archive_entry["view_url"].startswith("/admin/archive/view?")
        and api_archive_entry["preview_url"].startswith("/admin/archive/preview?")
        and api_archive_entry["download_url"].startswith("/admin/archive/download?"),
    )
    require("api-admin-archive-hides-server-paths", str(WORKROOM_HOME) not in json.dumps(api_admin_archive, ensure_ascii=False))
    archive_query = f"owner=user1&archive_path={urllib.parse.quote(api_archive['archive_path'])}"
    archive_view = opener.open(f"{BASE}/admin/archive/view?{archive_query}", timeout=10).read().decode("utf-8", "replace")
    require("admin-archive-view-content", api_archive_name in archive_view and "api archive selftest" in archive_view)
    archive_preview = opener.open(f"{BASE}/admin/archive/preview?{archive_query}", timeout=10).read().decode("utf-8", "replace")
    require("admin-archive-preview-content", api_archive_name in archive_preview and "api archive selftest" in archive_preview)
    archive_download = opener.open(f"{BASE}/admin/archive/download?{archive_query}", timeout=10).read()
    require("admin-archive-download-content", b"api archive selftest" in archive_download)
    api_restore = post_json(opener, "/api/actions/restore", {"owner": "user1", "archive_path": api_archive["archive_path"]})
    require(
        "api-restore-json",
        api_restore["ok"] is True
        and api_restore["action"] == "restore"
        and api_archive_target.exists()
        and not api_archive_destination.exists(),
    )
    require("api-restore-hides-server-paths", str(WORKROOM_HOME) not in json.dumps(api_restore, ensure_ascii=False))


def check_admin_pages(opener: Opener, user1: Opener) -> None:
    api_admin_summary = get_json(opener, "/api/admin/summary")
    for stale_pending in RESEARCH_DIR.glob("portal-pending-share-check-*.md"):
        stale_pending.unlink(missing_ok=True)
    pending_share_name = f"portal-pending-share-check-{int(time.time() * 1000)}.md"
    pending_share_target = RESEARCH_DIR / pending_share_name
    pending_share_target.write_text("# pending share check\n\nadmin dashboard should point this to research share.\n", encoding="utf-8")
    admin_response = opener.open(f"{BASE}/admin", timeout=30)
    admin_body = read_text_response(admin_response)
    require_react_shell("admin-overview-page", admin_response, admin_body, view="admin-overview", root="all")
    require("admin-overview-teams", "team-alpha" in api_admin_summary["teams"] and "team-beta" in api_admin_summary["teams"])
    require("admin-overview-members", api_admin_summary["member_count"] >= 7)

    admin_search_query = urllib.parse.urlencode({
        "q": pending_share_name,
        "owner": "user1",
        "team": "team-alpha",
        "scope": "개인 작업공간",
    })
    admin_search_response = opener.open(f"{BASE}/admin/search?{admin_search_query}", timeout=30)
    admin_search_body = read_text_response(admin_search_response)
    require_react_shell("admin-file-search-page", admin_search_response, admin_search_body, view="admin-search", root="all")
    api_admin_search = get_json(opener, f"/api/admin/search?{admin_search_query}")
    require(
        "api-admin-search",
        api_admin_search["filters"]["q"] == pending_share_name
        and api_admin_search["filters"]["owner"] == "user1"
        and api_admin_search["total"] >= 1
        and any(entry["name"] == pending_share_name and entry["view_url"].startswith("/app?") and "file=" in entry["view_url"] for entry in api_admin_search["entries"]),
    )
    require("api-admin-search-hides-server-paths", str(WORKROOM_HOME) not in json.dumps(api_admin_search, ensure_ascii=False))
    pending_share_target.unlink(missing_ok=True)

    for label, route in (
        ("admin-overview", "/admin"),
        ("admin-archive", "/admin/archive"),
        ("admin-activity", "/admin/activity"),
        ("admin-file-search", "/admin/search"),
        ("admin-user-report", "/admin/user?username=user1"),
    ):
        require(f"{label}-non-admin-forbidden", denied(open_page, user1, route)[0] == 403)
    for route in ("/api/admin/summary", "/api/admin/search", "/api/admin/activity", "/api/admin/archive", "/api/admin/user?username=user1"):
        require(f"non-admin-forbidden-{route}", denied(open_page, user1, route)[0] == 403)
    user_app_body = user1.open(f"{BASE}/app", timeout=30).read().decode("utf-8", "replace")
    require("user-react-app-route", '<div id="root"></div>' in user_app_body and "/static/app/assets/" in user_app_body)


def check_login_limits() -> tuple[str, str]:
    bad_login = urllib.request.build_opener()
    rate_username = f"selftest-rate-{int(time.time() * 1000)}"
    rate_status = ""
    rate_body = ""
    for _idx in range(6):
        try:
            bad_login.open(
                f"{BASE}/login",
                data=urllib.parse.urlencode({"username": rate_username, "password": "bad-password"}).encode(),
                timeout=10,
            )
            rate_status = "200"
        except urllib.error.HTTPError as exc:
            rate_status = str(exc.code)
            rate_body = exc.read().decode("utf-8", "replace")
    require("login-rate-limit-after-failures", rate_status == "429")
    require("login-rate-limit-recovery-copy", "10분 후 다시 시도" in rate_body and "비밀번호 초기화" in rate_body)

    forwarded_ip = "203.0.113.45"
    forwarded_username = f"selftest-forwarded-{int(time.time() * 1000)}"
    forwarded_request = urllib.request.Request(
        f"{BASE}/login",
        data=urllib.parse.urlencode({"username": forwarded_username, "password": "bad-password"}).encode(),
        headers={"CF-Connecting-IP": forwarded_ip},
    )
    urllib.request.build_opener().open(forwarded_request, timeout=10).read()
    return forwarded_username, forwarded_ip


def check_upload_and_archive(opener: Opener, user1: Opener) -> tuple[str, str]:
    for stale_admin_search in RESEARCH_DIR.glob("admin-search-check-*.md"):
        stale_admin_search.unlink(missing_ok=True)
    admin_search_name = f"admin-search-check-{int(time.time() * 1000)}.md"
    admin_search_target = RESEARCH_DIR / admin_search_name
    admin_search_target.write_text("# admin search check\n\nThis file verifies admin-wide file search.\n", encoding="utf-8")
    post_json(user1, "/api/actions/status", {"root": "personal", "path": f"research/{admin_search_name}", "file_status": "review_needed"})
    delete_target = RESEARCH_DIR / f"portal-delete-test-{int(time.time())}.txt"
    delete_target.write_text("portal archive delete selftest\n", encoding="utf-8")
    personal_response = user1.open(
        f"{BASE}/browse?root=personal&path=research",
        timeout=30,
    )
    personal_body = read_text_response(personal_response)
    require_react_shell("personal-list", personal_response, personal_body, root="personal", path="research")
    api_personal_folder = get_json(user1, "/api/folder?root=personal&path=research")
    require("personal-list-hides-archive-action", all("archive_delete" not in json.dumps(entry, ensure_ascii=False) for entry in api_personal_folder["entries"]))
    require("personal-upload-api-path", api_personal_folder["root"]["id"] == "personal" and api_personal_folder["path"] == "research")
    delete_detail = get_json(user1, f"/api/file?root=personal&path=research/{delete_target.name}")
    require("personal-archive-delete-action-visible", delete_detail["can_archive"] is True)

    personal_root_response = user1.open(
        f"{BASE}/browse?root=personal",
        timeout=30,
    )
    personal_root_body = read_text_response(personal_root_response)
    require_react_shell("personal-root", personal_root_response, personal_root_body, root="personal")
    api_personal_root = get_json(user1, "/api/folder?root=personal")
    require("personal-root-upload-form-hidden", api_personal_root["path"] == "")
    require("personal-root-upload-targets", all(any(entry["name"] == folder and entry["is_dir"] for entry in api_personal_root["entries"]) for folder in ("dev", "research", "summary")))

    archive_result = post_json(user1, "/api/actions/archive", {"root": "personal", "path": f"research/{delete_target.name}"})
    require(
        "personal-archive-delete-recovery-info",
        archive_result["name"] == delete_target.name
        and archive_result["path"] == f"research/{delete_target.name}"
        and bool(archive_result["archived_at"]),
    )
    require("personal-archive-delete-source-gone", not delete_target.exists())
    archive_root = (WORKROOM_HOME / "team-alpha/user1/.archive/deleted")
    archived_matches = list(archive_root.rglob(delete_target.name))
    require("personal-archive-delete-destination", bool(archived_matches))

    archive_response_page = opener.open(f"{BASE}/admin/archive", timeout=30)
    archive_page = read_text_response(archive_response_page)
    require_react_shell("admin-archive-page", archive_response_page, archive_page, view="admin-archive", root="all")
    archive_api_after_delete = get_json(opener, "/api/admin/archive")
    require("admin-archive-count-note", archive_api_after_delete["total"] >= 1)
    require("admin-archive-page-entry", any(entry.get("name") == delete_target.name for entry in archive_api_after_delete["entries"]))
    archived_rel = archived_matches[0].relative_to((WORKROOM_HOME / "team-alpha/user1")).as_posix()
    restore_result = post_json(opener, "/api/actions/restore", {"owner": "user1", "archive_path": archived_rel})
    require("admin-archive-restore-result", restore_result["path"] == f"research/{delete_target.name}")
    require("admin-archive-restore-destination", delete_target.exists())
    require("admin-archive-restore-source-gone", not archived_matches[0].exists())

    upload_stamp = int(time.time() * 1000)
    upload_name = f"portal-upload-test-{upload_stamp}.txt"
    upload_result = upload_file(user1, {"root": "personal", "path": "research"}, upload_name, b"portal upload selftest\n")
    upload_target = RESEARCH_DIR / upload_name
    require("personal-upload-result", upload_result["path"] == f"research/{upload_name}")
    require("personal-upload-destination-exists", upload_target.exists() and upload_target.read_text(encoding="utf-8") == "portal upload selftest\n")

    bad_content_request = urllib.request.Request(
        f"{BASE}/api/upload",
        data=b"not multipart",
        headers={"Content-Type": "text/plain", "X-CSRF-Token": csrf_token(user1)},
    )
    bad_content_status, bad_content_body = denied(user1.open, bad_content_request)
    require("upload-bad-content-type-guidance", bad_content_status == 400 and "다시 선택해 올리세요" in bad_content_body)

    oversize_status, oversize_body = oversized_upload_response(user1)
    require("upload-oversize-guidance", oversize_status == 413 and "파일이 너무 큽니다" in oversize_body and "나눠서 올리세요" in oversize_body)

    require("file-new-after-upload", get_json(user1, f"/api/file?root=personal&path=research/{upload_name}")["status"] == "new")
    post_json(user1, "/api/actions/status", {"root": "personal", "path": f"research/{upload_name}", "file_status": "review_needed"})
    status_detail = get_json(user1, f"/api/file?root=personal&path=research/{upload_name}")
    require("file-status-update-visible", status_detail["status_label"] == "검토 필요")
    require("file-status-in-recent-events", any(event["action"] == "status_update" for event in status_detail["events"]))
    require("personal-status-does-not-fake-shared", status_detail["root"]["id"] == "personal" and status_detail["status"] != "shared")

    upload_file(user1, {"root": "personal", "path": "research"}, upload_name, b"portal upload duplicate selftest\n")
    duplicate_target = RESEARCH_DIR / f"portal-upload-test-{upload_stamp}-1.txt"
    require("personal-upload-duplicate-does-not-overwrite", upload_target.read_text(encoding="utf-8") == "portal upload selftest\n" and duplicate_target.exists())

    blocked_root_name = f"portal-root-upload-blocked-{upload_stamp}.txt"
    blocked_root_target = (WORKROOM_HOME / "team-alpha/user1") / blocked_root_name
    status, body = denied(upload_file, user1, {"root": "personal", "path": ""}, blocked_root_name, b"blocked root\n")
    require("personal-root-upload-blocked", status == 403 and "여기에는 올릴 수 없습니다" in body and not blocked_root_target.exists())

    blocked_shared_name = f"portal-shared-upload-blocked-{upload_stamp}.txt"
    blocked_shared_target = (WORKROOM_HOME / "team-alpha/user1/shared") / blocked_shared_name
    status, body = denied(upload_file, user1, {"root": "personal", "path": "shared"}, blocked_shared_name, b"blocked shared\n")
    require("personal-shared-upload-blocked", status == 403 and "팀 공유공간에는 직접 올릴 수 없습니다" in body and not blocked_shared_target.exists())
    status, _body = denied(post_json, user1, "/api/actions/archive", {"root": "personal", "path": f"shared/{blocked_shared_name}"})
    require("personal-shared-subtree-archive-blocked", status == 403 and not blocked_shared_target.parent.exists())
    status, body = denied(upload_file, user1, {"root": "team_shared", "path": "research"}, f"blocked-upload-{upload_stamp}.txt", b"blocked\n")
    require("shared-upload-blocked", status == 403 and "팀 공유공간에는 직접 올릴 수 없습니다" in body)
    return upload_name, admin_search_name


def check_shared_space(user1: Opener) -> None:
    upload_stamp = int(time.time() * 1000)
    shared_browse_response = user1.open(
        f"{BASE}/browse?root=team_shared&path=research",
        timeout=30,
    )
    shared_browse = read_text_response(shared_browse_response)
    require_react_shell("shared-folder", shared_browse_response, shared_browse, root="team_shared", path="research")
    api_shared_folder = get_json(user1, "/api/folder?root=team_shared&path=research")
    require("shared-upload-form-hidden", api_shared_folder["root"]["id"] == "team_shared")
    require("shared-folder-context", api_shared_folder["path"] == "research" and "team_shared" in api_shared_folder["root"]["id"])

    shared_root_response = user1.open(
        f"{BASE}/browse?root=team_shared",
        timeout=30,
    )
    shared_root_body = read_text_response(shared_root_response)
    require_react_shell("shared-root", shared_root_response, shared_root_body, root="team_shared")
    api_shared_root = get_json(user1, "/api/folder?root=team_shared")
    require("shared-root-context", all(any(entry["name"] == folder and entry["is_dir"] for entry in api_shared_root["entries"]) for folder in ("dev", "research", "summary")))

    unsafe_upload_cases = [f"secret-token-{upload_stamp}.txt", f"blocked-exe-{upload_stamp}.exe", "CON.txt", "name."]
    for unsafe_name in unsafe_upload_cases:
        status, body = denied(upload_file, user1, {"root": "personal", "path": "research"}, unsafe_name, b"secret\n")
        require(
            f"unsafe-upload-name-blocked-{unsafe_name.replace(str(upload_stamp), 'n')}",
            status == 403 and "report-v1.pdf" in body and "실행 파일과 설치 파일" in body and not (RESEARCH_DIR / unsafe_name).exists(),
        )


def check_downloads(opener: Opener, user1: Opener) -> None:
    upload_stamp = int(time.time() * 1000)
    symlink_name = f"portal-symlink-leak-{upload_stamp}.txt"
    symlink_target = RESEARCH_DIR / symlink_name
    try:
        symlink_target.unlink(missing_ok=True)
        symlink_target.symlink_to("/etc/hostname")
        zip_response = user1.open(f"{BASE}/download?root=personal&path=research", timeout=30)
        zip_bytes = zip_response.read()
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            zip_names = set(zf.namelist())
        require("zip-download-skips-symlink-files", symlink_name not in zip_names)
    finally:
        symlink_target.unlink(missing_ok=True)

    non_ascii_download = RESEARCH_DIR / unicodedata.normalize("NFD", f"portal-download-test-한글-{upload_stamp}.txt")
    try:
        non_ascii_download.write_text("non ascii download selftest\n", encoding="utf-8")
        non_ascii_path = f"research/{non_ascii_download.name}"
        personal_download = user1.open(f"{BASE}/download?root=personal&path={urllib.parse.quote(non_ascii_path)}", timeout=30)
        personal_disposition = personal_download.headers.get("Content-Disposition", "")
        require(
            "non-ascii-personal-download",
            b"non ascii download selftest" in personal_download.read()
            and "filename*=UTF-8''" in personal_disposition
            and "%ED%95%9C%EA%B8%80" in personal_disposition,
        )
        admin_download_path = f"team-alpha/user1/{non_ascii_path}"
        admin_download = opener.open(f"{BASE}/download?root=all&path={urllib.parse.quote(admin_download_path)}", timeout=30)
        admin_disposition = admin_download.headers.get("Content-Disposition", "")
        require(
            "non-ascii-admin-download",
            b"non ascii download selftest" in admin_download.read()
            and "filename*=UTF-8''" in admin_disposition
            and "%ED%95%9C%EA%B8%80" in admin_disposition,
        )
        composed_download_path = unicodedata.normalize("NFC", admin_download_path)
        composed_download = opener.open(f"{BASE}/download?root=all&path={urllib.parse.quote(composed_download_path)}", timeout=30)
        require(
            "non-ascii-normalized-path-download",
            b"non ascii download selftest" in composed_download.read()
            and "filename*=UTF-8''" in composed_download.headers.get("Content-Disposition", ""),
        )
    finally:
        non_ascii_download.unlink(missing_ok=True)


def check_rename_and_share(user1: Opener) -> None:
    manage_stamp = int(time.time() * 1000)
    manage_target = RESEARCH_DIR / f"portal-manage-test-{manage_stamp}.md"
    renamed_name = f"portal-manage-renamed-{manage_stamp}.md"
    manage_target.write_text("# manage selftest\n\nrename and share move\n", encoding="utf-8")
    manage_path = f"research/{manage_target.name}"
    manage_detail = get_json(user1, f"/api/file?root=personal&path={manage_path}")
    require("personal-manage-actions-allowed", manage_detail["can_archive"] is True and manage_detail["can_share"] is True)
    require("personal-scope-visible", manage_detail["context"]["scope"] == "개인 작업공간")
    require("personal-share-default-target", manage_detail["share_plan"]["target"] == "research" and "팀 공유공간" in manage_detail["share_plan"]["destination"])

    post_json(user1, "/api/actions/rename", {"root": "personal", "path": manage_path, "new_name": renamed_name})
    renamed_target = RESEARCH_DIR / renamed_name
    require("personal-rename-source-gone", not manage_target.exists())
    require("personal-rename-destination-exists", renamed_target.exists())

    share_result = post_json(user1, "/api/actions/share", {"root": "personal", "path": f"research/{renamed_name}", "shared_target": "research"})
    shared_path = share_result["path"]
    shared_target = (WORKROOM_HOME / "team-alpha/shared") / shared_path
    shared_detail = get_json(user1, f"/api/file?root=team_shared&path={shared_path}")
    require("shared-post-move-scope-visible", shared_detail["context"]["scope"] == "팀 공유" and shared_detail["status"] == "shared" and shared_detail["can_share"] is False)
    require("personal-share-move-source-gone", not renamed_target.exists())
    require("personal-share-move-destination-exists", shared_target.exists())

    post_json(user1, "/api/actions/status", {"root": "team_shared", "path": shared_path, "file_status": "revision_needed"})
    shared_detail = get_json(user1, f"/api/file?root=team_shared&path={shared_path}")
    require("shared-status-update-visible", shared_detail["status_label"] == "수정 필요")
    require("shared-owner-kept-after-status-update", shared_detail["can_archive"] is True)

    status, _body = denied(post_json, user1, "/api/actions/rename", {"root": "team_shared", "path": f"research/{renamed_name}", "new_name": f"blocked-{renamed_name}"})
    require("shared-rename-blocked", status == 403)
    status, _body = denied(post_json, user1, "/api/actions/archive", {"root": "team_shared", "path": "research"})
    require("shared-archive-delete-blocked", status == 403)


def check_admin_records(opener: Opener, forwarded_username: str, forwarded_ip: str, upload_name: str, admin_search_name: str) -> None:
    audit_events = []
    if AUDIT_LOG.exists():
        for line in AUDIT_LOG.read_text(encoding="utf-8").splitlines()[-200:]:
            try:
                audit_events.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    audit_actions = {event.get("action") for event in audit_events}
    require("audit-log-records-core-actions", {"upload", "rename", "move_to_shared", "archive", "restore", "permission_denied", "status_update", "csrf_denied", "login_success"} <= audit_actions)
    forwarded_events = [
        event
        for event in audit_events
        if event.get("actor") == forwarded_username and event.get("action") == "login_failed"
    ]
    require("audit-log-records-forwarded-ip", bool(forwarded_events) and forwarded_events[-1].get("client_ip") == forwarded_ip)
    require("audit-log-records-forwarded-ip-source", forwarded_events[-1].get("client_ip_source") == "CF-Connecting-IP")

    admin_activity_response = opener.open(
        f"{BASE}/admin/activity?actor=user1&action=status_update&team=team-alpha&q={urllib.parse.quote(upload_name)}",
        timeout=30,
    )
    admin_activity = read_text_response(admin_activity_response)
    require_react_shell("admin-activity-page", admin_activity_response, admin_activity, view="admin-activity", root="all")
    api_admin_activity = get_json(opener, f"/api/admin/activity?actor=user1&action=status_update&team=team-alpha&q={urllib.parse.quote(upload_name)}")
    require(
        "api-admin-activity",
        api_admin_activity["filters"]["actor"] == "user1"
        and api_admin_activity["filters"]["action"] == "status_update"
        and api_admin_activity["summary"]["total"] >= 1
        and any(entry["action"] == "status_update" and upload_name in entry["path"] for entry in api_admin_activity["entries"]),
    )
    require("api-admin-activity-hides-server-paths", str(WORKROOM_HOME) not in json.dumps(api_admin_activity, ensure_ascii=False))

    admin_file_search_status_response = opener.open(
        f"{BASE}/admin/search?q={urllib.parse.quote(admin_search_name)}&owner=user1&status=review_needed",
        timeout=30,
    )
    admin_file_search_status = read_text_response(admin_file_search_status_response)
    require_react_shell("admin-file-search-status-filter", admin_file_search_status_response, admin_file_search_status, view="admin-search", root="all")
    api_admin_search_status = get_json(opener, f"/api/admin/search?q={urllib.parse.quote(admin_search_name)}&owner=user1&status=review_needed")
    require("admin-file-search-controls", api_admin_search_status["filters"]["owner"] == "user1" and api_admin_search_status["filters"]["status"] == "review_needed")
    (RESEARCH_DIR / admin_search_name).unlink(missing_ok=True)

    preview_failed_response = opener.open(
        f"{BASE}/admin/activity?action=preview_failed",
        timeout=30,
    )
    preview_failed_activity = read_text_response(preview_failed_response)
    require_react_shell("admin-activity-preview-failed-filter", preview_failed_response, preview_failed_activity, view="admin-activity", root="all")
    api_preview_failed = get_json(opener, "/api/admin/activity?action=preview_failed")
    require("admin-activity-preview-failed-api", api_preview_failed["filters"]["action"] == "preview_failed")

    admin_user_report_response = opener.open(
        f"{BASE}/admin/user?username=user1",
        timeout=30,
    )
    admin_user_report = read_text_response(admin_user_report_response)
    require_react_shell("admin-user-report-page", admin_user_report_response, admin_user_report, view="admin-user", root="all")
    api_admin_user = get_json(opener, "/api/admin/user?username=user1")
    require(
        "api-admin-user",
        api_admin_user["user"]["username"] == "user1"
        and api_admin_user["personal"]["files"] >= 1
        and any(event["action"] == "status_update" and admin_search_name in event["path"] for event in api_admin_user["recent_events"]),
    )
    require("api-admin-user-hides-server-paths", str(WORKROOM_HOME) not in json.dumps(api_admin_user, ensure_ascii=False))

    admin_overview_after_response = opener.open(f"{BASE}/admin", timeout=30)
    admin_overview_after = read_text_response(admin_overview_after_response)
    require_react_shell("admin-overview-hides-selftest-events", admin_overview_after_response, admin_overview_after, view="admin-overview", root="all")

    admin_activity_default_response = opener.open(f"{BASE}/admin/activity", timeout=30)
    admin_activity_default = read_text_response(admin_activity_default_response)
    require_react_shell("admin-activity-default-hides-selftest-events", admin_activity_default_response, admin_activity_default, view="admin-activity", root="all")


def check_browse(opener: Opener, user1: Opener, upload_name: str) -> None:
    browse_response = opener.open(
        f"{BASE}/browse?root=all&path=admin/portal_preview_tests&selected=admin/portal_preview_tests/sample-docx.docx&sort=modified",
        timeout=30,
    )
    browse_url = browse_response.geturl()
    browse_body = read_text_response(browse_response)
    parsed_browse = urllib.parse.urlparse(browse_url)
    browse_query = urllib.parse.parse_qs(parsed_browse.query)
    require("browse-selected-redirects-to-view", parsed_browse.path == "/app" and browse_query.get("file", [""])[0] == "admin/portal_preview_tests/sample-docx.docx")
    require("browse-selected-preserves-sort", browse_query.get("sort", [""])[0] == "modified")
    require("redirected-view-has-viewer-shell", is_react_shell(browse_body))
    require("redirected-view-has-no-inline-file-list", "file-row selected-row" not in browse_body and "viewer-file-nav" not in browse_body)

    folder_response = opener.open(
        f"{BASE}/browse?root=all&path=admin/portal_preview_tests",
        timeout=30,
    )
    folder_body = read_text_response(folder_response)
    require_react_shell("browse-has-file-table", folder_response, folder_body, root="all", path="admin/portal_preview_tests")
    api_folder_current = get_json(opener, "/api/folder?root=all&path=admin/portal_preview_tests")
    require("browse-has-kind-column", any(entry["name"] == "sample-docx.docx" for entry in api_folder_current["entries"]))
    require("browse-has-breadcrumbs", api_folder_current["path"] == "admin/portal_preview_tests")
    require("browse-has-type-badges", any(entry["kind"] == "code" for entry in api_folder_current["entries"]))
    require("browse-has-list-controls", api_folder_current["entry_count"] >= len(SAMPLES))
    require("browse-has-sort-select", api_folder_current["filters"]["sort"] == "name")
    require("browse-has-clickable-file-names", any(entry["url"].startswith("/app?") and "file=" in entry["url"] for entry in api_folder_current["entries"]))
    require("browse-has-no-row-action-buttons", '"can_archive": true' not in json.dumps(api_folder_current, ensure_ascii=False))
    require("browse-has-root-badge", api_folder_current["root"]["id"] == "all")
    require("browse-has-no-viewer-shell", "viewer-shell" not in folder_body)
    require("browse-has-no-preview-empty", "preview-empty" not in folder_body)

    root_folder_response = opener.open(
        f"{BASE}/browse?root=all",
        timeout=30,
    )
    root_folder_body = read_text_response(root_folder_response)
    require_react_shell("browse-root-folder", root_folder_response, root_folder_body, root="all")
    api_root_folder = get_json(opener, "/api/folder?root=all")
    require("browse-folder-has-clickable-folder-names", any(entry["is_dir"] and entry["url"].startswith("/app?") for entry in api_root_folder["entries"]))
    require("browse-folder-download-only-toolbar", '"can_archive": true' not in json.dumps(api_root_folder, ensure_ascii=False))

    sort_type_response = opener.open(
        f"{BASE}/browse?root=all&path=admin/portal_preview_tests&sort=type",
        timeout=30,
    )
    sort_type_body = read_text_response(sort_type_response)
    require("react-shell", is_react_shell(sort_type_body))
    api_sort_type = get_json(opener, "/api/folder?root=all&path=admin/portal_preview_tests&sort=type")
    sort_names = [entry["name"] for entry in api_sort_type["entries"]]
    require("browse-sort-select-type-selected", api_sort_type["filters"]["sort"] == "type")
    require("browse-sort-type-orders-code-before-doc", sort_names.index("sample-code.py") < sort_names.index("sample-docx.docx"))

    filtered_response = opener.open(
        f"{BASE}/browse?root=all&path=admin/portal_preview_tests&q=sample-page",
        timeout=30,
    )
    filtered_body = read_text_response(filtered_response)
    require("react-shell", is_react_shell(filtered_body))
    api_filtered = get_json(opener, "/api/folder?root=all&path=admin/portal_preview_tests&q=sample-page")
    require("browse-search-keeps-target", any(entry["name"] == "sample-page.html" for entry in api_filtered["entries"]))
    require("browse-search-hides-other-files", all(entry["name"] != "sample-code.py" for entry in api_filtered["entries"]))

    empty_response = opener.open(
        f"{BASE}/browse?root=all&path=admin/portal_preview_tests&q=no-such-portal-file",
        timeout=30,
    )
    empty_body = read_text_response(empty_response)
    require("react-shell", is_react_shell(empty_body))
    api_empty = get_json(opener, "/api/folder?root=all&path=admin/portal_preview_tests&q=no-such-portal-file")
    require("browse-search-empty-state", api_empty["entry_count"] == 0)
    require("browse-search-empty-state-copy", api_empty["filters"]["q"] == "no-such-portal-file")
    require("browse-empty-keeps-controls", api_empty["path"] == "admin/portal_preview_tests")

    personal_empty_dir = (WORKROOM_HOME / "team-alpha/user1/research/portal-empty-selftest")
    personal_empty_dir.mkdir(parents=True, exist_ok=True)
    personal_empty_response = user1.open(
        f"{BASE}/browse?root=personal&path=research/portal-empty-selftest",
        timeout=30,
    )
    personal_empty_body = read_text_response(personal_empty_response)
    require("react-shell", is_react_shell(personal_empty_body))
    api_personal_empty = get_json(user1, "/api/folder?root=personal&path=research/portal-empty-selftest")
    require("personal-empty-upload-copy", api_personal_empty["entry_count"] == 0)
    personal_empty_dir.rmdir()

    pdf_filter_response = opener.open(
        f"{BASE}/browse?root=all&path=admin/portal_preview_tests&type=pdf",
        timeout=30,
    )
    pdf_filter_body = read_text_response(pdf_filter_response)
    require("react-shell", is_react_shell(pdf_filter_body))
    api_pdf_filter = get_json(opener, "/api/folder?root=all&path=admin/portal_preview_tests&type=pdf")
    require("browse-type-filter-pdf", any(entry["name"] == "sample-pdf.pdf" for entry in api_pdf_filter["entries"]) and all(entry["name"] != "sample-code.py" for entry in api_pdf_filter["entries"]))

    combo_filter_response = opener.open(
        f"{BASE}/browse?root=all&path=admin/portal_preview_tests&q=sample&type=pdf&sort=modified",
        timeout=30,
    )
    combo_filter_body = read_text_response(combo_filter_response)
    require("react-shell", is_react_shell(combo_filter_body))
    api_combo_filter = get_json(opener, "/api/folder?root=all&path=admin/portal_preview_tests&q=sample&type=pdf&sort=modified")
    require("browse-combined-filter-pdf", any(entry["name"] == "sample-pdf.pdf" for entry in api_combo_filter["entries"]) and all(entry["name"] != "sample-code.py" for entry in api_combo_filter["entries"]))
    require("browse-filter-preserves-sort-in-chips", api_combo_filter["filters"]["sort"] == "modified")

    status_filter_response = user1.open(
        f"{BASE}/browse?root=personal&path=research&status=review_needed",
        timeout=30,
    )
    status_filter_body = read_text_response(status_filter_response)
    require("react-shell", is_react_shell(status_filter_body))
    api_status_filter = get_json(user1, "/api/folder?root=personal&path=research&status=review_needed")
    require(
        "browse-status-filter-review-needed",
        api_status_filter["filters"]["status"] == "review_needed"
        and all(entry["name"] != upload_name for entry in api_status_filter["entries"]),
    )

    sample_recent = (WORKROOM_HOME / "admin/portal_preview_tests/sample-page.html")
    sample_old = (WORKROOM_HOME / "admin/portal_preview_tests/sample-code.py")
    now = time.time()
    os.utime(sample_recent, (now, now))
    old = now - 10 * 24 * 60 * 60
    os.utime(sample_old, (old, old))
    today = time.strftime("%Y-%m-%d")
    date_filter_response = opener.open(
        f"{BASE}/browse?root=all&path=admin/portal_preview_tests&date_from={today}",
        timeout=30,
    )
    date_filter_body = read_text_response(date_filter_response)
    require("react-shell", is_react_shell(date_filter_body))
    api_date_filter = get_json(opener, f"/api/folder?root=all&path=admin/portal_preview_tests&date_from={today}")
    require("browse-date-filter-inputs", api_date_filter["filters"]["date_from"] == today)
    require("browse-date-filter-recent-only", any(entry["name"] == "sample-page.html" for entry in api_date_filter["entries"]) and all(entry["name"] != "sample-code.py" for entry in api_date_filter["entries"]))

    view_response = open_page(opener, f"/view?root=all&path=admin/portal_preview_tests/sample-code.py&q=sample&type=code&date_from={today}&sort=modified")
    require_react_shell(
        "view-redirects-to-app",
        view_response,
        read_text_response(view_response),
        root="all",
        file="admin/portal_preview_tests/sample-code.py",
        q="sample",
        type="code",
        date_from=today,
        sort="modified",
    )


def check_file_access(opener: Opener) -> None:
    try:
        opener.open(
            f"{BASE}/api/folder?root=all&path=admin/portal/preview_cache",
            timeout=30,
        )
        hidden_status = "allowed"
    except urllib.error.HTTPError as exc:
        hidden_status = str(exc.code)
    print("hidden-cache", hidden_status)
    require("hidden-cache-403", hidden_status == "403")

    try:
        opener.open(
            f"{BASE}/asset?root=all&path={sample_path('sample-page.html')}",
            timeout=30,
        )
        html_asset_status = "allowed"
    except urllib.error.HTTPError as exc:
        html_asset_status = str(exc.code)
    require("html-asset-direct-blocked", html_asset_status == "403")

    raw_html_response = opener.open(
        f"{BASE}/raw?root=all&path={sample_path('sample-page.html')}",
        timeout=30,
    )
    raw_html_response.read()
    raw_html_disposition = str(raw_html_response.headers.get("Content-Disposition", "")).lower()
    raw_html_type = str(raw_html_response.headers.get("Content-Type", "")).lower()
    require("raw-html-download-only", "attachment" in raw_html_disposition and raw_html_type.startswith("text/plain"))


def check_previews(opener: Opener) -> None:
    for filename in SAMPLES:
        body = opener.open(
            f"{BASE}/preview?root=all&path={sample_path(filename)}",
            timeout=30,
        ).read().decode("utf-8", "replace")
        rendered = body.split("</style>", 1)[-1]
        print(
            filename,
            "document-viewer=" + str("document-viewer" in rendered),
            "raw-pdf-iframe=" + str("<iframe src='/raw" in rendered or "<iframe src='/converted" in rendered),
            "html-preview=" + str("html-preview" in rendered),
            "markdown=" + str("<article class='markdown-body'>" in rendered),
            "code-viewer=" + str("code-viewer" in rendered),
        )
        if filename.endswith(".pdf"):
            require("pdf-preview-regression", "document-viewer" in rendered)
        elif filename.endswith(".docx"):
            require("docx-preview-regression", "document-viewer" in rendered or "텍스트 미리보기" in rendered)
        elif filename.endswith(".pptx"):
            require("pptx-preview-regression", "document-viewer" in rendered or "텍스트 미리보기" in rendered)
        elif filename.endswith(".html"):
            require("html-preview-regression", "html-preview" in rendered)
            require("html-preview-uses-srcdoc", "srcdoc=" in rendered and "<iframe sandbox" in rendered)
            require("html-source-code-viewer", "code-viewer" in rendered and "HTML" in rendered and "code-line-number" in rendered)
        elif filename.endswith(".md"):
            require("md-preview-regression", "<article class='markdown-body'>" in rendered)
            require("md-code-block-line-numbers", "markdown-code-block" in rendered and "code-line-number" in rendered and "PYTHON" in rendered)
            require("md-task-list", "task-list-item" in rendered and "task-checkbox" in rendered and "checked" in rendered)
            require("md-relative-link", "/app?root=all" in rendered and "sample-style.css" in rendered and 'target="_top"' in rendered)
            require("md-relative-image", "markdown-image" in rendered and "/asset_path/all/admin/portal_preview_tests/sample-diagram.svg" in rendered)
        elif filename.endswith(".py"):
            require("code-preview-regression", "code-viewer" in rendered and "code-line-number" in rendered)
            require("code-preview-copy-button", "data-copy-source" in rendered and "복사" in rendered)
        elif filename.endswith(".css"):
            require("css-code-preview-regression", "code-viewer" in rendered and "code-line-number" in rendered)
            require("css-code-preview-copy-button", "data-copy-source" in rendered and "복사" in rendered)

    asset_path_response = opener.open(
        f"{BASE}/asset_path/all/admin/portal_preview_tests/sample-style.css",
        timeout=30,
    )
    asset_path_body = asset_path_response.read().decode("utf-8", "replace")
    require("asset-path-css-route", asset_path_response.status == 200 and "color" in asset_path_body)

    try:
        opener.open(
            f"{BASE}/asset_path/all/admin/portal_preview_tests/sample-page.html",
            timeout=30,
        )
        asset_path_html_status = "allowed"
    except urllib.error.HTTPError as exc:
        asset_path_html_status = str(exc.code)
    require("asset-path-html-blocked", asset_path_html_status == "403")

    for filename in ("sample-xlsx.xlsx",):
        body = opener.open(
            f"{BASE}/preview?root=all&path={sample_path(filename)}",
            timeout=30,
        ).read().decode("utf-8", "replace")
        rendered = body.split("</style>", 1)[-1]
        print(
            "xlsx-preview",
            filename,
            "table=" + str("<table" in rendered),
            "table-scroll=" + str("table-scroll" in rendered),
            "sheet-grid=" + str("sheet-grid" in rendered),
            "sheet-tab=" + str("sheet-tab" in rendered),
            "pdf-error=" + str("PDF 변환 실패" in rendered),
            "sheet-note=" + str("선택한 시트 표 미리보기" in rendered),
        )
        require(f"xlsx-preview-regression-{filename}", "<table" in rendered and "선택한 시트 표 미리보기" in rendered)
        require(f"xlsx-table-scroll-{filename}", "table-scroll" in rendered)
        require(f"xlsx-sheet-grid-{filename}", "sheet-grid" in rendered and "sheet-row-header" in rendered and "sheet-col-header" in rendered)
        require(f"xlsx-sheet-tab-{filename}", "sheet-tab active" in rendered)
        if filename == "sample-xlsx.xlsx":
            require(f"xlsx-sheet-tabs-linkable-{filename}", "sheet=1" in rendered and "요약" in rendered)

            second_body = opener.open(
                f"{BASE}/preview?root=all&path={sample_path(filename)}&sheet=1",
                timeout=30,
            ).read().decode("utf-8", "replace")
            second_rendered = second_body.split("</style>", 1)[-1]
            require(f"xlsx-second-sheet-selected-{filename}", "선택한 시트 표 미리보기: 요약" in second_rendered and "전체 작업" in second_rendered)

    page_checks = [
        ("pdf_page", "sample-pdf.pdf"),
        ("converted_page", "sample-pptx.pptx"),
        ("converted_page", "sample-docx.docx"),
    ]
    for route, filename in page_checks:
        response = opener.open(
            f"{BASE}/{route}?root=all&path={sample_path(filename)}&page=1",
            timeout=30,
        )
        signature = response.read(8)
        print(
            route,
            filename,
            "status=" + str(response.status),
            "type=" + str(response.headers.get("Content-Type")),
            "png=" + str(signature == b"\x89PNG\r\n\x1a\n"),
        )
        require(f"{route}-{filename}-png", response.status == 200 and signature == b"\x89PNG\r\n\x1a\n")


def main() -> None:
    ensure_samples()
    check_login()
    opener = login()
    user1 = login("user1")
    check_session(opener)
    check_file_api(opener, user1)
    check_archive_api(opener, user1)
    check_admin_pages(opener, user1)
    forwarded_username, forwarded_ip = check_login_limits()
    upload_name, admin_search_name = check_upload_and_archive(opener, user1)
    check_shared_space(user1)
    check_downloads(opener, user1)
    check_rename_and_share(user1)
    check_admin_records(opener, forwarded_username, forwarded_ip, upload_name, admin_search_name)
    check_browse(opener, user1, upload_name)
    check_file_access(opener)
    check_previews(opener)


if __name__ == "__main__":
    main()
