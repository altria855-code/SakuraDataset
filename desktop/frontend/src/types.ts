export type Stage = "projects" | "import" | "media" | "subtitles" | "speakers" | "asr" | "qc" | "export";

export interface ProjectSummary {
  id: string;
  name: string;
  created_at?: string;
  path: string;
  episode_count: number;
}

export interface EpisodeFiles {
  source_wav: boolean;
  vocals: boolean;
  other: boolean;
  clips: number;
  lines: number;
}

export interface MediaTrack {
  index?: number;
  codec?: string;
  profile?: string;
  channels?: number;
  sample_rate?: string;
  bit_rate?: string;
  language?: string;
  title?: string;
}

export interface EpisodeSkip {
  skip_intro: boolean;
  intro_seconds: number;
  skip_outro: boolean;
  outro_seconds: number;
}

export interface EpisodeSummary {
  id: string;
  path: string;
  subtitle_path?: string | null;
  skip?: EpisodeSkip;
  media: {
    format?: string;
    container?: string;
    duration?: string;
    size?: string;
    bit_rate?: string;
    filename?: string;
    audio_streams: number;
    audio?: MediaTrack[];
    subtitles?: MediaTrack[];
    has_embedded_subtitles?: boolean;
    video?: {
      codec?: string;
      profile?: string;
      width?: number;
      height?: number;
    } | null;
  };
  files: EpisodeFiles;
}

export interface ProjectDetail extends ProjectSummary {
  config: Record<string, unknown>;
  episodes: EpisodeSummary[];
  stages: Record<string, string>;
}

export interface Job {
  id: string;
  kind: string;
  project_id: string;
  episode_id?: string | null;
  status: "queued" | "running" | "done" | "failed" | "cancelled";
  progress: number;
  message: string;
  result?: unknown;
  error?: string | null;
}

export interface Settings {
  data_root: string;
  separator_model?: string | null;
  model_exists: boolean;
  embedding_model?: string | null;
  embedding_exists: boolean;
  asr_model?: string | null;
  asr_exists: boolean;
  ffmpeg_path?: string | null;
  ffprobe_path?: string | null;
  ffmpeg_exists?: boolean;
}

export interface SetupItem {
  id: string;
  name: string;
  description: string;
  installed: boolean;
  required: boolean;
}

export interface SetupStatus {
  ready: boolean;
  items: SetupItem[];
}

export interface ComponentInfo {
  id: string;
  name: string;
  description: string;
  size: string;
  source: string;
  installed: boolean;
  ffmpeg_path: string;
  ffprobe_path: string;
}

export interface ModelInfo {
  id: "separator" | "embedding" | "asr";
  name: string;
  description: string;
  source: string;
  official_source: string;
  mirror_source: string;
  license: string;
  kind: "file" | "directory";
  size: string;
  installed: boolean;
  directory: string;
  setting_value?: string | null;
  files: string[];
}

export interface AudioRow {
  id: number;
  file: string;
  text_zh: string;
  text_ja: string;
  start?: number;
  duration?: number;
  url: string;
  episode?: string;
}

export interface ProjectTargetEpisode {
  id: string;
  included: boolean;
  has_target: boolean;
  cluster?: number | null;
  size: number;
}

export interface ProjectTargetData {
  project_id: string;
  speaker_id?: string | null;
  display_name?: string | null;
  episodes: ProjectTargetEpisode[];
  audio: AudioRow[];
  total: number;
}

export interface SpeakerCluster {
  id: number;
  size: number;
  members: number[];
  samples: AudioRow[];
}

export interface GlobalSpeakerCluster {
  id: number;
  size: number;
  samples: AudioRow[];
}

export interface GlobalSpeakerData {
  k?: number;
  episodes: { id: string; included: boolean }[];
  clusters: GlobalSpeakerCluster[];
  target_cluster?: number | null;
}

export interface SpeakerData {
  episode: string;
  k?: number;
  clusters: SpeakerCluster[];
  target?: {
    cluster: number;
    speaker_id: string;
    reference_line_id: number;
    size: number;
    audio: AudioRow[];
  } | null;
  global?: GlobalSpeakerData | null;
}

export interface QcRow {
  id: number;
  file: string;
  text_ja: string;
  text_zh: string;
  status: "accept" | "uncertain" | "reject";
  reasons: string[];
  episode?: string;
}

export interface QcData {
  episode: string;
  speaker_id?: string;
  cluster?: number;
  target_members?: number;
  counts: Record<string, number>;
  rows: QcRow[];
}

export interface Issue {
  job_id: string;
  project_id: string;
  episode_id?: string | null;
  kind: string;
  message: string;
  severity: "error" | "warning";
  created_at: number;
}

declare global {
  interface Window {
    pywebview?: {
      api?: {
        pick_file?: (kind?: string) => Promise<string | null>;
        pick_folder?: () => Promise<string | null>;
      };
    };
  }
}
