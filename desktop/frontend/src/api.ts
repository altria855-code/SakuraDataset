import type { AudioRow, ComponentInfo, EpisodeSkip, EpisodeSummary, Issue, Job, ModelInfo, ProjectDetail, ProjectSummary, ProjectTargetData, QcData, Settings, SetupStatus, SpeakerData } from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    let detail = `请求失败 (${response.status})`;
    try {
      const payload = await response.json();
      if (payload?.detail) detail = payload.detail;
    } catch {
      // keep generic message
    }
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

export const api = {
  listProjects: () => request<ProjectSummary[]>("/api/projects"),
  getProject: (id: string) => request<ProjectDetail>(`/api/projects/${encodeURIComponent(id)}`),
  createProject: (name: string, displayName?: string) =>
    request<ProjectDetail>("/api/projects", {
      method: "POST",
      body: JSON.stringify({ name, display_name: displayName || null }),
    }),
  deleteProject: (id: string) =>
    request<{ deleted: boolean }>(`/api/projects/${encodeURIComponent(id)}`, { method: "DELETE" }),
  updateSkip: (projectId: string, episodeId: string, skip: EpisodeSkip) =>
    request<EpisodeSkip>(`/api/projects/${encodeURIComponent(projectId)}/episodes/${encodeURIComponent(episodeId)}/skip`, {
      method: "PUT",
      body: JSON.stringify(skip),
    }),
  importEpisode: (projectId: string, episodeId: string, source: string) =>
    request<{ episode: EpisodeSummary }>(`/api/projects/${encodeURIComponent(projectId)}/episodes/import`, {
      method: "POST",
      body: JSON.stringify({ episode_id: episodeId, source }),
    }),
  extract: (projectId: string, episodeId: string) =>
    request<Job>(`/api/projects/${encodeURIComponent(projectId)}/episodes/${encodeURIComponent(episodeId)}/extract`, {
      method: "POST",
    }),
  separate: (projectId: string, episodeId: string) =>
    request<Job>(`/api/projects/${encodeURIComponent(projectId)}/episodes/${encodeURIComponent(episodeId)}/separate`, {
      method: "POST",
    }),
  subtitles: (projectId: string, episodeId: string, assPath: string) =>
    request<Job>(`/api/projects/${encodeURIComponent(projectId)}/episodes/${encodeURIComponent(episodeId)}/subtitles`, {
      method: "POST",
      body: JSON.stringify({ ass_path: assPath, offset: "auto" }),
    }),
  cut: (projectId: string, episodeId: string, assPath: string) =>
    request<Job>(`/api/projects/${encodeURIComponent(projectId)}/episodes/${encodeURIComponent(episodeId)}/cut`, {
      method: "POST",
      body: JSON.stringify({ ass_path: assPath, offset: "auto" }),
    }),
  extractAll: (projectId: string) =>
    request<Job>(`/api/projects/${encodeURIComponent(projectId)}/extract-all`, { method: "POST" }),
  cutAll: (projectId: string) =>
    request<Job>(`/api/projects/${encodeURIComponent(projectId)}/cut-all`, { method: "POST" }),
  getJob: (id: string) => request<Job>(`/api/jobs/${encodeURIComponent(id)}`),
  getSettings: () => request<Settings>("/api/settings"),
  getModels: () => request<{ mirror: string; models: ModelInfo[] }>("/api/models"),
  getSetupStatus: () => request<SetupStatus>("/api/setup/status"),
  getComponents: () => request<{ components: ComponentInfo[] }>("/api/components"),
  downloadFfmpeg: () => request<Job>("/api/components/ffmpeg/download", { method: "POST" }),
  downloadMl: () => request<Job>("/api/components/ml/install", { method: "POST" }),
  downloadModel: (id: string, source: "official" | "mirror") =>
    request<Job>(`/api/models/${encodeURIComponent(id)}/download`, {
      method: "POST",
      body: JSON.stringify({ source }),
    }),
  updateSettings: (payload: { separator_model?: string; embedding_model?: string; asr_model?: string }) =>
    request<Settings>("/api/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  getSpeakers: (projectId: string, episodeId: string) =>
    request<SpeakerData>(`/api/projects/${encodeURIComponent(projectId)}/episodes/${encodeURIComponent(episodeId)}/speakers`),
  getProjectTarget: (projectId: string) =>
    request<ProjectTargetData & { global?: unknown }>(`/api/projects/${encodeURIComponent(projectId)}/speakers`),
  globalCluster: (projectId: string, k = 6) =>
    request<Job>(`/api/projects/${encodeURIComponent(projectId)}/global-cluster`, {
      method: "POST",
      body: JSON.stringify({ k }),
    }),
  globalTarget: (projectId: string, clusterId: number, speakerId: string, displayName: string) =>
    request(`/api/projects/${encodeURIComponent(projectId)}/global-target`, {
      method: "POST",
      body: JSON.stringify({ cluster_id: clusterId, speaker_id: speakerId, display_name: displayName }),
    }),
  updateProjectTarget: (projectId: string, payload: { speaker_id?: string; display_name?: string; episodes?: Record<string, boolean> }) =>
    request<ProjectTargetData>(`/api/projects/${encodeURIComponent(projectId)}/speakers`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  embed: (projectId: string, episodeId: string) =>
    request<Job>(`/api/projects/${encodeURIComponent(projectId)}/episodes/${encodeURIComponent(episodeId)}/embed`, { method: "POST" }),
  cluster: (projectId: string, episodeId: string, referenceLineId: number, k = 6) =>
    request<Job>(`/api/projects/${encodeURIComponent(projectId)}/episodes/${encodeURIComponent(episodeId)}/cluster`, {
      method: "POST",
      body: JSON.stringify({ k, reference_line_id: referenceLineId }),
    }),
  deleteSpeakerSample: (projectId: string, episodeId: string, lineId: number) =>
    request(`/api/projects/${encodeURIComponent(projectId)}/episodes/${encodeURIComponent(episodeId)}/speakers/${lineId}`, { method: "DELETE" }),
  target: (projectId: string, episodeId: string, referenceLineId: number, speakerId: string, displayName: string) =>
    request(`/api/projects/${encodeURIComponent(projectId)}/episodes/${encodeURIComponent(episodeId)}/target`, {
      method: "POST",
      body: JSON.stringify({ reference_line_id: referenceLineId, speaker_id: speakerId, display_name: displayName }),
    }),
  getAsr: (projectId: string, episodeId: string) =>
    request<{ rows: AudioRow[] }>(`/api/projects/${encodeURIComponent(projectId)}/episodes/${encodeURIComponent(episodeId)}/asr`),
  getProjectAsr: (projectId: string) =>
    request<{ project_id: string; rows: AudioRow[] }>(`/api/projects/${encodeURIComponent(projectId)}/asr`),
  asrTarget: (projectId: string, episodeId: string) =>
    request<Job>(`/api/projects/${encodeURIComponent(projectId)}/episodes/${encodeURIComponent(episodeId)}/asr-target`, { method: "POST" }),
  asrTargetProject: (projectId: string) =>
    request<Job>(`/api/projects/${encodeURIComponent(projectId)}/asr-target`, { method: "POST" }),
  updateAsr: (projectId: string, episodeId: string, lineId: number, text: string) =>
    request(`/api/projects/${encodeURIComponent(projectId)}/episodes/${encodeURIComponent(episodeId)}/asr/${lineId}`, {
      method: "PUT",
      body: JSON.stringify({ text_ja: text }),
    }),
  deleteAsr: (projectId: string, episodeId: string, lineId: number) =>
    request(`/api/projects/${encodeURIComponent(projectId)}/episodes/${encodeURIComponent(episodeId)}/asr/${lineId}`, { method: "DELETE" }),
  runQc: (projectId: string, episodeId: string) =>
    request<Job>(`/api/projects/${encodeURIComponent(projectId)}/episodes/${encodeURIComponent(episodeId)}/qc`, { method: "POST" }),
  getQc: (projectId: string, episodeId: string) =>
    request<QcData>(`/api/projects/${encodeURIComponent(projectId)}/episodes/${encodeURIComponent(episodeId)}/qc`),
  getProjectQc: (projectId: string) =>
    request<QcData>(`/api/projects/${encodeURIComponent(projectId)}/qc`),
  runProjectQc: (projectId: string, minDuration: number, minDb: number) =>
    request<Job>(`/api/projects/${encodeURIComponent(projectId)}/qc`, {
      method: "POST",
      body: JSON.stringify({ min_duration: minDuration, min_db: minDb }),
    }),
  exportEpisode: (projectId: string, episodeId: string, exportRoot?: string) =>
    request<Job>(`/api/projects/${encodeURIComponent(projectId)}/episodes/${encodeURIComponent(episodeId)}/export`, {
      method: "POST",
      body: JSON.stringify({ export_root: exportRoot || null }),
    }),
  exportMerged: (projectId: string, exportRoot?: string, episodes?: string[]) =>
    request<Job>(`/api/projects/${encodeURIComponent(projectId)}/export-merged`, {
      method: "POST",
      body: JSON.stringify({ export_root: exportRoot || null, episodes: episodes || null }),
    }),
  issues: () => request<Issue[]>("/api/issues"),
  cancelJob: (id: string) => request<{ cancelled: boolean }>(`/api/jobs/${encodeURIComponent(id)}/cancel`, { method: "POST" }),
};
