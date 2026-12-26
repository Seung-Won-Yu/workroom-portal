"""작업 기록에서 파일별 이력을 찾는다."""
from collections import deque
import json
from pathlib import Path
import threading

PATH_FIELDS = ("path_abs", "before_path_abs", "after_path_abs", "archive_path_abs")
KEPT_FIELDS = ("ts", "action", "actor", "actor_name", "file_status")
# 이 작업이 남기면 그 자리에는 새 파일이 놓인 것이다.
ORIGIN_ACTIONS = {"upload", "rename", "move_to_shared", "copy_to_personal"}
RECENT_PER_FILE = 20


class FileHistory:
    """기록 파일은 처음 한 번만 끝까지 읽고, 그 뒤로는 늘어난 줄만 이어서 읽는다."""

    def __init__(self, log_path: Path):
        self.log_path = log_path
        self.lock = threading.Lock()
        self.loaded = False
        self.reset(None)

    def reset(self, inode: int | None) -> None:
        self.inode = inode
        self.offset = 0
        self.recent_events: dict[str, deque] = {}
        self.origins: dict[str, dict] = {}
        self.statuses: dict[str, dict] = {}

    def recent(self, target: Path, limit: int) -> list[dict]:
        """최근 작업부터 돌려준다."""
        with self.lock:
            self.refresh()
            return list(reversed(self.recent_events.get(str(target.resolve()), ())))[:limit]

    def status_events(self, target: Path) -> list[dict]:
        """상태를 정하는 기록만 돌려준다. 직접 지정한 상태가 먼저다."""
        with self.lock:
            self.refresh()
            key = str(target.resolve())
            return [event for event in (self.statuses.get(key), self.origins.get(key)) if event]

    def refresh(self) -> None:
        try:
            stat = self.log_path.stat()
            inode, size = stat.st_ino, stat.st_size
        except OSError:
            inode, size = None, 0
        if not self.loaded or inode != self.inode or size < self.offset:
            self.reset(inode)
            self.loaded = True
            for rotated in sorted(self.log_path.parent.glob(f"{self.log_path.stem}-[0-9]*.jsonl")):
                self.read_from(rotated, 0)
        if size > self.offset:
            self.offset = self.read_from(self.log_path, self.offset)

    def read_from(self, path: Path, offset: int) -> int:
        try:
            with path.open("rb") as file:
                file.seek(offset)
                for line in file:
                    if not line.endswith(b"\n"):
                        break
                    offset += len(line)
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(event, dict):
                        self.add(event)
        except OSError as exc:
            print(f"audit log read failed: {exc}", flush=True)
        return offset

    def add(self, event: dict) -> None:
        paths = {str(event[field]) for field in PATH_FIELDS if event.get(field)}
        if not paths:
            return
        kept = {field: event[field] for field in KEPT_FIELDS if field in event}
        for path in paths:
            self.recent_events.setdefault(path, deque(maxlen=RECENT_PER_FILE)).append(kept)
        path = str(event.get("after_path_abs") or event.get("path_abs") or "")
        action = event.get("action")
        if action == "status_update":
            self.statuses[path] = kept
        elif action in ORIGIN_ACTIONS:
            self.origins[path] = kept
            self.statuses.pop(path, None)
