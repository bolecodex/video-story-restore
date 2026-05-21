from pathlib import Path
import shutil
import subprocess

import pytest

from video_story_restore.media import extract_audio_clip, extract_frame_at
from video_story_restore.media import build_scene_candidates


def test_build_scene_candidates_uses_scene_ids() -> None:
    frames = [Path(f"frame_{i:04d}.jpg") for i in range(1, 5)]
    scenes = build_scene_candidates(12.0, frames, window_seconds=5.0)
    assert [scene.scene_id for scene in scenes] == ["1-1", "1-2", "1-3"]
    assert scenes[-1].end == 12.0
    assert scenes[0].frame_paths


@pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None, reason="ffmpeg required")
def test_extract_evidence_media_clamps_ranges(tmp_path: Path) -> None:
    video = tmp_path / "sample.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=160x90:rate=5:duration=1",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=1",
            "-shortest",
            str(video),
        ],
        check=True,
        capture_output=True,
    )
    frame = extract_frame_at(video, 0.5, tmp_path / "frame.jpg")
    clip = extract_audio_clip(video, 0.0, 2.0, tmp_path / "clip.wav", duration_limit=1.0)
    assert frame.exists()
    assert clip.exists()
