import { useState, type FormEvent } from "react";
import { createPortalUser, resetPortalUserPassword, setPortalUserDisabled } from "../../api";
import { LoadingState } from "../Feedback";
import type { AdminUserPayload } from "../../types";

type AdminUserOption = { username: string; name: string; team: string; disabled?: boolean };

export function AdminUserPanel({
  report,
  selectedUsername,
  users,
  csrfToken,
  onSelectUser,
  onOpenActivity,
  onUserChanged,
}: {
  report: AdminUserPayload | null;
  selectedUsername: string;
  users: AdminUserOption[];
  csrfToken: string;
  onSelectUser: (username: string) => void;
  onOpenActivity: (username: string) => void;
  onUserChanged: (message: string, username?: string) => void;
}) {
  const teams = Array.from(new Set(users.map((u) => u.team).filter(Boolean))).sort();
  const [newUsername, setNewUsername] = useState("");
  const [newName, setNewName] = useState("");
  const [newTeam, setNewTeam] = useState("");
  const [customTeam, setCustomTeam] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [issuedPassword, setIssuedPassword] = useState<{ title: string; username: string; password: string } | null>(null);
  const [copyState, setCopyState] = useState("");
  const credentialPassword = report?.credentials.password
    ? {
      title: `${report.credentials.name} 발급 정보`,
      username: report.credentials.username,
      password: report.credentials.password,
      source: "stored" as const,
    }
    : null;
  const visiblePassword = issuedPassword ? { ...issuedPassword, source: "issued" as const } : credentialPassword;

  async function handleCreateUser(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const team = (customTeam.trim() || newTeam || teams[0] || "").toLowerCase();
    if (!team) {
      setError("팀을 먼저 선택하세요.");
      return;
    }
    setError("");
    setBusy("create");
    try {
      const result = await createPortalUser(csrfToken, newUsername.trim(), newName.trim(), team);
      setIssuedPassword({ title: "신규 계정 임시 비밀번호", username: result.user.username, password: result.password });
      setCopyState("");
      setNewUsername("");
      setNewName("");
      setNewTeam(team);
      setCustomTeam("");
      onUserChanged(`${result.user.name} 계정을 만들었습니다.`, result.user.username);
    } catch (err) {
      setError(err instanceof Error ? err.message : "계정을 만들지 못했습니다.");
    } finally {
      setBusy("");
    }
  }

  async function handleResetPassword(username: string) {
    setError("");
    setBusy("reset");
    try {
      const result = await resetPortalUserPassword(csrfToken, username);
      setIssuedPassword({ title: "초기화된 임시 비밀번호", username: result.username, password: result.password });
      setCopyState("");
      onUserChanged("비밀번호를 초기화했습니다.", username);
    } catch (err) {
      setError(err instanceof Error ? err.message : "비밀번호를 초기화하지 못했습니다.");
    } finally {
      setBusy("");
    }
  }

  async function handleToggleDisabled(username: string, disabled: boolean) {
    setError("");
    setBusy(disabled ? "disable" : "enable");
    try {
      const result = await setPortalUserDisabled(csrfToken, username, disabled);
      onUserChanged(result.user.disabled ? "계정을 비활성화했습니다." : "계정을 활성화했습니다.", username);
    } catch (err) {
      setError(err instanceof Error ? err.message : "계정 상태를 변경하지 못했습니다.");
    } finally {
      setBusy("");
    }
  }

  function copyVisiblePassword() {
    if (!visiblePassword) return;
    if (!navigator.clipboard) {
      setCopyState("직접 선택해서 복사하세요.");
      return;
    }
    navigator.clipboard.writeText(visiblePassword.password)
      .then(() => {
        setCopyState("복사됨");
        window.setTimeout(() => setCopyState(""), 1800);
      })
      .catch(() => setCopyState("복사 실패"));
  }

  return (
    <>
      <div className="page-head">
        <div>
          <p className="eyebrow">관리자</p>
          <h1>사용자 관리</h1>
          <p className="sub">계정 발급, 임시 비밀번호 초기화, 계정 비활성화는 관리자만 수행합니다.</p>
        </div>
        <div className="actions">
          <select
            value={selectedUsername}
            onChange={(e) => onSelectUser(e.target.value)}
            style={{ height: 34, borderRadius: 10, border: "1px solid var(--line)", background: "var(--surface)", padding: "0 10px", minWidth: 220, fontSize: 13 }}
          >
            <option value="">사용자 선택</option>
            {users.map((u) => (<option key={u.username} value={u.username}>{u.disabled ? "[비활성] " : ""}{u.name} ({u.username}) · {u.team}</option>))}
          </select>
        </div>
      </div>
      <div className="account-admin-grid">
        <form className="card account-form" onSubmit={handleCreateUser}>
          <div>
            <p className="eyebrow">계정 발급</p>
            <h2>관리자 전용 계정 만들기</h2>
            <p className="sub">사용자는 직접 계정을 만들 수 없습니다. 팀을 선택하면 개인 작업공간과 dev/research/summary 폴더가 자동 생성됩니다.</p>
          </div>
          <div className="account-policy" aria-label="계정 운영 기준">
            <div>
              <strong>관리자 발급</strong>
              <span>계정 생성과 초기화는 admin만 처리합니다.</span>
            </div>
            <div>
              <strong>1:1 전달</strong>
              <span>임시 비밀번호는 자동 발송되지 않으며 사용자 본인에게만 전달합니다.</span>
            </div>
            <div>
              <strong>첫 로그인 변경</strong>
              <span>발급/초기화된 비밀번호로 로그인하면 새 비밀번호 설정이 필요합니다.</span>
            </div>
          </div>
          <div className="account-form-fields">
            <label>
              <span>아이디</span>
              <input value={newUsername} onChange={(e) => setNewUsername(e.target.value)} placeholder="예: intern01" autoComplete="off" />
            </label>
            <label>
              <span>이름</span>
              <input value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="예: 홍길동" autoComplete="off" />
            </label>
            <label>
              <span>팀</span>
              <select value={newTeam || teams[0] || ""} onChange={(e) => setNewTeam(e.target.value)}>
                {teams.length ? teams.map((team) => <option key={team} value={team}>{team}</option>) : <option value="">팀 없음</option>}
              </select>
            </label>
            <label>
              <span>새 팀명</span>
              <input value={customTeam} onChange={(e) => setCustomTeam(e.target.value)} placeholder="선택 입력: new_team" autoComplete="off" />
            </label>
          </div>
          {error ? <p className="form-error">{error}</p> : null}
          <div className="account-form-actions">
            <button type="submit" className="btn ink" disabled={busy === "create"}>{busy === "create" ? "생성 중" : "계정 생성"}</button>
          </div>
        </form>
        <div className="card issued-password">
          <p className="eyebrow">아이디 / 비밀번호</p>
          {visiblePassword ? (
            <>
              <h2>{visiblePassword.title}</h2>
              <p className="sub">
                {visiblePassword.source === "issued"
                  ? `${visiblePassword.username} 사용자 본인에게만 안전하게 전달하세요. 기존 비밀번호는 즉시 무효화되고, 로그인 후 새 비밀번호 설정 화면이 열립니다.`
                  : "관리자가 발급한 비밀번호 기록입니다. 사용자가 직접 새 비밀번호로 변경하면 더 이상 표시되지 않습니다."}
              </p>
              <div className="credential-row">
                <span>아이디</span>
                <strong>{visiblePassword.username}</strong>
              </div>
              <div className="issued-password-row">
                <input value={visiblePassword.password} readOnly aria-label="발급 비밀번호" />
                <button type="button" className="btn" onClick={copyVisiblePassword}>{copyState === "복사됨" ? "복사됨" : "복사"}</button>
              </div>
              {copyState ? <span className="copy-feedback" role="status">{copyState}</span> : null}
            </>
          ) : report?.credentials.status === "changed" ? (
            <>
              <h2>사용자가 직접 변경했습니다.</h2>
              <p className="sub">현재 비밀번호는 관리자 화면에 표시하지 않습니다. 필요하면 비밀번호 초기화로 새 임시 비밀번호를 발급하세요.</p>
              <div className="credential-row">
                <span>아이디</span>
                <strong>{report.credentials.username}</strong>
              </div>
              <span className="credential-status">{report.credentials.status_label}</span>
            </>
          ) : (
            <>
              <h2>{selectedUsername ? "비밀번호 기록이 없습니다." : "발급 후 여기에 표시됩니다."}</h2>
              <p className="sub">{selectedUsername ? "선택한 사용자에게 새 임시 비밀번호가 필요하면 초기화하세요." : "생성 또는 초기화 직후 한 번 확인하고 사용자 본인에게만 전달하세요. 자동 발송은 되지 않습니다."}</p>
            </>
          )}
        </div>
      </div>
      <div className="card" style={{ padding: 0 }}>
        {!selectedUsername ? (
          <div className="empty-state" role="status">
            <h2>사용자를 선택하세요.</h2>
            <p>사용자별 작업 현황과 최근 산출물을 볼 수 있습니다.</p>
          </div>
        ) : !report ? (
          <LoadingState />
        ) : (
          <AdminUserReport
            report={report}
            busy={busy}
            onOpenActivity={onOpenActivity}
            onResetPassword={() => handleResetPassword(report.user.username)}
            onToggleDisabled={() => handleToggleDisabled(report.user.username, !report.user.disabled)}
          />
        )}
      </div>
    </>
  );
}

function AdminUserReport({
  report,
  busy,
  onOpenActivity,
  onResetPassword,
  onToggleDisabled,
}: {
  report: AdminUserPayload;
  busy: string;
  onOpenActivity: (u: string) => void;
  onResetPassword: () => void;
  onToggleDisabled: () => void;
}) {
  const recentFiles = report.recent_files.slice(0, 5);
  const recentEvents = report.recent_events.slice(0, 5);
  const hiddenFiles = Math.max(report.recent_files.length - recentFiles.length, 0);
  const hiddenEvents = Math.max(report.recent_events.length - recentEvents.length, 0);
  return (
    <>
      <div className="user-card">
        <div className="avatar">{report.user.name.slice(0, 1)}</div>
        <div className="who">
          <h2>{report.user.name} <span style={{ color: "var(--muted)", fontSize: 14, fontWeight: 500, marginLeft: 6 }}>@{report.user.username}</span></h2>
          <p>{report.user.team}</p>
        </div>
        <div className="meta">
          {report.user.disabled ? <span className="pill danger">비활성</span> : <span className="pill shared">활성</span>}
          <span className="pill ink">개인 파일 {report.personal.files}개</span>
          <span className="pill shared">팀 공유 {report.shared.files}개</span>
          <button className="btn sm" onClick={() => onOpenActivity(report.user.username)}>이 사용자 기록</button>
        </div>
      </div>
      <div className="user-report-actions">
        <a className="btn sm" href={report.personal.url}>개인 폴더 열기</a>
        <a className="btn sm" href={report.shared.url}>공유 폴더 열기</a>
        <button className="btn sm ink" type="button" onClick={() => onOpenActivity(report.user.username)}>전체 작업 기록 보기</button>
        <button className="btn sm" type="button" disabled={Boolean(busy)} onClick={onResetPassword}>
          {busy === "reset" ? "초기화 중" : "비밀번호 초기화"}
        </button>
        <button className={`btn sm ${report.user.disabled ? "ink" : "danger"}`} type="button" disabled={Boolean(busy)} onClick={onToggleDisabled}>
          {report.user.disabled ? (busy === "enable" ? "활성화 중" : "계정 활성화") : (busy === "disable" ? "비활성화 중" : "계정 비활성화")}
        </button>
      </div>
      <div className="user-metrics">
        <div className="user-metric"><small>개인 용량</small><strong className="tnum">{report.personal.bytes_label}</strong><span className="sub">파일 {report.personal.files}개</span></div>
        <div className="user-metric"><small>팀 공유 용량</small><strong className="tnum">{report.shared.bytes_label}</strong><span className="sub">파일 {report.shared.files}개</span></div>
        <div className="user-metric"><small>업로드</small><strong className="tnum">{report.actions.upload}</strong><span className="sub">최근 30일</span></div>
        <div className="user-metric"><small>팀 공유</small><strong className="tnum">{report.actions.move_to_shared}</strong><span className="sub">최근 30일</span></div>
        <div className="user-metric"><small>상태 변경</small><strong className="tnum">{report.actions.status_update}</strong><span className="sub">최근 30일</span></div>
      </div>
      <div className="split-cols">
        <section>
          <h3>
            <span>최근 개인 파일</span>
            <em className="tnum">{recentFiles.length} / {report.recent_files.length}</em>
          </h3>
          {recentFiles.length ? (
            <ul>
              {recentFiles.map((file) => (
                <li key={file.path}>
                  <strong><a href={file.url}>{file.name}</a></strong>
                  <small>{file.path} · {file.size_label} · {file.modified}</small>
                </li>
              ))}
            </ul>
          ) : (
            <p style={{ color: "var(--muted)" }}>최근 파일이 없습니다.</p>
          )}
          {hiddenFiles ? <button type="button" className="inline-more" onClick={() => window.location.assign(report.personal.url)}>나머지 {hiddenFiles.toLocaleString()}개는 개인 폴더에서 보기</button> : null}
        </section>
        <section>
          <h3>
            <span>최근 작업 기록</span>
            <em className="tnum">{recentEvents.length} / {report.recent_events.length}</em>
          </h3>
          {recentEvents.length ? (
            <ul>
              {recentEvents.map((event, idx) => (
                <li key={`${event.time}-${event.action}-${idx}`} className={event.status !== "ok" ? "alert" : ""}>
                  <strong>{event.action_label}</strong>
                  <small>{event.path || "—"} · {event.time}</small>
                </li>
              ))}
            </ul>
          ) : (
            <p style={{ color: "var(--muted)" }}>최근 작업 기록이 없습니다.</p>
          )}
          {hiddenEvents ? <button type="button" className="inline-more" onClick={() => onOpenActivity(report.user.username)}>나머지 {hiddenEvents.toLocaleString()}건은 작업 기록에서 보기</button> : null}
        </section>
      </div>
    </>
  );
}
