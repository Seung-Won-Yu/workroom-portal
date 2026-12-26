#!/usr/bin/env python3
import os
from pathlib import Path

from workroom.core.scopes import (
    date_filter_bounds,
    file_status_key,
    file_type_info,
    is_operational_recent_path,
    is_selftest_path,
    normalized_rel_path,
    safe_name,
    search_key,
)
from workroom.core.settings import (
    HIDDEN_DIR_NAMES,
    MAX_ADMIN_FILE_SEARCH_RESULTS,
    MAX_SCAN_FILES,
)


class AdminSearchMixin:
    def admin_file_context_from_rel(self, rel_path: str) -> dict[str, str]:
        parts = [part for part in normalized_rel_path(rel_path).split("/") if part]
        if not parts:
            return {"team": "-", "owner": "-", "owner_username": "", "scope": "전체 작업공간"}
        team = parts[0]
        if len(parts) >= 2 and parts[1] == "shared":
            return {"team": team, "owner": "팀 공유", "owner_username": "", "scope": "팀 공유"}
        owner_username = parts[1] if len(parts) >= 2 else ""
        owner_name = owner_username or "-"
        member = self.portal.user(owner_username)
        if member:
            owner_name = member.get("name", owner_username)
        return {"team": team, "owner": owner_name, "owner_username": owner_username, "scope": "개인 작업공간"}

    def admin_file_search_entries(
        self,
        user: dict,
        q: str,
        type_filter: str,
        status_filter: str,
        date_from: str,
        date_to: str,
        owner_filter: str,
        team_filter: str,
        scope_filter: str,
        sort_key: str,
        result_limit: int = MAX_ADMIN_FILE_SEARCH_RESULTS,
    ) -> dict:
        admin_root = self.admin_root(user)
        if not admin_root:
            return {"entries": [], "total": 0, "scanned": 0, "truncated": False}
        root_path = Path(admin_root["path"]).resolve()
        if not root_path.exists() or not root_path.is_dir():
            return {"entries": [], "total": 0, "scanned": 0, "truncated": False}

        needle = search_key(q)
        date_start, date_end = date_filter_bounds(date_from, date_to)
        entries = []
        scanned = 0
        truncated = False

        for current, dirs, files in os.walk(root_path):
            dirs[:] = [d for d in dirs if safe_name(Path(d)) and d not in HIDDEN_DIR_NAMES]
            dirs[:] = [d for d in dirs if not self.portal.is_personal_shared_path(Path(current) / d)]
            for filename in files:
                scanned += 1
                if scanned > MAX_SCAN_FILES:
                    truncated = True
                    break
                path = Path(current) / filename
                try:
                    rel = path.relative_to(root_path).as_posix()
                    if not safe_name(Path(rel)) or is_operational_recent_path(admin_root, rel):
                        continue
                    if is_selftest_path(rel):
                        continue
                    if self.portal.is_personal_shared_path(path):
                        continue
                    stat = path.stat()
                except OSError:
                    continue

                context = self.admin_file_context_from_rel(rel)
                if team_filter and context["team"] != team_filter:
                    continue
                if owner_filter and context["owner_username"] != owner_filter:
                    continue
                if scope_filter and context["scope"] != scope_filter:
                    continue
                if needle:
                    haystack = search_key(" ".join((filename, rel, context["owner"], context["owner_username"], context["team"])))
                    if needle not in haystack:
                        continue
                if date_start is not None and stat.st_mtime < date_start:
                    continue
                if date_end is not None and stat.st_mtime > date_end:
                    continue

                type_key, type_label, type_token = file_type_info(path, False)
                if type_filter and type_key != type_filter:
                    continue
                status_key = ""
                if status_filter:
                    status_key = file_status_key(admin_root, rel, self.portal.events_for_target(path, limit=12))
                    if status_key != status_filter:
                        continue

                entries.append(
                    {
                        "path": path,
                        "rel": rel,
                        "name": filename,
                        "type_key": type_key,
                        "type_label": type_label,
                        "type_token": type_token,
                        "status_key": status_key,
                        "size": stat.st_size,
                        "mtime": stat.st_mtime,
                        **context,
                    }
                )
            if truncated:
                break

        if sort_key == "size":
            entries.sort(key=lambda item: (-int(item["size"]), search_key(item["name"])))
        elif sort_key == "type":
            entries.sort(key=lambda item: (str(item["type_key"]), search_key(item["name"])))
        elif sort_key == "name":
            entries.sort(key=lambda item: search_key(item["rel"]))
        else:
            entries.sort(key=lambda item: (-float(item["mtime"]), search_key(item["rel"])))
        display_entries = entries[:result_limit]
        if not status_filter:
            for item in display_entries:
                item["status_key"] = file_status_key(admin_root, str(item["rel"]), self.portal.events_for_target(item["path"], limit=12))
        return {
            "entries": display_entries,
            "total": len(entries),
            "scanned": scanned,
            "truncated": truncated,
            "entry_limit": result_limit,
        }
