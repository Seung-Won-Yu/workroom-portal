import { SHARE_TARGETS } from "../../constants";
import type { FolderPayload, RootInfo } from "../../types";
import { firstPathSegment } from "../../utils";

type FolderText = { title: string; description: string; shared: string; chat: string };

const FOLDER_TEXTS: Record<string, FolderText> = {
  research: {
    title: "리서치",
    description: "조사 자료와 수집 파일",
    shared: "팀원이 함께 보는 조사 자료와 수집 파일",
    chat: "리서치봇과 대화",
  },
  dev: {
    title: "개발 산출물",
    description: "코드, 스크립트, 자동화 결과",
    shared: "팀원이 함께 보는 코드, 스크립트, 자동화 결과",
    chat: "개발봇과 대화",
  },
  summary: {
    title: "요약·보고",
    description: "요약본과 보고 자료",
    shared: "팀원이 함께 보는 요약본과 보고 자료",
    chat: "요약봇과 대화",
  },
  admin: {
    title: "Adminbot",
    description: "Hermes 운영, 웹 권한, 봇 설정 점검",
    shared: "",
    chat: "Adminbot과 대화",
  },
  handoff: { title: "", description: "", shared: "팀원이 함께 보는 인수인계 자료", chat: "" },
};

function folderText(folder: FolderPayload | null): FolderText | undefined {
  return FOLDER_TEXTS[firstPathSegment(folder?.path || "")];
}

export function workspaceTitle(activeRoot: RootInfo, folder: FolderPayload | null) {
  if (activeRoot.id === "team_shared") {
    const first = firstPathSegment(folder?.path || "");
    return SHARE_TARGETS.find(([value]) => value === first)?.[1] || activeRoot.label;
  }
  if (activeRoot.id !== "personal") return activeRoot.label;
  return folderText(folder)?.title || "내 작업공간";
}

export function workspaceDescription(folder: FolderPayload | null) {
  return folderText(folder)?.description || "에이전트가 만든 파일";
}

export function teamSharedDescription(path: string) {
  return FOLDER_TEXTS[firstPathSegment(path)]?.shared || "개인 작업공간에서 팀 공유로 이동한 산출물";
}

export function conversationTabLabel(folder: FolderPayload | null) {
  return folderText(folder)?.chat || "에이전트와 대화";
}
