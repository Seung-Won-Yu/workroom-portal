import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { archiveItem, copyToPersonal, renameItem, shareItem, updateStatus } from "../../api";
import { STATUS_OPTIONS } from "../../constants";
import { ConfirmDialog } from "../ConfirmDialog";
import type { FilePayload } from "../../types";
import { firstPathSegment, shareLabel } from "../../utils";

const PERSONAL_COPY_TARGETS = [
  { value: "research", label: "리서치" },
  { value: "dev", label: "개발 산출물" },
  { value: "summary", label: "요약/보고" },
];

function defaultPersonalCopyTarget(path: string) {
  const first = firstPathSegment(path);
  return PERSONAL_COPY_TARGETS.some((target) => target.value === first) ? first : "research";
}

export function FileDetail({
  csrfToken,
  file,
  onChanged,
  onMoved,
  onArchived,
}: {
  csrfToken: string;
  file: FilePayload;
  onChanged: (message: string) => void;
  onMoved: (root: string, path: string, message: string) => void;
  onArchived: (message: string) => void;
}) {
  const [busy, setBusy] = useState("");
  const [actionError, setActionError] = useState("");
  const [newName, setNewName] = useState(file.name);
  const [previewReady, setPreviewReady] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [copyDialogOpen, setCopyDialogOpen] = useState(false);
  const [copyTarget, setCopyTarget] = useState(defaultPersonalCopyTarget(file.path));
  const shareTarget = file.share_plan?.target || firstPathSegment(file.path) || "research";

  useEffect(() => {
    setNewName(file.name);
    setPreviewReady(false);
    setConfirmDelete(false);
    setCopyDialogOpen(false);
    setCopyTarget(defaultPersonalCopyTarget(file.path));
    const t = window.setTimeout(() => setPreviewReady(true), 80);
    return () => window.clearTimeout(t);
  }, [file.name, file.path]);

  async function runAction<T>(name: string, action: () => Promise<T>, after: (result: T) => void) {
    setBusy(name); setActionError("");
    try {
      const result = await action();
      after(result);
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "작업을 처리하지 못했습니다.");
    } finally {
      setBusy("");
    }
  }

  return (
    <>
      <header className="preview-head">
        <div className="preview-title">
          <h2>{file.name}</h2>
          <div className="preview-subline">
            <p className="crumb">{file.root.label} · {file.path}</p>
            {file.status_label ? <span className={`pill ${file.status}`}><span className="dot" />{file.status_label}</span> : null}
          </div>
        </div>
        <div className="actions">
          <a className="btn sm" href={file.download_url}>
            다운로드
          </a>
          {file.can_copy_to_personal ? (
            <button
              type="button"
              className="btn ink sm"
              disabled={Boolean(busy)}
              onClick={() => setCopyDialogOpen(true)}
            >
              내 작업공간으로 복사
            </button>
          ) : null}
          {file.can_share ? (
            <button
              type="button"
              className="btn ink sm"
              disabled={Boolean(busy)}
              onClick={() => runAction(
                "share",
                () => shareItem(csrfToken, file.root.id, file.path, shareTarget),
                (result) => onMoved(result.root, result.path, "팀 공유공간으로 이동했습니다."),
              )}
            >
              {busy === "share" ? "공유 중" : shareLabel(shareTarget)}
            </button>
          ) : null}
          {file.can_archive ? (
            <button
              type="button"
              className="btn danger sm"
              disabled={Boolean(busy)}
              onClick={() => setConfirmDelete(true)}
            >
              {busy === "archive" ? "삭제 중" : "삭제"}
            </button>
          ) : null}
        </div>
      </header>

      <div className="preview-meta">
        <div className="cell"><small>유형</small><strong>{file.kind_label}</strong></div>
        <div className="cell"><small>상태</small><strong>{file.status_label || "—"}</strong></div>
        <div className="cell"><small>크기</small><strong className="tnum">{file.size_label}</strong></div>
        <div className="cell"><small>수정</small><strong className="tnum">{file.modified}</strong></div>
      </div>
      {actionError ? <p className="err preview-error" role="alert">{actionError}</p> : null}

      <div className="preview-frame">
        {previewReady ? (
          <iframe className="preview-embed" title={`${file.name} 미리보기`} src={file.preview_url} loading="lazy" />
        ) : (
          <div className="preview-loading" role="status">미리보기 준비 중</div>
        )}
      </div>

      <details className="action-panel">
        <summary>검토 후 처리</summary>
        <div className="action-panel-body">
          <form className="rename-form" onSubmit={(event) => {
            event.preventDefault();
            if (!newName.trim() || newName.trim() === file.name) return;
            runAction("rename",
              () => renameItem(csrfToken, file.root.id, file.path, newName.trim()),
              (result) => onMoved(file.root.id, result.path, "이름을 바꿨습니다."),
            );
          }}>
            <label>
              <span>파일명</span>
              <input value={newName} disabled={Boolean(busy)} onChange={(e) => setNewName(e.target.value)} />
            </label>
            <button className="btn ink sm" type="submit" disabled={Boolean(busy) || !newName.trim() || newName.trim() === file.name}>
              {busy === "rename" ? "변경 중" : "이름 변경"}
            </button>
          </form>
          <label>
            <span>검토 상태</span>
            <select
              value={file.status || "active"}
              disabled={Boolean(busy)}
              onChange={(e) => runAction(
                "status",
                () => updateStatus(csrfToken, file.root.id, file.path, e.target.value),
                (result) => onChanged(`상태를 ${result.status_label}(으)로 바꿨습니다.`),
              )}
            >
              {STATUS_OPTIONS.map(([value, label]) => (<option key={value} value={value}>{label}</option>))}
            </select>
          </label>
        </div>
      </details>

      {file.events.length ? (
        <div className="preview-events">
          <h3>최근 기록</h3>
          <ul>
            {file.events.map((ev, idx) => (
              <li key={`${ev.time}-${ev.action}-${idx}`} className={idx === 0 ? "now" : ""}>
                <span />
                <span className="what">{ev.action_label} <em>· {ev.actor}</em></span>
                <time>{ev.time}</time>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {confirmDelete ? (
        <ConfirmDialog
          danger
          title="파일을 삭제할까요?"
          description={file.root.id === "team_shared" ? "팀 공유 목록에서 내려가고, 공유한 본인의 보관함으로 이동합니다. 관리자가 필요할 때 복구할 수 있습니다." : "파일은 보관함으로 이동되며, 관리자가 필요할 때 복구할 수 있습니다."}
          confirmLabel={busy === "archive" ? "삭제 중" : "삭제"}
          cancelLabel="취소"
          busy={busy === "archive"}
          onCancel={() => setConfirmDelete(false)}
          onConfirm={() => runAction(
            "archive",
            () => archiveItem(csrfToken, file.root.id, file.path),
            () => {
              setConfirmDelete(false);
              onArchived(file.root.id === "team_shared" ? "팀 공유에서 내렸습니다. 보관함에서 복구할 수 있습니다." : "삭제 처리했습니다. 보관함에서 복구할 수 있습니다.");
            },
          )}
        />
      ) : null}

      {copyDialogOpen ? (
        <CopyToPersonalDialog
          fileName={file.name}
          target={copyTarget}
          busy={busy === "copy-personal"}
          onTargetChange={setCopyTarget}
          onCancel={() => setCopyDialogOpen(false)}
          onConfirm={() => runAction(
            "copy-personal",
            () => copyToPersonal(csrfToken, file.root.id, file.path, copyTarget),
            (result) => {
              setCopyDialogOpen(false);
              onMoved(result.root, result.path, "내 작업공간으로 복사했습니다.");
            },
          )}
        />
      ) : null}
    </>
  );
}

function CopyToPersonalDialog({
  fileName,
  target,
  busy,
  onTargetChange,
  onCancel,
  onConfirm,
}: {
  fileName: string;
  target: string;
  busy: boolean;
  onTargetChange: (value: string) => void;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const cancelRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    cancelRef.current?.focus();
    function onKeyDown(event: globalThis.KeyboardEvent) {
      if (event.key === "Escape" && !busy) onCancel();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [busy, onCancel]);

  return createPortal(
    <div className="modal-backdrop" role="presentation" onMouseDown={() => { if (!busy) onCancel(); }}>
      <section
        className="confirm-modal copy-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="copy-title"
        aria-describedby="copy-description"
        onMouseDown={(event) => event.stopPropagation()}
      >
        <div className="confirm-icon" aria-hidden="true">↘</div>
        <div className="confirm-copy">
          <h2 id="copy-title">내 작업공간으로 복사</h2>
          <p id="copy-description">{fileName} 원본은 팀 공유에 그대로 두고, 선택한 개인 폴더에 사본을 만듭니다.</p>
          <label className="copy-target-field">
            <span>복사 위치</span>
            <select value={target} disabled={busy} onChange={(event) => onTargetChange(event.target.value)}>
              {PERSONAL_COPY_TARGETS.map((item) => (
                <option key={item.value} value={item.value}>{item.label}</option>
              ))}
            </select>
          </label>
        </div>
        <div className="confirm-actions">
          <button ref={cancelRef} type="button" className="btn" disabled={busy} onClick={onCancel}>
            취소
          </button>
          <button type="button" className="btn ink solid" disabled={busy} onClick={onConfirm}>
            {busy ? "복사 중" : "복사"}
          </button>
        </div>
      </section>
    </div>,
    document.body,
  );
}
