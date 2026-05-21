from pathlib import Path

import pytest

from video_story_restore.renderer import write_outputs
from video_story_restore.schemas import AnalysisBundle, MediaMetadata, SceneCandidate


def test_write_outputs_creates_contract_files(tmp_path: Path, sample_video: Path) -> None:
    metadata = MediaMetadata(
        path=sample_video,
        duration=1.0,
        width=1280,
        height=720,
        fps=25.0,
        has_audio=True,
    )
    bundle = AnalysisBundle(
        characters=[{"id": "char_001", "name": "主角", "evidence_scene_ids": ["1-1"]}],
        script_sections=[{"id": "1-1", "lines": ["全景-主角走入房间。", "音效：脚步声。"]}],
        summary="测试摘要",
    )
    write_outputs(tmp_path, metadata, bundle, scene_candidates=[SceneCandidate(1, 0.0, 1.0)])
    assert (tmp_path / "assets" / "characters.json").exists()
    assert (tmp_path / "assets" / "bgm.json").exists()
    assert (tmp_path / "asset_packs" / "characters" / "char_001" / "metadata.json").exists()
    assert (tmp_path / "asset_packs" / "characters" / "char_001" / "review.md").exists()
    assert list((tmp_path / "asset_packs" / "characters" / "char_001" / "images").glob("*.jpg"))
    data = __import__("json").loads((tmp_path / "assets" / "characters.json").read_text(encoding="utf-8"))
    assert data[0]["asset_dir"] == "asset_packs/characters/char_001"
    assert data[0]["image_evidence"]
    assert (tmp_path / "script.md").read_text(encoding="utf-8").startswith("1-1\n全景")
    assert "测试摘要" in (tmp_path / "report.md").read_text(encoding="utf-8")


def test_write_outputs_falls_back_when_script_lines_empty(tmp_path: Path, sample_video: Path) -> None:
    metadata = MediaMetadata(
        path=sample_video,
        duration=1.0,
        width=1280,
        height=720,
        fps=25.0,
        has_audio=True,
    )
    bundle = AnalysisBundle(
        scenes=[{"visual_summary": "赛博城市雨夜。"}],
        characters=[{"description": "银发机甲青年"}],
        props=[{"description": "OPPO 手机"}],
        sfx=[{"description": "电子启动声"}],
        bgm=[{"description": "科幻电子乐"}],
        script_sections=[{"id": "1-1", "lines": []}],
    )
    write_outputs(tmp_path, metadata, bundle)
    script = (tmp_path / "script.md").read_text(encoding="utf-8")
    assert "赛博城市雨夜" in script
    assert "OPPO 手机" in script
    assert "冷静" in script or "利落" in script


def test_write_outputs_formats_dict_script_lines(tmp_path: Path, sample_video: Path) -> None:
    metadata = MediaMetadata(
        path=sample_video,
        duration=1.0,
        width=1280,
        height=720,
        fps=25.0,
        has_audio=True,
    )
    bundle = AnalysisBundle(
        script_sections=[
            {
                "id": "1-1",
                "lines": [
                    {
                        "shot": "特写推镜",
                        "action": "角色握紧手机，指节发力。",
                        "emotion": "压抑",
                        "dialogue": "角色A（低声）：开始。",
                        "sfx": "电子启动声。",
                    }
                ],
            }
        ]
    )
    write_outputs(tmp_path, metadata, bundle)
    script = (tmp_path / "script.md").read_text(encoding="utf-8")
    assert "{'shot'" not in script
    assert "特写推镜-角色握紧手机" in script
    assert "角色A（低声）：开始。" in script
    assert "音效：电子启动声。" in script


@pytest.fixture()
def sample_video(tmp_path: Path) -> Path:
    import shutil
    import subprocess

    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg required")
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
    return video
