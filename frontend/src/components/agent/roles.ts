import type { AgentJobsPayload, FilePayload, FolderPayload } from "../../types";
import { firstPathSegment } from "../../utils";

export const FALLBACK_AGENT_ROLES: AgentJobsPayload["roles"] = [
  {
    role: "research",
    label: "리서치 요청",
    profile: "researchbot",
    description: "자료 조사와 비교",
    folder: "research",
    placeholder: "예: 이 주제의 자료를 조사하고 결론, 근거, 출처, 다음 액션으로 정리해줘.",
    output_hint: "짧은 질문은 대화로 답하고, 조사 요청은 리서치 문서로 저장합니다.",
    templates: ["이 주제에 대해 핵심 결론, 비교표, 출처, 다음 액션을 정리해줘."],
  },
  {
    role: "dev",
    label: "개발 요청",
    profile: "devbot",
    description: "구현과 테스트",
    folder: "dev",
    placeholder: "예: 선택한 참고자료를 기준으로 구현 계획과 필요한 코드, 테스트 방법을 만들어줘.",
    output_hint: "짧은 질문은 대화로 답하고, 구현 요청은 개발 산출물로 저장합니다.",
    templates: ["구현 범위를 작게 나누고 필요한 코드와 실행 방법을 만들어줘."],
  },
  {
    role: "summary",
    label: "요약/보고 요청",
    profile: "summarybot",
    description: "정리와 보고서",
    folder: "summary",
    placeholder: "예: 참고자료를 1페이지 보고서와 액션아이템으로 정리해줘.",
    output_hint: "짧은 질문은 대화로 답하고, 정리 요청은 요약 보고서로 저장합니다.",
    templates: ["핵심 요약, 결정사항, 액션아이템, 리스크를 정리해줘."],
  },
  {
    role: "admin",
    label: "Adminbot 요청",
    profile: "adminbot",
    description: "Hermes 운영과 권한 점검",
    folder: "admin",
    placeholder: "예: Hermes 봇 역할, 웹 계정 권한, 개인 작업공간 흐름을 점검하고 운영 변경안을 정리해줘.",
    output_hint: "짧은 질문은 대화로 답하고, 운영 요청은 관리자 점검 문서로 저장합니다.",
    templates: ["현재 포털과 Hermes 봇 운영 흐름을 점검하고, 권한/개인 작업공간/폴더 기준으로 개선안을 정리해줘."],
  },
];

export function agentDisplayName(role: AgentJobsPayload["roles"][number] | undefined) {
  if (!role) return "에이전트";
  if (role.role === "research") return "리서치봇";
  if (role.role === "dev") return "개발봇";
  if (role.role === "summary") return "요약봇";
  if (role.role === "admin") return "Adminbot";
  return role.label.replace(" 요청", "봇");
}

export function suggestedRole(folder: FolderPayload | null, file: FilePayload | null) {
  const first = firstPathSegment(file?.path || folder?.path || "");
  if (first === "dev" || first === "research" || first === "summary" || first === "admin") return first;
  return "research";
}
