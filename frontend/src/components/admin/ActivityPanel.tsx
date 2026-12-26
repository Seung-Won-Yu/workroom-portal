import { useState } from "react";
import { cleanupAdminActivity } from "../../api";
import { DEFAULT_ADMIN_ACTIVITY } from "../../constants";
import { ConfirmDialog } from "../ConfirmDialog";
import { LoadingState } from "../Feedback";
import type { AdminActivityEntry, AdminActivityFilters, AdminActivityPayload } from "../../types";

export function AdminActivityPanel({
  csrfToken,
  activity,
  filters,
  onFiltersChange,
  onCleaned,
}: {
  csrfToken: string;
  activity: AdminActivityPayload | null;
  filters: AdminActivityFilters;
  onFiltersChange: (filters: AdminActivityFilters) => void;
  onCleaned: (message: string) => void;
}) {
  const [cleanupConfirmOpen, setCleanupConfirmOpen] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  function update(key: keyof AdminActivityFilters, value: string) {
    onFiltersChange({ ...filters, [key]: value });
  }

  async function cleanActivity() {
    setBusy("cleanup");
    setError("");
    try {
      const result = await cleanupAdminActivity(csrfToken);
      setCleanupConfirmOpen(false);
      onCleaned(`작업 기록에서 차단/테스트성 노이즈 ${result.removed.toLocaleString()}건을 정리했습니다.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "작업 기록을 정리하지 못했습니다.");
    } finally {
      setBusy("");
    }
  }
  const applied = [
    filters.actor ? { key: "actor" as const, label: `사용자: ${filters.actor}` } : null,
    filters.action ? { key: "action" as const, label: `작업: ${activity?.actions.find((item) => item.value === filters.action)?.label || filters.action}` } : null,
    filters.team ? { key: "team" as const, label: `팀: ${filters.team}` } : null,
    filters.q ? { key: "q" as const, label: `검색: ${filters.q}` } : null,
  ].filter(Boolean) as Array<{ key: keyof AdminActivityFilters; label: string }>;
  const quickActions = [
    ["portal_user_created", "계정 생성"],
    ["portal_password_reset", "비밀번호 초기화"],
    ["portal_user_disabled", "비활성화"],
    ["portal_user_enabled", "활성화"],
    ["archive_purged", "영구 삭제"],
    ["permission_denied", "권한 차단"],
  ] as const;

  return (
    <>
      <div className="page-head">
        <div>
          <p className="eyebrow">관리자</p>
          <h1>작업 기록</h1>
          <p className="sub">기본값은 업로드·상태 변경·팀 공유·보관·실패/차단 기록을 보여줍니다.</p>
        </div>
        <div className="actions">
          <button className="btn" type="button" disabled={!activity?.entries.length} onClick={() => activity && exportActivityCsv(activity.entries)}>CSV 내보내기</button>
          <button className="btn danger" type="button" onClick={() => setCleanupConfirmOpen(true)}>차단 로그 정리</button>
        </div>
      </div>
      <div className="card" style={{ padding: 0 }}>
        {error ? <div className="error-state" role="alert" style={{ margin: 0, borderRadius: 0 }}>{error}</div> : null}
        <div className="filter-bar" style={{ gridTemplateColumns: "minmax(220px,1fr) repeat(3, minmax(160px,.7fr)) auto" }}>
          <label>
            <span>검색</span>
            <input value={filters.q} type="search" placeholder="파일명, 경로, 사유" onChange={(e) => update("q", e.target.value)} />
          </label>
          <label>
            <span>사용자</span>
            <select value={filters.actor} onChange={(e) => update("actor", e.target.value)}>
              <option value="">전체 사용자</option>
              {activity?.users.map((u) => (<option key={u.username} value={u.username}>{u.name} ({u.username})</option>))}
            </select>
          </label>
          <label>
            <span>작업</span>
            <select value={filters.action} onChange={(e) => update("action", e.target.value)}>
              <option value="">전체 작업</option>
              {activity?.actions.map((a) => (<option key={a.value} value={a.value}>{a.label}</option>))}
            </select>
          </label>
          <label>
            <span>팀</span>
            <select value={filters.team} onChange={(e) => update("team", e.target.value)}>
              <option value="">전체 팀</option>
              {activity?.teams.map((t) => (<option key={t} value={t}>{t}</option>))}
            </select>
          </label>
          <button className="btn reset" onClick={() => onFiltersChange(DEFAULT_ADMIN_ACTIVITY)}>초기화</button>
        </div>
        <div className="quick-filter-row" aria-label="관리자 빠른 작업 필터">
          <span>빠른 필터</span>
          {quickActions.map(([value, label]) => (
            <button
              key={value}
              type="button"
              className={filters.action === value ? "active" : ""}
              onClick={() => update("action", filters.action === value ? "" : value)}
            >
              {label}
            </button>
          ))}
        </div>
        {applied.length ? (
          <div className="applied-chips" style={{ borderBottom: "1px solid var(--line)" }}>
            {applied.map((item) => (
              <span key={item.key} className="chip">
                {item.label}
                <button type="button" onClick={() => update(item.key, DEFAULT_ADMIN_ACTIVITY[item.key])}>×</button>
              </span>
            ))}
            <button type="button" className="chip reset" onClick={() => onFiltersChange(DEFAULT_ADMIN_ACTIVITY)}>모두 해제</button>
          </div>
        ) : null}
        {activity ? (
          <>
            <div className="stats-strip">
              <strong className="tnum">검색 결과 {activity.summary.total.toLocaleString()}건</strong>
              <span>권한 차단 {activity.summary.denied.toLocaleString()}건</span>
              <span>최근: {activity.summary.latest}</span>
              <span>{activity.limit_note}</span>
            </div>
            <AdminActivityTable entries={activity.entries} />
          </>
        ) : (
          <LoadingState />
        )}
      </div>
      {cleanupConfirmOpen ? (
        <ConfirmDialog
          title="관리자 로그를 정리할까요?"
          description="권한 차단, CSRF 차단, 로그인 실패, selftest 같은 운영 노이즈를 백업 후 정리합니다. 업로드, 다운로드, 계정 생성, 보관/복구 기록은 유지됩니다."
          confirmLabel={busy ? "정리 중" : "정리"}
          cancelLabel="취소"
          busy={Boolean(busy)}
          danger
          onCancel={() => setCleanupConfirmOpen(false)}
          onConfirm={cleanActivity}
        />
      ) : null}
    </>
  );
}

function exportActivityCsv(entries: AdminActivityEntry[]) {
  const headers = ["시간", "작업", "사용자", "아이디", "팀", "상태", "대상", "상세"];
  const rows = entries.map((entry) => [
    entry.time,
    entry.action_label,
    entry.actor_name,
    entry.actor,
    entry.team,
    entry.status,
    entry.path,
    entry.reason || entry.file_status_label,
  ]);
  const csv = [headers, ...rows]
    .map((row) => row.map((cell) => `"${String(cell || "").replaceAll('"', '""')}"`).join(","))
    .join("\n");
  const blob = new Blob([`\ufeff${csv}`], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `workroom-admin-activity-${new Date().toISOString().slice(0, 10)}.csv`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

function AdminActivityTable({ entries }: { entries: AdminActivityEntry[] }) {
  if (entries.length === 0) {
    return (
      <div className="empty-state" role="status">
        <h2>조건에 맞는 작업 기록이 없습니다.</h2>
        <p>사용자, 작업 종류, 팀 또는 검색어를 조정해보세요.</p>
      </div>
    );
  }
  return (
    <div className="table-wrap">
      <table className="data">
        <thead>
          <tr>
            <th>시간</th>
            <th>작업</th>
            <th>사용자</th>
            <th>팀</th>
            <th>상태</th>
            <th>대상</th>
            <th>상세</th>
          </tr>
        </thead>
        <tbody>
          {entries.map((entry, idx) => (
            <tr key={`${entry.time}-${entry.action}-${entry.path}-${idx}`}>
              <td className="tnum">{entry.time}</td>
              <td><strong>{entry.action_label}</strong></td>
              <td>
                <strong>{entry.actor_name || entry.actor || "—"}</strong>
                <small>{entry.actor}</small>
              </td>
              <td>{entry.team || "—"}</td>
              <td>{entry.status === "ok" ? <span className="pill shared"><span className="dot" />정상</span> : <span className="pill revision"><span className="dot" />{entry.status}</span>}</td>
              <td>
                <strong className="ellipsis">{entry.path || "—"}</strong>
                <small>{entry.root_label}</small>
              </td>
              <td>{entry.reason || entry.file_status_label || "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
