"""미리보기 틀 안에 들어가는 HTML 문서."""
import html

COPY_SCRIPT = """<script>
    document.addEventListener("click", async (event) => {
      const button = event.target.closest("[data-copy-source]");
      if (!button) return;
      const source = document.getElementById(button.dataset.copySource);
      if (!source) return;
      const original = button.textContent;
      try {
        await navigator.clipboard.writeText(source.value);
      } catch (_error) {
        source.focus();
        source.select();
        document.execCommand("copy");
      }
      button.textContent = "복사됨";
      window.setTimeout(() => {
        button.textContent = original;
      }, 1200);
    });
  </script>"""


def preview_page(title: str, body: str) -> bytes:
    return f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <link rel="stylesheet" href="/static/preview.css">
</head>
<body><main>{body}</main>
  {COPY_SCRIPT}
</body>
</html>""".encode("utf-8")
