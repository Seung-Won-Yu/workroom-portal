"""올리기, 이름 바꾸기, 공유, 보관, 복구."""
import datetime as dt
import posixpath
import shutil
from pathlib import Path

from workroom.core.scopes import (
    archive_destination,
    archive_root_path,
    can_archive_personal_path,
    can_upload_to_folder,
    cleanup_empty_archive_dirs,
    format_size,
    normalized_rel_path,
    path_tree_size,
    root_by_id,
    restore_rel_from_archive_rel,
    safe_archive_rel_path,
    safe_entry_name,
    safe_name,
    safe_upload_name,
    unique_peer_path,
)
from workroom.core.settings import (
    FILE_STATUS_LABELS,
    MAX_UPLOAD_BYTES,
    SHARED_MOVE_TARGETS,
)
from workroom.core.urls import app_file_url, app_folder_url
from workroom.web.uploads import read_multipart, save_upload

COPY_TO_PERSONAL_TARGETS = {
    "research": "리서치",
    "dev": "개발 산출물",
    "summary": "요약/보고",
}


class ActionsApiMixin:
    def api_action_copy_to_personal(self, user: dict, payload: dict):
        root_id = str(payload.get("root") or "")
        rel_path = str(payload.get("path") or "")
        target_folder = str(payload.get("target_folder") or "").strip()
        root, target = self.portal.resolve_path(user, root_id, rel_path)
        personal = root_by_id(user, "personal")
        if (
            not root
            or not target
            or not target.exists()
            or root.get("id") != "team_shared"
            or not personal
            or target_folder not in COPY_TO_PERSONAL_TARGETS
        ):
            self.api_action_error(user, "copy_to_personal", root, rel_path, target, "내 작업공간으로 복사할 수 없는 항목입니다.")
            return
        personal_root = Path(personal["path"]).resolve()
        destination_dir = (personal_root / target_folder).resolve()
        if personal_root not in destination_dir.parents:
            self.api_action_error(user, "copy_to_personal", root, rel_path, target, "복사할 위치를 사용할 수 없습니다.")
            return
        destination_dir.mkdir(parents=True, exist_ok=True)
        destination = unique_peer_path(destination_dir / target.name, target.is_dir())
        if target.is_dir():
            shutil.copytree(str(target), str(destination))
        else:
            shutil.copy2(str(target), str(destination))
        new_rel = destination.relative_to(personal_root).as_posix()
        self.audit_event(
            user,
            "copy_to_personal",
            personal,
            new_rel,
            destination,
            before_root_id=root.get("id", ""),
            before_root_label=root.get("label", ""),
            before_path=normalized_rel_path(rel_path),
            before_path_abs=target,
            after_root_id=personal.get("id", ""),
            after_root_label=personal.get("label", ""),
            target_folder=target_folder,
            target_folder_label=COPY_TO_PERSONAL_TARGETS[target_folder],
        )
        self.send_json(
            {
                "ok": True,
                "action": "copy_to_personal",
                "root": "personal",
                "path": new_rel,
                "name": destination.name,
                "url": app_file_url("personal", new_rel) if destination.is_file() else app_folder_url("personal", new_rel),
            }
        )

    def api_action_status(self, user: dict, payload: dict):
        root_id = str(payload.get("root") or "")
        rel_path = str(payload.get("path") or "")
        status_key = str(payload.get("file_status") or "")
        root, target = self.portal.resolve_path(user, root_id, rel_path)
        if (
            not root
            or not target
            or not target.exists()
            or not target.is_file()
            or status_key not in FILE_STATUS_LABELS
        ):
            self.api_action_error(
                user,
                "set_file_status",
                root,
                rel_path,
                target,
                "파일 상태를 바꿀 수 없습니다.",
                requested_status=status_key,
            )
            return
        self.audit_event(
            user,
            "status_update",
            root,
            rel_path,
            target,
            file_status=status_key,
            file_status_label=FILE_STATUS_LABELS[status_key],
        )
        self.send_json(
            {
                "ok": True,
                "action": "status_update",
                "root": root_id,
                "path": normalized_rel_path(rel_path),
                "status": status_key,
                "status_label": FILE_STATUS_LABELS[status_key],
                "view_url": app_file_url(root_id, rel_path),
            }
        )

    def api_action_rename(self, user: dict, payload: dict):
        root_id = str(payload.get("root") or "")
        rel_path = str(payload.get("path") or "")
        new_name = str(payload.get("new_name") or "").strip()
        root, target = self.portal.resolve_path(user, root_id, rel_path)
        if (
            not root
            or not target
            or not target.exists()
            or not can_archive_personal_path(root, rel_path)
            or not safe_entry_name(new_name)
        ):
            self.api_action_error(user, "rename_item", root, rel_path, target, "이름을 바꿀 수 없습니다. 개인 작업공간의 파일인지, 쓸 수 있는 이름인지 확인하세요.")
            return
        destination = (target.parent / new_name).resolve()
        root_path = Path(root["path"]).resolve()
        if root_path not in destination.parents or destination.exists() or not safe_name(destination.relative_to(root_path)):
            self.api_action_error(user, "rename_conflict", root, rel_path, target, "같은 이름이 이미 있거나 사용할 수 없는 이름입니다.", 409)
            return
        was_file = target.is_file()
        target.rename(destination)
        new_rel = destination.relative_to(root_path).as_posix()
        self.audit_event(
            user,
            "rename",
            root,
            new_rel,
            destination,
            before_path=normalized_rel_path(rel_path),
            before_path_abs=target,
            after_path=new_rel,
            after_path_abs=destination,
        )
        self.send_json(
            {
                "ok": True,
                "action": "rename",
                "root": root_id,
                "path": new_rel,
                "name": destination.name,
                "url": app_file_url(root_id, new_rel) if was_file else app_folder_url(root_id, new_rel),
            }
        )

    def api_action_share(self, user: dict, payload: dict):
        root_id = str(payload.get("root") or "")
        rel_path = str(payload.get("path") or "")
        shared_target = str(payload.get("shared_target") or "").strip()
        root, target = self.portal.resolve_path(user, root_id, rel_path)
        shared_root = self.portal.root_for(user, "team_shared")
        if (
            not root
            or not target
            or not target.exists()
            or root.get("id") != "personal"
            or not can_archive_personal_path(root, rel_path)
            or shared_target not in SHARED_MOVE_TARGETS
            or not shared_root
        ):
            self.api_action_error(user, "move_to_shared", root, rel_path, target, "팀 공유로 옮길 수 없는 항목입니다.")
            return
        shared_root_path = Path(shared_root["path"]).resolve()
        destination_dir = (shared_root_path / shared_target).resolve()
        if shared_root_path != destination_dir and shared_root_path not in destination_dir.parents:
            self.api_action_error(user, "move_target", root, rel_path, target, "옮길 위치를 사용할 수 없습니다.")
            return
        destination_dir.mkdir(parents=True, exist_ok=True)
        was_file = target.is_file()
        destination = unique_peer_path(destination_dir / target.name, target.is_dir())
        shutil.move(str(target), str(destination))
        new_rel = destination.relative_to(shared_root_path).as_posix()
        self.audit_event(
            user,
            "move_to_shared",
            shared_root,
            new_rel,
            destination,
            before_root_id=root.get("id", ""),
            before_root_label=root.get("label", ""),
            before_path=normalized_rel_path(rel_path),
            before_path_abs=target,
            after_root_id=shared_root.get("id", ""),
            after_root_label=shared_root.get("label", ""),
            after_path=new_rel,
            after_path_abs=destination,
        )
        self.send_json(
            {
                "ok": True,
                "action": "move_to_shared",
                "root": "team_shared",
                "path": new_rel,
                "name": destination.name,
                "url": app_file_url("team_shared", new_rel) if was_file else app_folder_url("team_shared", new_rel),
            }
        )

    def api_action_archive(self, user: dict, payload: dict):
        root_id = str(payload.get("root") or "")
        rel_path = str(payload.get("path") or "")
        root, target = self.portal.resolve_path(user, root_id, rel_path)
        if not root or not target or not target.exists():
            self.api_action_error(user, "archive_delete", root, rel_path, target, "보관함으로 옮길 수 없는 항목입니다.")
            return
        owner, archive_root = self.archive_owner_root_for_item(user, root, rel_path, target)
        if not owner or not archive_root:
            self.api_action_error(user, "archive_delete", root, rel_path, target, "보관함으로 옮길 수 없는 항목입니다.")
            return
        archive_root_path = Path(archive_root["path"]).resolve()
        destination = archive_destination(archive_root_path, rel_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(target), str(destination))
        archive_rel = destination.relative_to(archive_root_path).as_posix()
        self.audit_event(
            user,
            "archive",
            root,
            rel_path,
            target,
            owner=owner["username"],
            owner_name=owner.get("name", owner["username"]),
            archive_owner=owner["username"],
            archive_root_id=archive_root.get("id", ""),
            archive_root_label=archive_root.get("label", ""),
            before_root_id=root.get("id", ""),
            before_root_label=root.get("label", ""),
            before_path=normalized_rel_path(rel_path),
            before_path_abs=target,
            archive_path=archive_rel,
            archive_path_abs=destination,
        )
        parent = posixpath.dirname(normalized_rel_path(rel_path))
        parent_path = "" if parent in ("", ".") else parent
        self.send_json(
            {
                "ok": True,
                "action": "archive",
                "root": root_id,
                "path": normalized_rel_path(rel_path),
                "name": target.name,
                "archive_path": archive_rel,
                "archived_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
                "folder_url": app_folder_url(root_id, parent_path),
            }
        )

    def find_archive_item(self, user: dict, payload: dict, reason: str) -> tuple[dict, dict, Path, Path, str] | None:
        """보관함 안의 항목만 찾는다. 없거나 보관함 밖이면 오류를 보내고 None 을 돌려준다."""
        requested = str(payload.get("archive_path") or "").strip()
        owner = self.portal.user(str(payload.get("owner") or "").strip())
        archive_rel = safe_archive_rel_path(requested)
        personal = root_by_id(owner, "personal") if owner else None
        if not owner or not archive_rel or not personal:
            self.api_action_error(user, f"{reason}_invalid", None, requested, None, "보관 항목을 확인할 수 없습니다.", 400)
            return None
        personal_root = Path(personal["path"]).resolve()
        archive_root = archive_root_path(personal_root).resolve()
        target = (personal_root / archive_rel).resolve()
        if not target.exists() or (archive_root != target and archive_root not in target.parents):
            self.api_action_error(user, f"{reason}_missing", personal, archive_rel, target, "보관 항목을 찾을 수 없습니다. 이미 복구됐거나 삭제됐을 수 있습니다.", 404)
            return None
        return owner, personal, archive_root, target, archive_rel

    def api_action_restore(self, user: dict, payload: dict):
        if not self.require_admin_api(user):
            return
        found = self.find_archive_item(user, payload, "restore_archive")
        if not found:
            return
        owner, personal, archive_root, archive_target, archive_rel = found
        personal_root = Path(personal["path"]).resolve()
        restore_rel = restore_rel_from_archive_rel(archive_rel)
        restore_path = (personal_root / restore_rel).resolve()
        if personal_root not in restore_path.parents or not safe_name(restore_path.relative_to(personal_root)):
            self.api_action_error(user, "restore_destination", personal, archive_rel, archive_target, "복구할 위치를 사용할 수 없습니다.")
            return
        restore_path.parent.mkdir(parents=True, exist_ok=True)
        destination = unique_peer_path(restore_path, archive_target.is_dir())
        shutil.move(str(archive_target), str(destination))
        cleanup_empty_archive_dirs(archive_target.parent, archive_root)
        restored_rel = destination.relative_to(personal_root).as_posix()
        self.audit_event(
            user,
            "restore",
            personal,
            restored_rel,
            destination,
            owner=owner["username"],
            owner_name=owner.get("name", owner["username"]),
            before_path=archive_rel,
            before_path_abs=archive_target,
            after_path=restored_rel,
            after_path_abs=destination,
        )
        admin_root = self.admin_root(user)
        admin_rel = ""
        if admin_root:
            try:
                admin_rel = destination.relative_to(Path(admin_root["path"]).resolve()).as_posix()
            except ValueError:
                admin_rel = ""
        self.send_json(
            {
                "ok": True,
                "action": "restore",
                "owner": owner["username"],
                "path": restored_rel,
                "name": destination.name,
                "view_url": app_file_url("all", admin_rel) if admin_rel else "",
            }
        )

    def api_action_purge_archive(self, user: dict, payload: dict):
        if not self.require_admin_api(user):
            return
        found = self.find_archive_item(user, payload, "purge_archive")
        if not found:
            return
        owner, personal, archive_root, archive_target, archive_rel = found
        target_name = archive_target.name
        target_size = path_tree_size(archive_target)
        if archive_target.is_dir():
            shutil.rmtree(archive_target)
        else:
            archive_target.unlink()
        cleanup_empty_archive_dirs(archive_target.parent, archive_root)
        self.audit_event(
            user,
            "archive_purged",
            personal,
            archive_rel,
            archive_target,
            owner=owner["username"],
            owner_name=owner.get("name", owner["username"]),
            status="ok",
            reason="admin_permanent_delete",
            size=target_size,
        )
        self.send_json(
            {
                "ok": True,
                "action": "purge_archive",
                "owner": owner["username"],
                "archive_path": archive_rel,
                "name": target_name,
                "size": target_size,
            }
        )

    def api_upload(self, user: dict):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0:
            self.send_json({"error": "bad_request", "message": "업로드할 파일이 전달되지 않았습니다."}, 400)
            return
        if length > MAX_UPLOAD_BYTES:
            self.send_json({"error": "upload_too_large", "message": f"파일이 너무 큽니다. 한 번에 {format_size(MAX_UPLOAD_BYTES)}까지 올릴 수 있으니 나눠서 올리세요."}, 413)
            return
        content_type = self.headers.get("Content-Type", "")
        if not content_type.lower().startswith("multipart/form-data"):
            self.send_json({"error": "bad_request", "message": "업로드 형식이 올바르지 않습니다. 파일을 다시 선택해 올리세요."}, 400)
            return
        try:
            form = read_multipart(self.rfile, content_type, length)
        except ValueError as exc:
            self.send_json({"error": "bad_request", "message": str(exc)}, 400)
            return
        if not self.verify_api_csrf(user, form.fields.get("csrf_token", "")):
            return
        root_id = form.fields.get("root", "")
        rel_path = form.fields.get("path", "")
        root, folder = self.portal.resolve_path(user, root_id, rel_path)
        if not root or not folder or not can_upload_to_folder(root, folder, rel_path):
            reason = "upload_folder_scope" if root and root.get("id") == "personal" else "upload_file"
            in_shared = root_id == "team_shared" or normalized_rel_path(rel_path).split("/")[0] == "shared"
            message = (
                "팀 공유공간에는 직접 올릴 수 없습니다. 개인 작업공간에 올린 뒤 팀 공유로 이동하세요."
                if in_shared
                else "여기에는 올릴 수 없습니다. 개발 산출물, 조사 자료, 요약/보고 자료 폴더에서 올리세요."
            )
            self.api_action_error(user, reason, root, rel_path, folder, message)
            return
        upload = form.files.get("file")
        if not upload:
            self.send_json({"error": "bad_request", "message": "업로드할 파일을 고른 뒤 다시 시도하세요."}, 400)
            return
        filename = upload.filename
        if not filename or filename != Path(filename).name or not safe_upload_name(filename):
            self.api_action_error(user, "unsafe_upload_name", root, rel_path, folder, "파일 이름을 report-v1.pdf처럼 단순하게 바꿔 다시 올리세요. 실행 파일과 설치 파일은 올릴 수 없습니다.", filename=filename)
            return

        root_path = Path(root["path"]).resolve()
        destination = unique_peer_path((folder / filename).resolve(), is_dir=False)
        if root_path not in destination.parents or not safe_name(destination.relative_to(root_path)):
            self.api_action_error(user, "upload_destination", root, rel_path, folder, "업로드 위치를 사용할 수 없습니다.", filename=filename)
            return

        try:
            save_upload(upload, destination)
        except OSError as exc:
            print(f"upload failed: {exc}", flush=True)
            self.send_json({"error": "upload_failed", "message": "파일을 저장하지 못했습니다. 다시 시도해도 안 되면 관리자에게 알려주세요."}, 500)
            return

        new_rel = destination.relative_to(root_path).as_posix()
        self.audit_event(
            user,
            "upload",
            root,
            new_rel,
            destination,
            after_path=new_rel,
            after_path_abs=destination,
            file_size=destination.stat().st_size,
        )
        self.send_json(
            {
                "ok": True,
                "action": "upload",
                "root": root_id,
                "path": new_rel,
                "name": destination.name,
                "size": destination.stat().st_size,
                "size_label": format_size(destination.stat().st_size),
                "view_url": app_file_url(root_id, new_rel),
            },
            201,
        )
