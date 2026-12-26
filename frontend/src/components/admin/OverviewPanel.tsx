import type { AdminActivityPayload, AdminArchivePayload, AdminSearchPayload, AdminSummaryPayload } from "../../types";

export function AdminOverviewPanel({
  summary,
  search,
  activity,
  archive,
  onOpenSearch,
  onOpenActivity,
  onOpenArchive,
  onOpenUserReport,
  onOpenAdminbot,
}: {
  summary: AdminSummaryPayload | null;
  search: AdminSearchPayload | null;
  activity: AdminActivityPayload | null;
  archive: AdminArchivePayload | null;
  onOpenSearch: () => void;
  onOpenActivity: () => void;
  onOpenArchive: () => void;
  onOpenUserReport: (username?: string) => void;
  onOpenAdminbot: () => void;
}) {
  const latestEvent = summary?.recent_events[0];
  const recentOutputs = search?.entries.slice(0, 6) || [];
  const recentActivity = activity?.entries.slice(0, 6) || [];
  const memberSummaries = summary?.member_summaries?.slice(0, 5) || [];
  const deniedCount = activity?.summary.denied || 0;
  const archiveCount = archive?.total || 0;
  const activeMemberCount = summary?.active_member_count ?? summary?.member_count ?? 0;
  const disabledMemberCount = summary?.disabled_member_count ?? 0;

  return (
    <>
      <div className="page-head">
        <div>
          <p className="eyebrow">관리자</p>
          <h1>대시보드</h1>
          <p className="sub">팀 전체 산출물, 작업 흐름, 보관함 상태를 한 화면에서 점검합니다.</p>
        </div>
        <div className="actions">
          <button className="btn" onClick={onOpenSearch}>산출물 검색</button>
          <button className="btn ink" onClick={onOpenActivity}>작업 기록 열기</button>
        </div>
      </div>

      <div className="kpi-grid">
        <Kpi label="팀" value={summary ? summary.team_count.toLocaleString() : "—"} detail={summary?.teams.slice(0, 3).join(", ") || ""} />
        <Kpi
          label="구성원"
          value={summary ? `${activeMemberCount.toLocaleString()}명` : "—"}
          detail={summary ? `비활성 ${disabledMemberCount.toLocaleString()}명` : "활성 사용자"}
          tone={disabledMemberCount ? "warn" : undefined}
        />
        <Kpi label="전체 산출물" value={search ? search.total.toLocaleString() : "—"} detail={search?.truncated ? "스캔 제한 도달" : "검색 인덱스 기준"} />
        <Kpi label="보관함" value={archive ? archive.total.toLocaleString() : "—"} detail="복구 가능한 항목" tone={archive?.total ? "warn" : undefined} />
        <Kpi label="권한 차단" value={activity ? activity.summary.denied.toLocaleString() : "—"} detail={activity ? `전체 ${activity.summary.total.toLocaleString()}건` : "로딩 중"} tone={activity?.summary.denied ? "warn" : undefined} />
      </div>

      <div className="priority-strip">
        <strong>오늘 점검 항목</strong>
        {deniedCount ? <span className="alarm alert">권한 차단 {deniedCount.toLocaleString()}건</span> : <span className="alarm ok">권한 차단 없음</span>}
        {archiveCount ? <span className="alarm warn">보관함 {archiveCount.toLocaleString()}개</span> : <span className="alarm ok">보관함 정상</span>}
        {latestEvent ? <span className="alarm">최근: {latestEvent.action_label} · {latestEvent.actor}</span> : null}
      </div>

      <AdminOpsGuide
        outputTotal={search?.total || 0}
        deniedCount={deniedCount}
        archiveCount={archiveCount}
        latestEvent={latestEvent}
        onOpenSearch={onOpenSearch}
        onOpenActivity={onOpenActivity}
        onOpenArchive={onOpenArchive}
        onOpenUserReport={onOpenUserReport}
        onOpenAdminbot={onOpenAdminbot}
      />

      <div className="card admin-member-card">
        <div className="card-head">
          <h2>사용자 용량 상위</h2>
          <button className="btn ghost sm" onClick={() => onOpenUserReport()}>사용자 관리 →</button>
        </div>
        <div className="member-rank-list">
          {memberSummaries.length ? memberSummaries.map((member) => (
            <button key={member.username} type="button" className="member-rank-row" onClick={() => onOpenUserReport(member.username)}>
              <span>
                <strong>{member.name}</strong>
                <small>{member.username} · {member.team}{member.disabled ? " · 비활성" : ""}</small>
              </span>
              <span className="member-rank-metric">
                <strong>{member.bytes_label}</strong>
                <small>{member.files.toLocaleString()}개 · {member.last_activity}</small>
              </span>
            </button>
          )) : <p style={{ padding: 18, margin: 0, color: "var(--muted)" }}>사용자 용량 정보가 없습니다.</p>}
        </div>
      </div>

      <div className="dash-row">
        <div className="card">
          <div className="card-head">
            <h2>최근 작업 기록</h2>
            <button className="btn ghost sm" onClick={onOpenActivity}>전체 보기 →</button>
          </div>
          <div className="timeline">
            {recentActivity.length ? recentActivity.map((e, i) => (
              <div key={i} className={`timeline-item ${e.status !== "ok" ? "alert" : ""}`}>
                <div className="avatar">{(e.actor_name || e.actor || "?").charAt(0)}</div>
                <div className="what">
                  <strong>{e.action_label}</strong>
                  <small>{e.actor_name || e.actor} · {e.team || "-"}</small>
                  <span className="path">{e.path || e.reason || "-"}</span>
                </div>
                <time>{e.time}</time>
              </div>
            )) : <p style={{ padding: 18, margin: 0, color: "var(--muted)" }}>최근 작업 기록이 없습니다.</p>}
          </div>
        </div>
        <div className="card">
          <div className="card-head">
            <h2>최근 산출물</h2>
            <button className="btn ghost sm" onClick={onOpenSearch}>검색 열기 →</button>
          </div>
          <div className="recent-files">
            {recentOutputs.length ? recentOutputs.map((entry) => (
              <div key={entry.path} className="recent-file">
                <span className="kind-token">{entry.kind_token}</span>
                <div className="meta">
                  <strong>{entry.name}</strong>
                  <small>{entry.owner} · {entry.team} · <span className="tnum">{entry.size_label}</span></small>
                </div>
                {entry.status_label ? <span className={`pill ${entry.status}`}><span className="dot" />{entry.status_label}</span> : <span />}
              </div>
            )) : <p style={{ padding: 18, margin: 0, color: "var(--muted)" }}>표시할 산출물이 없습니다.</p>}
          </div>
        </div>
      </div>
    </>
  );
}

function AdminOpsGuide({
  outputTotal,
  deniedCount,
  archiveCount,
  latestEvent,
  onOpenSearch,
  onOpenActivity,
  onOpenArchive,
  onOpenUserReport,
  onOpenAdminbot,
}: {
  outputTotal: number;
  deniedCount: number;
  archiveCount: number;
  latestEvent?: AdminSummaryPayload["recent_events"][number];
  onOpenSearch: () => void;
  onOpenActivity: () => void;
  onOpenArchive: () => void;
  onOpenUserReport: (username?: string) => void;
  onOpenAdminbot: () => void;
}) {
  return (
    <section className="admin-ops" aria-label="관리자 운영 흐름">
      <div className="ops-head">
        <div>
          <p className="eyebrow">운영 흐름</p>
          <h2>관리자는 여기서 팀 산출물 상태를 정리합니다.</h2>
        </div>
        <button type="button" className="btn ink" onClick={onOpenAdminbot}>Adminbot 점검 요청</button>
      </div>
      <div className="ops-grid">
        <button type="button" className="ops-card" onClick={onOpenSearch}>
          <span className="ops-step">1</span>
          <strong>산출물 검토</strong>
          <small>전체 {outputTotal.toLocaleString()}개 중 소유자, 팀 공유 위치, 검토 상태를 확인합니다.</small>
        </button>
        <button type="button" className={`ops-card ${deniedCount ? "alert" : ""}`} onClick={onOpenActivity}>
          <span className="ops-step">2</span>
          <strong>이상 기록 확인</strong>
          <small>{deniedCount ? `권한 차단 ${deniedCount.toLocaleString()}건을 우선 확인하세요.` : "차단/실패 기록이 없으면 최근 작업 흐름만 훑습니다."}</small>
        </button>
        <button type="button" className={`ops-card ${archiveCount ? "warn" : ""}`} onClick={onOpenArchive}>
          <span className="ops-step">3</span>
          <strong>보관함 관리</strong>
          <small>{archiveCount ? `복구 가능한 보관 항목 ${archiveCount.toLocaleString()}개가 있습니다.` : "삭제 요청 파일은 보관함으로 이동되어 복구할 수 있습니다."}</small>
        </button>
        <button type="button" className="ops-card" onClick={() => onOpenUserReport()}>
          <span className="ops-step">4</span>
          <strong>사용자별 점검</strong>
          <small>개인 작업공간, 팀 공유, 최근 활동을 사용자 단위로 확인합니다.</small>
        </button>
      </div>
      <div className="ops-note">
        <strong>최근 신호</strong>
        <span>{latestEvent ? `${latestEvent.action_label} · ${latestEvent.actor} · ${latestEvent.time}` : "아직 최근 작업 기록이 없습니다."}</span>
      </div>
    </section>
  );
}

function Kpi({ label, value, detail, tone }: { label: string; value: string; detail?: string; tone?: "warn" }) {
  return (
    <div className={`kpi ${tone || ""}`}>
      <small>{label}</small>
      <strong className="tnum">{value}</strong>
      {detail ? <span className="delta">{detail}</span> : null}
    </div>
  );
}
