import { useEffect, useRef, useState } from "react";
import { LoadingState } from "../Feedback";
import { AgentConversationPanel } from "../agent/AgentConversationPanel";
import { AgentRequestDialog } from "../agent/AgentRequestDialog";
import { suggestedRole } from "../agent/roles";
import { EntryBrowser, FilterBar, UploadAction } from "./EntryBrowser";
import { FileDetail } from "./FileDetail";
import { RootOverview, TeamSharedSwitcher } from "./RootOverview";
import { conversationTabLabel, teamSharedDescription, workspaceDescription, workspaceTitle } from "./labels";
import type { AgentJobsPayload, FilePayload, FolderFilters, FolderPayload, RootInfo } from "../../types";
import { firstPathSegment, parentPath } from "../../utils";

export function FolderView({
  csrfToken,
  folder,
  file,
  loading,
  detailLoading,
  selectedPath,
  activeRoot,
  roots,
  filters,
  onFiltersChange,
  onOpenFolder,
  onOpenFile,
  onUploaded,
  onFileChanged,
  onFileMoved,
  onFileArchived,
  agentJobs,
  onAgentJobsChanged,
  onLoadMore,
  loadingMore,
}: {
  csrfToken: string;
  folder: FolderPayload | null;
  file: FilePayload | null;
  loading: boolean;
  detailLoading: boolean;
  selectedPath: string;
  activeRoot: RootInfo;
  roots: RootInfo[];
  filters: FolderFilters;
  onFiltersChange: (filters: FolderFilters) => void;
  onOpenFolder: (path: string) => void;
  onOpenFile: (path: string) => void;
  onUploaded: (path: string) => void;
  onFileChanged: (message: string) => void;
  onFileMoved: (root: string, path: string, message: string) => void;
  onFileArchived: (message: string) => void;
  agentJobs: AgentJobsPayload | null;
  onAgentJobsChanged: (message: string) => void;
  onLoadMore: () => void;
  loadingMore: boolean;
}) {
  const [mobilePane, setMobilePane] = useState<"list" | "detail">("list");
  const [activeTab, setActiveTab] = useState<"conversation" | "files">("files");
  const [agentDialogOpen, setAgentDialogOpen] = useState(false);
  const previewPaneRef = useRef<HTMLElement | null>(null);
  const previousConversationFolderRef = useRef("");
  const isRootOverview = Boolean(folder && !folder.path && !file);
  const title = workspaceTitle(activeRoot, folder);
  const description = activeRoot.id === "team_shared" ? teamSharedDescription(folder?.path || "") : workspaceDescription(folder);
  const subtitle = activeRoot.id === "personal"
    ? `${description} · ${folder ? `${folder.entry_count.toLocaleString()}개 산출물` : "불러오는 중"}`
    : `${folder?.title_path || "/"} · ${description} · ${folder ? `${folder.entry_count.toLocaleString()}개 산출물` : "불러오는 중"}`;
  const currentFolder = firstPathSegment(file?.path || folder?.path || "");
  const canUseAgentConversation = activeRoot.id === "personal";
  const currentRole = suggestedRole(folder, file);
  const conversationCount = canUseAgentConversation
    ? new Set((agentJobs?.jobs || []).filter((job) => job.role === currentRole).map((job) => job.session_id || job.id)).size
    : 0;

  useEffect(() => {
    if (file) setMobilePane("detail");
  }, [file?.path]);

  useEffect(() => {
    if (!canUseAgentConversation && activeTab === "conversation") {
      setActiveTab("files");
    }
  }, [activeTab, canUseAgentConversation]);

  useEffect(() => {
    const key = `${activeRoot.id}:${currentFolder}:${file?.path || ""}`;
    if (previousConversationFolderRef.current === key) return;
    previousConversationFolderRef.current = key;
    if (canUseAgentConversation && currentFolder === "admin" && !file) {
      setActiveTab("conversation");
    }
  }, [activeRoot.id, canUseAgentConversation, currentFolder, file?.path]);

  useEffect(() => {
    if (!file || !previewPaneRef.current || window.innerWidth > 920) return;
    window.requestAnimationFrame(() => {
      previewPaneRef.current?.scrollIntoView({ block: "start", behavior: "smooth" });
    });
  }, [file?.path]);

  if (isRootOverview && folder) {
    return <RootOverview root={activeRoot} folder={folder} onOpenFolder={onOpenFolder} />;
  }

  return (
    <>
      {canUseAgentConversation ? (
        <div className="page-tabs" role="tablist" aria-label="작업공간 보기">
          <button
            type="button"
            className={`page-tab ${activeTab === "conversation" ? "active" : ""}`}
            role="tab"
            aria-selected={activeTab === "conversation"}
            onClick={() => setActiveTab("conversation")}
          >
            {conversationTabLabel(folder)}
            <span className="count">{conversationCount}</span>
          </button>
          <button
            type="button"
            className={`page-tab ${activeTab === "files" ? "active" : ""}`}
            role="tab"
            aria-selected={activeTab === "files"}
            onClick={() => setActiveTab("files")}
          >
            파일 보기
            <span className="count">{folder?.entry_count.toLocaleString() || 0}</span>
          </button>
        </div>
      ) : null}
      {canUseAgentConversation && activeTab === "conversation" ? (
        <AgentConversationPanel
          csrfToken={csrfToken}
          folder={folder}
          file={file}
          activeRoot={activeRoot}
          roots={roots}
          jobs={agentJobs}
          onCreated={onAgentJobsChanged}
          onOpenFile={onOpenFile}
        />
      ) : (
        <>
      <div className="page-head">
        <div>
          <p className="eyebrow">{activeRoot.kind_label}</p>
          <h1>{title}</h1>
          <p className="sub">{subtitle}</p>
        </div>
        <div className="actions">
          {folder?.path ? (
            <button className="btn" onClick={() => onOpenFolder(parentPath(folder.path))}>상위 폴더</button>
          ) : null}
          {folder ? <a className="btn" href={folder.download_url}>ZIP 다운로드</a> : null}
          {folder?.can_upload ? <UploadAction csrfToken={csrfToken} folder={folder} onUploaded={onUploaded} /> : null}
        </div>
      </div>
      {activeRoot.id === "team_shared" ? (
        <TeamSharedSwitcher
          currentPath={folder?.path || file?.path || ""}
          onOpenFolder={onOpenFolder}
        />
      ) : null}

      <div className="mobile-pane-switch" role="tablist">
        <button type="button" className={mobilePane === "list" ? "active" : ""} onClick={() => setMobilePane("list")}>목록</button>
        <button type="button" className={mobilePane === "detail" ? "active" : ""} onClick={() => setMobilePane("detail")} disabled={!file}>상세</button>
      </div>

      <div className={`workspace ${mobilePane}-active`}>
        <section className="list-pane" aria-busy={loading}>
          {folder ? (
            <FilterBar
              filters={filters}
              onFiltersChange={onFiltersChange}
              entryCount={folder.entry_count}
            />
          ) : null}
          {folder ? (
            <EntryBrowser
              entries={folder.entries}
              selectedPath={selectedPath || file?.path || ""}
              totalCount={folder.entry_count}
              hasMore={folder.has_more}
              onLoadMore={onLoadMore}
              loadingMore={loadingMore}
              onOpenFolder={(path) => { setMobilePane("list"); onOpenFolder(path); }}
              onOpenFile={(path) => { setMobilePane("detail"); onOpenFile(path); }}
              emptyText={activeRoot.id === "team_shared" ? "개인 작업공간에서 팀 공유로 이동한 파일이 여기에 표시됩니다." : undefined}
            />
          ) : (
            <LoadingState />
          )}
        </section>
        <aside className="preview-pane" ref={previewPaneRef}>
          {detailLoading ? (
            <LoadingState />
          ) : file ? (
            <FileDetail
              csrfToken={csrfToken}
              file={file}
              onChanged={onFileChanged}
              onMoved={onFileMoved}
              onArchived={onFileArchived}
            />
          ) : (
            <EmptyDetail activeRoot={activeRoot} />
          )}
        </aside>
      </div>
        </>
      )}
      {agentDialogOpen ? (
        <AgentRequestDialog
          csrfToken={csrfToken}
          folder={folder}
          file={file}
          roots={roots}
          roles={agentJobs?.roles || []}
          onClose={() => setAgentDialogOpen(false)}
          onCreated={(message) => {
            setAgentDialogOpen(false);
            onAgentJobsChanged(message);
          }}
        />
      ) : null}
    </>
  );
}

function EmptyDetail({ activeRoot }: { activeRoot: RootInfo }) {
  const isAdminAll = activeRoot.id === "all";
  return (
    <div className="preview-empty">
      <div className="illu">
        <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
          <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" />
          <path d="M14 3v5h5M9 13h6M9 17h4" />
        </svg>
      </div>
      <h3>{isAdminAll ? "전체 작업공간을 빠르게 점검하세요" : "파일을 선택하세요"}</h3>
      <p>
        {isAdminAll
          ? "왼쪽에서 사용자와 팀 공유 위치를 훑어볼 수 있어요."
          : "왼쪽 목록에서 파일을 고르면 여기서 미리보고, 다운로드하거나 팀 공유공간으로 보낼 수 있어요."}
      </p>
    </div>
  );
}
