"""폴더 목록과 파일 상세."""
from pathlib import Path

from workroom.core.scopes import (
    SORT_OPTIONS,
    TYPE_FILTERS,
    action_label,
    audit_time_label,
    can_archive_personal_path,
    can_upload_to_folder,
    date_filter_bounds,
    file_status_key,
    file_type_info,
    format_mtime,
    format_size,
    is_selftest_path,
    normalize_date_filter,
    normalized_rel_path,
    root_type_info,
    root_by_id,
    safe_name,
    search_key,
    shared_move_plan,
    summarize_workspace,
    summary_last_activity,
    user_team_key,
)
from workroom.core.settings import (
    FILE_STATUS_LABELS,
    HIDDEN_DIR_NAMES,
    PERSONAL_UPLOAD_DIRS,
    SHARED_MOVE_TARGETS,
)
from workroom.core.urls import app_file_url, app_folder_url, portal_url



class FilesApiMixin:
    def api_root_payload(self, root: dict) -> dict:
        class_name, label, description = root_type_info(root)
        root_id = str(root.get("id", ""))
        return {
            "id": root_id,
            "label": str(root.get("label", "")),
            "kind": class_name.replace("scope-", ""),
            "kind_label": label,
            "description": description,
            "url": app_folder_url(root_id),
        }

    def api_session(self, user: dict, _query: dict):
        session = self.current_session() or {}
        self.send_json(
            {
                "user": {
                    "username": user.get("username", ""),
                    "name": user.get("name", user.get("username", "")),
                    "is_admin": user.get("username") == "admin",
                    "team": user_team_key(user),
                    "must_change_password": bool(user.get("must_change_password")),
                },
                "csrf_token": str(session.get("csrf", "")),
                "roots": [self.api_root_payload(root) for root in self.portal.roots_for(user)],
            }
        )

    def api_listing_state(self, query: dict) -> dict[str, str | int]:
        type_filter = query.get("type", [""])[0].strip()
        status_filter = query.get("status", [""])[0].strip()
        sort_key = query.get("sort", ["name"])[0].strip() or "name"
        valid_filters = {key for key, _label in TYPE_FILTERS}
        valid_sorts = {key for key, _label in SORT_OPTIONS}
        try:
            limit = int(query.get("limit", ["0"])[0] or 0)
        except ValueError:
            limit = 0
        try:
            offset = int(query.get("offset", ["0"])[0] or 0)
        except ValueError:
            offset = 0
        return {
            "q": query.get("q", [""])[0].strip(),
            "type": type_filter if type_filter in valid_filters else "",
            "status": status_filter if status_filter in FILE_STATUS_LABELS else "",
            "date_from": normalize_date_filter(query.get("date_from", [""])[0]),
            "date_to": normalize_date_filter(query.get("date_to", [""])[0]),
            "sort": sort_key if sort_key in valid_sorts else "name",
            "limit": max(0, min(limit, 200)),
            "offset": max(0, offset),
        }

    def team_shared_owner_for_target(self, target: Path) -> str:
        """팀 공유로 옮긴 사람. 봇이나 관리자가 직접 둔 파일이면 빈 값이다."""
        for event in self.portal.history.status_events(target):
            if event.get("action") == "move_to_shared":
                return str(event.get("actor") or "")
        return ""

    def can_archive_team_shared_file(self, user: dict, root: dict, rel_path: str, target: Path) -> bool:
        if root.get("id") != "team_shared" or not target.is_file():
            return False
        normalized = normalized_rel_path(rel_path)
        parts = [part for part in normalized.split("/") if part]
        if len(parts) < 2 or parts[0] not in SHARED_MOVE_TARGETS:
            return False
        return self.team_shared_owner_for_target(target) == str(user.get("username") or "")

    def archive_owner_root_for_item(self, user: dict, root: dict, rel_path: str, target: Path) -> tuple[dict | None, dict | None]:
        if can_archive_personal_path(root, rel_path):
            return user, root
        if self.can_archive_team_shared_file(user, root, rel_path, target):
            owner = self.portal.user(str(user.get("username") or ""))
            personal = root_by_id(owner, "personal") if owner else None
            if owner and personal:
                return owner, personal
        return None, None

    def can_archive_item(self, user: dict, root: dict, rel_path: str, target: Path) -> bool:
        _owner, archive_root = self.archive_owner_root_for_item(user, root, rel_path, target)
        return bool(archive_root)

    def api_folder_entries(self, user: dict, root: dict, folder: Path, state: dict[str, str | int]) -> tuple[list[dict], int, bool]:
        root_path = Path(root["path"]).resolve()
        try:
            folder_rel = folder.relative_to(root_path).as_posix()
        except ValueError:
            folder_rel = ""
        hide_selftest_entries = not is_selftest_path(folder_rel)
        needle = search_key(state["q"])
        date_start, date_end = date_filter_bounds(str(state["date_from"]), str(state["date_to"]))
        entries = []
        try:
            raw_entries = list(folder.iterdir())
        except OSError:
            raw_entries = []

        for entry in raw_entries:
            try:
                entry_rel = entry.relative_to(root_path)
            except ValueError:
                continue
            if self.portal.is_personal_shared_path(entry):
                continue
            if hide_selftest_entries and is_selftest_path(entry_rel.as_posix()):
                continue
            if entry.name in HIDDEN_DIR_NAMES or not safe_name(entry_rel):
                continue
            is_dir = entry.is_dir()
            type_key, type_label, type_token = file_type_info(entry, is_dir)
            if needle and needle not in search_key(entry.name):
                continue
            if state["type"] and type_key != state["type"]:
                continue
            try:
                stat = entry.stat()
                mtime = stat.st_mtime
                byte_size = 0 if is_dir else stat.st_size
            except OSError:
                mtime = 0
                byte_size = 0
            if date_start is not None and mtime < date_start:
                continue
            if date_end is not None and mtime > date_end:
                continue
            status_key = ""
            if is_dir:
                if state["status"]:
                    continue
            elif state["status"]:
                status_key = file_status_key(root, entry_rel.as_posix(), self.portal.history.status_events(entry))
                if state["status"] and status_key != state["status"]:
                    continue
            entries.append((entry, entry_rel, type_key, type_label, type_token, mtime, byte_size, status_key))

        sort_key = str(state["sort"])
        if sort_key == "modified":
            entries.sort(key=lambda item: (not item[0].is_dir(), -item[5], search_key(item[0].name)))
        elif sort_key == "size":
            entries.sort(key=lambda item: (not item[0].is_dir(), -item[6], search_key(item[0].name)))
        elif sort_key == "type":
            entries.sort(key=lambda item: (not item[0].is_dir(), item[2], search_key(item[0].name)))
        else:
            entries.sort(key=lambda item: (not item[0].is_dir(), search_key(item[0].name)))

        total_count = len(entries)
        offset = int(state.get("offset", 0) or 0)
        limit = int(state.get("limit", 0) or 0)
        if limit:
            page_entries = entries[offset : offset + limit]
        else:
            page_entries = entries
        has_more = bool(limit and offset + len(page_entries) < total_count)

        payload = []
        for entry, entry_rel, type_key, type_label, type_token, _mtime, byte_size, status_key in page_entries:
            rel_s = entry_rel.as_posix()
            is_dir = entry.is_dir()
            if not is_dir and not status_key:
                status_key = file_status_key(root, rel_s, self.portal.history.status_events(entry))
            if is_dir:
                open_url = app_folder_url(root["id"], rel_s)
            else:
                open_url = app_file_url(root["id"], rel_s)
            can_manage = self.can_archive_item(user, root, rel_s, entry)
            item = {
                "name": entry.name,
                "path": rel_s,
                "is_dir": is_dir,
                "kind": type_key,
                "kind_label": type_label,
                "kind_token": type_token,
                "status": status_key,
                "status_label": FILE_STATUS_LABELS.get(status_key, ""),
                "size": byte_size,
                "size_label": "-" if is_dir else format_size(byte_size),
                "modified": format_mtime(entry),
                "url": open_url,
                "download_url": portal_url("/download", {"root": root["id"], "path": rel_s}),
                "can_archive": can_manage,
                "can_share": root.get("id") == "personal" and can_manage,
                "can_agent_share": False,
                "can_copy_to_personal": root.get("id") == "team_shared",
            }
            if item["can_share"]:
                item["share_plan"] = shared_move_plan(rel_s, entry.name)
            payload.append(item)
        return payload, total_count, has_more

    def api_folder(self, user: dict, query: dict):
        root_id = query.get("root", [""])[0]
        rel_path = query.get("path", [""])[0]
        state = self.api_listing_state(query)
        root, target = self.portal.resolve_path(user, root_id, rel_path)
        if not root or not target or not target.exists() or not target.is_dir():
            self.send_json({"error": "forbidden", "message": "폴더를 열 수 없습니다. 옮겨졌거나 볼 권한이 없습니다."}, 403)
            return
        rel = target.relative_to(Path(root["path"]).resolve()).as_posix()
        rel = "" if rel == "." else rel
        parent = ""
        if rel:
            parent = normalized_rel_path(str(Path(rel).parent).replace("\\", "/"))
            if parent == ".":
                parent = ""
        entries, entry_count, has_more = self.api_folder_entries(user, root, target, state)
        upload_targets = []
        if root.get("id") == "personal":
            for folder, label in PERSONAL_UPLOAD_DIRS.items():
                upload_targets.append(
                    {
                        "path": folder,
                        "label": label,
                        "url": app_folder_url(root["id"], folder),
                    }
                )
        workspace_summary = summarize_workspace(target, exclude_selftests=True)
        self.send_json(
            {
                "root": self.api_root_payload(root),
                "path": rel,
                "title_path": "/" + rel if rel else "/",
                "parent_url": app_folder_url(root["id"], parent) if rel else "",
                "download_url": portal_url("/download", {"root": root["id"], "path": rel}),
                "can_upload": can_upload_to_folder(root, target, rel),
                "upload_targets": upload_targets,
                "filters": state,
                "entries": entries,
                "entry_count": entry_count,
                "entry_offset": int(state.get("offset", 0) or 0),
                "entry_limit": int(state.get("limit", 0) or 0),
                "has_more": has_more,
                "summary": {
                    "files": int(workspace_summary.get("files", 0) or 0),
                    "dirs": int(workspace_summary.get("dirs", 0) or 0),
                    "bytes": int(workspace_summary.get("bytes", 0) or 0),
                    "truncated": bool(workspace_summary.get("truncated", False)),
                    "last_activity": summary_last_activity(workspace_summary),
                },
            }
        )

    def api_file(self, user: dict, query: dict):
        root_id = query.get("root", [""])[0]
        rel_path = query.get("path", [""])[0]
        root, target = self.portal.resolve_path(user, root_id, rel_path)
        if not root or not target or not target.exists() or not target.is_file():
            self.send_json({"error": "forbidden", "message": "파일을 열 수 없습니다. 옮겨졌거나 볼 권한이 없습니다."}, 403)
            return
        stat = target.stat()
        type_key, type_label, type_token = file_type_info(target, False)
        events = self.portal.history.recent(target, limit=5)
        status_key = file_status_key(root, rel_path, self.portal.history.status_events(target))
        parent = normalized_rel_path(str(Path(rel_path).parent).replace("\\", "/"))
        if parent == ".":
            parent = ""
        can_manage = self.can_archive_item(user, root, rel_path, target)
        payload = {
            "root": self.api_root_payload(root),
            "path": normalized_rel_path(rel_path),
            "name": target.name,
            "kind": type_key,
            "kind_label": type_label,
            "kind_token": type_token,
            "status": status_key,
            "status_label": FILE_STATUS_LABELS.get(status_key, ""),
            "size": stat.st_size,
            "size_label": format_size(stat.st_size),
            "modified": format_mtime(target),
            "folder_url": app_folder_url(root["id"], parent),
            "view_url": app_file_url(root["id"], rel_path),
            "preview_url": portal_url("/preview", {"root": root["id"], "path": rel_path}),
            "download_url": portal_url("/download", {"root": root["id"], "path": rel_path}),
            "can_archive": can_manage,
            "can_share": root.get("id") == "personal" and can_manage,
            "can_agent_share": False,
            "can_copy_to_personal": root.get("id") == "team_shared",
            "context": self.file_context(user, root, rel_path),
            "events": [
                {
                    "time": audit_time_label(str(event.get("ts", ""))),
                    "action": str(event.get("action", "")),
                    "action_label": action_label(str(event.get("action", ""))),
                    "actor": str(event.get("actor_name") or event.get("actor") or ""),
                }
                for event in events
            ],
        }
        if payload["can_share"]:
            payload["share_plan"] = shared_move_plan(rel_path, target.name)
        self.send_json(payload)
