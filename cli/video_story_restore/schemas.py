from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


ASSET_FILES = {
    "characters": "characters.json",
    "costumes": "costumes.json",
    "scenes": "scenes.json",
    "props": "props.json",
    "voices": "voices.json",
    "sfx": "sfx.json",
    "bgm": "bgm.json",
}


@dataclass(frozen=True)
class SceneCandidate:
    index: int
    start: float
    end: float
    frame_paths: list[Path] = field(default_factory=list)

    @property
    def scene_id(self) -> str:
        return f"1-{self.index}"


@dataclass(frozen=True)
class MediaMetadata:
    path: Path
    duration: float
    width: int | None
    height: int | None
    fps: float | None
    has_audio: bool
    format_name: str | None = None


@dataclass
class AnalysisBundle:
    characters: list[dict[str, Any]] = field(default_factory=list)
    costumes: list[dict[str, Any]] = field(default_factory=list)
    scenes: list[dict[str, Any]] = field(default_factory=list)
    props: list[dict[str, Any]] = field(default_factory=list)
    voices: list[dict[str, Any]] = field(default_factory=list)
    sfx: list[dict[str, Any]] = field(default_factory=list)
    bgm: list[dict[str, Any]] = field(default_factory=list)
    script_sections: list[dict[str, Any]] = field(default_factory=list)
    pending_review: list[str] = field(default_factory=list)
    summary: str = ""

    def asset_map(self) -> dict[str, list[dict[str, Any]]]:
        return {
            "characters": self.characters,
            "costumes": self.costumes,
            "scenes": self.scenes,
            "props": self.props,
            "voices": self.voices,
            "sfx": self.sfx,
            "bgm": self.bgm,
        }


def validate_analysis(bundle: AnalysisBundle) -> None:
    for key, rows in bundle.asset_map().items():
        if not isinstance(rows, list):
            raise ValueError(f"{key} must be a list")
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError(f"{key} item must be an object")
    for section in bundle.script_sections:
        if "id" not in section or "lines" not in section:
            raise ValueError("script section must include id and lines")
        if not isinstance(section["lines"], list):
            raise ValueError("script section lines must be a list")

