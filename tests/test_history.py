"""파일별 이력 색인 검사."""
import json
from pathlib import Path
import tempfile
import unittest

from workroom.core.history import FileHistory


class FileHistoryTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.log = self.root / "audit_events.jsonl"
        self.file = self.root / "report.md"
        self.history = FileHistory(self.log)

    def write(self, action: str, **fields) -> None:
        with self.log.open("a", encoding="utf-8") as log:
            log.write(json.dumps({"action": action, "actor": "user1", **fields}) + "\n")

    def status(self) -> list[str]:
        return [event["action"] for event in self.history.status_events(self.file)]

    def test_status_survives_many_later_events(self) -> None:
        self.write("upload", path_abs=str(self.file))
        self.write("status_update", path_abs=str(self.file), file_status="review_needed")
        for _ in range(1000):
            self.write("download", path_abs=str(self.file))
        self.assertEqual(self.status(), ["status_update", "upload"])
        self.assertEqual(self.history.status_events(self.file)[0]["file_status"], "review_needed")
        self.assertEqual(len(self.history.recent(self.file, 5)), 5)

    def test_new_lines_are_picked_up(self) -> None:
        self.assertEqual(self.status(), [])
        self.write("upload", path_abs=str(self.file))
        self.assertEqual(self.status(), ["upload"])
        self.write("status_update", path_abs=str(self.file), file_status="organized")
        self.assertEqual(self.status(), ["status_update", "upload"])

    def test_new_file_does_not_inherit_old_status(self) -> None:
        self.write("status_update", path_abs=str(self.file), file_status="review_needed")
        self.write("archive", path_abs=str(self.file), before_path_abs=str(self.file))
        self.write("upload", path_abs=str(self.file), after_path_abs=str(self.file))
        self.assertEqual(self.status(), ["upload"])

    def test_status_survives_log_rotation(self) -> None:
        self.write("status_update", path_abs=str(self.file), file_status="review_needed")
        self.assertEqual(self.status(), ["status_update"])
        self.log.rename(self.root / "audit_events-20261226-090000.jsonl")
        self.assertEqual(self.status(), ["status_update"])
        self.write("download", path_abs=str(self.file))
        self.assertEqual(self.status(), ["status_update"])

    def test_broken_or_unfinished_lines_are_skipped(self) -> None:
        self.log.write_text('깨진 줄\n{"action": "upload", "path_abs": "' + str(self.file), encoding="utf-8")
        self.assertEqual(self.status(), [])
        with self.log.open("a", encoding="utf-8") as log:
            log.write('"}\n')
        self.assertEqual(self.status(), ["upload"])


if __name__ == "__main__":
    unittest.main()
