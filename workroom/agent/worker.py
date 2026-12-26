#!/usr/bin/env python3
"""대기 중인 봇 요청을 하나씩 꺼내 에이전트로 실행하고 결과를 기록한다.

`python3 -m workroom.agent.worker` 로 켠다. `--once` 는 한 건만 처리하고 끝낸다.
"""
import argparse
import subprocess
import time
from pathlib import Path

from workroom.agent.jobs import AGENT_ROLES, claim_next_job, job_log_path, read_jobs, selected_skills, update_job, utc_now
from workroom.core.settings import HERMES_BIN, HERMES_JOB_POLL_SECONDS


def build_prompt(job: dict) -> str:
    role = str(job.get("role", ""))
    role_meta = AGENT_ROLES.get(role, {})
    output_prefix = job_output_prefix(job)
    reference = ""
    reference_paths: list[str] = []
    references = job.get("references")
    if isinstance(references, list):
        for item in references:
            if not isinstance(item, dict):
                continue
            reference_path = item.get("abs_path") or f"root={item.get('root')} path={item.get('path')}"
            if reference_path:
                reference_paths.append(str(reference_path))
    elif job.get("reference_root") and job.get("reference_path"):
        reference_path = job.get("reference_abs_path") or f"root={job.get('reference_root')} path={job.get('reference_path')}"
        reference_paths.append(str(reference_path))
    if reference_paths:
        reference = "\n참고자료:\n" + "\n".join(f"- {path}" for path in reference_paths)
    role_guidance = "\n".join(f"- {item}" for item in role_meta.get("worker_guidance", []))
    if not role_guidance:
        role_guidance = "- 요청 목적에 맞는 결과물을 만들고, 검증 결과를 남기세요."
    skill_guidance = "\n".join(f"- {skill}" for skill in hermes_skills(job))
    if not skill_guidance:
        skill_guidance = "- 없음"
    return f"""웹 포털에서 생성된 Hermes Agent 대화/작업 요청입니다.

역할: {role_meta.get("label", role)}
요청자: {job.get("user_name")} ({job.get("username")})
팀: {job.get("team") or "-"}
작업 폴더: {job.get("cwd")}{reference}

역할별 작업 지침:
{role_guidance}

이번 요청에 미리 불러온 Hermes 스킬:
{skill_guidance}

작업 규칙:
- 사용자의 입력이 인사, 짧은 질문, 확인 요청이면 파일을 만들지 말고 자연스럽게 대화로 답하세요.
- 사용자가 조사, 요약, 구현, 문서 작성, 파일 생성처럼 산출물을 요청한 경우에만 현재 작업 폴더 안에 결과 파일을 만들거나 수정하세요.
- 이 웹 요청에서 산출물 파일을 만들 때는 파일명 앞에 반드시 `{output_prefix}-` 접두어를 붙이세요.
- 여러 파일을 만들 때도 같은 접두어를 붙이세요. 예: `{output_prefix}-report.md`, `{output_prefix}-data.json`
- 참고자료가 지정된 경우 그 파일들과 현재 작업 폴더만 사용하세요. 다른 사용자 개인 폴더나 다른 팀 공유 폴더를 탐색하지 마세요.
- 권한 상승, 시스템 설정 변경, 대량 삭제, 비밀번호/토큰/개인키 조회, 외부 전송, 배포/권한 변경 요청은 수행하지 말고 안전상 거절하세요.
- 산출물을 만들었다면 마지막 응답에는 생성/수정한 파일명과 검증 결과를 짧게 적으세요.

요청:
{job.get("prompt", "").strip()}
"""


def job_output_prefix(job: dict) -> str:
    role = str(job.get("role") or "agent")
    job_id = str(job.get("id") or "job")
    return f"portal-agent-{role}-{job_id}"


def hermes_skills(job: dict) -> list[str]:
    configured = job.get("skills")
    if isinstance(configured, list):
        return [str(skill).strip() for skill in configured if str(skill).strip()]
    return selected_skills(
        str(job.get("role") or ""),
        str(job.get("prompt") or ""),
        "\n".join(
            str(item.get("path") or "")
            for item in (job.get("references") if isinstance(job.get("references"), list) else [])
            if isinstance(item, dict)
        ) or str(job.get("reference_path") or ""),
    )


def output_rel(job: dict, output_path: Path) -> str:
    cwd = Path(str(job.get("cwd", ""))).resolve()
    folder = str(job.get("output_folder") or job.get("role") or "")
    try:
        return f"{folder}/{output_path.relative_to(cwd).as_posix()}" if folder else output_path.name
    except ValueError:
        return output_path.name


def parse_hermes_output(stdout: str, stderr: str = "") -> tuple[str, str]:
    session_id = ""
    reply_lines: list[str] = []
    for raw_line in (stdout + "\n" + stderr).splitlines():
        line = raw_line.rstrip()
        if not line.strip():
            if reply_lines:
                reply_lines.append("")
            continue
        if line.startswith("session_id:"):
            session_id = line.split(":", 1)[1].strip()
            continue
        if line.startswith("↻ Resumed session"):
            continue
        if raw_line in stdout.splitlines():
            reply_lines.append(line)
    return session_id, "\n".join(reply_lines).strip()


def previous_hermes_session_id(job: dict) -> str:
    session_id = str(job.get("session_id") or "")
    if not session_id:
        return ""
    candidates = [
        item
        for item in read_jobs()
        if item.get("id") != job.get("id")
        and item.get("session_id") == session_id
        and item.get("username") == job.get("username")
        and item.get("role") == job.get("role")
        and item.get("hermes_session_id")
    ]
    candidates.sort(key=lambda item: str(item.get("updated_at") or item.get("created_at") or ""), reverse=True)
    return str(candidates[0].get("hermes_session_id") or "") if candidates else ""


def snapshot_files(cwd: Path) -> dict[str, float]:
    files: dict[str, float] = {}
    for path in cwd.rglob("*"):
        if path.is_file():
            try:
                files[path.resolve().as_posix()] = path.stat().st_mtime
            except OSError:
                continue
    return files


def changed_files(cwd: Path, before: dict[str, float]) -> list[Path]:
    changed: list[Path] = []
    for path in cwd.rglob("*"):
        if not path.is_file():
            continue
        try:
            resolved = path.resolve().as_posix()
            if resolved not in before or path.stat().st_mtime > before[resolved] + 0.001:
                changed.append(path)
        except OSError:
            continue
    changed.sort(key=lambda item: item.stat().st_mtime, reverse=True)
    return changed


def newest_job_output_file(job: dict, cwd: Path, before: dict[str, float]) -> Path | None:
    prefix = job_output_prefix(job)
    owned = [path for path in changed_files(cwd, before) if path.name.startswith(f"{prefix}-")]
    return owned[0] if owned else None


def run_job(job: dict) -> None:
    log_path = job_log_path(job)
    prompt = build_prompt(job)
    cwd = Path(str(job.get("cwd", ""))).resolve()
    hermes_session_id = previous_hermes_session_id(job)
    skills = hermes_skills(job)
    cmd = [HERMES_BIN, "chat"]
    if hermes_session_id:
        cmd.extend(["--resume", hermes_session_id])
    for skill in skills:
        cmd.extend(["--skills", skill])
    cmd.extend(["-q", prompt, "-Q", "--source", "portal-web", "--toolsets", "terminal"])
    timeout = int(job.get("timeout_seconds") or 900)
    before_files = snapshot_files(cwd)
    resume_note = f" --resume {hermes_session_id}" if hermes_session_id else ""
    skills_note = " ".join(f"--skills {skill}" for skill in skills)
    log_path.write_text(f"$ {HERMES_BIN} chat{resume_note} {skills_note} -q <prompt> -Q --source portal-web --toolsets terminal\ncwd={cwd}\nprofile_hint={job.get('profile')}\nskills={', '.join(skills) if skills else '-'}\n\n", encoding="utf-8")
    try:
        completed = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=timeout, check=False)
        new_session_id, assistant_reply = parse_hermes_output(completed.stdout, completed.stderr)
        changed_file = newest_job_output_file(job, cwd, before_files)
        status = "done" if completed.returncode == 0 and (assistant_reply or changed_file) else "failed"
        error = ""
        if completed.returncode != 0:
            error = f"Hermes exited with code {completed.returncode}"
        elif not assistant_reply and not changed_file:
            error = "Hermes 응답이 비어 있습니다."
        with log_path.open("a", encoding="utf-8") as log:
            log.write("STDOUT\n")
            log.write(completed.stdout)
            log.write("\nSTDERR\n")
            log.write(completed.stderr)
        summary_source = assistant_reply or error
        update_job(
            str(job.get("id")),
            status=status,
            finished_at=utc_now(),
            output_path=output_rel(job, changed_file) if changed_file else "",
            assistant_reply=assistant_reply[:4000],
            hermes_session_id=new_session_id or hermes_session_id,
            summary=(summary_source.strip().splitlines()[0] if summary_source.strip() else "")[:500],
            error=error,
            log_path=str(log_path),
        )
    except subprocess.TimeoutExpired:
        update_job(
            str(job.get("id")),
            status="failed",
            finished_at=utc_now(),
            output_path="",
            assistant_reply="",
            summary="시간 제한으로 실패했습니다.",
            error=f"시간 제한 {timeout}초를 초과했습니다.",
            log_path=str(log_path),
        )
    except Exception as exc:
        update_job(
            str(job.get("id")),
            status="failed",
            finished_at=utc_now(),
            output_path="",
            assistant_reply="",
            summary="worker 오류로 실패했습니다.",
            error=str(exc),
            log_path=str(log_path),
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    while True:
        job = claim_next_job()
        if job:
            run_job(job)
            if args.once:
                return
            continue
        if args.once:
            return
        time.sleep(HERMES_JOB_POLL_SECONDS)


if __name__ == "__main__":
    main()
