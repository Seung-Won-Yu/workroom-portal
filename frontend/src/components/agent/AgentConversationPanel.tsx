import { Fragment, useEffect, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent as ReactPointerEvent } from "react";
import { Maximize2, Minimize2 } from "lucide-react";
import { createAgentJob, hideAgentSession } from "../../api";
import { ConfirmDialog } from "../ConfirmDialog";
import { AgentReferenceDialog, ReferenceChipList } from "./AgentReferenceDialog";
import { MarkdownMessage } from "./MarkdownMessage";
import { fileNameFromPath, outputKind, portalAssetUrl } from "./outputs";
import { referenceKey, referencesFromFile } from "./references";
import type { AgentReference } from "./references";
import { FALLBACK_AGENT_ROLES, agentDisplayName, suggestedRole } from "./roles";
import type { AgentJob, AgentJobsPayload, FilePayload, FolderPayload, RootInfo } from "../../types";
import { kindClass } from "../../utils";

const NEW_AGENT_SESSION_ID = "__new_agent_session__";
const OUTPUT_MIN_WIDTH = 34;
const DEFAULT_OUTPUT_WIDTH = 40;
const WIDE_OUTPUT_WIDTH = 54;
const OUTPUT_MAX_WIDTH = 58;
const OUTPUT_WIDTH_STORAGE_KEY = "workroom.agent.outputWidth";

function clampNumber(value: number, min: number, max: number) {
  return Math.min(max, Math.max(min, value));
}

function sessionTitle(prompt: string) {
  const title = prompt.trim().replace(/\s+/g, " ");
  return title ? `${title.slice(0, 32)}${title.length > 32 ? "..." : ""}` : "새 작업";
}

function jobTime(job: AgentJob) {
  return job.created_at || job.started_at || job.updated_at || "";
}

export function AgentConversationPanel({
  csrfToken,
  folder,
  file,
  activeRoot,
  roots,
  jobs,
  onCreated,
  onOpenFile,
}: {
  csrfToken: string;
  folder: FolderPayload | null;
  file: FilePayload | null;
  activeRoot: RootInfo;
  roots: RootInfo[];
  jobs: AgentJobsPayload | null;
  onCreated: (message: string) => void;
  onOpenFile: (path: string) => void;
}) {
  const roles = jobs?.roles.length ? jobs.roles : FALLBACK_AGENT_ROLES;
  const role = suggestedRole(folder, file);
  const [prompt, setPrompt] = useState("");
  const [references, setReferences] = useState<AgentReference[]>(() => referencesFromFile(file));
  const [referencePickerOpen, setReferencePickerOpen] = useState(false);
  const [activeSessionId, setActiveSessionId] = useState("");
  const [selectedOutputId, setSelectedOutputId] = useState("");
  const [confirmSessionDelete, setConfirmSessionDelete] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [outputWidth, setOutputWidth] = useState(() => {
    const saved = window.localStorage.getItem(OUTPUT_WIDTH_STORAGE_KEY);
    const value = saved ? Number(saved) : DEFAULT_OUTPUT_WIDTH;
    return Number.isFinite(value) ? clampNumber(value, OUTPUT_MIN_WIDTH, OUTPUT_MAX_WIDTH) : DEFAULT_OUTPUT_WIDTH;
  });
  const agentPageRef = useRef<HTMLDivElement>(null);
  const chatStreamRef = useRef<HTMLDivElement>(null);
  const selectedRole = roles.find((item) => item.role === role) || roles[0];
  const roleJobs = useMemo(() => (jobs?.jobs || []).filter((job) => job.role === selectedRole?.role), [jobs?.jobs, selectedRole?.role]);
  const sessions = useMemo(() => roleJobs.reduce<Array<{ id: string; title: string; jobs: AgentJob[] }>>((items, job) => {
    const id = job.session_id || job.id;
    const found = items.find((item) => item.id === id);
    if (found) {
      found.jobs.push(job);
    } else {
      items.push({ id, title: job.session_title || sessionTitle(job.prompt), jobs: [job] });
    }
    return items;
  }, []), [roleJobs]);
  const activeSession = activeSessionId === NEW_AGENT_SESSION_ID ? null : sessions.find((item) => item.id === activeSessionId) || null;
  const activeSessionJobs = useMemo(
    () => [...(activeSession?.jobs || [])].sort((a, b) => jobTime(a).localeCompare(jobTime(b))),
    [activeSession],
  );
  const chatScrollKey = useMemo(
    () => activeSessionJobs.map((job) => `${job.id}:${job.status}:${job.assistant_reply?.length || 0}:${job.output_path || ""}`).join("|"),
    [activeSessionJobs],
  );
  const sessionOutputs = useMemo(() => activeSessionJobs.filter((job) => job.output_path), [activeSessionJobs]);
  const selectedOutput = sessionOutputs.find((job) => job.id === selectedOutputId) || sessionOutputs[0] || null;
  const canRequest = activeRoot.id === "personal";
  const outputExpanded = outputWidth >= 55;
  const agentLayoutStyle = { "--outputs-width": `${outputWidth}%` } as CSSProperties;

  useEffect(() => {
    window.localStorage.setItem(OUTPUT_WIDTH_STORAGE_KEY, String(Math.round(outputWidth)));
  }, [outputWidth]);

  useEffect(() => {
    setPrompt("");
    setError("");
    setReferences(referencesFromFile(file));
    setReferencePickerOpen(false);
    setActiveSessionId("");
    setSelectedOutputId("");
  }, [folder?.root.id, folder?.path, file?.path]);

  useEffect(() => {
    if (activeSessionId === NEW_AGENT_SESSION_ID) {
      return;
    }
    if (!activeSessionId && sessions.length) {
      setActiveSessionId(sessions[0].id);
      return;
    }
    if (activeSessionId && sessions.length && !sessions.some((item) => item.id === activeSessionId)) {
      setActiveSessionId(sessions[0].id);
    }
  }, [activeSessionId, sessions]);

  useEffect(() => {
    if (!sessionOutputs.length) {
      setSelectedOutputId("");
      return;
    }
    if (!selectedOutputId || !sessionOutputs.some((job) => job.id === selectedOutputId)) {
      setSelectedOutputId(sessionOutputs[0].id);
    }
  }, [selectedOutputId, sessionOutputs]);

  useEffect(() => {
    const stream = chatStreamRef.current;
    if (!stream) return;
    const frame = window.requestAnimationFrame(() => {
      stream.scrollTop = stream.scrollHeight;
    });
    return () => window.cancelAnimationFrame(frame);
  }, [activeSessionId, chatScrollKey, busy]);

  function applyTemplate(template: string) {
    setPrompt((current) => {
      const trimmed = current.trim();
      return trimmed ? `${trimmed}\n\n${template}` : template;
    });
    setError("");
  }

  async function submit() {
    if (!canRequest) {
      setError("봇 요청은 개인 작업공간에서만 만들 수 있습니다.");
      return;
    }
    if (!prompt.trim()) {
      setError("요청 내용을 입력해주세요.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const result = await createAgentJob(
        csrfToken,
        selectedRole.role,
        prompt.trim(),
        references.map((reference) => ({ root: reference.root, path: reference.path })),
        activeSession ? { id: activeSession.id, title: activeSession.title } : { title: sessionTitle(prompt) },
      );
      setPrompt("");
      setActiveSessionId(result.job.session_id);
      onCreated(`${selectedRole.label}을 큐에 등록했습니다.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "봇 요청을 만들지 못했습니다.");
    } finally {
      setBusy(false);
    }
  }

  function handleComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    if (busy || !canRequest || !prompt.trim()) return;
    void submit();
  }

  async function hideCurrentSession() {
    if (!activeSession || busy) return;
    setBusy(true);
    setError("");
    try {
      await hideAgentSession(csrfToken, activeSession.id);
      setActiveSessionId("");
      setConfirmSessionDelete(false);
      onCreated("대화 기록을 삭제했습니다.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "대화를 삭제하지 못했습니다.");
    } finally {
      setBusy(false);
    }
  }

  function updateOutputWidthFromPointer(clientX: number) {
    const rect = agentPageRef.current?.getBoundingClientRect();
    if (!rect || rect.width <= 0) return;
    const next = ((rect.right - clientX) / rect.width) * 100;
    setOutputWidth(clampNumber(next, OUTPUT_MIN_WIDTH, OUTPUT_MAX_WIDTH));
  }

  function startOutputResize(event: ReactPointerEvent<HTMLDivElement>) {
    if (event.pointerType === "mouse" && event.button !== 0) return;
    event.preventDefault();
    document.body.classList.add("is-resizing-output");
    updateOutputWidthFromPointer(event.clientX);
    const handleMove = (moveEvent: PointerEvent) => updateOutputWidthFromPointer(moveEvent.clientX);
    const handleUp = () => {
      document.body.classList.remove("is-resizing-output");
      window.removeEventListener("pointermove", handleMove);
      window.removeEventListener("pointerup", handleUp);
      window.removeEventListener("pointercancel", handleUp);
    };
    window.addEventListener("pointermove", handleMove);
    window.addEventListener("pointerup", handleUp);
    window.addEventListener("pointercancel", handleUp);
  }

  function handleOutputResizeKey(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "ArrowLeft") {
      event.preventDefault();
      setOutputWidth((current) => clampNumber(current + 4, OUTPUT_MIN_WIDTH, OUTPUT_MAX_WIDTH));
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      setOutputWidth((current) => clampNumber(current - 4, OUTPUT_MIN_WIDTH, OUTPUT_MAX_WIDTH));
    } else if (event.key === "Home") {
      event.preventDefault();
      setOutputWidth(DEFAULT_OUTPUT_WIDTH);
    } else if (event.key === "End") {
      event.preventDefault();
      setOutputWidth(WIDE_OUTPUT_WIDTH);
    }
  }

  return (
    <div className="agent-page live-agent-page" ref={agentPageRef} style={agentLayoutStyle}>
      <section className="chat-pane">
        <header className="chat-head">
          <div className="bot-avatar">W</div>
          <div className="meta">
            <strong>{agentDisplayName(selectedRole)}</strong>
            <small><span className="bot-dot running" /> {selectedRole.description} · 오늘 작업 {roleJobs.length.toLocaleString()}건</small>
          </div>
          <div className="actions">
            {activeSession ? (
              <button type="button" className="btn ghost sm" onClick={() => setConfirmSessionDelete(true)} disabled={busy}>대화 삭제</button>
            ) : null}
          </div>
        </header>

        <div className="session-tabs" role="tablist" aria-label="대화 세션">
          {sessions.map((session) => {
            const latest = session.jobs[0];
            return (
              <button
                type="button"
                className={`session-tab ${session.id === activeSessionId ? "active" : ""}`}
                key={session.id}
                onClick={() => setActiveSessionId(session.id)}
                title={session.title}
              >
                <span className={`dot ${latest?.status === "done" ? "completed" : latest?.status || ""}`} />
                <span className="title">{session.title}</span>
              </button>
            );
          })}
          <button type="button" className={`session-tab new-session ${activeSessionId === NEW_AGENT_SESSION_ID || !activeSession ? "active" : ""}`} onClick={() => { setActiveSessionId(NEW_AGENT_SESSION_ID); setPrompt(""); setError(""); }}>
            <span className="title">+ 새 작업</span>
          </button>
        </div>

        {!activeSession && !prompt ? (
          <div className="agent-empty inline">
            <div className="illu">W</div>
            <h2>{agentDisplayName(selectedRole)}에게 새 작업을 맡겨보세요</h2>
            <p>{selectedRole.output_hint}</p>
            <div className="prompts">
              {(selectedRole.templates || []).map((template, index) => (
                <button type="button" key={`${selectedRole.role}-prompt-${index}`} onClick={() => applyTemplate(template)} disabled={busy}>
                  <strong>예시 {index + 1}</strong>
                  <span>{template}</span>
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="chat-stream" ref={chatStreamRef}>
            <div className="chat-day">{activeSession ? activeSession.title : "새 작업"}</div>
            <div className="msg agent">
              <div className="avatar">W</div>
              <div className="bubble">
                <div className="top">
                  <strong>{selectedRole.profile}</strong>
                  <span>준비됨</span>
                </div>
                <div className="body">
                  {selectedRole.output_hint || "요청을 보내면 작업이 큐에 등록되고 완료 후 산출물 파일로 저장됩니다."}
                </div>
              </div>
            </div>
            {activeSessionJobs.length ? activeSessionJobs.map((job) => {
              const pending = job.status === "running" || job.status === "queued";
              const agentBody = pending
                ? "요청을 처리하고 있어요. 잠시 뒤 답변이나 산출물이 이 대화에 붙습니다."
                : job.assistant_reply || job.error || "처리 결과가 비어 있습니다. 작업 기록을 확인해주세요.";
              return (
                <Fragment key={job.id}>
                  <div className="msg user">
                    <div className="avatar">{(job.user_name || job.username || "U").slice(0, 1)}</div>
                    <div className="bubble">
                      <div className="top">
                        <span>{job.status_label}</span>
                        <strong>{job.role_label}</strong>
                      </div>
                      <div className="body">
                        {job.prompt}
                      </div>
                    </div>
                  </div>
                  <div className="msg agent">
                    <div className="avatar">W</div>
                    <div className="bubble">
                      <div className="top">
                        <strong>{selectedRole.profile}</strong>
                        <span>{job.status_label}</span>
                      </div>
                      <div className={`body ${pending ? "thinking" : "markdown-body"}`}>
                        {pending ? agentBody : <MarkdownMessage text={agentBody} />}
                      </div>
                      {job.output_path ? (
                        <div className="msg-outputs">
                          <button type="button" className="msg-output" onClick={() => setSelectedOutputId(job.id)}>
                            <span className={`kind-token ${kindClass(outputKind(job.output_path).kind)}`}>{outputKind(job.output_path).label}</span>
                            <div className="info">
                              <strong>{fileNameFromPath(job.output_path)}</strong>
                              <small>{job.status_label} · 오른쪽에서 바로 확인</small>
                            </div>
                            <span className="open">미리보기</span>
                          </button>
                        </div>
                      ) : null}
                    </div>
                  </div>
                </Fragment>
              );
            }) : null}
          </div>
        )}

        <div className="composer">
          <div className="composer-dropzone">
            <textarea
              value={prompt}
              onChange={(event) => setPrompt(event.target.value)}
              onKeyDown={handleComposerKeyDown}
              placeholder={selectedRole.placeholder || "봇에게 작업을 시키거나 질문해보세요."}
              rows={3}
              disabled={busy || !canRequest}
            />
          </div>
          <div className="composer-actions">
            <div className="left">
              {references.length ? (
                <ReferenceChipList
                  references={references}
                  disabled={busy}
                  onRemove={(target) => setReferences((current) => current.filter((item) => referenceKey(item) !== referenceKey(target)))}
                />
              ) : (
                <span className="hint">내 산출물 또는 우리 팀 공유자료만 참고할 수 있습니다.</span>
              )}
              <button type="button" className="reference-button" onClick={() => setReferencePickerOpen(true)} disabled={busy}>
                참고자료 선택
              </button>
            </div>
            <button type="button" className="send" onClick={submit} disabled={busy || !canRequest || !prompt.trim()}>
              {busy ? "등록 중" : "전송"}
            </button>
          </div>
          {error ? <p className="err" role="alert">{error}</p> : null}
        </div>
      </section>

      <div
        className="pane-resizer"
        role="separator"
        aria-label="산출물 패널 너비 조절"
        aria-orientation="vertical"
        aria-valuemin={OUTPUT_MIN_WIDTH}
        aria-valuemax={OUTPUT_MAX_WIDTH}
        aria-valuenow={Math.round(outputWidth)}
        tabIndex={0}
        onPointerDown={startOutputResize}
        onKeyDown={handleOutputResizeKey}
      >
        <span className="resizer-line" aria-hidden="true" />
      </div>

      <aside className="outputs-pane">
        <div className="outputs-head">
          <h3>이 세션의 산출물 <span className="count">{sessionOutputs.length}</span></h3>
          <div className="actions">
            <button
              type="button"
              className="btn sm"
              onClick={() => setOutputWidth(outputExpanded ? DEFAULT_OUTPUT_WIDTH : WIDE_OUTPUT_WIDTH)}
              aria-pressed={outputExpanded}
            >
              {outputExpanded ? <Minimize2 size={14} /> : <Maximize2 size={14} />}
              <span>{outputExpanded ? "기본 보기" : "크게 보기"}</span>
            </button>
          </div>
        </div>
        {sessionOutputs.length ? (
          <>
            <div className="outputs-list">
              {sessionOutputs.map((job) => {
                const kind = outputKind(job.output_path);
                return (
                  <button
                    type="button"
                    key={job.id}
                    className={`output-row ${selectedOutput?.id === job.id ? "selected" : ""}`}
                    onClick={() => setSelectedOutputId(job.id)}
                  >
                    <span className={`kind-token ${kindClass(kind.kind)}`}>{kind.label}</span>
                    <div className="info">
                      <strong>{fileNameFromPath(job.output_path)}</strong>
                      <small>{job.status_label} · {job.summary || "작업 결과"}</small>
                    </div>
                    <span className="size">보기</span>
                  </button>
                );
              })}
            </div>
            {selectedOutput ? (
              <>
                <div className="outputs-preview">
                  {outputKind(selectedOutput.output_path).previewable ? (
                    <iframe
                      className="output-preview-frame"
                      title={`${fileNameFromPath(selectedOutput.output_path)} 미리보기`}
                      src={portalAssetUrl("/preview", selectedOutput.output_root || activeRoot.id, selectedOutput.output_path)}
                      loading="lazy"
                    />
                  ) : (
                    <div className="card-doc output-fallback">
                      <h3>{fileNameFromPath(selectedOutput.output_path)}</h3>
                      <p>이 파일은 인라인 미리보기를 지원하지 않습니다.</p>
                      <p>다운로드하거나 파일 보기에서 상세 작업을 이어가세요.</p>
                    </div>
                  )}
                </div>
                <div className="outputs-foot">
                  <span className="filename">{selectedOutput.output_path}</span>
                  <div className="actions">
                    <button type="button" className="btn sm" onClick={() => onOpenFile(selectedOutput.output_path)}>파일 보기</button>
                    <a className="btn sm primary" href={portalAssetUrl("/download", selectedOutput.output_root || activeRoot.id, selectedOutput.output_path)}>다운로드</a>
                  </div>
                </div>
              </>
            ) : null}
          </>
        ) : (
          <div className="outputs-empty">
            <div className="illu">W</div>
            <h3>아직 산출물이 없어요</h3>
            <p>이 대화의 작업이 완료되면 여기에서 결과 파일을 바로 열 수 있습니다.</p>
          </div>
        )}
      </aside>
      {confirmSessionDelete ? (
        <ConfirmDialog
          danger
          title="대화를 삭제할까요?"
          description="대화 기록만 숨겨지고, 이미 만들어진 결과 파일은 작업공간에 그대로 남습니다."
          confirmLabel={busy ? "삭제 중" : "삭제"}
          cancelLabel="취소"
          busy={busy}
          onCancel={() => setConfirmSessionDelete(false)}
          onConfirm={hideCurrentSession}
        />
      ) : null}
      {referencePickerOpen ? (
        <AgentReferenceDialog
          roots={roots}
          selectedReferences={references}
          onClose={() => setReferencePickerOpen(false)}
          onApply={(nextReferences) => {
            setReferences(nextReferences);
            setReferencePickerOpen(false);
          }}
        />
      ) : null}
    </div>
  );
}
