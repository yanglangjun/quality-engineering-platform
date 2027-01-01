import { useEffect, useMemo, useState } from "react";

type Project = {
  id: string; name: string; path: string; repository_url?: string | null;
  language?: string | null; framework?: string | null;
};
type Requirement = {
  requirement_id: string; version: number | string; title: string; description: string;
  acceptance_criteria: string[]; content_sha256: string; status: "draft" | "confirmed";
};
type Revision = { sha: string; short_sha: string; message: string; author: string; authored_at: string };
type Finding = { severity: string; title: string; detail: string; file?: string };
type Evidence = { file: string; detail: string };
type VerificationTask = {
  task_id: string; project_id: string; status: string; requested_attempt: number; verdict?: string | null;
  created_at: string; target_commit_sha: string; base_commit_sha: string;
  task_sha256: string; requirement_snapshot: Requirement; report?: {
    summary: string; verdict: string; findings: Finding[]; evidence: Evidence[];
  } | null;
  runs: Array<{ run_id: string; attempt_number: number; execution_status: string; verdict?: string | null }>;
  human_decision: string;
};

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { ...(init?.body ? { "Content-Type": "application/json" } : {}), ...init?.headers },
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload?.error?.message || `Request failed (${response.status})`);
  }
  return payload as T;
}

function shortSha(value: string) {
  return value.slice(0, 12);
}
function statusLabel(value: string) {
  const labels: Record<string, string> = {
    queued: "排队中", claimed: "已领取", prepared: "环境就绪", running: "验证中",
    completed: "已完成", failed: "执行失败", blocked: "受阻", cancelled: "已取消",
    PASS: "通过", FAIL: "未通过", BLOCKED: "受阻", INCONCLUSIVE: "证据不足",
    NEEDS_HUMAN_REVIEW: "需要人工复核", pending: "待验收", accepted: "已接受",
    rejected: "已拒绝", accepted_with_follow_up: "接受，需跟进",
  };
  return labels[value] || value;
}

export default function App() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState("");
  const [requirements, setRequirements] = useState<Requirement[]>([]);
  const [revisions, setRevisions] = useState<Revision[]>([]);
  const [tasks, setTasks] = useState<VerificationTask[]>([]);
  const [selectedTask, setSelectedTask] = useState<VerificationTask | null>(null);
  const [health, setHealth] = useState<"checking" | "ok" | "error">("checking");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const [projectName, setProjectName] = useState("");
  const [projectPath, setProjectPath] = useState("");
  const [requirementTitle, setRequirementTitle] = useState("");
  const [requirementDescription, setRequirementDescription] = useState("");
  const [criteriaText, setCriteriaText] = useState("");
  const [selectedRequirement, setSelectedRequirement] = useState("");
  const [baseSha, setBaseSha] = useState("");
  const [targetSha, setTargetSha] = useState("");

  const currentProject = useMemo(() => projects.find((item) => item.id === projectId) || null, [projects, projectId]);
  const confirmedRequirements = useMemo(
    () => requirements.filter((item) => item.status === "confirmed"),
    [requirements],
  );

  async function refreshProjects() {
    const result = await api<{ projects: Project[] }>("/api/projects");
    setProjects(result.projects);
    if (!projectId && result.projects.length) setProjectId(result.projects[0].id);
  }

  async function refreshProjectData(id: string) {
    const [reqResult, revisionResult, taskResult] = await Promise.all([
      api<{ requirements: Requirement[] }>(`/api/projects/${id}/requirements`),
      api<{ revisions: Revision[] }>(`/api/projects/${id}/revisions?limit=50`),
      api<{ tasks: VerificationTask[] }>(`/api/projects/${id}/verification-tasks`),
    ]);
    setRequirements(reqResult.requirements);
    setRevisions(revisionResult.revisions);
    setTasks(taskResult.tasks);
    const confirmed = reqResult.requirements.find((item) => item.status === "confirmed");
    setSelectedRequirement((current) => current || confirmed?.requirement_id || "");
    setTargetSha((current) => current || revisionResult.revisions[0]?.sha || "");
    setBaseSha((current) => current || revisionResult.revisions[1]?.sha || "");
  }

  useEffect(() => {
    api<{ status: string }>("/api/health").then(() => setHealth("ok")).catch(() => setHealth("error"));
    refreshProjects().catch((reason) => setError(reason.message));
  }, []);

  useEffect(() => {
    if (!projectId) {
      setRequirements([]); setRevisions([]); setTasks([]); setSelectedTask(null);
      return;
    }
    setError("");
    refreshProjectData(projectId).catch((reason) => setError(reason.message));
  }, [projectId]);

  async function perform(action: () => Promise<void>) {
    setBusy(true); setError("");
    try { await action(); } catch (reason) { setError(reason instanceof Error ? reason.message : "操作失败"); }
    finally { setBusy(false); }
  }

  function createProject() {
    return perform(async () => {
      const result = await api<{ project: Project }>("/api/projects", {
        method: "POST", body: JSON.stringify({ name: projectName, path: projectPath }),
      });
      setProjects((items) => [result.project, ...items]);
      setProjectId(result.project.id);
      setProjectName(""); setProjectPath("");
    });
  }

  function createRequirement() {
    return perform(async () => {
      if (!projectId) throw new Error("请先选择项目");
      const criteria = criteriaText.split("\n").map((item) => item.trim()).filter(Boolean);
      if (!criteria.length) throw new Error("至少填写一条验收标准");
      await api(`/api/projects/${projectId}/requirements`, {
        method: "POST", body: JSON.stringify({
          title: requirementTitle, description: requirementDescription, acceptance_criteria: criteria,
        }),
      });
      setRequirementTitle(""); setRequirementDescription(""); setCriteriaText("");
      await refreshProjectData(projectId);
    });
  }

  function confirmRequirement(item: Requirement) {
    return perform(async () => {
      await api(`/api/projects/${projectId}/requirements/${item.requirement_id}/versions/${item.version}/confirm`, {
        method: "POST", body: JSON.stringify({}),
      });
      await refreshProjectData(projectId);
    });
  }

  function createTask() {
    return perform(async () => {
      if (!selectedRequirement || !baseSha || !targetSha) throw new Error("请选择已确认需求、基线提交和目标提交");
      if (baseSha === targetSha) throw new Error("基线提交和目标提交不能相同");
      const requirement = confirmedRequirements.find((item) => item.requirement_id === selectedRequirement);
      if (!requirement) throw new Error("只能使用已确认的需求版本");
      await api(`/api/projects/${projectId}/verification-tasks`, {
        method: "POST", body: JSON.stringify({
          requirement_id: requirement.requirement_id, requirement_version: Number(requirement.version),
          base_commit_sha: baseSha, target_commit_sha: targetSha,
        }),
      });
      await refreshProjectData(projectId);
    });
  }

  function openTask(task: VerificationTask) {
    return perform(async () => {
      const result = await api<{ task: VerificationTask }>(
        `/api/projects/${projectId}/verification-tasks/${task.task_id}`,
      );
      setSelectedTask(result.task);
    });
  }

  function retryTask() {
    return perform(async () => {
      if (!selectedTask) return;
      const result = await api<{ task: VerificationTask }>(
        `/api/projects/${projectId}/verification-tasks/${selectedTask.task_id}/retry`,
        { method: "POST", body: JSON.stringify({}) },
      );
      setSelectedTask(result.task);
      await refreshProjectData(projectId);
    });
  }

  function decide(decision: "accepted" | "rejected" | "accepted_with_follow_up") {
    return perform(async () => {
      if (!selectedTask) return;
      const note = decision === "accepted" ? "" : window.prompt("请填写决定说明") || "";
      if (decision !== "accepted" && !note.trim()) return;
      const result = await api<{ task: VerificationTask }>(
        `/api/projects/${projectId}/verification-tasks/${selectedTask.task_id}/decisions`,
        { method: "POST", body: JSON.stringify({ decision, note }) },
      );
      setSelectedTask(result.task);
      await refreshProjectData(projectId);
    });
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <a className="brand" href="/">
          <span className="brand-mark">Q</span>
          <span><strong>QEP</strong><small>Quality Engineering Platform</small></span>
        </a>
        <div className="topbar-right">
          <span className={`health-pill ${health}`}><i />{health === "ok" ? "服务正常" : health === "error" ? "服务不可用" : "连接中"}</span>
          <span className="environment-label">需求 · Diff · 验证</span>
        </div>
      </header>

      {error && <div className="error-banner" role="alert">{error}</div>}

      <section className="workspace">
        <aside className="sidebar">
          <div className="section-heading"><div><span className="eyebrow">PROJECT</span><h2>项目</h2></div></div>
          <select className="control project-select" value={projectId} onChange={(event) => { setProjectId(event.target.value); setBaseSha(""); setTargetSha(""); setSelectedRequirement(""); }}>
            <option value="">选择项目</option>
            {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
          </select>
          {currentProject && <div className="project-meta"><strong>{currentProject.name}</strong><span>{currentProject.repository_url || currentProject.path}</span></div>}
          <div className="divider" />
          <div className="section-heading"><div><span className="eyebrow">VERIFICATION</span><h2>验证任务</h2></div><span className="count">{tasks.length}</span></div>
          <div className="task-list">
            {tasks.map((task) => (
              <button className={`task-item ${selectedTask?.task_id === task.task_id ? "active" : ""}`} key={task.task_id} onClick={() => openTask(task)}>
                <span className="task-item-top"><strong>{task.requirement_snapshot.title}</strong><small>{statusLabel(task.status)}</small></span>
                <span className="task-sha">{shortSha(task.target_commit_sha)}</span>
                {task.verdict && <span className={`verdict-tag ${task.verdict.toLowerCase()}`}>{statusLabel(task.verdict)}</span>}
              </button>
            ))}
            {!tasks.length && <p className="empty-state">尚无验证任务</p>}
          </div>
          <div className="divider" />
          <span className="eyebrow">REGISTER PROJECT</span>
          <input className="control" value={projectName} onChange={(event) => setProjectName(event.target.value)} placeholder="项目名称" />
          <input className="control" value={projectPath} onChange={(event) => setProjectPath(event.target.value)} placeholder="本地 Git 仓库绝对路径" />
          <button className="button secondary full" disabled={busy || !projectName.trim() || !projectPath.trim()} onClick={createProject}>注册项目</button>
        </aside>

        <section className="main-panel">
          {!currentProject ? (
            <div className="welcome-panel">
              <p className="eyebrow">QUALITY VERIFICATION</p>
              <h1>让每一次代码变更，都有质量证据。</h1>
              <p className="welcome-copy">选择或注册一个 Git 项目，然后基于已确认需求和精确代码 Diff 创建验证任务。</p>
            </div>
          ) : (
            <>
              <div className="page-title">
                <div><p className="eyebrow">PROJECT WORKSPACE</p><h1>{currentProject.name}</h1><p>{currentProject.path}</p></div>
                <button className="button secondary" onClick={() => perform(() => refreshProjectData(projectId))} disabled={busy}>刷新</button>
              </div>

              <div className="two-column">
                <section className="panel">
                  <div className="section-heading"><div><span className="eyebrow">REQUIREMENTS</span><h2>需求与验收标准</h2></div><span className="count">{requirements.length}</span></div>
                  <div className="requirement-list">
                    {requirements.map((item) => (
                      <article className="requirement-card" key={item.requirement_id + String(item.version)}>
                        <div className="card-title"><strong>{item.title}</strong><span className={`status-tag ${item.status}`}>{item.status === "confirmed" ? "已确认" : "草稿"}</span></div>
                        <p>{item.description}</p>
                        <ul>{item.acceptance_criteria.map((criterion, index) => <li key={index}>{criterion}</li>)}</ul>
                        {item.status === "draft" && <button className="button small" disabled={busy} onClick={() => confirmRequirement(item)}>确认需求版本</button>}
                      </article>
                    ))}
                    {!requirements.length && <p className="empty-state">创建第一条需求和验收标准</p>}
                  </div>
                  <div className="form-divider" />
                  <h3>新增需求</h3>
                  <input className="control" value={requirementTitle} onChange={(event) => setRequirementTitle(event.target.value)} placeholder="需求标题" />
                  <textarea className="control" rows={2} value={requirementDescription} onChange={(event) => setRequirementDescription(event.target.value)} placeholder="需求描述" />
                  <textarea className="control" rows={4} value={criteriaText} onChange={(event) => setCriteriaText(event.target.value)} placeholder={"验收标准，每行一条\n例如：请求成功时返回账户信息"} />
                  <button className="button secondary" disabled={busy || !requirementTitle.trim() || !criteriaText.trim()} onClick={createRequirement}>保存需求草稿</button>
                </section>

                <section className="panel">
                  <div className="section-heading"><div><span className="eyebrow">CODE CHANGE</span><h2>创建验证任务</h2></div></div>
                  <p className="muted">只需选择已确认的需求版本和本次代码变更。测试范围由外部执行器根据需求与 Diff 自主推导。</p>
                  <label className="field-label">已确认需求</label>
                  <select className="control" value={selectedRequirement} onChange={(event) => setSelectedRequirement(event.target.value)}>
                    <option value="">选择需求</option>
                    {confirmedRequirements.map((item) => <option key={item.requirement_id} value={item.requirement_id}>{item.title} · v{item.version}</option>)}
                  </select>
                  <label className="field-label">基线 Commit</label>
                  <select className="control mono" value={baseSha} onChange={(event) => setBaseSha(event.target.value)}>
                    <option value="">选择基线提交</option>
                    {revisions.map((item) => <option key={item.sha} value={item.sha}>{item.short_sha} · {item.message}</option>)}
                  </select>
                  <label className="field-label">目标 Commit</label>
                  <select className="control mono" value={targetSha} onChange={(event) => setTargetSha(event.target.value)}>
                    <option value="">选择目标提交</option>
                    {revisions.map((item) => <option key={item.sha} value={item.sha}>{item.short_sha} · {item.message}</option>)}
                  </select>
                  <div className="diff-summary">
                    <span>变更范围</span><strong>{baseSha && targetSha ? `${shortSha(baseSha)} → ${shortSha(targetSha)}` : "请选择两个不同的 Commit"}</strong>
                  </div>
                  <button className="button primary full" disabled={busy || !selectedRequirement || !baseSha || !targetSha || baseSha === targetSha} onClick={createTask}>创建验证任务</button>
                  <div className="info-note">QEP 将固定需求快照、Commit SHA 与 Diff，并交由 qe-monitor 执行。此处不需要填写测试提示词或用例。</div>
                </section>
              </div>

              {selectedTask && (
                <section className="panel report-panel">
                  <div className="section-heading"><div><span className="eyebrow">VERIFICATION RESULT</span><h2>验证报告</h2></div><span className={`status-tag ${selectedTask.status}`}>{statusLabel(selectedTask.status)}</span></div>
                  <div className="task-identity">
                    <span>任务 <code>{selectedTask.task_id}</code></span>
                    <span>目标 SHA <code>{selectedTask.target_commit_sha}</code></span>
                    <span>需求 <strong>{selectedTask.requirement_snapshot.title}</strong></span>
                  </div>
                  {selectedTask.report ? (
                    <>
                      <div className="report-summary"><span className={`verdict-tag ${(selectedTask.verdict || "").toLowerCase()}`}>{statusLabel(selectedTask.verdict || "")}</span><p>{selectedTask.report.summary}</p></div>
                      <div className="report-columns">
                        <div><h3>发现的问题 ({selectedTask.report.findings.length})</h3>
                          {selectedTask.report.findings.map((finding, index) => <article className="finding" key={index}><div><span className={`severity ${finding.severity}`}>{finding.severity}</span><strong>{finding.title}</strong></div><p>{finding.detail}</p>{finding.file && <code>{finding.file}</code>}</article>)}
                          {!selectedTask.report.findings.length && <p className="empty-state">没有记录到缺陷发现</p>}
                        </div>
                        <div><h3>验证证据 ({selectedTask.report.evidence.length})</h3>
                          {selectedTask.report.evidence.map((item, index) => <article className="evidence" key={index}><code>{item.file}</code><p>{item.detail}</p></article>)}
                          {!selectedTask.report.evidence.length && <p className="empty-state">暂无证据</p>}
                        </div>
                      </div>
                      <div className="decision-row">
                        <span>人工验收：<strong>{statusLabel(selectedTask.human_decision)}</strong></span>
                        <div>
                          <button className="button secondary" disabled={busy || !["completed", "failed", "blocked", "cancelled"].includes(selectedTask.status)} onClick={retryTask}>重新验证 · 第 {selectedTask.requested_attempt + 1} 次</button>
                          <button className="button secondary" disabled={busy || selectedTask.human_decision !== "pending"} onClick={() => decide("rejected")}>拒绝</button>
                          <button className="button secondary" disabled={busy || selectedTask.human_decision !== "pending"} onClick={() => decide("accepted_with_follow_up")}>接受并跟进</button>
                          <button className="button primary" disabled={busy || selectedTask.human_decision !== "pending"} onClick={() => decide("accepted")}>接受报告</button>
                        </div>
                      </div>
                    </>
                  ) : <p className="empty-state">任务尚未生成验证报告。可刷新查看最新执行状态。</p>}
                </section>
              )}
            </>
          )}
        </section>
      </section>
      <footer className="page-footer"><span>QEP · Requirement-driven verification</span><span>PostgreSQL · Exact Commit · Evidence-backed report</span></footer>
    </main>
  );
}
