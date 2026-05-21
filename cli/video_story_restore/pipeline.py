from __future__ import annotations

from pathlib import Path

from .media import build_scene_candidates, extract_audio, extract_frames, probe_video
from .providers import make_provider
from .renderer import write_outputs
from .schemas import validate_analysis


def analyze_video(
    video_path: Path,
    out_dir: Path,
    provider_name: str = "openai",
    language: str = "zh",
    mock: bool = False,
    model: str | None = None,
    frame_interval: float = 2.0,
    scene_window: float = 8.0,
) -> Path:
    if not video_path.exists():
        raise FileNotFoundError(f"输入视频不存在: {video_path}")
    out_dir.mkdir(parents=True, exist_ok=True)
    frames_dir = out_dir / "media" / "frames"
    audio_dir = out_dir / "media" / "audio"

    metadata = probe_video(video_path)
    frames = extract_frames(video_path, frames_dir, interval_seconds=frame_interval)
    audio_path = extract_audio(video_path, audio_dir, metadata.has_audio)
    scenes = build_scene_candidates(metadata.duration, frames, window_seconds=scene_window)

    provider = make_provider(provider_name, mock=mock, model=model)
    bundle = provider.analyze(metadata, scenes, audio_path, language)
    validate_analysis(bundle)
    write_outputs(out_dir, metadata, bundle, scene_candidates=scenes, audio_path=audio_path)
    return out_dir
