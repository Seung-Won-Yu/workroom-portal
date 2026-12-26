"""관리자 요약, 전체 검색, 작업 기록, 보관함, 사용자 점검."""
import datetime as dt
import json
import posixpath
import shutil
import tempfile
import time
from pathlib import Path

from workroom.core.scopes import (
    SORT_OPTIONS,
    TYPE_FILTERS,
    archive_root_path,
    action_label,
    audit_time_label,
    cleanup_empty_archive_dirs,
    event_primary_path,
    format_size,
    normalize_date_filter,
    operational_events,
    path_tree_size,
    root_by_id,
    summarize_workspace,
    summary_last_activity,
    user_team_key,
)
from workroom.core.settings import (
    AUDIT_ACTION_LABELS,
    AUDIT_LOG_PATH,
    FILE_STATUS_LABELS,
    MAX_ADMIN_FILE_SEARCH_RESULTS,
    MAX_ARCHIVE_DISPLAY,
    WORKROOM_HOME,
)
from workroom.core.urls import app_file_url, app_folder_url, portal_url

WORKFLOW_AUDIT_ACTIONS = {
    "archive",
    "archive_bulk_purged",
    "archive_purged",
    "copy_to_agent_shared",
    "copy_to_personal",
    "move_to_shared",
    "admin_audit_cleaned",
    "permission_denied",
    "portal_password_reset",
    "portal_password_changed",
    "portal_user_created",
    "portal_user_disabled",
    "portal_user_enabled",
    "preview_failed",
    "rename",
    "restore",
    "status_update",
    "upload",
}


class AdminApiMixin:
    def api_admin_summary(self, user: dict, _query: dict):
        if not self.require_admin_api(user):
            return
        members = [member for member in self.portal.all_users() if member.get("username") != "admin"]
        active_members = [member for member in members if not member.get("disabled")]
        disabled_members = [member for member in members if member.get("disabled")]
        teams = sorted({user_team_key(member) for member in members})
        member_summaries = []
        for member in members:
            personal = root_by_id(member, "personal")
            workspace_summary = (
                summarize_workspace(Path(personal["path"]).resolve(), exclude_selftests=True)
                if personal
                else {"files": 0, "bytes": 0, "last_mtime": 0}
            )
            bytes_used = int(workspace_summary.get("bytes", 0) or 0)
            member_summaries.append(
                {
                    "username": str(member.get("username", "")),
                    "name": str(member.get("name") or member.get("username") or ""),
                    "team": user_team_key(member),
                    "disabled": bool(member.get("disabled")),
                    "files": int(workspace_summary.get("files", 0) or 0),
                    "bytes": bytes_used,
                    "bytes_label": format_size(bytes_used),
                    "last_activity": summary_last_activity(workspace_summary),
                }
            )
        member_summaries.sort(key=lambda item: int(item["bytes"]), reverse=True)
        events = [
            event
            for event in operational_events(self.portal.recent_events(200))
            if str(event.get("action") or "") in WORKFLOW_AUDIT_ACTIONS
        ]
        self.send_json(
            {
                "member_count": len(members),
                "active_member_count": len(active_members),
                "disabled_member_count": len(disabled_members),
                "teams": teams,
                "team_count": len(teams),
                "member_summaries": member_summaries[:8],
                "recent_events": [
                    {
                        "time": audit_time_label(str(event.get("ts", ""))),
                        "action": str(event.get("action", "")),
                        "action_label": action_label(str(event.get("action", ""))),
                        "actor": str(event.get("actor_name") or event.get("actor") or ""),
                        "team": self.event_team(event),
                        "path": event_primary_path(event),
                    }
                    for event in events[:12]
                ],
                "maintenance": self.portal.maintenance_summary,
            }
        )

    def cleanup_noise_event(self, event: dict) -> bool:
        action = str(event.get("action") or "")
        actor = str(event.get("actor") or "")
        reason = str(event.get("reason") or "")
        if actor.startswith("selftest-"):
            return True
        if action == "permission_denied" and reason in {
            "agent_job_cancel",
            "agent_job_create",
            "agent_session_hide",
            "archive_delete",
            "purge_archive_invalid",
            "purge_archive_missing",
            "purge_archive_outside",
            "rename_item",
            "restore_archive_invalid",
            "restore_archive_missing",
            "unsafe_upload_name",
            "upload_file",
            "upload_folder_scope",
        }:
            return True
        return False

    def api_admin_activity_cleanup(self, user: dict, payload: dict):
        if not self.require_admin_api(user):
            return
        if not AUDIT_LOG_PATH.exists():
            self.send_json({"ok": True, "removed": 0, "kept": 0, "backup_path": ""})
            return
        raw_lines = AUDIT_LOG_PATH.read_text(encoding="utf-8").splitlines()
        timestamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_path = AUDIT_LOG_PATH.with_name(f"audit_events-cleanup-{timestamp}.jsonl")
        backup_path.write_text("\n".join(raw_lines).rstrip() + ("\n" if raw_lines else ""), encoding="utf-8")
        backup_path.chmod(0o600)

        kept_lines = []
        removed = 0
        for line in raw_lines:
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                kept_lines.append(line)
                continue
            if self.cleanup_noise_event(event):
                removed += 1
            else:
                kept_lines.append(line)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=AUDIT_LOG_PATH.parent, delete=False) as tmp:
            tmp.write("\n".join(kept_lines).rstrip() + ("\n" if kept_lines else ""))
            tmp_path = Path(tmp.name)
        tmp_path.chmod(0o600)
        tmp_path.replace(AUDIT_LOG_PATH)
        self.audit_event(
            user,
            "admin_audit_cleaned",
            status="ok",
            reason="denied_noise_cleanup",
            removed=removed,
            backup_path=str(backup_path),
        )
        self.send_json(
            {
                "ok": True,
                "removed": removed,
                "kept": len(kept_lines) + 1,
                "backup_path": str(backup_path),
            }
        )

    def api_admin_search(self, user: dict, query: dict):
        if not self.require_admin_api(user):
            return
        q = query.get("q", [""])[0].strip()
        type_filter = query.get("type", [""])[0].strip()
        status_filter = query.get("status", [""])[0].strip()
        date_from = normalize_date_filter(query.get("date_from", [""])[0])
        date_to = normalize_date_filter(query.get("date_to", [""])[0])
        owner_filter = query.get("owner", [""])[0].strip()
        team_filter = query.get("team", [""])[0].strip()
        scope_filter = query.get("scope", [""])[0].strip()
        sort_key = query.get("sort", ["modified"])[0].strip() or "modified"
        try:
            result_limit = int(query.get("limit", [str(MAX_ADMIN_FILE_SEARCH_RESULTS)])[0] or MAX_ADMIN_FILE_SEARCH_RESULTS)
        except ValueError:
            result_limit = MAX_ADMIN_FILE_SEARCH_RESULTS
        result_limit = max(0, min(result_limit, MAX_ADMIN_FILE_SEARCH_RESULTS))
        users = [member for member in self.portal.all_users() if member.get("username") != "admin"]
        teams = sorted({user_team_key(member) for member in users})
        valid_owners = {member["username"] for member in users}
        if owner_filter not in valid_owners:
            owner_filter = ""
        if team_filter not in teams:
            team_filter = ""
        if scope_filter not in {"개인 작업공간", "팀 공유"}:
            scope_filter = ""
        valid_filters = {key for key, _label in TYPE_FILTERS}
        if type_filter not in valid_filters:
            type_filter = ""
        if status_filter not in FILE_STATUS_LABELS:
            status_filter = ""
        valid_sorts = {key for key, _label in SORT_OPTIONS}
        if sort_key not in valid_sorts:
            sort_key = "modified"

        result = self.admin_file_search_entries(
            user,
            q,
            type_filter,
            status_filter,
            date_from,
            date_to,
            owner_filter,
            team_filter,
            scope_filter,
            sort_key,
            result_limit,
        )
        admin_root = self.admin_root(user)
        root_id = admin_root["id"] if admin_root else "all"
        entries = []
        for entry in result["entries"]:
            rel = str(entry["rel"])
            parent = posixpath.dirname(rel)
            parent_path = "" if parent == "." else parent
            entries.append(
                {
                    "name": str(entry["name"]),
                    "path": rel,
                    "owner": str(entry["owner"]),
                    "owner_username": str(entry["owner_username"]),
                    "team": str(entry["team"]),
                    "scope": str(entry["scope"]),
                    "kind": str(entry["type_key"]),
                    "kind_label": str(entry["type_label"]),
                    "kind_token": str(entry["type_token"]),
                    "status": str(entry["status_key"]),
                    "status_label": FILE_STATUS_LABELS.get(str(entry["status_key"]), ""),
                    "size": int(entry["size"]),
                    "size_label": format_size(int(entry["size"])),
                    "modified": dt.datetime.fromtimestamp(float(entry["mtime"])).strftime("%Y-%m-%d %H:%M"),
                    "view_url": app_file_url(root_id, rel),
                    "folder_url": app_folder_url(root_id, parent_path),
                    "download_url": portal_url("/download", {"root": root_id, "path": rel}),
                }
            )
        self.send_json(
            {
                "filters": {
                    "q": q,
                    "type": type_filter,
                    "status": status_filter,
                    "date_from": date_from,
                    "date_to": date_to,
                    "owner": owner_filter,
                    "team": team_filter,
                    "scope": scope_filter,
                    "sort": sort_key,
                },
                "users": [
                    self.admin_user_option_payload(member)
                    for member in users
                ],
                "teams": teams,
                "entries": entries,
                "total": int(result["total"]),
                "scanned": int(result["scanned"]),
                "truncated": bool(result["truncated"]),
                "entry_limit": int(result["entry_limit"]),
            }
        )

    def api_admin_activity(self, user: dict, query: dict):
        if not self.require_admin_api(user):
            return
        actor = query.get("actor", [""])[0].strip()
        action = query.get("action", [""])[0].strip()
        team = query.get("team", [""])[0].strip()
        q = query.get("q", [""])[0].strip()
        include_tests = query.get("include_tests", [""])[0].strip() == "1"
        has_filters = bool(actor or action or team or q)
        events = self.portal.recent_events(1000)
        if not include_tests and not has_filters:
            events = operational_events(events)
            events = [event for event in events if str(event.get("action") or "") in WORKFLOW_AUDIT_ACTIONS]
        filtered = self.filter_events(events, query)
        users = [member for member in self.portal.all_users() if member.get("username") != "admin"]
        teams = sorted({user_team_key(member) for member in users})
        actions = sorted(AUDIT_ACTION_LABELS.keys(), key=action_label)
        summary = self.audit_summary(filtered)
        self.send_json(
            {
                "filters": {
                    "actor": actor,
                    "action": action,
                    "team": team,
                    "q": q,
                    "include_tests": "1" if include_tests else "",
                },
                "users": [
                    self.admin_user_option_payload(member)
                    for member in users
                ],
                "teams": teams,
                "actions": [{"value": key, "label": action_label(key)} for key in actions],
                "summary": {
                    "total": len(filtered),
                    "denied": int(summary["denied"]),
                    "latest": audit_time_label(summary["latest"]),
                },
                "entries": [
                    {
                        "time": audit_time_label(str(event.get("ts", ""))),
                        "action": str(event.get("action", "")),
                        "action_label": action_label(str(event.get("action", ""))),
                        "actor": str(event.get("actor", "")),
                        "actor_name": str(event.get("actor_name") or event.get("actor") or ""),
                        "team": self.event_team(event),
                        "status": str(event.get("status", "ok")),
                        "path": event_primary_path(event),
                        "root_label": str(event.get("root_label", "")),
                        "reason": str(event.get("reason", "")),
                        "file_status_label": str(event.get("file_status_label", "")),
                    }
                    for event in filtered[:120]
                ],
                "limit_note": "최근 1,000건 기준",
            }
        )

    def api_admin_archive(self, user: dict, _query: dict):
        if not self.require_admin_api(user):
            return
        entries = self.archive_entries_for_admin(MAX_ARCHIVE_DISPLAY)
        payload_entries = []
        owner_stats = {}
        total_bytes = 0
        for entry in entries:
            archive_rel = str(entry["archive_rel"])
            original_rel = str(entry["original_rel"])
            if str(WORKROOM_HOME) in archive_rel or str(WORKROOM_HOME) in original_rel:
                continue
            owner = str(entry["owner_username"])
            size = int(entry["size"])
            total_bytes += size
            owner_stat = owner_stats.setdefault(
                owner,
                {
                    "owner": owner,
                    "owner_name": str(entry["owner_name"]),
                    "team": str(entry["team"]),
                    "count": 0,
                    "bytes": 0,
                },
            )
            owner_stat["count"] += 1
            owner_stat["bytes"] += size
            archive_urls = self.admin_archive_urls(owner, archive_rel)
            payload_entries.append(
                {
                    "owner": owner,
                    "owner_name": str(entry["owner_name"]),
                    "team": str(entry["team"]),
                    "archive_path": archive_rel,
                    "original_path": original_rel,
                    "name": Path(original_rel).name,
                    "kind": str(entry["type_key"]),
                    "kind_label": str(entry["type_label"]),
                    "size": size,
                    "size_label": format_size(size) if size else "-",
                    "archived_at": dt.datetime.fromtimestamp(float(entry["mtime"])).strftime("%Y-%m-%d %H:%M"),
                    "actor": str((entry.get("event") or {}).get("actor_name") or (entry.get("event") or {}).get("actor") or entry["owner_name"]),
                    "view_url": archive_urls["view"],
                    "preview_url": archive_urls["preview"],
                    "download_url": archive_urls["download"],
                }
            )
        self.send_json(
            {
                "entries": payload_entries,
                "total": len(payload_entries),
                "limit": MAX_ARCHIVE_DISPLAY,
                "total_bytes": total_bytes,
                "total_bytes_label": format_size(total_bytes) if total_bytes else "0 B",
                "owners": sorted(
                    [
                        {
                            **stat,
                            "bytes_label": format_size(int(stat["bytes"])) if int(stat["bytes"]) else "0 B",
                        }
                        for stat in owner_stats.values()
                    ],
                    key=lambda item: int(item["bytes"]),
                    reverse=True,
                ),
            }
        )

    def api_admin_archive_purge_old(self, user: dict, payload: dict):
        if not self.require_admin_api(user):
            return
        try:
            min_days = int(payload.get("min_days") or 30)
        except (TypeError, ValueError):
            min_days = 30
        min_days = max(1, min(min_days, 3650))
        cutoff = time.time() - (min_days * 24 * 60 * 60)
        purged = 0
        reclaimed_bytes = 0
        for entry in self.archive_entries_for_admin(10000):
            try:
                mtime = float(entry.get("mtime") or 0)
                archive_target = Path(entry["archive_abs"]).resolve()
                owner = entry["owner"]
                personal = root_by_id(owner, "personal")
            except (KeyError, OSError, TypeError, ValueError):
                continue
            if mtime > cutoff or not personal:
                continue
            archive_root = archive_root_path(Path(personal["path"]).resolve()).resolve()
            if archive_target != archive_root and archive_root not in archive_target.parents:
                continue
            if not archive_target.exists():
                continue
            size = path_tree_size(archive_target)
            if archive_target.is_dir():
                shutil.rmtree(archive_target)
            else:
                archive_target.unlink()
            cleanup_empty_archive_dirs(archive_target.parent, archive_root)
            purged += 1
            reclaimed_bytes += size
        self.audit_event(
            user,
            "archive_bulk_purged",
            status="ok",
            reason=f"older_than_{min_days}_days",
            count=purged,
            size=reclaimed_bytes,
        )
        self.send_json(
            {
                "ok": True,
                "action": "archive_bulk_purged",
                "purged": purged,
                "reclaimed_bytes": reclaimed_bytes,
                "reclaimed_label": format_size(reclaimed_bytes) if reclaimed_bytes else "0 B",
            }
        )

    def api_admin_user(self, user: dict, query: dict):
        if not self.require_admin_api(user):
            return
        username = query.get("username", [""])[0].strip()
        target_user = self.portal.user(username)
        if not target_user or username == "admin":
            self.send_json({"error": "not_found", "message": "사용자를 찾을 수 없습니다."}, 404)
            return
        personal = root_by_id(target_user, "personal")
        shared = root_by_id(target_user, "team_shared")
        personal_summary = summarize_workspace(Path(personal["path"]).resolve(), exclude_selftests=True) if personal else {"exists": False, "files": 0, "bytes": 0, "last_mtime": 0}
        shared_summary = summarize_workspace(Path(shared["path"]).resolve(), exclude_selftests=True) if shared else {"exists": False, "files": 0, "bytes": 0, "last_mtime": 0}
        since = (dt.datetime.now() - dt.timedelta(days=30)).isoformat(timespec="seconds")
        events = [
            event
            for event in self.portal.recent_events(5000)
            if str(event.get("ts") or "") >= since and (str(event.get("actor") or "") == username or str(event.get("owner") or "") == username)
        ]
        events = operational_events(events)
        report_events = [
            event
            for event in events
            if str(event.get("action", "")) in WORKFLOW_AUDIT_ACTIONS
        ]
        summary = self.audit_summary(events)
        recent_files = self.recent_files_for_root(personal, 10) if personal else []
        password_record = self.portal_password_record(username)
        password_changed_at = str(target_user.get("password_changed_at") or "")
        must_change_password = bool(target_user.get("must_change_password"))
        password_value = str(password_record.get("password") or "")
        if password_changed_at:
            credential_status = "changed"
            credential_label = "사용자가 직접 변경함"
            password_value = ""
        elif password_value and must_change_password:
            credential_status = "temporary"
            credential_label = "임시 비밀번호"
        elif password_value:
            credential_status = "issued"
            credential_label = "관리자 발급 비밀번호"
        else:
            credential_status = "missing"
            credential_label = "기록 없음"
        self.send_json(
            {
                "user": {
                    "username": username,
                    "name": target_user.get("name", username),
                    "team": user_team_key(target_user),
                    "disabled": bool(target_user.get("disabled")),
                },
                "credentials": {
                    "username": username,
                    "name": target_user.get("name", username),
                    "password": password_value,
                    "status": credential_status,
                    "status_label": credential_label,
                    "must_change_password": must_change_password,
                    "changed_at": password_changed_at,
                    "issued_at": str(target_user.get("password_issued_at") or ""),
                },
                "personal": {
                    "exists": bool(personal_summary.get("exists")),
                    "files": int(personal_summary.get("files", 0)),
                    "bytes": int(personal_summary.get("bytes", 0)),
                    "bytes_label": format_size(int(personal_summary.get("bytes", 0))),
                    "last_activity": summary_last_activity(personal_summary),
                    "url": self.admin_browse_url(user, Path(personal["path"]).resolve()) if personal else "",
                },
                "shared": {
                    "exists": bool(shared_summary.get("exists")),
                    "files": int(shared_summary.get("files", 0)),
                    "bytes": int(shared_summary.get("bytes", 0)),
                    "bytes_label": format_size(int(shared_summary.get("bytes", 0))),
                    "last_activity": summary_last_activity(shared_summary),
                    "url": self.admin_browse_url(user, Path(shared["path"]).resolve()) if shared else "",
                },
                "actions": {
                    "upload": int(summary["actions"].get("upload", 0)),
                    "move_to_shared": int(summary["actions"].get("move_to_shared", 0)),
                    "status_update": int(summary["actions"].get("status_update", 0)),
                },
                "recent_files": [
                    {
                        "path": rel,
                        "name": Path(rel).name,
                        "size": size,
                        "size_label": format_size(size),
                        "modified": dt.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M"),
                        "url": self.admin_browse_url(user, Path(personal["path"]).resolve() / rel) if personal else "",
                    }
                    for mtime, rel, size in recent_files
                    if str(WORKROOM_HOME) not in rel
                ],
                "recent_events": [
                    {
                        "time": audit_time_label(str(event.get("ts", ""))),
                        "action": str(event.get("action", "")),
                        "action_label": action_label(str(event.get("action", ""))),
                        "path": event_primary_path(event),
                        "status": str(event.get("status", "ok")),
                    }
                    for event in report_events[:12]
                ],
            }
        )
