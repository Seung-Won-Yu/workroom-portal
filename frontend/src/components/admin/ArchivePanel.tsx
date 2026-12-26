import { useState } from "react";
import { purgeArchiveItem, purgeOldArchiveItems, restoreArchiveItem } from "../../api";
import { ConfirmDialog } from "../ConfirmDialog";
import { LoadingState } from "../Feedback";
import type { AdminArchiveEntry, AdminArchivePayload } from "../../types";

export function AdminArchivePanel({
  csrfToken,
  archive,
  onRestored,
}: {
  csrfToken: string;
  archive: AdminArchivePayload | null;
  onRestored: (message: string) => void;
}) {
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [restoreTarget, setRestoreTarget] = useState<AdminArchiveEntry | null>(null);
  const [purgeTarget, setPurgeTarget] = useState<AdminArchiveEntry | null>(null);
  const [purgeOldOpen, setPurgeOldOpen] = useState(false);
  const [ageFilter, setAgeFilter] = useState("all");
  const archiveEntries = archive ? filterArchiveEntries(archive.entries, ageFilter) : [];
  const stale30Count = archive ? filterArchiveEntries(archive.entries, "30").length : 0;

  async function restore(entry: AdminArchiveEntry) {
    setBusy(`restore:${entry.owner}:${entry.archive_path}`);
    setError("");
    try {
      await restoreArchiveItem(csrfToken, entry.owner, entry.archive_path);
      onRestored(`${entry.name} 항목을 복구했습니다.`);
      setRestoreTarget(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "복구하지 못했습니다.");
    } finally {
      setBusy("");
    }
  }

  async function purge(entry: AdminArchiveEntry) {
    setBusy(`purge:${entry.owner}:${entry.archive_path}`);
    setError("");
    try {
      await purgeArchiveItem(csrfToken, entry.owner, entry.archive_path);
      onRestored(`${entry.name} 항목을 보관함에서 영구 삭제했습니다.`);
      setPurgeTarget(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "영구 삭제하지 못했습니다.");
    } finally {
      setBusy("");
    }
  }

  async function purgeOld() {
    setBusy("purge-old");
    setError("");
    try {
      const result = await purgeOldArchiveItems(csrfToken, 30);
      setPurgeOldOpen(false);
      onRestored(`30일 이상 보관 항목 ${result.purged.toLocaleString()}개를 영구 삭제했습니다. 회수 용량: ${result.reclaimed_label}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "오래된 보관 항목을 삭제하지 못했습니다.");
    } finally {
      setBusy("");
    }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <p className="eyebrow">관리자</p>
          <h1>보관함</h1>
          <p className="sub">사용자가 보관함으로 이동한 산출물을 확인하고 원래 위치로 복구합니다.</p>
        </div>
      </div>
      <div className="card" style={{ padding: 0 }}>
        {error ? <div className="error-state" role="alert" style={{ margin: 0, borderRadius: 0 }}>{error}</div> : null}
        {archive ? (
          <>
            <div className="stats-strip">
              <strong className="tnum">보관 항목 {archive.total.toLocaleString()}개</strong>
              <span>보관 용량 {archive.total_bytes_label}</span>
              <span>30일 이상 {stale30Count.toLocaleString()}개</span>
              <span>최대 표시 {archive.limit.toLocaleString()}개</span>
            </div>
            <div className={`archive-policy-strip ${stale30Count ? "warn" : "ok"}`}>
              <div>
                <strong>30일 보관 정책</strong>
                <span>{stale30Count ? `30일 이상 보관된 항목 ${stale30Count.toLocaleString()}개를 검토하세요.` : "30일 이상 오래된 보관 항목이 없습니다."}</span>
              </div>
              <div className="archive-policy-actions">
                <button type="button" className="btn sm ghost" onClick={() => setAgeFilter("30")}>30일 이상 보기</button>
                {stale30Count ? <button type="button" className="btn sm danger" onClick={() => setPurgeOldOpen(true)}>30일 이상 영구삭제</button> : null}
              </div>
            </div>
            <div className="archive-control-row">
              <div className="archive-owner-strip" aria-label="사용자별 보관함 용량">
                {archive.owners.slice(0, 4).map((owner) => (
                  <span key={owner.owner}>
                    <strong>{owner.owner_name}</strong> {owner.count.toLocaleString()}개 · {owner.bytes_label}
                  </span>
                ))}
              </div>
              <div className="archive-age-filter" aria-label="보관 기간 필터">
                <button className={ageFilter === "all" ? "active" : ""} type="button" onClick={() => setAgeFilter("all")}>전체</button>
                <button className={ageFilter === "30" ? "active" : ""} type="button" onClick={() => setAgeFilter("30")}>30일+</button>
                <button className={ageFilter === "60" ? "active" : ""} type="button" onClick={() => setAgeFilter("60")}>60일+</button>
                <button className={ageFilter === "90" ? "active" : ""} type="button" onClick={() => setAgeFilter("90")}>90일+</button>
              </div>
            </div>
            <AdminArchiveTable entries={archiveEntries} busy={busy} onRestore={setRestoreTarget} onPurge={setPurgeTarget} />
          </>
        ) : (
          <LoadingState />
        )}
      </div>
      {restoreTarget ? (
        <ConfirmDialog
          title="보관 항목을 복구할까요?"
          description={`${restoreTarget.name} 항목을 원래 위치로 복구합니다. 같은 이름이 있으면 안전한 새 이름으로 복구됩니다.`}
          confirmLabel={busy ? "복구 중" : "복구"}
          cancelLabel="취소"
          busy={Boolean(busy)}
          onCancel={() => setRestoreTarget(null)}
          onConfirm={() => restore(restoreTarget)}
        />
      ) : null}
      {purgeTarget ? (
        <ConfirmDialog
          title="보관 항목을 영구 삭제할까요?"
          description={`${purgeTarget.name} 항목을 보관함에서 완전히 삭제합니다. 소유자: ${purgeTarget.owner_name}, 원래 위치: ${purgeTarget.original_path}. 이 작업은 되돌릴 수 없습니다.`}
          confirmLabel={busy ? "삭제 중" : "영구 삭제"}
          cancelLabel="취소"
          busy={Boolean(busy)}
          danger
          onCancel={() => setPurgeTarget(null)}
          onConfirm={() => purge(purgeTarget)}
        />
      ) : null}
      {purgeOldOpen ? (
        <ConfirmDialog
          title="30일 이상 보관 항목을 모두 삭제할까요?"
          description={`현재 표시 기준 30일 이상 보관된 항목 ${stale30Count.toLocaleString()}개가 대상입니다. 보관함 용량 관리를 위한 영구 삭제이며 작업 후 복구할 수 없습니다.`}
          confirmLabel={busy ? "삭제 중" : "영구 삭제"}
          cancelLabel="취소"
          busy={Boolean(busy)}
          danger
          onCancel={() => setPurgeOldOpen(false)}
          onConfirm={purgeOld}
        />
      ) : null}
    </>
  );
}

function filterArchiveEntries(entries: AdminArchiveEntry[], ageFilter: string) {
  if (ageFilter === "all") return entries;
  const minDays = Number(ageFilter);
  const cutoff = Date.now() - minDays * 24 * 60 * 60 * 1000;
  return entries.filter((entry) => {
    const archivedAt = Date.parse(entry.archived_at.replace(" ", "T"));
    return Number.isFinite(archivedAt) && archivedAt <= cutoff;
  });
}

function AdminArchiveTable({
  entries,
  busy,
  onRestore,
  onPurge,
}: {
  entries: AdminArchiveEntry[];
  busy: string;
  onRestore: (entry: AdminArchiveEntry) => void;
  onPurge: (entry: AdminArchiveEntry) => void;
}) {
  if (entries.length === 0) {
    return (
      <div className="empty-state" role="status">
        <h2>복구할 보관 항목이 없습니다.</h2>
        <p>사용자가 보관함으로 이동한 항목이 생기면 여기에 표시됩니다.</p>
      </div>
    );
  }
  return (
    <div className="table-wrap">
      <table className="data">
        <thead>
          <tr>
            <th>소유자</th>
            <th>유형</th>
            <th>원래 위치</th>
            <th>크기</th>
            <th>보관일</th>
            <th>작업</th>
          </tr>
        </thead>
        <tbody>
          {entries.map((entry) => {
            const restoreKey = `restore:${entry.owner}:${entry.archive_path}`;
            const purgeKey = `purge:${entry.owner}:${entry.archive_path}`;
            return (
              <tr key={`${entry.owner}:${entry.archive_path}`}>
                <td className="actions">
                  <strong>{entry.owner_name}</strong>
                  <small>{entry.team}</small>
                </td>
                <td>{entry.kind_label}</td>
                <td>
                  <strong className="ellipsis">{entry.name}</strong>
                  <small>{entry.original_path}</small>
                </td>
                <td className="tnum">{entry.size_label}</td>
                <td>
                  <strong className="tnum">{entry.archived_at}</strong>
                  <small>처리: {entry.actor}</small>
                </td>
                <td>
                  <button className="btn sm ink" type="button" disabled={Boolean(busy)} onClick={() => onRestore(entry)}>
                    {busy === restoreKey ? "복구 중" : "복구"}
                  </button>
                  <button className="btn sm danger" type="button" disabled={Boolean(busy)} onClick={() => onPurge(entry)}>
                    {busy === purgeKey ? "삭제 중" : "영구 삭제"}
                  </button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
