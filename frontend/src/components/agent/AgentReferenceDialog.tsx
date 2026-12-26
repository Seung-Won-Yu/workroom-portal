import { useEffect, useMemo, useState } from "react";
import { FileText, FolderOpen } from "lucide-react";
import { fetchFolder } from "../../api";
import { ModalFrame } from "../ConfirmDialog";
import { LoadingState } from "../Feedback";
import { agentReferenceSources, referenceKey, sourceForReferences } from "./references";
import type { AgentReference, ReferenceSource } from "./references";
import type { FolderEntry, FolderPayload, RootInfo } from "../../types";
import { kindClass, parentPath } from "../../utils";

const MAX_AGENT_REFERENCES = 5;

export function ReferenceChipList({
  references,
  disabled = false,
  onRemove,
}: {
  references: AgentReference[];
  disabled?: boolean;
  onRemove: (reference: AgentReference) => void;
}) {
  return (
    <div className="reference-chip-list" aria-label="선택한 참고자료">
      {references.map((reference) => (
        <span className="reference-chip" key={referenceKey(reference)}>
          <FileText size={13} />
          <span>{reference.label}</span>
          <button
            type="button"
            onClick={() => onRemove(reference)}
            disabled={disabled}
            aria-label={`${reference.label} 참고자료 해제`}
          >
            ×
          </button>
        </span>
      ))}
    </div>
  );
}

export function AgentReferenceDialog({
  roots,
  selectedReferences,
  onClose,
  onApply,
}: {
  roots: RootInfo[];
  selectedReferences: AgentReference[];
  onClose: () => void;
  onApply: (references: AgentReference[]) => void;
}) {
  const sources = useMemo(() => agentReferenceSources(roots), [roots]);
  const initialSource = sourceForReferences(sources, selectedReferences);
  const [sourceId, setSourceId] = useState(initialSource?.id || "");
  const activeSource = sources.find((source) => source.id === sourceId) || sources[0];
  const [currentPath, setCurrentPath] = useState(activeSource?.basePath || "");
  const [query, setQuery] = useState("");
  const [folder, setFolder] = useState<FolderPayload | null>(null);
  const [draftReferences, setDraftReferences] = useState<AgentReference[]>(selectedReferences);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [selectionError, setSelectionError] = useState("");
  const canGoUp = Boolean(activeSource && currentPath && currentPath !== activeSource.basePath);

  useEffect(() => {
    if (!activeSource) return;
    setCurrentPath(activeSource.basePath);
    setQuery("");
  }, [activeSource?.id]);

  useEffect(() => {
    if (!activeSource) return;
    const controller = new AbortController();
    setLoading(true);
    setError("");
    fetchFolder(
      activeSource.root,
      currentPath,
      { q: query, type: "", status: "", sort: "modified" },
      { limit: 100 },
      controller.signal,
    ).then((payload) => {
      setFolder(payload);
    }).catch((err: Error) => {
      if (controller.signal.aborted) return;
      setFolder(null);
      setError(err.message || "참고자료 목록을 불러오지 못했습니다.");
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false);
    });
    return () => controller.abort();
  }, [activeSource?.root, activeSource?.id, currentPath, query]);

  function selectSource(nextSource: ReferenceSource) {
    setSourceId(nextSource.id);
    setCurrentPath(nextSource.basePath);
    setQuery("");
  }

  function openParent() {
    if (!activeSource || !canGoUp) return;
    const next = parentPath(currentPath);
    setCurrentPath(next && next.startsWith(activeSource.basePath) ? next : activeSource.basePath);
  }

  function referenceLabel(entry: FolderEntry) {
    if (!activeSource) return entry.name;
    return `${activeSource.label} · ${entry.name}`;
  }

  function toggleReference(entry: FolderEntry) {
    if (!activeSource || entry.is_dir) return;
    const nextReference = { root: activeSource.root, path: entry.path, label: referenceLabel(entry) };
    const key = referenceKey(nextReference);
    setSelectionError("");
    if (draftReferences.some((item) => referenceKey(item) === key)) {
      setDraftReferences((current) => current.filter((item) => referenceKey(item) !== key));
      return;
    }
    if (draftReferences.length >= MAX_AGENT_REFERENCES) {
      setSelectionError(`참고자료는 최대 ${MAX_AGENT_REFERENCES}개까지 선택할 수 있습니다.`);
      return;
    }
    setDraftReferences((current) => [...current, nextReference]);
  }

  return (
    <ModalFrame onClose={onClose} labelledBy="agent-reference-title">
      <div className="reference-dialog">
        <div className="dialog-head">
          <div>
            <p className="eyebrow">참고자료</p>
            <h2 id="agent-reference-title">봇이 참고할 파일 선택</h2>
            <p className="sub">내 개인 산출물과 우리 팀 공유공간 안의 파일만 최대 {MAX_AGENT_REFERENCES}개까지 선택할 수 있습니다.</p>
          </div>
          <button type="button" className="icon-button" onClick={onClose} aria-label="닫기">×</button>
        </div>

        <div className="reference-sources" role="tablist" aria-label="참고자료 위치">
          {sources.map((source) => (
            <button
              type="button"
              key={source.id}
              className={source.id === activeSource?.id ? "active" : ""}
              onClick={() => selectSource(source)}
            >
              <strong>{source.label}</strong>
              <span>{source.description}</span>
            </button>
          ))}
        </div>

        {activeSource ? (
          <>
            <div className="reference-toolbar">
              <button type="button" className="btn sm" onClick={openParent} disabled={!canGoUp}>상위 폴더</button>
              <label className="reference-search">
                <span>검색</span>
                <input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="파일명 검색" />
              </label>
            </div>
            <div className="reference-path">
              <FolderOpen size={14} />
              <span>{activeSource.label} / {currentPath || "전체"}</span>
            </div>
            <div className="reference-list" aria-busy={loading}>
              {loading ? <LoadingState /> : null}
              {!loading && error ? <p className="err" role="alert">{error}</p> : null}
              {!loading && !error && folder?.entries.length ? folder.entries.map((entry) => (
                <button
                  type="button"
                  key={entry.path}
                  className={`reference-row ${entry.is_dir ? "folder" : "file"} ${draftReferences.some((item) => item.root === activeSource.root && item.path === entry.path) ? "selected" : ""}`}
                  onClick={() => {
                    if (entry.is_dir) {
                      setCurrentPath(entry.path);
                      setQuery("");
                      return;
                    }
                    toggleReference(entry);
                  }}
                >
                  <span className={`kind-token ${entry.is_dir ? "folder" : kindClass(entry.kind)}`}>{entry.is_dir ? "DIR" : entry.kind_token}</span>
                  <span className="info">
                    <strong>{entry.name}</strong>
                    <small>{entry.is_dir ? "폴더 열기" : `${entry.kind_label} · ${entry.modified}`}</small>
                  </span>
                  <span className="action">{entry.is_dir ? "열기" : draftReferences.some((item) => item.root === activeSource.root && item.path === entry.path) ? "해제" : "추가"}</span>
                </button>
              )) : null}
              {!loading && !error && folder && !folder.entries.length ? (
                <div className="reference-empty">선택할 파일이 없습니다.</div>
              ) : null}
            </div>
          </>
        ) : (
          <div className="reference-empty">참고자료를 선택할 수 있는 작업공간이 없습니다.</div>
        )}

        <div className="reference-selected">
          <strong>{draftReferences.length}/{MAX_AGENT_REFERENCES}개 선택됨</strong>
          {draftReferences.length ? (
            <ReferenceChipList
              references={draftReferences}
              onRemove={(target) => setDraftReferences((current) => current.filter((item) => referenceKey(item) !== referenceKey(target)))}
            />
          ) : (
            <span className="hint">선택된 참고자료가 없습니다.</span>
          )}
        </div>
        {selectionError ? <p className="err" role="alert">{selectionError}</p> : null}
        <div className="dialog-actions">
          <button type="button" className="btn" onClick={() => onApply([])}>참고 안 함</button>
          <button type="button" className="btn" onClick={onClose}>취소</button>
          <button type="button" className="btn ink" onClick={() => onApply(draftReferences)}>선택 완료</button>
        </div>
      </div>
    </ModalFrame>
  );
}
