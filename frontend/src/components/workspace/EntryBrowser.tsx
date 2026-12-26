import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { uploadFile } from "../../api";
import { DEFAULT_FILTERS, SORT_OPTIONS, STATUS_OPTIONS, TYPE_OPTIONS } from "../../constants";
import type { FolderEntry, FolderFilters, FolderPayload } from "../../types";
import { kindClass, optionLabel } from "../../utils";

export function FilterBar({
  filters,
  entryCount,
  onFiltersChange,
}: {
  filters: FolderFilters;
  entryCount: number;
  onFiltersChange: (filters: FolderFilters) => void;
}) {
  const [open, setOpen] = useState(false);
  function update(key: keyof FolderFilters, value: string) {
    onFiltersChange({ ...filters, [key]: value });
  }
  const active = filters.type || filters.status || (filters.sort && filters.sort !== DEFAULT_FILTERS.sort);
  const applied = [
    filters.q ? { key: "q" as const, label: `검색: ${filters.q}` } : null,
    filters.type ? { key: "type" as const, label: `유형: ${optionLabel(TYPE_OPTIONS, filters.type)}` } : null,
    filters.status ? { key: "status" as const, label: `상태: ${optionLabel(STATUS_OPTIONS, filters.status)}` } : null,
    filters.sort !== DEFAULT_FILTERS.sort ? { key: "sort" as const, label: `정렬: ${optionLabel(SORT_OPTIONS, filters.sort)}` } : null,
  ].filter(Boolean) as Array<{ key: keyof FolderFilters; label: string }>;

  return (
    <>
      <div className="list-toolbar">
        <label className="search">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
            <circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" />
          </svg>
          <input type="search" placeholder="이 폴더 안에서 검색" value={filters.q} onChange={(e) => update("q", e.target.value)} />
        </label>
        <button className={`filter-toggle ${open || active ? "active" : ""}`} onClick={() => setOpen((v) => !v)}>
          필터
        </button>
        <span className="count tnum">{entryCount.toLocaleString()}개</span>
      </div>
      {open ? (
        <div className="list-filters">
          <label>
            <span>유형</span>
            <select value={filters.type} onChange={(e) => update("type", e.target.value)}>
              {TYPE_OPTIONS.map(([value, label]) => (<option key={value} value={value}>{label}</option>))}
            </select>
          </label>
          <label>
            <span>상태</span>
            <select value={filters.status} onChange={(e) => update("status", e.target.value)}>
              <option value="">전체 상태</option>
              {STATUS_OPTIONS.map(([value, label]) => (<option key={value} value={value}>{label}</option>))}
            </select>
          </label>
          <label>
            <span>정렬</span>
            <select value={filters.sort} onChange={(e) => update("sort", e.target.value)}>
              {SORT_OPTIONS.map(([value, label]) => (<option key={value} value={value}>{label}</option>))}
            </select>
          </label>
        </div>
      ) : null}
      {applied.length ? (
        <div className="applied-chips" aria-label="적용된 필터">
          {applied.map((item) => (
            <span key={item.key} className="chip">
              {item.label}
              <button type="button" onClick={() => update(item.key, DEFAULT_FILTERS[item.key])}>×</button>
            </span>
          ))}
          <button type="button" className="chip reset" onClick={() => onFiltersChange(DEFAULT_FILTERS)}>모두 해제</button>
        </div>
      ) : null}
    </>
  );
}

export function UploadAction({
  csrfToken,
  folder,
  onUploaded,
}: {
  csrfToken: string;
  folder: FolderPayload;
  onUploaded: (path: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  async function uploadSelected(event: ChangeEvent<HTMLInputElement>) {
    const file = event.currentTarget.files?.[0];
    if (!file) return;
    setBusy(true); setMessage("");
    try {
      const result = await uploadFile(csrfToken, folder.root.id, folder.path, file);
      onUploaded(result.path);
      event.currentTarget.value = "";
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "업로드하지 못했습니다.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <span className="upload-action">
      <label className={`btn primary ${busy ? "busy" : ""}`}>
        <span aria-hidden="true">+</span>
        <span>{busy ? "업로드 중" : "업로드"}</span>
        <input name="file" type="file" disabled={busy} onChange={uploadSelected} />
      </label>
      {message ? <span className="err upload-action-error" role="alert">{message}</span> : null}
    </span>
  );
}

export function EntryBrowser({
  entries,
  selectedPath,
  totalCount,
  hasMore,
  onLoadMore,
  loadingMore,
  onOpenFolder,
  onOpenFile,
  emptyText,
}: {
  entries: FolderEntry[];
  selectedPath: string;
  totalCount: number;
  hasMore: boolean;
  onLoadMore: () => void;
  loadingMore: boolean;
  onOpenFolder: (path: string) => void;
  onOpenFile: (path: string) => void;
  emptyText?: string;
}) {
  const selectedRef = useRef<HTMLButtonElement | null>(null);
  useEffect(() => {
    selectedRef.current?.scrollIntoView({ block: "nearest" });
  }, [selectedPath]);

  if (entries.length === 0) {
    return (
      <div className="empty-state" role="status">
        <h2>표시할 산출물이 없습니다.</h2>
        <p>{emptyText || "웹에서 에이전트에게 요청하거나 직접 업로드하면 여기에 표시됩니다."}</p>
      </div>
    );
  }

  const hiddenCount = Math.max(totalCount - entries.length, 0);

  return (
    <div className="entry-list">
      <div className="entry-list-head">
        <span />
        <span>이름</span>
        <span>상태</span>
      </div>
      {entries.map((entry) => {
        const isSelected = !entry.is_dir && entry.path === selectedPath;
        const details = [
          entry.kind_label,
          entry.modified,
          entry.is_dir ? null : entry.size_label,
        ].filter(Boolean).join(" · ");
        return (
          <button
            key={entry.path}
            ref={isSelected ? selectedRef : undefined}
            type="button"
            className={`entry ${isSelected ? "selected" : ""}`}
            aria-current={isSelected ? "true" : undefined}
            onClick={() => (entry.is_dir ? onOpenFolder(entry.path) : onOpenFile(entry.path))}
          >
            <span className={`kind-token ${kindClass(entry.kind)}`}>{entry.kind_token}</span>
            <span className="name">
              <strong>{entry.name}</strong>
              <small>{details}</small>
            </span>
            <span className="meta-cell status-cell">
              {entry.status_label ? (
                <span className={`pill ${entry.status}`}><span className="dot" />{entry.status_label}</span>
              ) : "—"}
            </span>
          </button>
        );
      })}
      {hiddenCount ? (
        <button type="button" className="load-more" onClick={onLoadMore} disabled={!hasMore || loadingMore}>
          {loadingMore ? "불러오는 중" : `${Math.min(60, hiddenCount).toLocaleString()}개 더 보기`}
        </button>
      ) : null}
    </div>
  );
}
