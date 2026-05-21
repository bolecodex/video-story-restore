from pathlib import Path
import shutil
import subprocess

import pytest

from video_story_restore.pipeline import analyze_video


@pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None, reason="ffmpeg required")
def test_analyze_video_mock_generates_outputs(tmp_path: Path) -> None:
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
    out = tmp_path / "out"
    analyze_video(video, out, mock=True, frame_interval=0.5, scene_window=1.0)
    assert (out / "media" / "frames").exists()
    assert (out / "media" / "audio" / "audio.wav").exists()
    assert (out / "assets" / "characters.json").exists()
    assert (out / "asset_packs" / "characters" / "char_001" / "metadata.json").exists()
    assert list((out / "asset_packs" / "characters" / "char_001" / "images").glob("*.jpg"))
    assert (out / "asset_packs" / "sfx" / "sfx_001" / "audio").exists()
    assert (out / "script.md").exists()
    assert (out / "report.md").exists()
