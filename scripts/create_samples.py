#!/usr/bin/env python3
"""미리보기를 확인할 문서 샘플(PDF·Office·Markdown·HTML 등)을 만든다.

PDF와 Office 샘플은 포털의 문서 변환과 같은 LibreOffice로 만든다.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile

from workroom.core.settings import WORKROOM_HOME


OUT = WORKROOM_HOME / "admin" / "portal_preview_tests"

ODF_NAMESPACES = " ".join(
    f'xmlns:{prefix}="urn:oasis:names:tc:opendocument:xmlns:{name}:1.0"'
    for prefix, name in {
        "office": "office",
        "table": "table",
        "text": "text",
        "draw": "drawing",
        "style": "style",
        "svg": "svg-compatible",
    }.items()
)


def html_page(title: str, *paragraphs: str) -> str:
    body = "".join(f"<p>{text}</p>" for text in paragraphs)
    return f'<!doctype html><html lang="ko"><head><meta charset="utf-8"></head><body><h1>{title}</h1>{body}</body></html>'


def spreadsheet(sheets: dict[str, list[list[str | int]]]) -> str:
    def cell(value: str | int) -> str:
        if isinstance(value, int):
            return f'<table:table-cell office:value-type="float" office:value="{value}"><text:p>{value}</text:p></table:table-cell>'
        return f'<table:table-cell office:value-type="string"><text:p>{value}</text:p></table:table-cell>'

    tables = "".join(
        f'<table:table table:name="{name}">'
        + "".join(f"<table:table-row>{''.join(map(cell, row))}</table:table-row>" for row in rows)
        + "</table:table>"
        for name, rows in sheets.items()
    )
    return (
        f'<?xml version="1.0" encoding="UTF-8"?><office:document {ODF_NAMESPACES} office:version="1.3" '
        'office:mimetype="application/vnd.oasis.opendocument.spreadsheet">'
        f"<office:body><office:spreadsheet>{tables}</office:spreadsheet></office:body></office:document>"
    )


def slide(title: str, *paragraphs: str) -> str:
    def frame(y: str, lines: tuple[str, ...]) -> str:
        text = "".join(f"<text:p>{line}</text:p>" for line in lines)
        return (
            f'<draw:frame svg:x="2cm" svg:y="{y}" svg:width="22cm" svg:height="3cm">'
            f"<draw:text-box>{text}</draw:text-box></draw:frame>"
        )

    return (
        f'<?xml version="1.0" encoding="UTF-8"?><office:document {ODF_NAMESPACES} office:version="1.3" '
        'office:mimetype="application/vnd.oasis.opendocument.presentation">'
        '<office:automatic-styles><style:page-layout style:name="page"/></office:automatic-styles>'
        '<office:master-styles><style:master-page style:name="default" style:page-layout-name="page"/></office:master-styles>'
        '<office:body><office:presentation><draw:page draw:name="1" draw:master-page-name="default">'
        f"{frame('2cm', (title,))}{frame('6cm', paragraphs)}"
        "</draw:page></office:presentation></office:body></office:document>"
    )


OFFICE_SAMPLES = {
    "sample-pdf.pdf": (
        ".html",
        html_page("PDF 미리보기 샘플", "포털은 PDF를 페이지 이미지로 변환해서 보여줍니다."),
    ),
    "sample-docx.docx": (
        ".html",
        html_page(
            "DOCX 미리보기 샘플",
            "포털은 Word 문서 안의 텍스트를 추출해서 보여줍니다.",
            "복잡한 서식은 다운로드해서 확인하면 됩니다.",
        ),
    ),
    "sample-xlsx.xlsx": (
        ".fods",
        spreadsheet(
            {
                "업무현황": [
                    ["담당자", "작업", "상태"],
                    ["사용자1", "핵심 루프 조사", "진행중"],
                    ["사용자2", "프로토타입 검토", "대기"],
                ],
                "요약": [["항목", "값"], ["전체 작업", 2], ["완료", 0], ["진행중", 1]],
            }
        ),
    ),
    "sample-pptx.pptx": (
        ".fodp",
        slide(
            "PPTX 미리보기 샘플",
            "LibreOffice 변환으로 슬라이드를 PDF 미리보기로 표시합니다.",
            "원본 파일은 다운로드 버튼으로 받을 수 있습니다.",
        ),
    ),
}


def convert(source: str, source_suffix: str, target: Path) -> None:
    office = shutil.which("soffice") or shutil.which("libreoffice")
    if not office:
        raise SystemExit("문서 샘플을 만들려면 LibreOffice가 필요합니다.")
    with tempfile.TemporaryDirectory(prefix="portal-sample-") as tmp:
        source_path = Path(tmp, target.stem).with_suffix(source_suffix)
        source_path.write_text(source, encoding="utf-8")
        output_format = "docx:MS Word 2007 XML" if target.suffix == ".docx" else target.suffix[1:]
        result = subprocess.run(
            [office, "--headless", "--nologo", "--nofirststartwizard", "--convert-to", output_format, "--outdir", tmp, str(source_path)],
            capture_output=True,
            timeout=90,
            check=False,
        )
        converted = Path(tmp, target.name)
        if not converted.exists():
            raise SystemExit(f"{target.name} 변환 실패: {result.stderr.decode('utf-8', 'replace').strip()}")
        shutil.move(converted, target)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "sample-markdown.md").write_text(
        """# 포털 미리보기 샘플

이 문서는 **Markdown 렌더링**을 확인하기 위한 샘플입니다.

## 지원 확인

- 제목과 문단
- 목록
- `inline code`
- 코드블록
- 체크리스트
- 상대 링크/이미지
- 표
- 링크: [OpenAI](https://openai.com)
- 상대 링크: [CSS 샘플](sample-style.css)
- 상대 이미지:

![포털 다이어그램](sample-diagram.svg)

## 체크리스트

- [x] Markdown 미리보기
- [ ] 작업물 검토

| 형식 | 상태 |
| --- | --- |
| Markdown | 보기 가능 |
| PDF | 브라우저 미리보기 |
| DOCX | 텍스트 추출 |
| XLSX | 첫 시트 표 |

> 인용문도 별도 박스로 표시됩니다.

```python
def hello():
    return "portal"
```
""",
        encoding="utf-8",
    )
    (OUT / "sample-diagram.svg").write_text(
        """<svg xmlns="http://www.w3.org/2000/svg" width="720" height="180" viewBox="0 0 720 180">
  <rect width="720" height="180" rx="14" fill="#f8fafc"/>
  <rect x="36" y="54" width="150" height="72" rx="10" fill="#e8f0ff" stroke="#b8c7f6"/>
  <rect x="286" y="54" width="150" height="72" rx="10" fill="#ecfdf3" stroke="#abefc6"/>
  <rect x="536" y="54" width="150" height="72" rx="10" fill="#fff7ed" stroke="#fed7aa"/>
  <path d="M196 90 H276 M446 90 H526" stroke="#667085" stroke-width="3" stroke-linecap="round"/>
  <text x="111" y="96" text-anchor="middle" font-family="Arial, sans-serif" font-size="18" font-weight="700" fill="#3538cd">Markdown</text>
  <text x="361" y="96" text-anchor="middle" font-family="Arial, sans-serif" font-size="18" font-weight="700" fill="#067647">Preview</text>
  <text x="611" y="96" text-anchor="middle" font-family="Arial, sans-serif" font-size="18" font-weight="700" fill="#b45309">Download</text>
</svg>
""",
        encoding="utf-8",
    )
    (OUT / "sample-code.py").write_text(
        "def add(a, b):\n    return a + b\n\nprint(add(2, 3))\n",
        encoding="utf-8",
    )
    (OUT / "sample-page.html").write_text(
        """<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <title>HTML Preview Sample</title>
  <style>
    body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background: #f8fafc; color: #111827; }
    main { max-width: 760px; margin: 42px auto; padding: 0 24px; }
    section { background: white; border: 1px solid #d8dde6; border-radius: 10px; padding: 28px; }
    h1 { margin: 0 0 12px; font-size: 30px; }
    p { line-height: 1.7; color: #475467; }
    .badge { display: inline-block; margin-top: 12px; padding: 6px 10px; border-radius: 999px; background: #e8f0ff; color: #2563eb; font-weight: 700; }
  </style>
</head>
<body>
  <main>
    <section>
      <h1>HTML 샘플</h1>
      <p>HTML 파일은 포털 안에서 별도 페이지로 이동하지 않고 미리보기 패널에 렌더링됩니다.</p>
      <span class="badge">Preview ready</span>
    </section>
  </main>
</body>
</html>
""",
        encoding="utf-8",
    )
    (OUT / "sample-style.css").write_text(
        "body { font-family: sans-serif; color: #1f2937; }\n.card { border-radius: 8px; }\n",
        encoding="utf-8",
    )
    for filename, (source_suffix, source) in OFFICE_SAMPLES.items():
        convert(source, source_suffix, OUT / filename)
    print(f"samples written: {OUT}")


if __name__ == "__main__":
    main()
