# -*- coding: utf-8 -*-
"""CLI for the local data-preparation pipeline."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .project import Project
from .runner import run_stages
from .state import DEFAULT_STAGES

ROOT = Path(__file__).resolve().parents[2]
RUN_ORDER = [
    "import", "extract", "separate", "subtitles", "asr",
    "text_qc", "embed", "cluster", "target", "qc", "export",
]
DOWNSTREAM = {
    "import": ["extract", "separate", "subtitles", "asr", "text_qc", "embed", "cluster", "target", "qc", "export"],
    "extract": ["separate", "subtitles", "asr", "text_qc", "embed", "cluster", "target", "qc", "export"],
    "separate": ["subtitles", "asr", "text_qc", "embed", "cluster", "target", "qc", "export"],
    "subtitles": ["asr", "text_qc", "embed", "cluster", "target", "qc", "export"],
    "asr": ["text_qc", "embed", "cluster", "target", "qc", "export"],
    "text_qc": ["qc", "export"],
    "embed": ["cluster", "target", "qc", "export"],
    "cluster": ["target", "qc", "export"],
    "target": ["qc", "export"],
    "qc": ["export"],
    "export": [],
}


def expand_order(stage: str | None) -> list[str]:
    if stage is None:
        return list(RUN_ORDER)
    return [stage, *DOWNSTREAM.get(stage, [])]


def _speech_intervals(path: str | None) -> list[tuple[float, float]]:
    if not path or not Path(path).is_file():
        return []
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    segments = payload.get("segments") or payload.get("rows") or []
    return [(float(item["start"]), float(item["end"])) for item in segments]


def _functions(project: Project) -> dict:
    config = project.config
    sources = config.get("sources", {})
    subtitle_cfg = config.get("subtitles", {})
    asr_cfg = config.get("asr", {})
    embedding_cfg = config.get("embedding", {})
    cluster_cfg = config.get("cluster", {})
    target_cfg = config.get("target", {})
    media_cfg = config.get("media", {})
    separator_cfg = config.get("separator", {})

    def import_media(project, episode_id):
        from .stages.media import run_import
        return run_import(
            project,
            episode_id,
            sources["video"],
            ffprobe_path=media_cfg.get("ffprobe", str(ROOT / "bin/ffprobe.exe")),
        )

    def extract(project, episode_id):
        from .stages.media import run_extract
        return run_extract(
            project,
            episode_id,
            sources["video"],
            ffmpeg_path=media_cfg.get("ffmpeg", str(ROOT / "bin/ffmpeg.exe")),
            sample_rate=int(media_cfg.get("sample_rate", 44100)),
            channels=int(media_cfg.get("channels", 2)),
        )

    def separate(project, episode_id):
        from .providers.separator import RoformerSeparator
        from .stages.media import run_separate
        provider = RoformerSeparator(
            separator_cfg.get("model", str(ROOT / "models/separator/model_bs_roformer_ep_317_sdr_12.9755.ckpt")),
            device=separator_cfg.get("device", "cuda"),
        )
        return run_separate(project, episode_id, provider)

    def subtitles(project, episode_id):
        from .stages.subtitles import run_subtitle_branch
        episode = project.episode_dir(episode_id)
        vocals = episode / "audio" / "vocals.wav"
        audio_path = vocals if vocals.is_file() else sources["vocals"]
        return run_subtitle_branch(
            project,
            episode_id,
            ass_path=sources["subtitles"],
            audio_path=audio_path,
            speech_intervals=_speech_intervals(subtitle_cfg.get("speech_json")),
            style=subtitle_cfg.get("style"),
            offset=subtitle_cfg.get("offset", "auto"),
            min_duration=float(subtitle_cfg.get("min_duration", 0.3)),
            max_duration=float(subtitle_cfg.get("max_duration", 15.0)),
        )

    def asr(project, episode_id):
        from .providers.asr import FasterWhisperProvider
        from .stages.asr import run_asr_lines
        provider = FasterWhisperProvider(
            asr_cfg.get("model", str(ROOT / "models/faster-whisper")),
            device=asr_cfg.get("device", "cuda"),
            compute_type=asr_cfg.get("compute_type", "float16"),
            language=asr_cfg.get("language", "ja"),
            beam_size=int(asr_cfg.get("beam_size", 5)),
        )
        return run_asr_lines(project, episode_id, provider, hotwords=asr_cfg.get("hotwords") or [])

    def text_qc(project, episode_id):
        from .stages.text_qc import run_text_qc
        return run_text_qc(
            project,
            episode_id,
            min_duration=float(config.get("qc", {}).get("min_duration", 0.4)),
            min_db=float(config.get("qc", {}).get("min_db", -60.0)),
        )

    def embed(project, episode_id):
        from .providers.embedding import AnimeSpeakerEmbeddingProvider
        from .stages.embed import run_embed
        provider = AnimeSpeakerEmbeddingProvider(
            embedding_cfg.get("ckpt", str(ROOT / "models/anime_speaker_embedding_char/embedding_model.pth")),
            variant=embedding_cfg.get("variant", "char"),
            device=embedding_cfg.get("device", "cuda"),
        )
        return run_embed(project, episode_id, provider)

    def cluster(project, episode_id):
        from .stages.cluster import run_cluster
        return run_cluster(
            project,
            episode_id,
            k=int(cluster_cfg.get("k", 6)),
            reference_line_id=cluster_cfg.get("reference_line_id"),
            seed=int(cluster_cfg.get("seed", 42)),
        )

    def target(project, episode_id):
        from .stages.target import run_target
        reference = target_cfg.get("reference_line_id", cluster_cfg.get("reference_line_id"))
        if reference is None:
            raise ValueError("target.reference_line_id is required")
        return run_target(
            project,
            episode_id,
            reference_line_id=int(reference),
            speaker_id=target_cfg.get("speaker_id", "target"),
        )

    def qc(project, episode_id):
        from .stages.qc import run_final_qc
        return run_final_qc(project, episode_id)

    def export(project, episode_id):
        from .stages.export import run_export
        return run_export(project, episode_id)

    return {
        "import": import_media,
        "extract": extract,
        "separate": separate,
        "subtitles": subtitles,
        "asr": asr,
        "text_qc": text_qc,
        "embed": embed,
        "cluster": cluster,
        "target": target,
        "qc": qc,
        "export": export,
    }


def _cmd_init(args: argparse.Namespace) -> int:
    project = Project.create(args.root, args.name)
    print(f"created: {project.path}")
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    project = Project.load(args.project)
    state = project.load_state()
    print(f"project: {project.name} ({project.path})")
    for stage in DEFAULT_STAGES:
        entry = state.stage(stage)
        print(f"  {stage:10s} {entry.get('status', 'pending')}")
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    project = Project.load(args.project)
    order = expand_order(args.stage)
    results = run_stages(
        project,
        args.episode,
        _functions(project),
        order=order,
        force=args.force,
    )
    failed = False
    for item in results:
        print(f"{item['stage']:10s} {item['status']}")
        if item["status"] == "failed":
            failed = True
            print(f"  error: {item.get('error')}")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pipeline")
    subparsers = parser.add_subparsers(dest="command")

    init_parser = subparsers.add_parser("init", help="create a project")
    init_parser.add_argument("--root", required=True)
    init_parser.add_argument("--name", required=True)
    init_parser.set_defaults(func=_cmd_init)

    status_parser = subparsers.add_parser("status", help="show stage statuses")
    status_parser.add_argument("--project", required=True)
    status_parser.set_defaults(func=_cmd_status)

    run_parser = subparsers.add_parser("run", help="run pipeline stages")
    run_parser.add_argument("--project", required=True)
    run_parser.add_argument("--episode", required=True)
    run_parser.add_argument("--stage", choices=RUN_ORDER)
    run_parser.add_argument("--force", action="store_true")
    run_parser.set_defaults(func=_cmd_run)

    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
