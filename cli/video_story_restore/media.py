from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from .schemas import MediaMetadata, SceneCandidate


class MediaToolError(RuntimeError):
    pass


def _require_tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise MediaToolError(f"未找到 {name}，请先安装 ffmpeg/ffprobe 并加入 PATH。")
    return path


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise MediaToolError(result.stderr.strip() or f"命令失败: {' '.join(command)}")
    return result


def probe_video(video_path: Path) -> MediaMetadata:
    ffprobe = _require_tool("ffprobe")
    result = _run(
        [
            ffprobe,
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(video_path),
        ]
    )
    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = float(data.get("format", {}).get("duration") or video_stream.get("duration") or 0)
    fps = _parse_fps(video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate"))
    return MediaMetadata(
        path=video_path,
        duration=duration,
        width=_as_int(video_stream.get("width")),
        height=_as_int(video_stream.get("height")),
        fps=fps,
        has_audio=audio_stream is not None,
        format_name=data.get("format", {}).get("format_name"),
    )


def extract_frames(video_path: Path, frames_dir: Path, interval_seconds: float = 2.0) -> list[Path]:
    _require_tool("ffmpeg")
    frames_dir.mkdir(parents=True, exist_ok=True)
    pattern = frames_dir / "frame_%04d.jpg"
    fps = 1 / max(interval_seconds, 0.1)
    _run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            "-vf",
            f"fps={fps}",
            "-q:v",
            "2",
            str(pattern),
        ]
    )
    return sorted(frames_dir.glob("frame_*.jpg"))


def extract_audio(video_path: Path, audio_dir: Path, has_audio: bool) -> Path | None:
    if not has_audio:
        return None
    _require_tool("ffmpeg")
    audio_dir.mkdir(parents=True, exist_ok=True)
    output = audio_dir / "audio.wav"
    _run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            str(output),
        ]
    )
    return output


def extract_frame_at(video_path: Path, timestamp: float, output_path: Path) -> Path:
    _require_tool("ffmpeg")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    _run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            f"{max(timestamp, 0):.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-q:v",
            "2",
            str(output_path),
        ]
    )
    return output_path


def extract_audio_clip(
    source_path: Path,
    start: float,
    end: float,
    output_path: Path,
    duration_limit: float | None = None,
) -> Path:
    _require_tool("ffmpeg")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    start = max(start, 0)
    end = max(end, start + 0.1)
    if duration_limit is not None:
        end = min(end, duration_limit)
    duration = max(end - start, 0.1)
    _run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{duration:.3f}",
            "-i",
            str(source_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            str(output_path),
        ]
    )
    return output_path


def build_scene_candidates(
    duration: float,
    frames: list[Path],
    window_seconds: float = 8.0,
) -> list[SceneCandidate]:
    if duration <= 0:
        duration = max(len(frames), 1) * 2.0
    count = max(1, int((duration + window_seconds - 0.001) // window_seconds))
    candidates: list[SceneCandidate] = []
    for i in range(count):
        start = i * window_seconds
        end = min(duration, (i + 1) * window_seconds)
        frame_slice = _frames_for_window(frames, i, count)
        candidates.append(SceneCandidate(index=i + 1, start=start, end=end, frame_paths=frame_slice))
    return candidates


def _frames_for_window(frames: list[Path], index: int, count: int) -> list[Path]:
    if not frames:
        return []
    per_window = max(1, len(frames) // count)
    start = index * per_window
    end = len(frames) if index == count - 1 else (index + 1) * per_window
    return frames[start:end] or frames[:1]


def _parse_fps(value: str | None) -> float | None:
    if not value or value == "0/0":
        return None
    if "/" in value:
        numerator, denominator = value.split("/", 1)
        denominator_float = float(denominator)
        return float(numerator) / denominator_float if denominator_float else None
    return float(value)


def _as_int(value: object) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
