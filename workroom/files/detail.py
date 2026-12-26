#!/usr/bin/env python3
import html
import mimetypes
from pathlib import Path
import urllib.parse

from workroom.core.scopes import (
    format_mtime,
    format_size,
    normalized_rel_path,
    user_team_key,
)
from workroom.files.preview import (
    code_preview_html,
    convert_office_to_pdf,
    docx_text_preview,
    html_preview_srcdoc,
    page_gallery_html,
    pptx_slide_text,
    pptx_thumbnail,
    render_markdown,
    render_pdf_pages,
    xlsx_grid_preview,
    xlsx_preview_html,
)
from workroom.core.settings import (
    MAX_PREVIEW_BYTES,
    OFFICE_PREVIEW_EXTENSIONS,
    TEXT_EXTENSIONS,
)


class FileDetailMixin:
    def file_preview_body(
        self,
        root: dict,
        target: Path,
        rel_path: str,
        show_toolbar: bool = True,
        show_heading: bool = True,
        xlsx_sheet: int = 0,
        xlsx_route: str = "/preview",
        state_params: dict[str, str] | None = None,
        download_url: str | None = None,
        raw_url: str | None = None,
        pdf_page_route: str = "/pdf_page",
        converted_page_route: str = "/converted_page",
        thumbnail_url: str | None = None,
    ) -> str:
        root_q = urllib.parse.quote(root["id"])
        rel_q = urllib.parse.quote(rel_path)
        effective_download_url = download_url or f"/download?root={root_q}&path={rel_q}"
        toolbar = f"""<div class='toolbar'><a class="button primary" href="{html.escape(effective_download_url, quote=True)}">원본 다운로드</a></div>""" if show_toolbar else ""
        download_hint = "원본 다운로드로 확인하세요." if show_toolbar else "상단 다운로드로 확인하세요."

        stat = target.stat()
        info = f"<p class='muted'>{html.escape(rel_path)} · {format_size(stat.st_size)} · {format_mtime(target)}</p>"
        suffix = target.suffix.lower()
        heading = f"<section class='file-head'><div><h2>{html.escape(target.name)}</h2>{info}</div></section>" if show_heading else ""

        if suffix == ".md" and stat.st_size <= MAX_PREVIEW_BYTES:
            content = target.read_text(encoding="utf-8", errors="replace")
            return toolbar + heading + render_markdown(content, root["id"], rel_path)

        if suffix in {".html", ".htm"}:
            source = target.read_text(encoding="utf-8", errors="replace") if stat.st_size <= MAX_PREVIEW_BYTES else "파일이 커서 소스 미리보기를 생략합니다."
            srcdoc = html.escape(html_preview_srcdoc(source, root["id"], rel_path), quote=True)
            return (
                toolbar
                + heading
                + "<div class='html-preview'>"
                + f"<iframe sandbox referrerpolicy='no-referrer' srcdoc=\"{srcdoc}\"></iframe>"
                + "</div>"
                + "<details class='source-details'><summary>소스 보기</summary>"
                + code_preview_html(source, "HTML")
                + "</details>"
            )

        if suffix in TEXT_EXTENSIONS and stat.st_size <= MAX_PREVIEW_BYTES:
            content = target.read_text(encoding="utf-8", errors="replace")
            label = suffix.lstrip(".").upper() or "TEXT"
            return toolbar + heading + code_preview_html(content, label)

        if suffix == ".pdf":
            pages, error = render_pdf_pages(target)
            if pages:
                return toolbar + heading + page_gallery_html(root_q, rel_q, pages, converted=False, route=pdf_page_route, extra_params=state_params)
            return (
                toolbar
                + heading
                + f"<div class='card'><p>페이지 이미지 미리보기를 만들 수 없습니다.</p><p class='muted'>{html.escape(error or '알 수 없는 오류')}</p><p class='muted'>{download_hint}</p></div>"
            )

        if suffix == ".xlsx":
            grid = xlsx_grid_preview(target, xlsx_sheet)
            sheet_name = str(grid.get("sheet_name", "Sheet1"))
            return (
                toolbar
                + heading
                + f"<p class='viewer-note'>선택한 시트 표 미리보기: {html.escape(sheet_name)}</p>"
                + xlsx_preview_html(grid, root["id"], rel_path, xlsx_route, state_params)
            )

        if suffix in OFFICE_PREVIEW_EXTENSIONS:
            pdf_path, error = convert_office_to_pdf(target)
            if pdf_path:
                pages, page_error = render_pdf_pages(pdf_path)
                if pages:
                    return (
                        toolbar
                        + heading
                        + f"<p class='viewer-note'>LibreOffice로 변환한 미리보기입니다. 실제 파일은 {download_hint}</p>"
                        + page_gallery_html(root_q, rel_q, pages, converted=True, route=converted_page_route, extra_params=state_params)
                    )
                return (
                    toolbar
                    + heading
                    + f"<div class='card'><p>페이지 이미지 미리보기를 만들 수 없습니다.</p><p class='muted'>{html.escape(page_error or '알 수 없는 오류')}</p><p class='muted'>{download_hint}</p></div>"
                )

            fallback = "<div class='card'><p class='muted'>문서 이미지 미리보기를 만들 수 없어 텍스트 미리보기로 표시합니다.</p></div>"
            if suffix == ".docx":
                content = docx_text_preview(target)
                fallback += f"<pre>{html.escape(content)}</pre>"
            elif suffix == ".pptx":
                effective_thumbnail_url = thumbnail_url or f"/thumbnail?root={root_q}&path={rel_q}"
                text = pptx_slide_text(target)
                thumb = pptx_thumbnail(target)
                if thumb:
                    fallback += f"<img class='preview-thumbnail' src='{html.escape(effective_thumbnail_url, quote=True)}' alt='PPTX 썸네일'>"
                fallback += f"<pre>{html.escape(text)}</pre>"
            return toolbar + heading + fallback

        if mimetypes.guess_type(str(target))[0] and mimetypes.guess_type(str(target))[0].startswith("image/"):
            effective_raw_url = raw_url or f"/raw?root={root_q}&path={rel_q}"
            return toolbar + heading + f"<img class='preview-image' src='{html.escape(effective_raw_url, quote=True)}' alt='{html.escape(target.name, quote=True)}'>"

        return toolbar + heading + f"<div class='card'><p>미리보기를 지원하지 않는 파일입니다. {download_hint}</p></div>"

    def file_context(self, user: dict, root: dict, rel_path: str) -> dict[str, str]:
        root_id = root.get("id", "")
        parts = [part for part in normalized_rel_path(rel_path).split("/") if part]
        if root_id == "personal":
            return {
                "owner": user.get("name", user.get("username", "")),
                "team": user_team_key(user),
                "scope": "개인 작업공간",
            }
        if root_id == "team_shared":
            return {
                "owner": "팀 공유",
                "team": user_team_key(user),
                "scope": "팀 공유",
            }
        if root_id == "all" and parts:
            team = parts[0]
            owner = "팀 공유" if len(parts) >= 2 and parts[1] == "shared" else (parts[1] if len(parts) >= 2 else "-")
            for member in self.portal.all_users():
                if member.get("username") == owner:
                    owner = member.get("name", owner)
                    break
            return {
                "owner": owner,
                "team": team,
                "scope": "관리자 전체",
            }
        return {
            "owner": "-",
            "team": "-",
            "scope": root.get("label", "작업공간"),
        }
