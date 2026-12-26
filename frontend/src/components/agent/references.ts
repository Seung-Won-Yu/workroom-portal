import type { FilePayload, RootInfo } from "../../types";
import { firstPathSegment } from "../../utils";

const AGENT_REFERENCE_FOLDERS = [
  { value: "research", label: "내 리서치" },
  { value: "dev", label: "내 개발 산출물" },
  { value: "summary", label: "내 요약·보고" },
] as const;

export type AgentReference = {
  root: string;
  path: string;
  label: string;
};

export type ReferenceSource = {
  id: string;
  root: string;
  basePath: string;
  label: string;
  description: string;
};

export function agentReferenceSources(roots: RootInfo[]): ReferenceSource[] {
  const sources: ReferenceSource[] = [];
  if (roots.some((root) => root.id === "personal")) {
    AGENT_REFERENCE_FOLDERS.forEach((folder) => {
      sources.push({
        id: `personal:${folder.value}`,
        root: "personal",
        basePath: folder.value,
        label: folder.label,
        description: "내 개인 작업공간",
      });
    });
  }
  if (roots.some((root) => root.id === "team_shared")) {
    sources.push({
      id: "team_shared:",
      root: "team_shared",
      basePath: "",
      label: "팀 공유",
      description: "같은 팀원과 공유된 자료",
    });
  }
  return sources;
}

export function referenceKey(reference: Pick<AgentReference, "root" | "path">) {
  return `${reference.root}:${reference.path}`;
}

export function sourceForReferences(sources: ReferenceSource[], references: AgentReference[]) {
  const reference = references[0];
  if (!reference) return sources[0];
  return sources.find((source) => (
    source.root === reference.root
    && (!source.basePath || reference.path === source.basePath || reference.path.startsWith(`${source.basePath}/`))
  )) || sources[0];
}

export function referencesFromFile(file: FilePayload | null): AgentReference[] {
  if (!file) return [];
  if (file.root.id === "team_shared") {
    return [{ root: file.root.id, path: file.path, label: `팀 공유 · ${file.name}` }];
  }
  if (file.root.id !== "personal") return [];
  const first = firstPathSegment(file.path);
  const folder = AGENT_REFERENCE_FOLDERS.find((item) => item.value === first);
  if (!folder) return [];
  return [{ root: file.root.id, path: file.path, label: `${folder.label} · ${file.name}` }];
}
