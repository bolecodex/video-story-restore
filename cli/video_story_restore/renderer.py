from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .media import extract_audio_clip, extract_frame_at
from .schemas import ASSET_FILES, AnalysisBundle, MediaMetadata
from .schemas import SceneCandidate


def write_outputs(
    out_dir: Path,
    metadata: MediaMetadata,
    bundle: AnalysisBundle,
    scene_candidates: list[SceneCandidate] | None = None,
    audio_path: Path | None = None,
) -> None:
    assets_dir = out_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    build_asset_packs(out_dir, metadata, bundle, scene_candidates or [], audio_path)
    for key, filename in ASSET_FILES.items():
        _write_json(assets_dir / filename, bundle.asset_map()[key])
    _write_script(out_dir / "script.md", bundle)
    _write_report(out_dir / "report.md", metadata, bundle)


def _write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_asset_packs(
    out_dir: Path,
    metadata: MediaMetadata,
    bundle: AnalysisBundle,
    scene_candidates: list[SceneCandidate],
    audio_path: Path | None,
) -> None:
    scene_ranges = _scene_range_map(bundle.scenes, scene_candidates, metadata.duration)
    for category, rows in bundle.asset_map().items():
        for index, row in enumerate(rows, start=1):
            asset_id = _asset_id(row, category, index)
            row["id"] = asset_id
            pack_dir = out_dir / "asset_packs" / category / asset_id
            image_dir = pack_dir / "images"
            audio_dir = pack_dir / "audio"
            image_dir.mkdir(parents=True, exist_ok=True)
            audio_dir.mkdir(parents=True, exist_ok=True)

            time_ranges, low_confidence_note = _resolve_time_ranges(row, category, index, scene_ranges, scene_candidates, metadata.duration)
            row["time_ranges"] = time_ranges
            row.setdefault("review_status", "pending")
            row["asset_dir"] = str(pack_dir.relative_to(out_dir))

            image_evidence = _write_image_evidence(metadata.path, image_dir, time_ranges, metadata.duration)
            audio_evidence = _write_audio_evidence(audio_path, audio_dir, time_ranges, metadata.duration, _needs_audio(category, row))
            row["image_evidence"] = [str(path.relative_to(out_dir)) for path in image_evidence]
            row["audio_evidence"] = [str(path.relative_to(out_dir)) for path in audio_evidence]
            if low_confidence_note:
                notes = row.setdefault("review_notes", [])
                if isinstance(notes, list):
                    notes.append(low_confidence_note)
                else:
                    row["review_notes"] = [str(notes), low_confidence_note]

            _write_json(pack_dir / "metadata.json", row)
            (pack_dir / "review.md").write_text(_review_markdown(category, row, image_evidence, audio_evidence, low_confidence_note), encoding="utf-8")


def _asset_id(row: dict[str, Any], category: str, index: int) -> str:
    raw = str(row.get("id") or row.get("name") or f"{category}_{index:03d}")
    slug = re.sub(r"[^A-Za-z0-9_\-\u4e00-\u9fff]+", "-", raw).strip("-")
    return slug or f"{category}_{index:03d}"


def _scene_range_map(
    scene_rows: list[dict[str, Any]],
    scene_candidates: list[SceneCandidate],
    duration: float,
) -> dict[str, tuple[float, float]]:
    mapping: dict[str, tuple[float, float]] = {}
    for candidate in scene_candidates:
        mapping[candidate.scene_id] = (candidate.start, candidate.end)
    for index, row in enumerate(scene_rows, start=1):
        row_id = str(row.get("id") or f"1-{index}")
        start = _float_or_none(row.get("start"))
        end = _float_or_none(row.get("end"))
        if start is not None and end is not None:
            mapping[row_id] = _clamp_range(start, end, duration)
        elif index <= len(scene_candidates):
            mapping[row_id] = (scene_candidates[index - 1].start, scene_candidates[index - 1].end)
    return mapping


def _resolve_time_ranges(
    row: dict[str, Any],
    category: str,
    index: int,
    scene_ranges: dict[str, tuple[float, float]],
    scene_candidates: list[SceneCandidate],
    duration: float,
) -> tuple[list[list[float]], str | None]:
    explicit = _ranges_from_value(row.get("time_ranges"), duration)
    explicit.extend(_ranges_from_value(row.get("time_range"), duration))
    start = _float_or_none(row.get("start"))
    end = _float_or_none(row.get("end"))
    if start is not None and end is not None:
        explicit.append(list(_clamp_range(start, end, duration)))
    if explicit:
        return _unique_ranges(explicit), None

    scene_ids = _as_strings(row.get("evidence_scene_ids")) + _as_strings(row.get("evidence"))
    ranges = [list(scene_ranges[scene_id]) for scene_id in scene_ids if scene_id in scene_ranges]
    if ranges:
        return _unique_ranges(ranges), None

    if scene_candidates:
        candidate = scene_candidates[(index - 1) % len(scene_candidates)]
        return [[candidate.start, candidate.end]], f"{category} 缺少明确时间证据，已按资产序号映射到 {candidate.scene_id}。"
    return [[0.0, min(duration, 5.0)]], f"{category} 缺少明确时间证据，已使用视频开头作为审核片段。"


def _ranges_from_value(value: Any, duration: float) -> list[list[float]]:
    if value is None:
        return []
    if isinstance(value, (tuple, list)) and len(value) == 2 and all(isinstance(v, (int, float, str)) for v in value):
        start = _float_or_none(value[0])
        end = _float_or_none(value[1])
        return [list(_clamp_range(start, end, duration))] if start is not None and end is not None else []
    if isinstance(value, list):
        ranges: list[list[float]] = []
        for item in value:
            ranges.extend(_ranges_from_value(item, duration))
        return ranges
    return []


def _write_image_evidence(video_path: Path, image_dir: Path, time_ranges: list[list[float]], duration: float) -> list[Path]:
    outputs: list[Path] = []
    for index, (start, end) in enumerate(time_ranges[:3], start=1):
        midpoint = min(max((start + end) / 2, 0), max(duration - 0.1, 0))
        output = image_dir / f"evidence_{index:02d}_{midpoint:.1f}s.jpg"
        outputs.append(extract_frame_at(video_path, midpoint, output))
    return outputs


def _write_audio_evidence(
    audio_path: Path | None,
    audio_dir: Path,
    time_ranges: list[list[float]],
    duration: float,
    should_write: bool,
) -> list[Path]:
    if not audio_path or not should_write:
        return []
    outputs: list[Path] = []
    for index, (start, end) in enumerate(time_ranges[:3], start=1):
        clip_start, clip_end = _short_audio_range(start, end, duration)
        output = audio_dir / f"evidence_{index:02d}_{clip_start:.1f}-{clip_end:.1f}s.wav"
        outputs.append(extract_audio_clip(audio_path, clip_start, clip_end, output, duration_limit=duration))
    return outputs


def _needs_audio(category: str, row: dict[str, Any]) -> bool:
    if category in {"voices", "sfx", "bgm"}:
        return True
    return bool(row.get("audio_details") or row.get("voice_details"))


def _short_audio_range(start: float, end: float, duration: float) -> tuple[float, float]:
    start, end = _clamp_range(start, end, duration)
    if end - start > 5.0:
        midpoint = (start + end) / 2
        start = max(0.0, midpoint - 2.5)
        end = min(duration, midpoint + 2.5)
    elif end - start < 2.0:
        end = min(duration, start + 2.0)
    return start, max(end, start + 0.1)


def _review_markdown(
    category: str,
    row: dict[str, Any],
    image_evidence: list[Path],
    audio_evidence: list[Path],
    low_confidence_note: str | None,
) -> str:
    title = row.get("name") or row.get("id")
    description = row.get("description") or row.get("visual_summary") or row.get("audio_details") or "待审核资产。"
    lines = [
        f"# {title}",
        "",
        f"- 类型：{category}",
        f"- 置信度：{row.get('confidence', '未知')}",
        f"- 审核状态：{row.get('review_status', 'pending')}",
        f"- 时间证据：{row.get('time_ranges', [])}",
        "",
        "## 说明",
        str(description),
        "",
        "## 截图证据",
    ]
    if image_evidence:
        lines.extend(f"- {path.name}" for path in image_evidence)
    else:
        lines.append("- 无截图证据。")
    lines.extend(["", "## 音频证据"])
    if audio_evidence:
        lines.extend(f"- {path.name}" for path in audio_evidence)
    else:
        lines.append("- 无音频证据或该资产不需要音频证据。")
    if low_confidence_note:
        lines.extend(["", "## 待确认", f"- {low_confidence_note}"])
    return "\n".join(lines) + "\n"


def _unique_ranges(ranges: list[list[float]]) -> list[list[float]]:
    seen: set[tuple[float, float]] = set()
    unique: list[list[float]] = []
    for start, end in ranges:
        key = (round(float(start), 3), round(float(end), 3))
        if key not in seen:
            seen.add(key)
            unique.append([key[0], key[1]])
    return unique


def _clamp_range(start: float | None, end: float | None, duration: float) -> tuple[float, float]:
    safe_start = max(float(start or 0.0), 0.0)
    safe_end = min(float(end if end is not None else safe_start + 5.0), duration)
    if safe_end <= safe_start:
        safe_end = min(duration, safe_start + 0.1)
    return safe_start, safe_end


def _float_or_none(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _as_strings(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value]
    return [str(value)]


def _write_script(path: Path, bundle: AnalysisBundle) -> None:
    script_sections = bundle.script_sections
    if not _has_script_content(script_sections):
        script_sections = _fallback_script_sections(bundle)
    lines: list[str] = []
    for index, section in enumerate(script_sections, start=1):
        section_id = str(section.get("id") or f"1-{index}")
        lines.append(section_id)
        for line in section.get("lines", []):
            lines.extend(_script_line_to_text(line))
        lines.append("")
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def _has_script_content(script_sections: list[dict[str, Any]]) -> bool:
    return any(section.get("lines") for section in script_sections)


def _fallback_script_sections(bundle: AnalysisBundle) -> list[dict[str, Any]]:
    scenes = bundle.scenes or [{"visual_summary": "视频画面进入新的剧情段落。"}]
    characters = [str(row.get("description") or row.get("name") or row.get("id")) for row in bundle.characters[:3]]
    props = [str(row.get("description") or row.get("name") or row.get("id")) for row in bundle.props[:5]]
    sfx = [str(row.get("description") or row.get("name") or row.get("id")) for row in bundle.sfx[:6]]
    bgm = str(bundle.bgm[0].get("description")) if bundle.bgm else "保留原视频背景音乐。"
    voices = [str(row.get("description") or row.get("name") or row.get("id")) for row in bundle.voices[:3]]

    sections: list[dict[str, Any]] = []
    for index, scene in enumerate(scenes, start=1):
        scene_text = str(scene.get("visual_summary") or scene.get("description") or scene.get("location") or "视频画面推进。")
        lines = [f"全景-{scene_text}"]
        if index == 1 and characters:
            lines.append(f"近景-{characters[0]}站定，表情冷静，眼神压低，像在确认眼前局势。")
            if voices:
                lines.append(f"{_role_name(characters[0])}（冷静，压着情绪）：确认目标，开始行动。")
        elif index <= len(characters):
            character = characters[index - 1]
            lines.append(f"近景-{character}进入段落，肩颈微微绷紧，视线锁向画面外的对手或目标。")
            voice = voices[min(index - 1, len(voices) - 1)] if voices else "角色声线待确认"
            lines.append(f"{_role_name(character)}（利落，带一点戒备）：{voice}")
        if index <= len(props):
            lines.append(f"特写-{props[index - 1]}，镜头停留半秒，强调它在这一场里的功能。")
        if index <= len(sfx):
            lines.append(f"音效：{sfx[index - 1]}，压住画面转场节奏。")
        if index == len(scenes):
            lines.append(f"背景音乐：{bgm}")
        sections.append({"id": f"1-{index}", "lines": lines})
    return sections


def _role_name(description: str) -> str:
    for delimiter in ["：", ":", "，", ","]:
        if delimiter in description:
            return description.split(delimiter, 1)[0][:12] or "角色"
    return description[:8] or "角色"


def _script_line_to_text(line: Any) -> list[str]:
    if not isinstance(line, dict):
        return [str(line)]
    output: list[str] = []
    shot = str(line.get("shot") or "中景")
    action = line.get("action")
    emotion = line.get("emotion")
    if action:
        prefix = shot if any(token in shot for token in ["景", "特写", "黑屏", "旁白"]) else f"中景-{shot}"
        separator = "" if prefix.endswith("-") else "-"
        emotion_text = f"（{emotion}）" if emotion else ""
        output.append(f"{prefix}{separator}{action}{emotion_text}")
    if line.get("dialogue"):
        output.append(str(line["dialogue"]))
    if line.get("os"):
        output.append(f"画外音：{line['os']}")
    if line.get("sfx"):
        output.append(f"音效：{line['sfx']}")
    if line.get("bgm"):
        output.append(f"背景音乐：{line['bgm']}")
    return output or [str(line)]


def _write_report(path: Path, metadata: MediaMetadata, bundle: AnalysisBundle) -> None:
    counts = {key: len(value) for key, value in bundle.asset_map().items()}
    lines = [
        "# 视频拆解报告",
        "",
        "## 摘要",
        bundle.summary or "已完成视频拆解。",
        "",
        "## 媒体信息",
        f"- 文件：{metadata.path}",
        f"- 时长：{metadata.duration:.2f}s",
        f"- 分辨率：{metadata.width or '未知'}x{metadata.height or '未知'}",
        f"- 帧率：{metadata.fps if metadata.fps is not None else '未知'}",
        f"- 音轨：{'有' if metadata.has_audio else '无'}",
        "",
        "## 资产数量",
    ]
    lines.extend(f"- {key}: {count}" for key, count in counts.items())
    lines.extend(["", "## 待人工确认"])
    if bundle.pending_review:
        lines.extend(f"- {item}" for item in bundle.pending_review)
    else:
        lines.append("- 暂无。")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
