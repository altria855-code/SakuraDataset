import { useCallback, useEffect, useMemo, useRef, useState, type Dispatch, type ReactNode, type SetStateAction } from "react";
import { api } from "./api";
import type { AudioRow, ComponentInfo, EpisodeSkip, EpisodeSummary, Issue, Job, ModelInfo, ProjectDetail, ProjectSummary, ProjectTargetData, ProjectTargetEpisode, QcData, Settings, SetupStatus, SpeakerData, Stage } from "./types";

const STAGES: { id: Stage; label: string; hint: string }[] = [
  { id: "projects", label: "① 项目", hint: "项目与剧集总览" },
  { id: "import", label: "② 导入", hint: "选择片源并探测" },
  { id: "media", label: "③ 抽音/分离", hint: "音轨与人声" },
  { id: "subtitles", label: "④ 字幕/切句", hint: "字幕与片段" },
  { id: "speakers", label: "⑤ 声纹", hint: "命名与选目标" },
  { id: "asr", label: "⑥ 目标 ASR", hint: "逐行转写" },
  { id: "qc", label: "⑦ QC", hint: "自动过滤" },
  { id: "export", label: "⑧ 复核/导出", hint: "数据集输出" },
];

function thumbUrl(projectId: string, episodeId: string): string {
  return `/api/projects/${encodeURIComponent(projectId)}/episodes/${encodeURIComponent(episodeId)}/thumbnail`;
}

function seconds(value?: string): string {
  const number = Number(value);
  if (!Number.isFinite(number) || number <= 0) return "—";
  const minutes = Math.floor(number / 60);
  const rest = Math.round(number % 60);
  return `${minutes}:${String(rest).padStart(2, "0")}`;
}

function languageLabel(value?: string): string {
  return !value || value === "und" ? "未标语言" : value;
}

function nextEpisodeId(episodes: EpisodeSummary[]): string {
  let index = episodes.length + 1;
  const ids = new Set(episodes.map((episode) => episode.id));
  while (ids.has(`ep${String(index).padStart(2, "0")}`)) index += 1;
  return `ep${String(index).padStart(2, "0")}`;
}

function Modal({
  title,
  children,
  onClose,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
}) {
  return (
    <div className="modal-mask" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <div className="modal">
        <div className="modal-head">
          <h2>{title}</h2>
          <button className="icon-btn" onClick={onClose} aria-label="关闭">×</button>
        </div>
        {children}
      </div>
    </div>
  );
}

export default function App() {
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ProjectDetail | null>(null);
  const [stage, setStage] = useState<Stage>("projects");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [issues, setIssues] = useState<Issue[]>([]);
  const [job, setJob] = useState<Job | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [newProjectOpen, setNewProjectOpen] = useState(false);
  const [newProjectName, setNewProjectName] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<ProjectSummary | null>(null);
  const [deleteConfirmed, setDeleteConfirmed] = useState(false);
  const [sourcePath, setSourcePath] = useState("");
  const [subtitlePaths, setSubtitlePaths] = useState<Record<string, string>>({});
  const [selectedEpisode, setSelectedEpisode] = useState<string | null>(null);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [components, setComponents] = useState<ComponentInfo[]>([]);
  const [setupStatus, setSetupStatus] = useState<SetupStatus | null>(null);
  const [setupOpen, setSetupOpen] = useState(false);
  const [issuesCollapsed, setIssuesCollapsed] = useState(false);
  const [modelMirror, setModelMirror] = useState("");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [modelPath, setModelPath] = useState("");
  const [embeddingPath, setEmbeddingPath] = useState("");
  const [asrPath, setAsrPath] = useState("");
  const [speakers, setSpeakers] = useState<SpeakerData | null>(null);
  const [projectTarget, setProjectTarget] = useState<ProjectTargetData | null>(null);
  const [asrRows, setAsrRows] = useState<AudioRow[]>([]);
  const [qc, setQc] = useState<QcData | null>(null);
  const [qcMinDuration, setQcMinDuration] = useState(0.4);
  const [qcMinDb, setQcMinDb] = useState(-60);
  const autoQcStarted = useRef(false);
  const [exportRoot, setExportRoot] = useState("");
  const [exportResult, setExportResult] = useState<string | null>(null);
  const [exportSelected, setExportSelected] = useState<Record<string, boolean>>({});
  const [targetName, setTargetName] = useState("kagami");

  const refreshProjects = useCallback(async () => {
    try {
      const list = await api.listProjects();
      setProjects(list);
      if (!selectedId && list[0]) setSelectedId(list[0].id);
      if (selectedId && !list.some((project) => project.id === selectedId)) {
        setSelectedId(list[0]?.id ?? null);
        setDetail(null);
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    }
  }, [selectedId]);

  const refreshDetail = useCallback(async () => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    try {
      const next = await api.getProject(selectedId);
      setDetail(next);
      setSelectedEpisode((current) => current ?? next.episodes[0]?.id ?? null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    }
  }, [selectedId]);

  const refreshIssues = useCallback(async () => {
    try {
      setIssues(await api.issues());
    } catch {
      // issues are advisory; a broken issues endpoint must not break the app
    }
  }, []);

  const refreshModels = useCallback(async () => {
    try {
      const payload = await api.getModels();
      setModels(payload.models);
      setModelMirror(payload.mirror);
    } catch {
      // model catalog is optional until the settings page is opened
    }
  }, []);

  const refreshComponents = useCallback(async () => {
    try {
      setComponents((await api.getComponents()).components);
    } catch {
      // component catalog is optional until the settings page is opened
    }
  }, []);

  const loadStageData = useCallback(async () => {
    const episodeId = detail?.episodes.find((episode) => episode.id === selectedEpisode)?.id
      ?? detail?.episodes[0]?.id;
    if (!selectedId || !episodeId) return;
    try {
      if (stage === "speakers") {
        const project = await api.getProjectTarget(selectedId);
        const perEpisode = await api.getSpeakers(selectedId, episodeId);
        setProjectTarget(project);
        setSpeakers({ ...perEpisode, global: (project as { global?: SpeakerData["global"] }).global ?? null });
      } else if (stage === "asr") {
        setAsrRows((await api.getProjectAsr(selectedId)).rows);
      } else if (stage === "qc" || stage === "export") {
        setQc(await api.getProjectQc(selectedId));
        if (stage === "export") {
          setProjectTarget(await api.getProjectTarget(selectedId));
        }
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
      if (stage === "speakers") setSpeakers(null);
    }
  }, [detail, selectedEpisode, selectedId, stage]);

  useEffect(() => {
    setLoading(true);
    Promise.all([
      refreshProjects(),
      refreshIssues(),
      api.getSettings().then((value) => {
        setSettings(value);
        setModelPath(value.separator_model ?? "");
        setEmbeddingPath(value.embedding_model ?? "");
        setAsrPath(value.asr_model ?? "");
      }),
      refreshModels(),
      refreshComponents(),
      api.getSetupStatus().then((status) => {
        setSetupStatus(status);
        if (!status.ready) setSetupOpen(true);
      }),
    ]).finally(() => setLoading(false));
  }, [refreshProjects, refreshIssues, refreshModels, refreshComponents]);

  useEffect(() => {
    void loadStageData();
  }, [loadStageData]);

  useEffect(() => {
    if (stage === "qc" && detail && !autoQcStarted.current) {
      autoQcStarted.current = true;
      void startJob(() => api.runProjectQc(detail.id, qcMinDuration, qcMinDb));
    }
    if (stage !== "qc") autoQcStarted.current = false;
  }, [stage, detail, qcMinDuration, qcMinDb]);

  useEffect(() => {
    if (!projectTarget) return;
    setExportSelected(Object.fromEntries(
      projectTarget.episodes.filter((episode) => episode.included && episode.has_target).map((episode) => [episode.id, true]),
    ));
  }, [projectTarget?.project_id, projectTarget?.episodes.map((episode) => `${episode.id}:${episode.included}:${episode.has_target}`).join(",")]);

  useEffect(() => {
    refreshDetail();
  }, [refreshDetail]);

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 2800);
    return () => window.clearTimeout(timer);
  }, [toast]);

  useEffect(() => {
    if (!job || ["done", "failed", "cancelled"].includes(job.status)) return;
    const timer = window.setInterval(async () => {
      try {
        const next = await api.getJob(job.id);
        setJob(next);
        if (next.status === "done") {
          setToast(`${next.kind} 完成`);
          if ((next.kind === "export" || next.kind === "export-merged") && next.result && typeof next.result === "object" && "export_dir" in next.result) {
            setExportResult(String((next.result as { export_dir?: unknown }).export_dir ?? ""));
          }
          if (next.kind.startsWith("model:") || next.kind.startsWith("component:")) {
            const value = await api.getSettings();
            setSettings(value);
            setModelPath(value.separator_model ?? "");
            setEmbeddingPath(value.embedding_model ?? "");
            setAsrPath(value.asr_model ?? "");
            await Promise.all([refreshModels(), refreshComponents()]);
            setSetupStatus(await api.getSetupStatus());
          }
          await Promise.all([refreshDetail(), refreshIssues(), loadStageData()]);
        }
        if (next.status === "failed") {
          setError(next.error || "任务失败");
          await refreshIssues();
        }
      } catch (reason) {
        setError(reason instanceof Error ? reason.message : String(reason));
      }
    }, 650);
    return () => window.clearInterval(timer);
  }, [job, refreshDetail, refreshIssues, loadStageData, refreshModels, refreshComponents]);

  async function pickPath(kind: "video" | "subtitle" | "model"): Promise<string | null> {
    const bridge = window.pywebview?.api;
    if (bridge?.pick_file) {
      return (await bridge.pick_file(kind)) || null;
    }
    const message = kind === "video"
      ? "输入片源完整路径"
      : kind === "subtitle"
        ? "输入 ASS/SRT 字幕完整路径"
        : "输入分离模型完整路径";
    return window.prompt(message)?.trim() || null;
  }

  async function startJob(action: () => Promise<Job>) {
    setError(null);
    try {
      setJob(await action());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    }
  }

  function currentEpisodeId(): string | undefined {
    return detail?.episodes.find((episode) => episode.id === selectedEpisode)?.id ?? detail?.episodes[0]?.id;
  }

  async function pickFolder(): Promise<string | null> {
    const bridge = window.pywebview?.api;
    if (bridge?.pick_folder) return (await bridge.pick_folder()) || null;
    return window.prompt("输入导出文件夹完整路径")?.trim() || null;
  }

  async function setTargetCluster(clusterId: number, referenceLineId: number) {
    if (!selectedId) return;
    const episodeId = currentEpisodeId();
    if (!episodeId) return;
    const name = targetName.trim() || "target";
    try {
      await api.target(selectedId, episodeId, referenceLineId, name, name);
      await Promise.all([refreshDetail(), loadStageData()]);
      setProjectTarget(await api.getProjectTarget(selectedId));
      setToast(`目标角色已设为 ${name}`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    }
  }

  async function createProject() {
    const name = newProjectName.trim();
    if (!name) return;
    try {
      const created = await api.createProject(name);
      setNewProjectOpen(false);
      setNewProjectName("");
      await refreshProjects();
      setSelectedId(created.id);
      setStage("projects");
      setToast(`已创建项目：${created.name}`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    }
  }

  async function saveSettings() {
    const payload: { separator_model?: string; embedding_model?: string; asr_model?: string } = {};
    if (modelPath.trim()) payload.separator_model = modelPath.trim();
    if (embeddingPath.trim()) payload.embedding_model = embeddingPath.trim();
    if (asrPath.trim()) payload.asr_model = asrPath.trim();
    if (Object.keys(payload).length === 0) return;
    try {
      const next = await api.updateSettings(payload);
      setSettings(next);
      setSettingsOpen(false);
      setToast("模型设置已保存");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    }
  }

  async function downloadComponent(componentId: string) {
    setError(null);
    try {
      setJob(componentId === "ml" ? await api.downloadMl() : await api.downloadFfmpeg());
      setToast(componentId === "ml" ? "开始安装 ML 依赖（体积较大）" : "开始下载 FFmpeg");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    }
  }

  async function downloadModelById(modelId: string, source: "official" | "mirror") {
    setError(null);
    try {
      setJob(await api.downloadModel(modelId, source));
      setToast(source === "official" ? "从官方源开始下载" : "从镜像源开始下载");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    }
  }

  async function confirmDelete() {
    if (!deleteTarget) return;
    try {
      await api.deleteProject(deleteTarget.id);
      const removed = deleteTarget;
      setDeleteTarget(null);
      setDeleteConfirmed(false);
      if (selectedId === removed.id) {
        setSelectedId(null);
        setDetail(null);
      }
      await refreshProjects();
      setToast(`已删除项目：${removed.name}`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    }
  }

  async function setGlobalTarget(clusterId: number) {
    if (!selectedId) return;
    const name = targetName.trim() || "target";
    try {
      await api.globalTarget(selectedId, clusterId, name, name);
      await Promise.all([refreshDetail(), loadStageData()]);
      setToast(`跨集目标角色已设为 ${name}`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    }
  }

  async function toggleProjectEpisode(episodeId: string, included: boolean) {
    if (!selectedId || !projectTarget) return;
    const episodes = Object.fromEntries(projectTarget.episodes.map((episode) => [episode.id, episode.id === episodeId ? included : episode.included]));
    try {
      setProjectTarget(await api.updateProjectTarget(selectedId, { episodes }));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    }
  }

  async function saveProjectName() {
    if (!selectedId || !projectTarget) return;
    const name = targetName.trim();
    if (!name) return;
    try {
      setProjectTarget(await api.updateProjectTarget(selectedId, { speaker_id: name, display_name: name }));
      setToast(`项目角色名已保存：${name}`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    }
  }

  async function saveSkip(episodeId: string, skip: EpisodeSkip) {
    if (!detail) return;
    try {
      await api.updateSkip(detail.id, episodeId, skip);
      await refreshDetail();
      setToast("片头片尾设置已保存；请重新切句");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    }
  }

  async function importEpisode() {
    if (!detail) return;
    const path = sourcePath.trim() || (await pickPath("video"));
    if (!path) return;
    setSourcePath(path);
    const episodeId = nextEpisodeId(detail.episodes);
    try {
      await api.importEpisode(detail.id, episodeId, path);
      setSourcePath("");
      setSelectedEpisode(episodeId);
      await refreshDetail();
      setToast(`已导入 ${episodeId}`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    }
  }

  async function importSubtitle(episode: EpisodeSummary) {
    if (!detail) return;
    const path = await pickPath("subtitle");
    if (!path) return;
    setSubtitlePaths((previous) => ({ ...previous, [episode.id]: path }));
    await startJob(() => api.subtitles(detail.id, episode.id, path));
  }

  const stats = useMemo(() => {
    const episodes = detail?.episodes ?? [];
    return {
      episodes: episodes.length,
      extracted: episodes.filter((episode) => episode.files.source_wav).length,
      separated: episodes.filter((episode) => episode.files.vocals).length,
      cut: episodes.filter((episode) => episode.files.lines > 0).length,
      clips: episodes.reduce((total, episode) => total + episode.files.clips, 0),
    };
  }, [detail]);

  const activeEpisode = detail?.episodes.find((episode) => episode.id === selectedEpisode) ?? detail?.episodes[0];

  return (
    <div className={`app ${issuesCollapsed ? "issues-collapsed" : ""}`}>
      <aside className="rail">
        <div className="brand">
          <span className="flower">🌸</span>
          <div><b>Sakura</b><span>Dataset Studio</span></div>
        </div>
        <h2>项目</h2>
        <div className="project-list">
          {projects.length === 0 && <div className="muted small">还没有项目</div>}
          {projects.map((project) => (
            <div
              key={project.id}
              className={`project-row ${project.id === selectedId ? "active" : ""}`}
              onClick={() => { setSelectedId(project.id); setStage("projects"); }}
            >
              <div className="pinfo">
                <b>{project.name}</b>
                <span>{project.episode_count} 集 · {project.id}</span>
              </div>
              <button
                className="project-del"
                title="删除整个项目"
                onClick={(event) => {
                  event.stopPropagation();
                  setDeleteTarget(project);
                  setDeleteConfirmed(false);
                }}
              >🗑</button>
            </div>
          ))}
        </div>
        <button className="btn primary wide" onClick={() => setNewProjectOpen(true)}>＋ 新建项目</button>
        <div className="rail-stats">
          <div><span>项目</span><b>{projects.length}</b></div>
          <div><span>剧集</span><b>{stats.episodes}</b></div>
          <div><span>已抽音</span><b>{stats.extracted}</b></div>
          <div><span>已切句</span><b>{stats.cut}</b></div>
        </div>
        <div className="rail-note">本地管线 · 不上传片源 · 模型不内置</div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div>
            <div className="eyebrow">{settingsOpen ? "SETTINGS" : (detail ? detail.name : "Sakura Dataset")}</div>
            <h1>{settingsOpen ? "设置" : (STAGES.find((item) => item.id === stage)?.hint ?? "项目与剧集")}</h1>
          </div>
          <div className="top-actions">
            {!settingsOpen && detail && detail.episodes.length > 0 && (
              <select
                className="episode-select"
                value={selectedEpisode ?? detail.episodes[0].id}
                onChange={(event) => setSelectedEpisode(event.target.value)}
              >
                {detail.episodes.map((episode) => <option key={episode.id} value={episode.id}>{episode.id}</option>)}
              </select>
            )}
            {settingsOpen
              ? <button className="btn small" onClick={() => setSettingsOpen(false)}>← 返回项目</button>
              : <button className="btn small" onClick={() => { setSettingsOpen(true); setModelPath(settings?.separator_model ?? ""); setEmbeddingPath(settings?.embedding_model ?? ""); setAsrPath(settings?.asr_model ?? ""); }}>⚙ 设置</button>}
            {job && !["done", "failed", "cancelled"].includes(job.status) && (
              <span className="job-pill">{job.message || job.kind} {Math.round(job.progress * 100)}%</span>
            )}
            {job && job.status === "running" && <button className="btn small" onClick={() => api.cancelJob(job.id)}>取消</button>}
          </div>
        </header>

        {!settingsOpen && (
          <nav className="stage-nav">
            {STAGES.map((item) => {
              const disabled = item.id !== "projects" && !detail;
              return (
                <button
                  key={item.id}
                  className={`stage-tab ${stage === item.id ? "active" : ""}`}
                  disabled={disabled}
                  onClick={() => setStage(item.id)}
                >
                  <b>{item.label}</b><span>{item.hint}</span>
                </button>
              );
            })}
          </nav>
        )}

        {loading ? <div className="panel">加载中…</div> : null}
        {settingsOpen ? (
          <SettingsScreen
            settings={settings}
            models={models}
            components={components}
            modelMirror={modelMirror}
            modelPath={modelPath}
            setModelPath={setModelPath}
            embeddingPath={embeddingPath}
            setEmbeddingPath={setEmbeddingPath}
            asrPath={asrPath}
            setAsrPath={setAsrPath}
            onPickModel={async () => { const picked = await pickPath("model"); return picked; }}
            onPickFolder={pickFolder}
            onSave={saveSettings}
            onDownload={(id, source) => downloadModelById(id, source)}
            onDownloadComponent={downloadComponent}
            downloading={Boolean(job && (job.kind.startsWith("model:") || job.kind.startsWith("component:")) && !["done", "failed", "cancelled"].includes(job.status))}
          />
        ) : (
          <>
        {!loading && stage === "projects" && (
          <ProjectsScreen
            detail={detail}
            projects={projects}
            onOpenProject={(id) => { setSelectedId(id); setStage("projects"); }}
            onGoImport={() => detail && setStage("import")}
          />
        )}
        {!loading && stage === "import" && detail && (
          <ImportScreen
            detail={detail}
            sourcePath={sourcePath}
            setSourcePath={setSourcePath}
            onPick={async () => { const path = await pickPath("video"); if (path) setSourcePath(path); }}
            onImport={importEpisode}
            onSaveSkip={saveSkip}
            selectedEpisode={activeEpisode}
            onSelectEpisode={setSelectedEpisode}
          />
        )}
        {!loading && stage === "media" && detail && (
          <MediaScreen
            detail={detail}
            onExtract={(episodeId) => startJob(() => api.extract(detail.id, episodeId))}
            onSeparate={(episodeId) => startJob(() => api.separate(detail.id, episodeId))}
            onExtractAll={() => startJob(() => api.extractAll(detail.id))}
            modelReady={Boolean(settings?.model_exists)}
          />
        )}
        {!loading && stage === "subtitles" && detail && (
          <SubtitlesScreen
            detail={detail}
            subtitlePaths={subtitlePaths}
            onRun={(episode) => importSubtitle(episode)}
            onCut={(episode, path) => startJob(() => api.cut(detail.id, episode.id, path))}
            onCutAll={() => startJob(() => api.cutAll(detail.id))}
          />
        )}
        {!loading && stage === "speakers" && detail && activeEpisode && (
          <SpeakersScreen
            data={speakers}
            targetName={targetName}
            setTargetName={setTargetName}
            onEmbed={() => startJob(() => api.embed(detail.id, activeEpisode.id))}
            onCluster={() => startJob(() => api.cluster(detail.id, activeEpisode.id, speakers?.clusters[0]?.members[0] ?? 1, 6))}
            onSetTarget={(clusterId, referenceLineId) => setTargetCluster(clusterId, referenceLineId)}
            onDeleteSample={async (lineId) => {
              await api.deleteSpeakerSample(detail.id, activeEpisode.id, lineId);
              await loadStageData();
            }}
            projectTarget={projectTarget}
            onToggleEpisode={toggleProjectEpisode}
            onSaveProjectName={saveProjectName}
            onGlobalCluster={() => startJob(() => api.globalCluster(detail.id, 6))}
            onGlobalTarget={setGlobalTarget}
          />
        )}
        {!loading && stage === "asr" && detail && (
          <AsrScreen
            rows={asrRows}
            onRun={() => startJob(() => api.asrTargetProject(detail.id))}
            onEdit={async (row, value) => {
              if (!row.episode) return;
              await api.updateAsr(detail.id, row.episode, row.id, value);
              setAsrRows((previous) => previous.map((item) => item.episode === row.episode && item.id === row.id ? { ...item, text_ja: value } : item));
            }}
            onDelete={async (row) => {
              if (!row.episode) return;
              await api.deleteAsr(detail.id, row.episode, row.id);
              setAsrRows((previous) => previous.filter((item) => !(item.episode === row.episode && item.id === row.id)));
            }}
          />
        )}
        {!loading && stage === "qc" && detail && activeEpisode && (
          <QcScreen
            data={qc}
            minDuration={qcMinDuration}
            minDb={qcMinDb}
            setMinDuration={setQcMinDuration}
            setMinDb={setQcMinDb}
            onRun={() => startJob(() => api.runProjectQc(detail.id, qcMinDuration, qcMinDb))}
          />
        )}
        {!loading && stage === "export" && detail && activeEpisode && (
          <ExportScreen
            qc={qc}
            exportRoot={exportRoot}
            setExportRoot={setExportRoot}
            exportResult={exportResult}
            onPickFolder={async () => { const picked = await pickFolder(); if (picked) setExportRoot(picked); }}
            onExport={() => startJob(() => api.exportEpisode(detail.id, activeEpisode.id, exportRoot || undefined))}
            episodes={projectTarget?.episodes ?? []}
            activeEpisodeId={activeEpisode.id}
            selectedEpisodes={exportSelected}
            setSelectedEpisodes={setExportSelected}
            onExportMerged={() => startJob(() => api.exportMerged(
              detail.id,
              exportRoot || undefined,
              Object.entries(exportSelected).filter(([, selected]) => selected).map(([episodeId]) => episodeId),
            ))}
          />
        )}
          </>
        )}
      </main>

      <aside className={`issues ${issuesCollapsed ? "collapsed" : ""}`}>
        <div className="issues-head">
          <h3>报错报告</h3>
          <span className="badge">{issues.length}</span>
          <button className="btn small" title={issuesCollapsed ? "展开报错报告" : "收起报错报告"} onClick={() => setIssuesCollapsed((value) => !value)}>{issuesCollapsed ? "⟨" : "⟩"}</button>
        </div>
        <div className="issues-list">
          {error && <div className="issue error"><b>当前错误</b><span>{error}</span><button onClick={() => setError(null)}>清除</button></div>}
          {issues.map((issue) => (
            <div className="issue" key={issue.job_id}>
              <b>{issue.kind} · {issue.episode_id || issue.project_id}</b>
              <span>{issue.message}</span>
            </div>
          ))}
          {!error && issues.length === 0 && <div className="muted small">还没有错误。任务失败会出现在这里。</div>}
        </div>
      </aside>

      {setupOpen && setupStatus && (
        <Modal title="首次启动：安装运行组件" onClose={() => setSetupOpen(false)}>
          <p className="muted" style={{ fontSize: 12 }}>
            程序本体已安装。下面这些组件和模型不随安装包分发，需要你按需下载；下载失败可以稍后再试。
          </p>
          <div className="setup-list">
            {setupStatus.items.map((item) => (
              <div className={`setup-item ${item.installed ? "ready" : ""}`} key={item.id}>
                <span className="setup-icon">{item.installed ? "✓" : "!"}</span>
                <div><b>{item.name}</b><small>{item.description}</small></div>
                <span className={`pill ${item.installed ? "done" : ""}`}>{item.installed ? "已安装" : "缺失"}</span>
              </div>
            ))}
          </div>
          <div className="note">模型支持官方源和镜像源；FFmpeg 和 PyTorch/ML 依赖可在设置页下载。</div>
          <div className="modal-foot">
            <button className="btn" onClick={() => setSetupOpen(false)}>稍后</button>
            <button className="btn primary" onClick={() => { setSetupOpen(false); setSettingsOpen(true); setModelPath(settings?.separator_model ?? ""); setEmbeddingPath(settings?.embedding_model ?? ""); setAsrPath(settings?.asr_model ?? ""); }}>去设置页安装</button>
          </div>
        </Modal>
      )}

      {newProjectOpen && (
        <Modal title="新建项目" onClose={() => setNewProjectOpen(false)}>
          <div className="form-field">
            <label>项目名称</label>
            <input autoFocus value={newProjectName} onChange={(event) => setNewProjectName(event.target.value)} placeholder="例如：lucky_star_ep06" onKeyDown={(event) => event.key === "Enter" && createProject()} />
            <span className="hint">项目目录会创建在 SakuraDataset/projects 下；目标角色到 ⑤ 再选。</span>
          </div>
          <div className="modal-foot">
            <button className="btn" onClick={() => setNewProjectOpen(false)}>取消</button>
            <button className="btn primary" disabled={!newProjectName.trim()} onClick={createProject}>创建项目</button>
          </div>
        </Modal>
      )}

      {deleteTarget && (
        <Modal title={`删除项目：${deleteTarget.name}`} onClose={() => setDeleteTarget(null)}>
          <div className="danger-box">
            <h3>⚠ 永久删除整个项目</h3>
            <p>将删除项目目录内的片源副本、抽音、vocals/other、字幕、切片段、ASR、声纹、QC 和项目内导出。</p>
            <p><b>外部引用的源视频、项目外的导出文件夹不会被删除。</b></p>
            <label className="check-line">
              <input type="checkbox" checked={deleteConfirmed} onChange={(event) => setDeleteConfirmed(event.target.checked)} />
              我确认删除整个项目，不可恢复。
            </label>
          </div>
          <div className="modal-foot">
            <button className="btn" onClick={() => setDeleteTarget(null)}>取消</button>
            <button className="btn danger" disabled={!deleteConfirmed} onClick={confirmDelete}>永久删除</button>
          </div>
        </Modal>
      )}

      {toast && <div className="toast">{toast}</div>}
    </div>
  );
}

function AudioLine({ row, display = "zh", onDelete }: { row: AudioRow; display?: "zh" | "ja"; onDelete?: () => void }) {
  const text = display === "ja" ? (row.text_ja || row.text_zh) : (row.text_zh || row.text_ja);
  return (
    <div className="audio-line">
      <div className="audio-meta"><b>{row.episode ? `${row.episode} #${row.id}` : row.id}</b><span>{row.start != null ? `${Number(row.start).toFixed(2)}s` : row.file}</span></div>
      <audio controls preload="none" src={row.url} />
      <div className="audio-text"><span className="text-label">{display === "ja" ? "日文" : "中文"}</span>{text || "—"}{onDelete && <button className="sample-del" onClick={onDelete}>删除</button>}</div>
    </div>
  );
}

function SpeakersScreen({
  data,
  targetName,
  setTargetName,
  onEmbed,
  onCluster,
  onSetTarget,
  onDeleteSample,
  projectTarget,
  onToggleEpisode,
  onSaveProjectName,
  onGlobalCluster,
  onGlobalTarget,
}: {
  data: SpeakerData | null;
  targetName: string;
  setTargetName: (value: string) => void;
  onEmbed: () => void;
  onCluster: () => void;
  onSetTarget: (clusterId: number, referenceLineId: number) => void;
  onDeleteSample: (lineId: number) => void;
  projectTarget: ProjectTargetData | null;
  onToggleEpisode: (episodeId: string, included: boolean) => void;
  onSaveProjectName: () => void;
  onGlobalCluster: () => void;
  onGlobalTarget: (clusterId: number) => void;
}) {
  if (!data) {
    return (
      <section className="panel">
        <div className="section-title"><div><h2>声纹 / 目标角色</h2><p className="muted">先跑声纹，再聚类；聚类后从每个簇里挑出目标角色。</p></div></div>
        <div className="empty-box">还没有声纹聚类结果。<div className="actions" style={{ justifyContent: "center", marginTop: 12 }}><button className="btn" onClick={onEmbed}>运行声纹</button><button className="btn primary" onClick={onCluster}>聚类并查看</button></div></div>
        <div className="note">首次使用需要先在 ⚙ 设置里选择动漫声纹模型。声纹和聚类是本地模型，不会上传音频。</div>
      </section>
    );
  }
  return (
    <section className="panel">
      <div className="section-title">
        <div><h2>声纹 / 目标角色</h2><p className="muted">{data.episode} · {data.k ?? 6} 个簇 · 目标 {data.target?.speaker_id ?? "未选择"}</p></div>
        <div className="actions"><button className="btn small" onClick={onEmbed}>重跑声纹</button><button className="btn small" onClick={onCluster}>当前集聚类</button><button className="btn small primary" onClick={onGlobalCluster}>跨集全局聚类</button></div>
      </div>
      {projectTarget && projectTarget.episodes.some((episode) => episode.has_target) && (
        <div className="project-target">
          <div className="target-head">
            <div><h3>项目角色 · {projectTarget.display_name || projectTarget.speaker_id || "未命名"}</h3><span className="muted small">勾选集参与后面的目标角色音频</span></div>
            <span className="pill done">{projectTarget.total} 条</span>
          </div>
          <div className="episode-checks">
            {projectTarget.episodes.map((episode) => (
              <label key={episode.id} className={episode.has_target ? "" : "disabled"}>
                <input type="checkbox" checked={episode.included} disabled={!episode.has_target} onChange={(event) => onToggleEpisode(episode.id, event.target.checked)} />
                <span>{episode.id}</span><small>{episode.has_target ? `${episode.size} 条` : "未选目标"}</small>
              </label>
            ))}
          </div>
          <div className="audio-scroll">
            {projectTarget.audio.map((row) => <AudioLine key={`${row.episode}-${row.id}`} row={row} display="zh" />)}
            {projectTarget.audio.length === 0 && <div className="muted small">当前没有参与的角色音频。</div>}
          </div>
        </div>
      )}
      {data.global && data.global.clusters.length > 0 ? (
        <div className="global-clusters">
          <div className="section-title" style={{ marginTop: 0 }}>
            <div><h3>跨集簇 · 同一角色共享簇</h3><p className="muted">只显示 ⑤ 勾选参与集的音频；取消某集后，该集不会出现在簇里。</p></div>
            <span className="pill done">{data.global.k} 簇</span>
          </div>
          <div className="picker-line">
            <input value={targetName} onChange={(event) => setTargetName(event.target.value)} placeholder="项目角色名，例如 kagami" />
            <button className="btn small" onClick={onSaveProjectName}>保存角色名</button>
          </div>
          <div className="cluster-grid">
            {data.global.clusters.map((cluster) => (
              <div className={`cluster-card ${data.global?.target_cluster === cluster.id ? "active" : ""}`} key={cluster.id}>
                <div className="ep-head"><b>global_cluster_{cluster.id}</b><span className="pill">{cluster.size} 条</span></div>
                <div className="cluster-samples">
                  {cluster.samples.map((row) => <AudioLine key={`${row.episode}-${row.id}`} row={row} />)}
                </div>
                <button className="btn small primary wide" onClick={() => onGlobalTarget(cluster.id)}>设为目标角色</button>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="note">还没有跨集簇。先跑各集声纹，再点“跨集全局聚类”，同一角色才会落到同一个 global_cluster。</div>
      )}
      {!data.global && (
        <>
          <div className="speaker-target">
            <div className="target-head"><h3>当前集目标簇</h3><span className={`pill ${data.target ? "done" : ""}`}>{data.target ? `${data.target.size} 条` : "未选择"}</span></div>
            <div className="picker-line">
              <input value={targetName} onChange={(event) => setTargetName(event.target.value)} placeholder="项目角色名，例如 kagami" />
              <button className="btn small" onClick={onSaveProjectName}>保存角色名</button>
              <span className="hint" style={{ margin: 0 }}>点某个簇的“设为目标”</span>
            </div>
            <div className="audio-scroll">
              {data.target?.audio.map((row) => <AudioLine key={row.id} row={row} onDelete={() => onDeleteSample(row.id)} />)}
              {!data.target && <div className="muted small">在下面选一个簇作为目标角色。</div>}
            </div>
          </div>
          <div className="cluster-grid">
            {data.clusters.map((cluster) => (
              <div className={`cluster-card ${data.target?.cluster === cluster.id ? "active" : ""}`} key={cluster.id}>
                <div className="ep-head"><b>cluster_{cluster.id}</b><span className="pill">{cluster.size} 条</span></div>
                <div className="cluster-samples">
                  {cluster.samples.map((row) => <AudioLine key={row.id} row={row} onDelete={() => onDeleteSample(row.id)} />)}
                </div>
                <button className="btn small primary wide" disabled={!cluster.members.length} onClick={() => onSetTarget(cluster.id, cluster.members[0])}>设为目标</button>
              </div>
            ))}
          </div>
        </>
      )}
    </section>
  );
}

function AsrScreen({
  rows,
  onRun,
  onEdit,
  onDelete,
}: {
  rows: AudioRow[];
  onRun: () => void;
  onEdit: (row: AudioRow, value: string) => Promise<void>;
  onDelete: (row: AudioRow) => Promise<void>;
}) {
  return (
    <section className="panel">
      <div className="section-title">
        <div><h2>目标角色逐行 ASR</h2><p className="muted">显示 ⑤ 勾选参与的所有集的目标音频；文本可改，删除只影响 ⑥ 及之后。</p></div>
        <button className="btn small primary" onClick={onRun}>运行项目目标 ASR</button>
      </div>
      <div className="stat-row">
        <div className="stat"><b>{rows.length}</b><span>目标行</span></div>
        <div className="stat"><b>{rows.filter((row) => row.text_ja).length}</b><span>已有日文</span></div>
        <div className="stat"><b>{rows.filter((row) => !row.text_ja).length}</b><span>待转写</span></div>
        <div className="stat"><b>{new Set(rows.map((row) => row.episode).filter(Boolean)).size}</b><span>参与集</span></div>
      </div>
      <div className="audio-scroll tall">
        {rows.map((row) => (
          <div className="asr-row" key={`${row.episode}-${row.id}`}>
            <AudioLine row={row} />
            <textarea defaultValue={row.text_ja} placeholder="日文 ASR 文本" onBlur={(event) => { if (event.target.value !== row.text_ja) void onEdit(row, event.target.value); }} />
            <button className="btn small" onClick={() => void onDelete(row)}>删除</button>
          </div>
        ))}
        {rows.length === 0 && <div className="empty-box">还没有目标 ASR。先在 ⑤ 勾选参与集，再运行项目目标 ASR。</div>}
      </div>
    </section>
  );
}

function QcScreen({
  data,
  minDuration,
  minDb,
  setMinDuration,
  setMinDb,
  onRun,
}: {
  data: QcData | null;
  minDuration: number;
  minDb: number;
  setMinDuration: (value: number) => void;
  setMinDb: (value: number) => void;
  onRun: () => void;
}) {
  return (
    <section className="panel">
      <div className="section-title"><div><h2>自动 QC</h2><p className="muted">进入本页自动运行；⑥ 改文本/删行后也可手动重跑。</p></div><button className="btn small primary" onClick={onRun}>重新运行自动过滤</button></div>
      <div className="qc-thresholds">
        <label>最短时长 <input type="number" step="0.1" value={minDuration} onChange={(event) => setMinDuration(Number(event.target.value))} /> s</label>
        <label>最低能量 <input type="number" step="1" value={minDb} onChange={(event) => setMinDb(Number(event.target.value))} /> dB</label>
        <span className="hint">阈值只影响文本/音频 QC 分桶，不改音频。</span>
      </div>
      <div className="stat-row">
        <div className="stat"><b>{data?.counts.accept ?? 0}</b><span>accept</span></div>
        <div className="stat"><b>{data?.counts.uncertain ?? 0}</b><span>uncertain</span></div>
        <div className="stat"><b>{data?.counts.reject ?? 0}</b><span>reject</span></div>
        <div className="stat"><b>{data?.target_members ?? 0}</b><span>目标行</span></div>
      </div>
      <div className="audio-scroll tall">
        {data?.rows.map((row) => (
          <div className={`qc-row status-${row.status}`} key={`${row.episode}-${row.id}`}>
            <div className="audio-meta"><b>{row.episode ? `${row.episode} #${row.id}` : row.id}</b><span>{row.status}</span></div>
            <div className="audio-text">{row.text_ja || row.text_zh}</div>
            <span className={`pill ${row.status === "accept" ? "done" : row.status === "reject" ? "warn" : ""}`}>{row.reasons.join(", ") || row.status}</span>
          </div>
        ))}
        {!data && <div className="empty-box">还没有 QC。先完成 ⑥，再运行。</div>}
      </div>
    </section>
  );
}

function ExportScreen({
  qc,
  exportRoot,
  setExportRoot,
  exportResult,
  onPickFolder,
  onExport,
  onExportMerged,
  episodes,
  activeEpisodeId,
  selectedEpisodes,
  setSelectedEpisodes,
}: {
  qc: QcData | null;
  exportRoot: string;
  setExportRoot: (value: string) => void;
  exportResult: string | null;
  onPickFolder: () => void;
  onExport: () => void;
  onExportMerged: () => void;
  episodes: ProjectTargetEpisode[];
  activeEpisodeId: string;
  selectedEpisodes: Record<string, boolean>;
  setSelectedEpisodes: Dispatch<SetStateAction<Record<string, boolean>>>;
}) {
  const selectedCount = episodes.filter((episode) => episode.included && episode.has_target && selectedEpisodes[episode.id]).length;
  const activeAllowed = Boolean(episodes.find((episode) => episode.id === activeEpisodeId)?.included && episodes.find((episode) => episode.id === activeEpisodeId)?.has_target);
  return (
    <section className="panel">
      <div className="section-title"><div><h2>复核 / 导出</h2><p className="muted">导出由 ⑦ 的结果决定；只导出 accept，且严格使用 ⑤ 的目标成员。</p></div><div className="actions"><button className="btn small" disabled={selectedCount === 0} onClick={onExportMerged}>合并导出（{selectedCount} 集）</button><button className="btn small primary" disabled={!activeAllowed} onClick={onExport} title={activeAllowed ? "" : "当前集没有参与 ⑤ 的目标角色"}>导出本集</button></div></div>
      <div className="stat-row">
        <div className="stat"><b>{qc?.counts.accept ?? 0}</b><span>可导出</span></div>
        <div className="stat"><b>{qc?.counts.uncertain ?? 0}</b><span>待复核</span></div>
        <div className="stat"><b>{qc?.counts.reject ?? 0}</b><span>丢弃</span></div>
        <div className="stat"><b>3</b><span>格式</span></div>
      </div>
      <div className="export-episodes">
        <div className="section-title" style={{ marginTop: 0 }}><div><h3>合并导出的剧集</h3><p className="muted">只能选择 ⑤ 勾选且已选目标角色的集。</p></div></div>
        <div className="episode-checks">
          {episodes.length === 0 && <span className="muted small">还没有 ⑤ 的目标角色集。</span>}
          {episodes.map((episode) => (
            <label key={episode.id} className={episode.included && episode.has_target ? "" : "disabled"}>
              <input
                type="checkbox"
                checked={Boolean(selectedEpisodes[episode.id])}
                disabled={!episode.included || !episode.has_target}
                onChange={(event) => setSelectedEpisodes((previous) => ({ ...previous, [episode.id]: event.target.checked }))}
              />
              <span>{episode.id}</span>
              <small>{episode.has_target ? `${episode.size} 条` : "⑤未选目标"}</small>
            </label>
          ))}
        </div>
      </div>
      <div className="form-field">
        <label>导出文件夹</label>
        <div className="picker-line"><input value={exportRoot} onChange={(event) => setExportRoot(event.target.value)} placeholder="留空使用默认 exports 目录" /><button className="btn small" onClick={onPickFolder}>选择文件夹</button></div>
        <span className="hint">导出结构：&lt;文件夹&gt;/&lt;项目&gt;/&lt;角色&gt;/&lt;集&gt;/wavs + dataset.list + esd.list + jsonl。</span>
      </div>
      {exportResult && <div className="note">已导出到：{exportResult}</div>}
    </section>
  );
}

function SettingsScreen({
  settings,
  models,
  components,
  modelMirror,
  modelPath,
  setModelPath,
  embeddingPath,
  setEmbeddingPath,
  asrPath,
  setAsrPath,
  onPickModel,
  onPickFolder,
  onSave,
  onDownload,
  onDownloadComponent,
  downloading,
}: {
  settings: Settings | null;
  models: ModelInfo[];
  components: ComponentInfo[];
  modelMirror: string;
  modelPath: string;
  setModelPath: (value: string) => void;
  embeddingPath: string;
  setEmbeddingPath: (value: string) => void;
  asrPath: string;
  setAsrPath: (value: string) => void;
  onPickModel: () => Promise<string | null>;
  onPickFolder: () => Promise<string | null>;
  onSave: () => void;
  onDownload: (id: string, source: "official" | "mirror") => void;
  onDownloadComponent: (id: string) => void;
  downloading: boolean;
}) {
  const pathFor = (id: string) => id === "separator" ? modelPath : id === "embedding" ? embeddingPath : asrPath;
  const setPathFor = (id: string, value: string) => id === "separator" ? setModelPath(value) : id === "embedding" ? setEmbeddingPath(value) : setAsrPath(value);
  const readyFor = (id: string) => id === "separator" ? Boolean(settings?.model_exists) : id === "embedding" ? Boolean(settings?.embedding_exists) : Boolean(settings?.asr_exists);
  return (
    <section className="panel settings-page">
      <div className="settings-hero">
        <div>
          <div className="eyebrow">PREFERENCES</div>
          <h2>设置</h2>
          <p className="muted">模型由你自己选择来源；下载后保存到数据目录，不随程序分发。</p>
        </div>
        <span className="pill">模型不随程序分发</span>
      </div>
      <div className="settings-section">
        <div className="section-title"><div><h3>数据目录</h3><p className="muted">项目、模型和日志保存的位置。</p></div></div>
        <div className="settings-path"><input value={settings?.data_root ?? ""} readOnly /><span className="hint">程序升级不会删除这里的项目。</span></div>
      </div>
      <div className="settings-section">
        <div className="section-title"><div><h3>运行组件</h3><p className="muted">最小安装包不包含这些组件，按需下载。</p></div><span className="pill">下载页</span></div>
        <div className="model-cards">
          {components.map((component) => (
            <div className="model-card" key={component.id}>
              <div className="model-head">
                <div><h3>{component.name}</h3><p className="muted">{component.description}</p></div>
                <span className={`pill ${component.installed ? "done" : ""}`}>{component.installed ? "已安装" : "未安装"}</span>
              </div>
              <div className="model-meta"><span>{component.size}</span><span>来源：{component.source}</span></div>
              <div className="model-actions">
                <button className="btn small primary" disabled={downloading} onClick={() => onDownloadComponent(component.id)}>
                  {component.installed ? "重新安装" : component.id === "ml" ? "安装 ML 依赖" : "下载 FFmpeg"}
                </button>
                <span className="hint">
                  {component.id === "ml" ? "会安装 torch/CUDA、faster-whisper、声纹依赖；体积可达数 GB。" : "下载后保存到数据目录 bin；失败时可用你自己的 ffmpeg 替换。"}
                </span>
              </div>
            </div>
          ))}
          {components.length === 0 && <div className="empty-box">正在读取运行组件…</div>}
        </div>
      </div>
      <div className="settings-section">
        <div className="section-title"><div><h3>模型管理</h3><p className="muted">下载到数据目录，或者直接选择已有文件。当前镜像：{modelMirror || "—"}</p></div><span className="pill">下载管理器</span></div>
        <div className="model-cards">
          {models.length === 0 && <div className="empty-box">正在读取模型目录…</div>}
          {models.map((model) => {
            const ready = model.installed || readyFor(model.id);
            const path = pathFor(model.id);
            const kind = model.kind;
            return (
              <div className="model-card" key={model.id}>
                <div className="model-head">
                  <div><h3>{model.name}</h3><p className="muted">{model.description}</p></div>
                  <span className={`pill ${ready ? "done" : ""}`}>{ready ? "已安装" : "未配置"}</span>
                </div>
                <div className="model-meta">
                  <span>{model.size}</span><span>{model.license}</span>
                  <span>官方源：{model.official_source}</span>
                  <span>镜像源：{model.mirror_source}</span>
                </div>
                <div className="picker-line">
                  <input value={path} onChange={(event) => setPathFor(model.id, event.target.value)} placeholder={kind === "directory" ? "模型目录" : "模型文件"} />
                  <button className="btn small" onClick={async () => {
                    const picked = kind === "directory" ? await onPickFolder() : await onPickModel();
                    if (picked) setPathFor(model.id, picked);
                  }}>{kind === "directory" ? "选择目录" : "选择文件"}</button>
                </div>
                <div className="model-actions">
                  {model.installed && <span className="pill done">已安装</span>}
                  <button className="btn small primary" disabled={downloading} onClick={() => onDownload(model.id, "official")}>
                    {model.installed ? "重新下载（官方源）" : "直接下载"}
                  </button>
                  <button className="btn small" disabled={downloading} onClick={() => onDownload(model.id, "mirror")}>
                    {model.installed ? "重新下载（镜像源）" : "镜像下载"}
                  </button>
                  <span className="hint">直接下载使用官方源；官方源失败时点镜像下载。保存到 {model.directory}。</span>
                </div>
              </div>
            );
          })}
        </div>
      </div>
      <div className="settings-save">
        <button className="btn primary" disabled={!modelPath.trim() && !embeddingPath.trim() && !asrPath.trim()} onClick={onSave}>保存模型路径</button>
      </div>
    </section>
  );
}

function ProjectsScreen({
  detail,
  projects,
  onOpenProject,
  onGoImport,
}: {
  detail: ProjectDetail | null;
  projects: ProjectSummary[];
  onOpenProject: (id: string) => void;
  onGoImport: () => void;
}) {
  if (!detail) {
    return (
      <section className="panel">
        <h2>还没有打开项目</h2>
        <p className="muted">在左侧选择一个项目，或新建项目。</p>
      </section>
    );
  }
  return (
    <section className="panel">
      <div className="hero">
        <div>
          <div className="eyebrow">PROJECT</div>
          <h2>{detail.name}</h2>
          <p className="muted">{detail.episode_count} 集 · {detail.path}</p>
        </div>
        <button className="btn primary" onClick={onGoImport}>＋ 导入剧集</button>
      </div>
      <div className="stat-row">
        <div className="stat"><b>{detail.episodes.length}</b><span>剧集</span></div>
        <div className="stat"><b>{detail.episodes.filter((episode) => episode.files.source_wav).length}</b><span>已抽音</span></div>
        <div className="stat"><b>{detail.episodes.filter((episode) => episode.files.vocals).length}</b><span>已分离</span></div>
        <div className="stat"><b>{detail.episodes.reduce((total, episode) => total + episode.files.clips, 0)}</b><span>片段</span></div>
      </div>
      <div className="section-title"><h3>剧集</h3><span className="muted small">{projects.length} 个项目</span></div>
      {detail.episodes.length === 0 ? (
        <div className="empty-box">还没有剧集。进入 ② 导入片源。</div>
      ) : (
        <div className="episode-grid">
          {detail.episodes.map((episode) => (
            <button className="episode-card" key={episode.id} onClick={() => onOpenProject(detail.id)}>
              <img className="ep-thumb" src={thumbUrl(detail.id, episode.id)} alt={`${episode.id} 缩略图`} loading="lazy" onError={(event) => { event.currentTarget.style.display = "none"; }} />
              <div className="ep-head"><b>{episode.id}</b><span className={episode.files.lines ? "pill done" : "pill"}>{episode.files.lines ? "已切句" : "未切句"}</span></div>
              <span className="muted small">{episode.media.format || "未探测"} · {seconds(episode.media.duration)}</span>
              <div className="mini-row"><span>抽音 {episode.files.source_wav ? "✓" : "—"}</span><span>分离 {episode.files.vocals ? "✓" : "—"}</span><span>片段 {episode.files.clips}</span></div>
            </button>
          ))}
        </div>
      )}
    </section>
  );
}

function ImportScreen({
  detail,
  sourcePath,
  setSourcePath,
  onPick,
  onImport,
  onSaveSkip,
  selectedEpisode,
  onSelectEpisode,
}: {
  detail: ProjectDetail;
  sourcePath: string;
  setSourcePath: (value: string) => void;
  onPick: () => void;
  onImport: () => void;
  onSaveSkip: (episodeId: string, skip: EpisodeSkip) => void;
  selectedEpisode?: EpisodeSummary;
  onSelectEpisode: (id: string) => void;
}) {
  const [skip, setSkip] = useState<EpisodeSkip>({ skip_intro: false, intro_seconds: 0, skip_outro: false, outro_seconds: 0 });
  useEffect(() => {
    setSkip(selectedEpisode?.skip ?? { skip_intro: false, intro_seconds: 0, skip_outro: false, outro_seconds: 0 });
  }, [selectedEpisode?.id, selectedEpisode?.skip?.skip_intro, selectedEpisode?.skip?.intro_seconds, selectedEpisode?.skip?.skip_outro, selectedEpisode?.skip?.outro_seconds]);
  return (
    <section className="panel">
      <div className="section-title"><div><h2>导入片源</h2><p className="muted">导入后只做探测，不抽音；到 ③ 再处理音轨。</p></div></div>
      <div className="two">
        <div className="subpanel">
          <h3>导入新一集</h3>
          <label className="form-label">片源路径</label>
          <div className="picker-line">
            <input value={sourcePath} onChange={(event) => setSourcePath(event.target.value)} placeholder="D:\videos\episode.mp4" />
            <button className="btn small" onClick={onPick}>选择文件</button>
          </div>
          <button className="btn primary wide" disabled={!sourcePath.trim()} onClick={onImport}>＋ 导入本集</button>
          <p className="hint">支持 MP4/MKV/MOV/AVI 等带音轨的视频。</p>
        </div>
        <div className="subpanel">
          <h3>项目剧集</h3>
          {detail.episodes.length === 0 ? <div className="empty-box">还没有剧集</div> : detail.episodes.map((episode) => (
            <button key={episode.id} className={`list-row ${selectedEpisode?.id === episode.id ? "active" : ""}`} onClick={() => onSelectEpisode(episode.id)}>
              <img className="thumb" src={thumbUrl(detail.id, episode.id)} alt={`${episode.id} 缩略图`} loading="lazy" onError={(event) => { event.currentTarget.style.display = "none"; }} />
              <span className="row-main"><b>{episode.id}</b><small>{episode.media.format || "未探测"} · {seconds(episode.media.duration)}</small></span>
              <span className="pill">{episode.files.source_wav ? "已抽音" : "待抽音"}</span>
            </button>
          ))}
        </div>
      </div>
      {selectedEpisode ? (
        <div className="episode-info">
          <div className="ep-info-head">
            <div><h3>本集信息 · {selectedEpisode.id}</h3><span className="muted small">{selectedEpisode.media.filename || selectedEpisode.path}</span></div>
            <span className="pill">{selectedEpisode.media.size ? `${Math.round(Number(selectedEpisode.media.size) / 1024 / 1024)} MB` : "大小未知"}</span>
          </div>
          <div className="info-grid">
            <div><span>时长</span><b>{seconds(selectedEpisode.media.duration)}</b></div>
            <div><span>容器</span><b>{selectedEpisode.media.container?.split(",")[0] || selectedEpisode.media.format || "未知"}</b></div>
            <div><span>音频轨道</span><b>{selectedEpisode.media.audio?.length ?? selectedEpisode.media.audio_streams} 条</b></div>
            <div><span>内挂字幕</span><b className={selectedEpisode.media.has_embedded_subtitles ? "info-ok" : ""}>{selectedEpisode.media.has_embedded_subtitles ? `有（${selectedEpisode.media.subtitles?.length ?? 0} 条）` : "无"}</b></div>
          </div>
          <div className="skip-box">
            <div className="skip-head"><b>片头 / 片尾过滤</b><span>只影响 ④ 之后的切句数据，不删源音频</span></div>
            <div className="skip-row">
              <label><input type="checkbox" checked={skip.skip_intro} onChange={(event) => setSkip({ ...skip, skip_intro: event.target.checked })} /> 跳过片头</label>
              <input type="number" min={0} step={0.1} value={skip.intro_seconds} onChange={(event) => setSkip({ ...skip, intro_seconds: Number(event.target.value) })} /> 秒
              <label><input type="checkbox" checked={skip.skip_outro} onChange={(event) => setSkip({ ...skip, skip_outro: event.target.checked })} /> 跳过片尾</label>
              <input type="number" min={0} step={0.1} value={skip.outro_seconds} onChange={(event) => setSkip({ ...skip, outro_seconds: Number(event.target.value) })} /> 秒
              <button className="btn small primary" onClick={() => onSaveSkip(selectedEpisode.id, skip)}>保存过滤设置</button>
            </div>
            <div className="hint">例：片头 90 秒、片尾 120 秒。修改后会清空该集旧切句、ASR、QC 和导出，需要重新切句。</div>
          </div>
          <div className="info-block">
            <b>视频</b>
            {selectedEpisode.media.video
              ? <span>{selectedEpisode.media.video.codec?.toUpperCase()} {selectedEpisode.media.video.width}×{selectedEpisode.media.video.height}{selectedEpisode.media.video.profile ? ` · ${selectedEpisode.media.video.profile}` : ""}</span>
              : <span>无视频流</span>}
          </div>
          <div className="info-block">
            <b>音频轨道</b>
            {(selectedEpisode.media.audio ?? []).length === 0 ? <span>未探测到音频轨道</span> : (
              <div className="track-list">
                {(selectedEpisode.media.audio ?? []).map((track) => (
                  <div className="track-row" key={`a-${track.index}`}>
                    <span className="track-badge">A{track.index}</span>
                    <span>{track.codec?.toUpperCase() || "未知"}{track.profile ? ` · ${track.profile}` : ""}</span>
                    <span>{track.channels ? `${track.channels} 声道` : ""}</span>
                    <span>{track.sample_rate ? `${track.sample_rate} Hz` : ""}</span>
                    <span>{track.bit_rate ? `${Math.round(Number(track.bit_rate) / 1000)} kbps` : ""}</span>
                    <span>{languageLabel(track.language)}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
          <div className="info-block">
            <b>内挂字幕</b>
            {(selectedEpisode.media.subtitles ?? []).length === 0 ? <span>无内挂字幕；可在 ④ 外挂 ASS/SRT</span> : (
              <div className="track-list">
                {(selectedEpisode.media.subtitles ?? []).map((track) => (
                  <div className="track-row" key={`s-${track.index}`}>
                    <span className="track-badge">S{track.index}</span>
                    <span>{track.codec?.toUpperCase() || "未知"}</span>
                    <span>{languageLabel(track.language)}</span>
                    <span>{track.title || ""}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      ) : <div className="note">先在右侧选择一集查看基本信息。</div>}
    </section>
  );
}

function MediaScreen({
  detail,
  onExtract,
  onSeparate,
  onExtractAll,
  modelReady,
}: {
  detail: ProjectDetail;
  onExtract: (episodeId: string) => void;
  onSeparate: (episodeId: string) => void;
  onExtractAll: () => void;
  modelReady: boolean;
}) {
  return (
    <section className="panel">
      <div className="section-title">
        <div><h2>抽音 / 分离</h2><p className="muted">抽音用 ffmpeg；分离用本地 BS-RoFormer。未抽音不能切句。</p></div>
        <button className="btn small" onClick={onExtractAll}>全部抽音</button>
      </div>
      {!modelReady && <div className="note">还没有配置人声分离模型。可以先用“抽音”，分离会报错；模型路径在右上角 ⚙ 设置里选择。</div>}
      <div className="list">
        {detail.episodes.map((episode) => (
          <div className="list-row static" key={episode.id}>
            <span><b>{episode.id}</b><small>{episode.files.source_wav ? "音轨已抽出" : episode.media.format || "未探测"} · {episode.files.clips} 片段</small></span>
            <div className="actions">
              <span className={`pill ${episode.files.source_wav ? "done" : ""}`}>{episode.files.source_wav ? "已抽音" : "未抽音"}</span>
              <button className="btn small" onClick={() => onExtract(episode.id)}>抽音</button>
              <button className="btn small" disabled={!episode.files.source_wav} onClick={() => onSeparate(episode.id)}>分离</button>
              {episode.files.vocals && <span className="pill done">vocals</span>}
            </div>
          </div>
        ))}
        {detail.episodes.length === 0 && <div className="empty-box">先到 ② 导入片源。</div>}
      </div>
    </section>
  );
}

function SubtitlesScreen({
  detail,
  subtitlePaths,
  onRun,
  onCut,
  onCutAll,
}: {
  detail: ProjectDetail;
  subtitlePaths: Record<string, string>;
  onRun: (episode: EpisodeSummary) => void;
  onCut: (episode: EpisodeSummary, path: string) => void;
  onCutAll: () => void;
}) {
  return (
    <section className="panel">
      <div className="section-title">
        <div><h2>字幕 / 切句</h2><p className="muted">字幕导入在每一集的栏上；未抽音不能切句。</p></div>
        <button className="btn small" onClick={onCutAll}>全部切句</button>
      </div>
      <div className="list">
        {detail.episodes.map((episode) => {
          const path = subtitlePaths[episode.id] ?? episode.subtitle_path ?? "";
          const hasSubtitle = episode.files.lines > 0 || Boolean(path);
          return (
            <div className="episode-block" key={episode.id}>
              <div className="ep-head">
                <div><b>{episode.id}</b><small className="muted">抽音 {episode.files.source_wav ? "已完成" : "未完成"} · 字幕 {hasSubtitle ? "已配置" : "未导入"} · 片段 {episode.files.clips}</small></div>
                <span className={`pill ${episode.files.lines ? "done" : ""}`}>{episode.files.lines ? "已切句" : "未切句"}</span>
              </div>
              <div className="picker-line">
                <input value={path} readOnly placeholder="还没有字幕；点右侧按钮选择" />
                <button className="btn small primary" onClick={() => onRun(episode)}>{hasSubtitle ? "替换字幕" : "导入字幕"}</button>
              </div>
              <div className="actions">
                <button className="btn small" disabled={!episode.files.source_wav || !path} onClick={() => onCut(episode, path)}>{episode.files.lines ? "重跑切句" : "切句本集"}</button>
                {!episode.files.source_wav && <span className="pill">需先抽音</span>}
              </div>
            </div>
          );
        })}
        {detail.episodes.length === 0 && <div className="empty-box">先到 ② 导入片源。</div>}
      </div>
    </section>
  );
}
