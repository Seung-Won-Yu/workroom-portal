"""작업 처리기 점검. 실제 에이전트 대신 가짜 실행 파일로 큐 → 실행 → 기록을 확인한다."""
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest

_tmp = tempfile.TemporaryDirectory()
HOME = Path(_tmp.name).resolve()
FAKE = HOME / "fake-agent"
os.environ["WORKROOM_HOME"] = str(HOME)
os.environ["WORKROOM_PORTAL_HOME"] = str(HOME / "admin" / "portal")
os.environ["WORKROOM_AGENT_JOBS_PATH"] = ""
os.environ["WORKROOM_AGENT_JOB_LOG_DIR"] = ""
os.environ["HERMES_BIN"] = str(FAKE)

from workroom.agent import jobs, worker  # noqa: E402  (환경변수를 먼저 정해야 한다)


def write_agent(body: str) -> None:
    FAKE.write_text(f"#!{sys.executable}\nimport re, sys\nfrom pathlib import Path\n{body}\n", encoding="utf-8")
    FAKE.chmod(FAKE.stat().st_mode | stat.S_IXUSR)


class WorkerTest(unittest.TestCase):
    def setUp(self) -> None:
        personal = HOME / "team-alpha" / "user1"
        personal.mkdir(parents=True, exist_ok=True)
        (HOME / "admin" / "portal").mkdir(parents=True, exist_ok=True)
        self.user = {
            "username": "user1",
            "name": "사용자1",
            "team": "team-alpha",
            "roots": [{"id": "personal", "label": "개인", "path": str(personal)}],
        }

    def run_one(self, prompt: str) -> dict:
        created = jobs.create_job(self.user, "research", prompt)
        worker.run_job(jobs.claim_next_job())
        return next(job for job in jobs.read_jobs() if job["id"] == created["id"])

    def test_reply_and_output_file_are_recorded(self) -> None:
        write_agent(
            'prompt = sys.argv[sys.argv.index("-q") + 1]\n'
            'prefix = re.search(r"`(portal-agent-[^`]+)-`", prompt).group(1)\n'
            'Path(f"{prefix}-report.md").write_text("# 결과", encoding="utf-8")\n'
            'print("session_id: s1")\nprint("조사했습니다.")'
        )
        job = self.run_one("자료를 조사해줘")
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["assistant_reply"], "조사했습니다.")
        self.assertEqual(job["hermes_session_id"], "s1")
        self.assertTrue(job["output_path"].endswith("-report.md"))

    def test_agent_error_is_recorded_as_failed(self) -> None:
        write_agent("sys.exit(3)")
        job = self.run_one("실패하는 요청")
        self.assertEqual(job["status"], "failed")
        self.assertIn("3", job["error"])

    def test_missing_agent_does_not_stop_the_worker(self) -> None:
        FAKE.unlink(missing_ok=True)
        job = self.run_one("에이전트가 없는 요청")
        self.assertEqual(job["status"], "failed")
        self.assertTrue(job["error"])


if __name__ == "__main__":
    unittest.main()
