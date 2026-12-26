#!/usr/bin/env python3
import os
from pathlib import Path

from workroom.core.scopes import (
    is_selftest_path,
    root_by_id,
    safe_name,
    search_key,
)
from workroom.core.settings import (
    AUDIT_ACTION_LABELS,
    HIDDEN_DIR_NAMES,
    MAX_SCAN_FILES,
    WORKROOM_HOME,
)
from workroom.core.urls import app_file_url, app_folder_url


class AdminCommonMixin:
    def admin_root(self, user: dict) -> dict | None:
        return root_by_id(user, "all")

    def admin_browse_url(self, admin_user: dict, target_path: Path) -> str:
        admin_root = self.admin_root(admin_user)
        if not admin_root:
            return "#"
        root_path = Path(admin_root["path"]).resolve()
        try:
            resolved = target_path.resolve()
            rel = resolved.relative_to(root_path).as_posix()
        except (OSError, ValueError):
            rel = ""
        rel_path = "" if rel == "." else rel
        if target_path.is_file():
            return app_file_url(admin_root["id"], rel_path)
        return app_folder_url(admin_root["id"], rel_path)

    def audit_summary(self, events: list[dict]) -> dict:
        actions = {key: 0 for key in AUDIT_ACTION_LABELS}
        actors: dict[str, int] = {}
        denied = 0
        latest = ""
        for event in events:
            action = str(event.get("action", ""))
            if action in actions:
                actions[action] += 1
            if str(event.get("status", "ok")) != "ok" or action == "permission_denied":
                denied += 1
            actor = str(event.get("actor_name") or event.get("actor") or "").strip()
            if actor:
                actors[actor] = actors.get(actor, 0) + 1
            latest = latest or str(event.get("ts", ""))
        return {
            "actions": actions,
            "actors": actors,
            "denied": denied,
            "latest": latest,
        }

    def event_team(self, event: dict) -> str:
        for key in ("after_path_abs", "path_abs", "before_path_abs", "archive_path_abs"):
            value = str(event.get(key) or "")
            marker = f"{WORKROOM_HOME.as_posix().rstrip('/')}/"
            if marker in value:
                tail = value.split(marker, 1)[1]
                team = tail.split("/", 1)[0]
                if team:
                    return team
        root_label = str(event.get("root_label") or "")
        if "team-alpha" in root_label:
            return "team-alpha"
        if "team-beta" in root_label:
            return "team-beta"
        return ""

    def filter_events(self, events: list[dict], query: dict) -> list[dict]:
        actor = query.get("actor", [""])[0].strip()
        action = query.get("action", [""])[0].strip()
        team = query.get("team", [""])[0].strip()
        needle = search_key(query.get("q", [""])[0].strip())
        filtered = []
        for event in events:
            if actor and str(event.get("actor") or "") != actor:
                continue
            if action and str(event.get("action") or "") != action:
                continue
            if team and self.event_team(event) != team:
                continue
            if needle:
                haystack = search_key(" ".join(
                    str(event.get(key) or "")
                    for key in (
                        "actor",
                        "actor_name",
                        "action",
                        "path",
                        "before_path",
                        "after_path",
                        "archive_path",
                        "root_label",
                        "reason",
                        "file_status_label",
                    )
                ))
                if needle not in haystack:
                    continue
            filtered.append(event)
        return filtered

    def recent_files_for_root(self, root: dict, limit: int = 8) -> list[tuple[float, str, int]]:
        root_path = Path(root["path"]).resolve()
        rows = []
        if not root_path.exists():
            return rows
        scanned = 0
        for current, dirs, files in os.walk(root_path):
            dirs[:] = [d for d in dirs if safe_name(Path(d)) and d not in HIDDEN_DIR_NAMES]
            dirs[:] = [d for d in dirs if not self.portal.is_personal_shared_path(Path(current) / d)]
            for filename in files:
                scanned += 1
                if scanned > MAX_SCAN_FILES:
                    break
                path = Path(current) / filename
                try:
                    rel = path.relative_to(root_path).as_posix()
                    stat = path.stat()
                except OSError:
                    continue
                if is_selftest_path(rel):
                    continue
                if self.portal.is_personal_shared_path(path):
                    continue
                if safe_name(Path(rel)):
                    rows.append((stat.st_mtime, rel, stat.st_size))
            if scanned > MAX_SCAN_FILES:
                break
        rows.sort(reverse=True, key=lambda item: item[0])
        return rows[:limit]
