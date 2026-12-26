import { useState } from "react";
import { createAgentJob } from "../../api";
import { ModalFrame } from "../ConfirmDialog";
import { AgentReferenceDialog, ReferenceChipList } from "./AgentReferenceDialog";
import { referenceKey, referencesFromFile } from "./references";
import type { AgentReference } from "./references";
import { FALLBACK_AGENT_ROLES, suggestedRole } from "./roles";
import type { AgentJobsPayload, FilePayload, FolderPayload, RootInfo } from "../../types";

export function AgentRequestDialog({
  csrfToken,
  folder,
  file,
  roots,
  roles,
  onClose,
  onCreated,
}: {
  csrfToken: string;
  folder: FolderPayload | null;
  file: FilePayload | null;
  roots: RootInfo[];
  roles: AgentJobsPayload["roles"];
  onClose: () => void;
  onCreated: (message: string) => void;
}) {
  const [role, setRole] = useState(suggestedRole(folder, file));
  const [prompt, setPrompt] = useState("");
  const [references, setReferences] = useState<AgentReference[]>(() => referencesFromFile(file));
  const [referencePickerOpen, setReferencePickerOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const availableRoles = roles.length ? roles : FALLBACK_AGENT_ROLES;
  const selectedRole = availableRoles.find((item) => item.role === role) || availableRoles[0];
  const roleTemplates = selectedRole?.templates || [];

  function applyTemplate(template: string) {
    setPrompt((current) => {
      const trimmed = current.trim();
      return trimmed ? `${trimmed}\n\n${template}` : template;
    });
    setError("");
  }

  async function submit() {
    if (!prompt.trim()) {
      setError("요청 내용을 입력해주세요.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await createAgentJob(
        csrfToken,
        role,
        prompt.trim(),
        references.map((reference) => ({ root: reference.root, path: reference.path })),
      );
      onCreated("봇 요청을 큐에 등록했습니다.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "봇 요청을 만들지 못했습니다.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <ModalFrame onClose={onClose} labelledBy="agent-request-title">
      <div className="agent-dialog">
        <div className="dialog-head">
          <div>
            <p className="eyebrow">Hermes Agent</p>
            <h2 id="agent-request-title">봇에게 작업 요청</h2>
            <p className="sub">요청은 현재 사용자 작업공간에서 실행되고, 결과 파일은 해당 봇 폴더에 저장됩니다.</p>
          </div>
          <button type="button" className="icon-button" onClick={onClose} aria-label="닫기">×</button>
        </div>
        <label className="field">
          <span>작업 종류</span>
          <select value={role} onChange={(event) => setRole(event.target.value)} disabled={busy}>
            {availableRoles.map((item) => (
              <option key={item.role} value={item.role}>{item.label} · {item.profile}</option>
            ))}
          </select>
        </label>
        {selectedRole ? (
          <div className="role-help">
            <strong>{selectedRole.description}</strong>
            <span>{selectedRole.output_hint}</span>
          </div>
        ) : null}
        {roleTemplates.length ? (
          <div className="template-row" aria-label="요청 예시">
            {roleTemplates.map((template, index) => (
              <button type="button" className="template-chip" key={`${selectedRole.role}-${index}`} onClick={() => applyTemplate(template)} disabled={busy}>
                예시 {index + 1}
              </button>
            ))}
          </div>
        ) : null}
        <label className="field">
          <span>요청 내용</span>
          <textarea
            value={prompt}
            onChange={(event) => setPrompt(event.target.value)}
            disabled={busy}
            rows={7}
            placeholder={selectedRole?.placeholder || "예: 이 자료를 기준으로 핵심 내용과 다음 개발 액션을 정리해줘."}
          />
        </label>
        <div className="dialog-reference">
          {references.length ? (
            <ReferenceChipList
              references={references}
              disabled={busy}
              onRemove={(target) => setReferences((current) => current.filter((item) => referenceKey(item) !== referenceKey(target)))}
            />
          ) : (
            <span className="hint">참고자료 없이 요청합니다.</span>
          )}
          <button type="button" className="btn sm" onClick={() => setReferencePickerOpen(true)} disabled={busy}>참고자료 선택</button>
        </div>
        {error ? <p className="err" role="alert">{error}</p> : null}
        <div className="dialog-actions">
          <button type="button" className="btn" onClick={onClose} disabled={busy}>취소</button>
          <button type="button" className="btn ink" onClick={submit} disabled={busy}>{busy ? "등록 중" : "요청 등록"}</button>
        </div>
        {referencePickerOpen ? (
          <AgentReferenceDialog
            roots={roots}
            selectedReferences={references}
            onClose={() => setReferencePickerOpen(false)}
            onApply={(nextReferences) => {
              setReferences(nextReferences);
              setReferencePickerOpen(false);
            }}
          />
        ) : null}
      </div>
    </ModalFrame>
  );
}
