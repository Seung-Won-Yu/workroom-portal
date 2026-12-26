import { SHARE_TARGETS } from "./constants";

export function parentPath(path: string) {
  const parts = path.split("/").filter(Boolean);
  parts.pop();
  return parts.join("/");
}

export function firstPathSegment(path: string) {
  return path.split("/").filter(Boolean)[0] || "";
}

export function shareLabel(target: string) {
  const option = SHARE_TARGETS.find(([value]) => value === target);
  return option ? `${option[1]}로 이동` : "팀 공유공간으로 이동";
}

/** 파일 종류를 아이콘 색으로 바꾼다. */
export function kindClass(kind: string): string {
  if (["image", "img", "png", "jpg", "jpeg", "gif", "svg", "webp"].includes(kind)) return "image";
  if (["code", "py", "ts", "tsx", "js", "jsx", "html", "json", "yaml", "yml"].includes(kind)) return "code";
  if (["document", "doc", "docx", "pdf", "md", "txt", "csv", "xlsx"].includes(kind)) return "doc";
  if (["video", "mp4", "mov", "webm"].includes(kind)) return "video";
  if (["archive", "zip", "tar", "gz"].includes(kind)) return "archive";
  if (kind === "folder") return "folder";
  return "";
}

export function optionLabel(options: readonly (readonly [string, string])[], value: string) {
  return options.find(([item]) => item === value)?.[1] || value;
}
