import { Archive, CheckCircle2, Clock, Download, Eye, FileText, FolderOpen, Share2, ShieldCheck } from "lucide-react";
import { SHARE_TARGETS } from "../../constants";
import type { FolderPayload, RootInfo } from "../../types";
import { firstPathSegment } from "../../utils";

function folderDisplayName(name: string, root: RootInfo) {
  if (root.id === "team_shared") {
    const shared = SHARE_TARGETS.find(([value]) => value === name);
    if (shared) return shared[1];
  }
  if (name === "research") return "리서치";
  if (name === "dev") return "개발 산출물";
  if (name === "summary") return "요약·보고";
  return name;
}

function folderPurpose(name: string, root?: RootInfo) {
  if (root?.id === "team_shared") {
    if (name === "research") return "팀원이 함께 보는 조사 자료와 최종 리서치";
    if (name === "dev") return "팀원이 함께 보는 코드, 스크립트, 자동화 결과";
    if (name === "summary") return "팀원이 함께 보는 요약본, 보고서, 액션아이템";
    if (name === "handoff") return "다음 담당자가 이어받을 팀 인수인계 자료";
  }
  if (name === "research") return "조사 자료와 수집 파일";
  if (name === "dev") return "코드, 스크립트, 자동화 결과";
  if (name === "summary") return "요약본, 보고서, 발표 자료";
  if (name === "handoff") return "팀 인수인계 자료";
  return "폴더 열기";
}

export function RootOverview({
  root,
  folder,
  onOpenFolder,
}: {
  root: RootInfo;
  folder: FolderPayload;
  onOpenFolder: (path: string) => void;
}) {
  const folderEntries = folder.entries.filter((e) => e.is_dir);
  const summary = folder.summary;
  const folderCount = summary?.dirs ?? folderEntries.length;
  const fileCount = summary?.files ?? Math.max(folder.entry_count - folderEntries.length, 0);
  const totalCount = folderCount + fileCount;
  const isAdminAll = root.id === "all";
  const isTeamShared = root.id === "team_shared";
  const guideSteps = isAdminAll
    ? [
        { title: "전체 작업공간 확인", body: "사용자별 개인 산출물과 팀 공유 위치를 함께 보고, 문제 파일은 바로 열어 내용을 확인합니다.", icon: <ShieldCheck size={16} /> },
        { title: "작업 기록 점검", body: "업로드, 공유, 이름 변경, 삭제, 차단 기록을 사용자·팀 기준으로 좁혀서 봅니다.", icon: <Clock size={16} /> },
        { title: "보관함 확인", body: "삭제된 파일은 즉시 제거되지 않으므로 보관함에서 원위치와 복구 필요 여부를 확인합니다.", icon: <Archive size={16} /> },
      ]
    : isTeamShared
      ? [
          { title: "최종본만 모으기", body: "개인 작업공간에서 검토가 끝난 파일만 팀 공유로 이동합니다.", icon: <CheckCircle2 size={16} /> },
          { title: "폴더별 확인", body: "팀 리서치, 팀 개발, 팀 요약 공유를 목적에 맞게 바로 엽니다.", icon: <FolderOpen size={16} /> },
          { title: "필요 시 복사", body: "다시 작업해야 하는 파일은 내 작업공간으로 복사해 이어갑니다.", icon: <Download size={16} /> },
        ]
    : [
        { title: "폴더 열기", body: "왼쪽 메뉴나 아래 폴더 카드에서 리서치, 개발 산출물, 요약·보고를 엽니다.", icon: <FolderOpen size={16} /> },
        { title: "미리보기", body: "파일을 클릭하면 오른쪽에서 내용을 바로 확인합니다. 검토가 끝난 파일만 다운로드하거나 공유하세요.", icon: <Eye size={16} /> },
        { title: "다운로드·공유", body: "개인 확인용은 다운로드, 팀원이 함께 봐야 하는 결과물은 팀 공유로 이동합니다.", icon: <Download size={16} /> },
      ];
  const guideFolders = isAdminAll
    ? [
        ["전체 작업공간", "모든 사용자와 팀 공유 폴더를 루트 기준으로 확인합니다."],
        ["전체 산출물", "파일명, 사용자, 팀, 공간, 유형, 상태로 산출물을 검색합니다."],
        ["사용자 리포트", "사용자별 개인 파일, 공유 파일, 최근 작업 기록을 확인합니다."],
        ["Adminbot", "운영 규칙, 권한, Hermes 설정 점검 요청을 남깁니다."],
      ]
    : isTeamShared
      ? [
          ["팀 리서치 공유", "팀원이 함께 볼 조사 결과, 비교 자료, 출처 정리 문서를 모읍니다."],
          ["팀 개발 공유", "공유가 필요한 코드, 스크립트, 실행 결과, 압축 파일을 모읍니다."],
          ["팀 요약 공유", "회의록, 보고서, 액션아이템처럼 같이 확인할 정리본을 모읍니다."],
          ["팀 인수인계 공유", "다음 담당자가 이어받아야 하는 자료를 모읍니다."],
        ]
    : [
        ["리서치", "researchbot 조사 결과, 비교 자료, 출처 정리 문서가 저장됩니다."],
        ["개발 산출물", "devbot 코드, 스크립트, 실행 결과, 압축 파일이 저장됩니다."],
        ["요약·보고", "summarybot 회의록, 보고서, 액션아이템 정리가 저장됩니다."],
      ];
  const guideRules = isAdminAll
    ? [
        "관리자는 전체를 볼 수 있지만, 개인 작업공간 화면은 로그인한 관리자 본인 파일만 보여야 합니다.",
        "외부 공유 전에는 파일 소유자, 팀, 저장 위치, 상태를 함께 확인합니다.",
        "문제 파일은 바로 삭제하지 않고 보관함으로 이동해 복구 여지를 남깁니다.",
        "운영 이슈는 작업 기록과 Adminbot 결과 파일을 함께 남겨 추적합니다.",
      ]
    : isTeamShared
      ? [
          "팀원이 함께 봐야 하는 최종본만 팀 공유로 이동합니다.",
          "초안과 개인 참고자료는 개인 작업공간에 그대로 둡니다.",
          "팀 공유에는 직접 업로드하지 않고 개인 파일에서 공유로 이동합니다.",
          "헷갈리는 파일은 열어본 뒤 이름을 바꿔 용도를 알 수 있게 정리합니다.",
        ]
    : [
        "봇이 만든 결과는 봇 역할에 맞는 개인 폴더에 먼저 저장됩니다.",
        "봇이 참고해야 하는 자료는 요청창에서 내 산출물이나 우리 팀 공유자료 중에서 직접 선택합니다.",
        "팀 전체가 봐야 하는 최종본만 팀 공유로 이동하고, 초안은 개인 폴더에 둡니다.",
        "삭제한 파일은 보관함으로 이동되며, 필요하면 관리자에게 복구를 요청할 수 있습니다.",
        "파일명이 헷갈리면 미리보기 후 이름 변경으로 용도를 알 수 있게 정리하세요.",
      ];
  return (
    <div className="workspace-home">
      <section className="hero">
        <div>
          <span className="pill-lg">{root.kind_label}</span>
          <h1>
            {isAdminAll
              ? "전체 작업공간 관리"
              : isTeamShared
                ? `${root.label} 허브`
              : `${root.label}을 정리할 시간이에요`}
          </h1>
          <p>
            {isAdminAll
              ? "사용자별 산출물과 팀 공유 상태를 빠르게 확인하세요."
              : isTeamShared
                ? "팀원이 함께 볼 최종본을 모아둔 공간입니다. 아래 폴더 카드나 왼쪽 메뉴에서 목적별 공유 폴더로 바로 이동하세요."
              : "에이전트가 만든 파일을 폴더별로 열어 미리보고, 필요한 파일만 다운로드하거나 팀에 공유하세요."}
          </p>
        </div>
        <div className="hero-stats">
          <div className="hero-stat">
            <strong className="tnum">{totalCount.toLocaleString()}</strong>
            <span>{summary?.truncated ? "표시 항목" : "전체 항목"}</span>
            {summary ? <em>하위 포함</em> : null}
          </div>
          <div className="hero-stat">
            <strong className="tnum">{folderCount.toLocaleString()}</strong>
            <span>폴더</span>
            {summary ? <em>하위 포함</em> : null}
          </div>
          <div className="hero-stat share">
            <strong className="tnum">{fileCount.toLocaleString()}</strong>
            <span>파일</span>
            {summary ? <em>하위 포함</em> : null}
          </div>
        </div>
      </section>

      <section className="notice-board" aria-labelledby="workspace-guide-title">
        <div className="notice-intro">
          <span className="eyebrow">공지</span>
          <h2 id="workspace-guide-title">{isAdminAll ? "관리 기본 흐름" : isTeamShared ? "팀 공유 기준" : "기본 사용법"}</h2>
          <p>
            {isAdminAll
              ? "팀별 산출물, 공유 상태, 보관함과 작업 기록을 같은 기준으로 점검하세요."
              : isTeamShared
                ? "팀 공유는 결과물을 새로 만드는 곳이 아니라, 개인 작업공간에서 확정한 파일을 팀원이 함께 확인하는 곳입니다."
              : "처음에는 폴더를 열고, 파일을 미리 본 뒤, 필요한 산출물만 다운로드하거나 공유하면 됩니다."}
          </p>
        </div>
        <div className="guide-panel">
          <div className="guide-card">
            <div className="guide-card-head">
              <FileText size={16} />
              <strong>{isAdminAll ? "확인 순서" : isTeamShared ? "공유 흐름" : "사용 순서"}</strong>
            </div>
            <ol className="guide-steps">
              {guideSteps.map((step) => (
                <li key={step.title}>
                  <span className="step-icon">{step.icon}</span>
                  <div>
                    <strong>{step.title}</strong>
                    <span>{step.body}</span>
                  </div>
                </li>
              ))}
            </ol>
          </div>
          <div className="guide-card folder-guide">
            <div className="guide-card-head">
              <FolderOpen size={16} />
              <strong>{isAdminAll ? "관리 메뉴 기준" : isTeamShared ? "공유 폴더" : "폴더 기준"}</strong>
            </div>
            <dl className="guide-folders">
              {guideFolders.map(([title, body]) => (
                <div key={title}>
                  <dt>{title}</dt>
                  <dd>{body}</dd>
                </div>
              ))}
            </dl>
          </div>
          <div className="guide-card rule">
            <div className="guide-card-head">
              <Share2 size={16} />
              <strong>{isAdminAll ? "관리 규칙" : isTeamShared ? "운영 기준" : "작업 규칙"}</strong>
            </div>
            <ul className="guide-rules">
              {guideRules.map((rule) => (
                <li key={rule}>
                  <CheckCircle2 size={15} />
                  <span>{rule}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      {folderEntries.length ? (
        <div className="folder-grid">
          {folderEntries.map((entry) => (
            <button key={entry.path} className="folder-card" onClick={() => onOpenFolder(entry.path)}>
              <div className="folder-head">
                <div className="ico">
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
                  </svg>
                </div>
                <strong>{folderDisplayName(entry.name, root)}</strong>
              </div>
              <p>{folderPurpose(entry.name, root)}</p>
              <div className="folder-meta">
                {entry.size_label !== "-" ? (
                  <>
                    <span><strong className="tnum">{entry.size_label}</strong></span>
                    <span>·</span>
                  </>
                ) : null}
                <span>{entry.modified} 갱신</span>
              </div>
            </button>
          ))}
        </div>
      ) : (
        <div className="empty-state">
          <h2>표시할 폴더가 없습니다.</h2>
          <p>웹 에이전트가 산출물을 만들면 역할별 폴더에 자동으로 정리됩니다.</p>
        </div>
      )}
    </div>
  );
}

export function TeamSharedSwitcher({
  currentPath,
  onOpenFolder,
}: {
  currentPath: string;
  onOpenFolder: (path: string) => void;
}) {
  const active = firstPathSegment(currentPath) || "research";
  return (
    <nav className="shared-folder-switcher" aria-label="팀 공유 폴더 이동">
      <span>팀 공유 폴더</span>
      <div>
        {SHARE_TARGETS.map(([path, label]) => (
          <button
            key={path}
            type="button"
            className={active === path ? "active" : ""}
            onClick={() => onOpenFolder(path)}
          >
            {label}
          </button>
        ))}
      </div>
    </nav>
  );
}
