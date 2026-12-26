

export function fileNameFromPath(path: string) {
  return path.split("/").filter(Boolean).pop() || path || "산출물";
}

function extensionFromPath(path: string) {
  const name = fileNameFromPath(path);
  const index = name.lastIndexOf(".");
  return index >= 0 ? name.slice(index + 1).toLowerCase() : "";
}

export function outputKind(path: string) {
  const ext = extensionFromPath(path);
  if (["md", "markdown", "txt"].includes(ext)) return { label: ext === "txt" ? "TXT" : "MD", kind: "doc", previewable: true };
  if (["json", "csv", "html", "htm", "js", "ts", "tsx", "jsx", "py", "yml", "yaml"].includes(ext)) return { label: ext.toUpperCase(), kind: "code", previewable: true };
  if (["png", "jpg", "jpeg", "gif", "svg", "webp"].includes(ext)) return { label: "IMG", kind: "image", previewable: true };
  if (ext === "pdf") return { label: "PDF", kind: "doc", previewable: true };
  if (["zip", "tar", "gz", "7z"].includes(ext)) return { label: "ZIP", kind: "archive", previewable: false };
  return { label: ext ? ext.toUpperCase().slice(0, 4) : "FILE", kind: "doc", previewable: false };
}

export function portalAssetUrl(pathname: "/preview" | "/download", root: string, path: string) {
  const params = new URLSearchParams({ root, path });
  return `${pathname}?${params.toString()}`;
}
