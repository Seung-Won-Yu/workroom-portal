import { DEFAULT_ADMIN_SEARCH, SORT_OPTIONS, STATUS_OPTIONS, TYPE_OPTIONS } from "../../constants";
import { LoadingState } from "../Feedback";
import type { AdminSearchEntry, AdminSearchFilters, AdminSearchPayload } from "../../types";
import { optionLabel } from "../../utils";

export function AdminSearchPanel({
  search,
  filters,
  onFiltersChange,
}: {
  search: AdminSearchPayload | null;
  filters: AdminSearchFilters;
  onFiltersChange: (filters: AdminSearchFilters) => void;
}) {
  function update(key: keyof AdminSearchFilters, value: string) {
    onFiltersChange({ ...filters, [key]: value });
  }
  const applied = [
    filters.q ? { key: "q" as const, label: `검색: ${filters.q}` } : null,
    filters.owner ? { key: "owner" as const, label: `사용자: ${filters.owner}` } : null,
    filters.team ? { key: "team" as const, label: `팀: ${filters.team}` } : null,
    filters.scope ? { key: "scope" as const, label: `공간: ${filters.scope}` } : null,
    filters.type ? { key: "type" as const, label: `유형: ${optionLabel(TYPE_OPTIONS, filters.type)}` } : null,
    filters.status ? { key: "status" as const, label: `상태: ${optionLabel(STATUS_OPTIONS, filters.status)}` } : null,
    filters.sort !== DEFAULT_ADMIN_SEARCH.sort ? { key: "sort" as const, label: `정렬: ${optionLabel(SORT_OPTIONS, filters.sort)}` } : null,
  ].filter(Boolean) as Array<{ key: keyof AdminSearchFilters; label: string }>;

  return (
    <>
      <div className="page-head">
        <div>
          <p className="eyebrow">관리자</p>
          <h1>전체 산출물 검색</h1>
          <p className="sub">웹 에이전트와 사용자가 만든 산출물을 팀, 사용자, 상태, 유형으로 찾습니다.</p>
        </div>
      </div>
      <div className="card" style={{ padding: 0 }}>
        <div className="filter-bar">
          <label>
            <span>검색</span>
            <input value={filters.q} type="search" placeholder="파일명, 경로, 사용자" onChange={(e) => update("q", e.target.value)} />
          </label>
          <label>
            <span>사용자</span>
            <select value={filters.owner} onChange={(e) => update("owner", e.target.value)}>
              <option value="">전체 사용자</option>
              {search?.users.map((u) => (<option key={u.username} value={u.username}>{u.name} ({u.username})</option>))}
            </select>
          </label>
          <label>
            <span>팀</span>
            <select value={filters.team} onChange={(e) => update("team", e.target.value)}>
              <option value="">전체 팀</option>
              {search?.teams.map((t) => (<option key={t} value={t}>{t}</option>))}
            </select>
          </label>
          <label>
            <span>공간</span>
            <select value={filters.scope} onChange={(e) => update("scope", e.target.value)}>
              <option value="">전체 공간</option>
              <option value="개인 작업공간">개인 작업공간</option>
              <option value="팀 공유">팀 공유</option>
            </select>
          </label>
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
          <button className="btn reset" onClick={() => onFiltersChange(DEFAULT_ADMIN_SEARCH)}>초기화</button>
        </div>
        {applied.length ? (
          <div className="applied-chips" style={{ borderBottom: "1px solid var(--line)" }}>
            {applied.map((item) => (
              <span key={item.key} className="chip">
                {item.label}
                <button type="button" onClick={() => update(item.key, DEFAULT_ADMIN_SEARCH[item.key])}>×</button>
              </span>
            ))}
            <button type="button" className="chip reset" onClick={() => onFiltersChange(DEFAULT_ADMIN_SEARCH)}>모두 해제</button>
          </div>
        ) : null}
        {search ? (
          <>
            <div className="stats-strip">
              <strong className="tnum">검색 결과 {search.total.toLocaleString()}개</strong>
              <span>표시 {search.entries.length.toLocaleString()}개</span>
              <span>스캔 {search.scanned.toLocaleString()}개</span>
              {search.truncated ? <span>스캔 제한 도달</span> : null}
            </div>
            <AdminSearchTable entries={search.entries} />
          </>
        ) : (
          <LoadingState />
        )}
      </div>
    </>
  );
}

function AdminSearchTable({ entries }: { entries: AdminSearchEntry[] }) {
  if (entries.length === 0) {
    return (
      <div className="empty-state" role="status">
        <h2>조건에 맞는 산출물이 없습니다.</h2>
        <p>검색어, 사용자, 팀, 상태를 조정해보세요.</p>
      </div>
    );
  }
  return (
    <div className="table-wrap">
      <table className="data">
        <thead>
          <tr>
            <th>산출물</th>
            <th>소유 / 공간</th>
            <th>유형</th>
            <th>상태</th>
            <th>크기</th>
            <th>수정일</th>
            <th>작업</th>
          </tr>
        </thead>
        <tbody>
          {entries.map((entry) => (
            <tr key={entry.path}>
              <td>
                <div style={{ display: "grid", gridTemplateColumns: "28px 1fr", gap: 10, alignItems: "center" }}>
                  <span className="kind-token" style={{ width: 28, height: 28 }}>{entry.kind_token}</span>
                  <div style={{ minWidth: 0 }}>
                    <strong className="ellipsis">{entry.name}</strong>
                    <small>{entry.path}</small>
                  </div>
                </div>
              </td>
              <td>
                <strong>{entry.owner}</strong>
                <small>{entry.team} · {entry.scope}</small>
              </td>
              <td>{entry.kind_label}</td>
              <td>{entry.status_label ? <span className={`pill ${entry.status}`}><span className="dot" />{entry.status_label}</span> : "—"}</td>
              <td className="tnum">{entry.size_label}</td>
              <td className="tnum">{entry.modified}</td>
              <td className="actions">
                <a className="btn sm ghost" href={entry.view_url}>보기</a>
                <a className="btn sm ghost" href={entry.folder_url}>폴더</a>
                <a className="btn sm" href={entry.download_url}>다운로드</a>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
