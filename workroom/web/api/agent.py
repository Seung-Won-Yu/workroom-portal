"""봇 요청 만들기, 취소, 대화 숨기기."""

from workroom.core.scopes import (
    root_by_id,
)
from workroom.agent.jobs import cancel_job, create_job, hide_session, jobs_for_user, role_options



class AgentApiMixin:
    def api_agent_jobs(self, user: dict, query: dict):
        try:
            limit = int(query.get("limit", ["30"])[0])
        except ValueError:
            limit = 30
        limit = max(1, min(limit, 100))
        include_all_admin = user.get("username") == "admin" and query.get("scope", [""])[0] == "all"
        self.send_json({"jobs": jobs_for_user(user, limit, include_all_admin=include_all_admin), "roles": role_options(user)})

    def api_agent_job_create(self, user: dict, payload: dict):
        try:
            job = create_job(
                user,
                str(payload.get("role") or ""),
                str(payload.get("prompt") or ""),
                str(payload.get("reference_root") or ""),
                str(payload.get("reference_path") or ""),
                str(payload.get("session_id") or ""),
                str(payload.get("session_title") or ""),
                payload.get("references"),
            )
        except PermissionError as exc:
            self.audit_event(user, "permission_denied", None, "", None, status="denied", reason="agent_job_create")
            self.send_json({"error": "agent_job_create", "message": str(exc)}, 403)
            return
        except ValueError as exc:
            self.send_json({"error": "agent_job_create", "message": str(exc)}, 400)
            return
        self.audit_event(
            user,
            "agent_job_created",
            root_by_id(user, "personal"),
            str(job.get("output_path") or ""),
            None,
            status="queued",
            reason=str(job.get("role", "")),
            agent_job_id=str(job.get("id", "")),
            agent_role=str(job.get("role", "")),
        )
        self.send_json({"ok": True, "job": job})

    def api_agent_job_cancel(self, user: dict, payload: dict):
        try:
            job = cancel_job(user, str(payload.get("job_id") or ""))
        except FileNotFoundError as exc:
            self.send_json({"error": "agent_job_cancel", "message": str(exc)}, 404)
            return
        except PermissionError as exc:
            self.audit_event(user, "permission_denied", None, "", None, status="denied", reason="agent_job_cancel")
            self.send_json({"error": "agent_job_cancel", "message": str(exc)}, 403)
            return
        except ValueError as exc:
            self.send_json({"error": "agent_job_cancel", "message": str(exc)}, 409)
            return
        self.send_json({"ok": True, "job": job})

    def api_agent_session_hide(self, user: dict, payload: dict):
        try:
            result = hide_session(user, str(payload.get("session_id") or ""))
        except FileNotFoundError as exc:
            self.send_json({"error": "agent_session_hide", "message": str(exc)}, 404)
            return
        except PermissionError as exc:
            self.audit_event(user, "permission_denied", None, "", None, status="denied", reason="agent_session_hide")
            self.send_json({"error": "agent_session_hide", "message": str(exc)}, 403)
            return
        except ValueError as exc:
            self.send_json({"error": "agent_session_hide", "message": str(exc)}, 400)
            return
        self.send_json({"ok": True, **result})
