#!/usr/bin/env python3
import html
from pathlib import Path
import urllib.parse

from workroom.core.scopes import (
    can_archive_personal_path,
    confirm_onsubmit,
    normalized_rel_path,
    shared_move_plan,
)
from workroom.core.settings import (
    PERSONAL_UPLOAD_DIRS,
    PERSONAL_UPLOAD_HINTS,
    SHARED_MOVE_TARGETS,
)


class FileBrowseMixin:
    def archive_delete_form(self, root: dict, rel_path: str, label: str = "보관함으로 이동", small: bool = True) -> str:
        if not can_archive_personal_path(root, rel_path):
            return ""
        button_class = "button danger-button"
        if small:
            button_class += " small"
        target_name = Path(normalized_rel_path(rel_path)).name or normalized_rel_path(rel_path)
        confirm = confirm_onsubmit(f"'{target_name}' 항목을 개인 작업공간의 보관함으로 이동합니다. 실제 삭제는 아니며 관리자가 복구할 수 있습니다. 계속할까요?")
        return f"""<form class="inline-form" method="post" action="/archive_delete" {confirm}>
          {self.csrf_input()}
          <input type="hidden" name="root" value="{html.escape(root['id'], quote=True)}">
          <input type="hidden" name="path" value="{html.escape(rel_path, quote=True)}">
          <button class="{button_class}" type="submit">{html.escape(label)}</button>
        </form>"""

    def shared_target_options_html(self, selected_target: str) -> str:
        options = []
        for value, label in SHARED_MOVE_TARGETS.items():
            selected = " selected" if value == selected_target else ""
            options.append(f'<option value="{html.escape(value, quote=True)}"{selected}>{html.escape(label)}</option>')
        return "".join(options)

    def share_action_form_html(self, root: dict, rel_path: str, name: str, plan: dict[str, str], compact: bool = False) -> str:
        select_id = f"{'quick-share' if compact else 'share'}-{html.escape(rel_path, quote=True)}"
        hint = "" if compact else f"""<p class="form-hint">{html.escape(plan["reason"])}</p>
              <p class="destination-preview">이동 후 위치: {html.escape(plan["destination"])}</p>"""
        confirm = confirm_onsubmit(
            f"'{name}' 항목을 팀 공유공간으로 이동합니다. 이동 후 위치: {plan['destination']}. "
            "이동 후에는 개인 작업공간 목록에서 사라지고, 같은 팀원이 볼 수 있습니다. 계속할까요?"
        )
        return f"""<form class="{'share-action-form' if compact else 'mini-form'}" method="post" action="/move_to_shared" {confirm}>
          {self.csrf_input()}
          <input type="hidden" name="root" value="{html.escape(root['id'], quote=True)}">
          <input type="hidden" name="path" value="{html.escape(rel_path, quote=True)}">
          <label for="{select_id}">공유 위치
            <select id="{select_id}" name="shared_target">{self.shared_target_options_html(plan["target"])}</select>
          </label>
          <button class="button primary" type="submit">팀 공유로 이동</button>
          {hint}
        </form>"""

    def quick_share_button_html(self, root: dict, rel_path: str, name: str, plan: dict[str, str]) -> str:
        confirm = confirm_onsubmit(
            f"'{name}' 항목을 팀 공유공간으로 이동합니다. 이동 후 위치: {plan['destination']}. "
            "이동 후에는 개인 작업공간 목록에서 사라지고, 같은 팀원이 볼 수 있습니다. 계속할까요?"
        )
        return f"""<form class="inline-form" method="post" action="/move_to_shared" {confirm}>
          {self.csrf_input()}
          <input type="hidden" name="root" value="{html.escape(root['id'], quote=True)}">
          <input type="hidden" name="path" value="{html.escape(rel_path, quote=True)}">
          <input type="hidden" name="shared_target" value="{html.escape(plan["target"], quote=True)}">
          <button class="button primary" type="submit">팀 공유로 이동</button>
        </form>"""

    def share_callout_html(self, root: dict, rel_path: str, name: str) -> str:
        if root.get("id") == "team_shared":
            return """<section class="share-callout shared" aria-label="팀 공유 상태">
              <div>
                <strong>팀 공유공간에 있는 파일입니다</strong>
                <p>같은 팀원이 함께 확인할 수 있습니다. 수정 요청이나 검토 상태는 파일 상태에서 남겨두세요.</p>
              </div>
            </section>"""
        if not can_archive_personal_path(root, rel_path):
            return ""
        plan = shared_move_plan(rel_path, name)
        return f"""<section class="share-callout" aria-label="팀 공유 안내">
          <div>
            <strong>팀과 공유할 준비가 됐나요?</strong>
            <p>검토가 끝난 파일만 팀 공유공간으로 이동하세요.</p>
            <p class="share-destination">추천 위치: {html.escape(plan["target_label"])} · {html.escape(plan["reason"])}</p>
            <p class="destination-preview">이동 후 위치: {html.escape(plan["destination"])}</p>
          </div>
          {self.share_action_form_html(root, rel_path, name, plan, compact=True)}
        </section>"""

    def manage_menu_html(self, root: dict, rel_path: str, name: str) -> str:
        if not can_archive_personal_path(root, rel_path):
            return ""
        rename_confirm = confirm_onsubmit(f"'{name}' 항목의 이름을 변경합니다. 기존 링크나 보고서에서 쓰던 파일명과 달라질 수 있습니다. 계속할까요?")
        return f"""<details class="manage-menu">
          <summary class="button">이름 변경</summary>
          <div class="manage-panel">
            <form class="mini-form" method="post" action="/rename_item" {rename_confirm}>
              <h3>이름 변경</h3>
              {self.csrf_input()}
              <input type="hidden" name="root" value="{html.escape(root['id'], quote=True)}">
              <input type="hidden" name="path" value="{html.escape(rel_path, quote=True)}">
              <label for="rename-{html.escape(rel_path, quote=True)}">새 이름</label>
              <div class="form-row">
                <input id="rename-{html.escape(rel_path, quote=True)}" name="new_name" value="{html.escape(name, quote=True)}" required>
                <button class="button primary" type="submit">변경</button>
              </div>
            </form>
          </div>
        </details>"""

    def upload_location_guide_html(self, root: dict) -> str:
        if root.get("id") != "personal":
            return ""
        root_q = urllib.parse.quote(root["id"])
        links = []
        for folder, label in PERSONAL_UPLOAD_DIRS.items():
            url = f"/browse?root={root_q}&path={urllib.parse.quote(folder)}"
            links.append(
                f"""<a class="upload-target" href="{html.escape(url, quote=True)}">
                  <strong>{html.escape(label)}</strong>
                  <span>{html.escape(PERSONAL_UPLOAD_HINTS.get(folder, ""))}</span>
                  <em>열기</em>
                </a>"""
            )
        return f"""<section class="upload-panel upload-guide" aria-label="업로드 위치 안내">
          <strong>업로드 위치 선택</strong>
          <span class="upload-hint">파일을 올릴 위치를 선택하세요. 파일 성격에 맞는 위치를 먼저 열고, 검토가 끝난 파일만 팀 공유로 이동하세요. 팀 공유공간에는 직접 업로드하지 않습니다.</span>
          <div class="upload-targets">{''.join(links)}</div>
        </section>"""
