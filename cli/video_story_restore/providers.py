from __future__ import annotations

import base64
import json
import os
import socket
import urllib.error
import urllib.request
from pathlib import Path
from typing import Protocol

from .schemas import AnalysisBundle, MediaMetadata, SceneCandidate


class AnalysisProvider(Protocol):
    def analyze(
        self,
        metadata: MediaMetadata,
        scenes: list[SceneCandidate],
        audio_path: Path | None,
        language: str,
    ) -> AnalysisBundle:
        ...


class MockProvider:
    def analyze(
        self,
        metadata: MediaMetadata,
        scenes: list[SceneCandidate],
        audio_path: Path | None,
        language: str,
    ) -> AnalysisBundle:
        first_scene = scenes[0] if scenes else None
        scene_id = first_scene.scene_id if first_scene else "1-1"
        return AnalysisBundle(
            characters=[
                {
                    "id": "char_001",
                    "name": "待命名主角",
                    "description": "画面中的主要行动人物，身份需要人工复核。",
                    "confidence": 0.45,
                    "evidence": [scene_id],
                }
            ],
            costumes=[
                {
                    "id": "costume_001",
                    "character_id": "char_001",
                    "description": "服装颜色、材质与款式需由真实多模态分析补全。",
                    "confidence": 0.3,
                    "evidence": [scene_id],
                }
            ],
            scenes=[
                {
                    "id": scene.scene_id,
                    "start": scene.start,
                    "end": scene.end,
                    "location": "待识别场景",
                    "visual_summary": "mock 模式只保留时间段与帧证据，未进行真实视觉识别。",
                    "confidence": 0.3,
                    "frames": [p.name for p in scene.frame_paths[:3]],
                }
                for scene in scenes
            ],
            props=[
                {
                    "id": "prop_001",
                    "name": "待确认关键道具",
                    "description": "mock 模式无法确认道具名称。",
                    "confidence": 0.2,
                    "evidence": [scene_id],
                }
            ],
            voices=[
                {
                    "id": "voice_001",
                    "character_id": "char_001",
                    "description": "角色声音需通过云端或本地语音分析补全。",
                    "confidence": 0.25,
                    "evidence": ["audio.wav"] if audio_path else [],
                }
            ],
            sfx=[
                {
                    "id": "sfx_001",
                    "name": "待确认音效",
                    "time_range": [0, min(metadata.duration, 2.0)],
                    "description": "mock 模式未识别真实音效。",
                    "confidence": 0.2,
                }
            ],
            bgm=[
                {
                    "id": "bgm_001",
                    "description": "背景音乐情绪与曲风需进一步分析。",
                    "time_range": [0, metadata.duration],
                    "confidence": 0.2,
                }
            ],
            script_sections=[
                {
                    "id": scene.scene_id,
                    "lines": [
                        f"全景-视频进入第 {scene.index} 个时间段（{scene.start:.1f}s-{scene.end:.1f}s）。",
                        "近景-待命名主角出现在画面中，动作和表情需结合真实模型结果补全。",
                        "音效：保留原视频环境声。",
                    ],
                }
                for scene in scenes
            ],
            pending_review=[
                "当前使用 --mock，所有语义识别结果仅用于验证流程。",
                "请使用 --provider openai 并配置 OPENAI_API_KEY 获取真实拆解结果。",
            ],
            summary=f"已完成 mock 流程：视频时长 {metadata.duration:.2f}s，场景候选 {len(scenes)} 个。",
        )


class OpenAIProvider:
    def __init__(self, model: str = "gpt-4.1-mini", base_url: str | None = None) -> None:
        self.model = model or os.getenv("ARK_MODEL") or os.getenv("OPENAI_MODEL") or "gpt-4.1-mini"
        self.base_url = (
            base_url
            or os.getenv("ARK_BASE_URL")
            or os.getenv("OPENAI_BASE_URL")
            or "https://api.openai.com/v1"
        ).rstrip("/")
        self.api_key = os.getenv("ARK_API_KEY") or os.getenv("OPENAI_API_KEY")
        self.timeout = float(os.getenv("ARK_TIMEOUT") or os.getenv("OPENAI_TIMEOUT") or 300)
        self.max_tokens = int(os.getenv("ARK_MAX_TOKENS") or os.getenv("OPENAI_MAX_TOKENS") or 16000)

    def analyze(
        self,
        metadata: MediaMetadata,
        scenes: list[SceneCandidate],
        audio_path: Path | None,
        language: str,
    ) -> AnalysisBundle:
        if not self.api_key:
            raise RuntimeError("缺少 OPENAI_API_KEY。可配置环境变量，或使用 --mock 跑完整流程。")
        content = self._build_content(metadata, scenes, audio_path, language)
        raw = self._chat_completion(content)
        data = _json_from_text(raw)
        return AnalysisBundle(
            characters=_coerce_objects(data.get("characters", []), "char", "description"),
            costumes=_coerce_objects(data.get("costumes", []), "costume", "description"),
            scenes=_coerce_objects(data.get("scenes", []), "scene", "visual_summary"),
            props=_coerce_objects(data.get("props", []), "prop", "description"),
            voices=_coerce_objects(data.get("voices", []), "voice", "description"),
            sfx=_coerce_objects(data.get("sfx", []), "sfx", "description"),
            bgm=_coerce_objects(data.get("bgm", []), "bgm", "description"),
            script_sections=_coerce_script_sections(data.get("script_sections", [])),
            pending_review=_coerce_strings(data.get("pending_review", [])),
            summary=data.get("summary", ""),
        )

    def _build_content(
        self,
        metadata: MediaMetadata,
        scenes: list[SceneCandidate],
        audio_path: Path | None,
        language: str,
    ) -> list[dict[str, object]]:
        prompt = {
            "type": "text",
            "text": (
                "你是中文短剧视频拆解、设定还原与剧本还原专家。必须先拆设定资产，再根据设定生成剧本。"
                "输出严格 JSON，字段包含 characters,costumes,scenes,props,voices,sfx,bgm,"
                "script_sections,pending_review,summary。"
                "第一阶段设定资产要求：characters/costumes/scenes/props/voices/sfx/bgm 中每一项必须尽量包含 "
                "id,name,description,confidence,time_ranges,evidence_scene_ids；视觉资产补 visual_details，"
                "声音资产补 audio_details。time_ranges 格式为 [[start,end]] 秒，必须可用于人工审核截图和短音频。"
                "第二阶段剧本要求：script_sections 使用 1-1 这种分场编号，lines 必须写成中文短剧分镜脚本，"
                "参考剧本示例风格，包含景别、具体动作、表情、情绪、台词语气、OS/旁白、音效、BGM。"
                "不要只写摘要，不要空 lines。无法听清的对白可以写为待确认，但画面动作和情绪必须具体。"
                "JSON 约束：只返回一个 JSON object；所有字符串必须单行；不要在字符串里写未转义换行；"
                "台词内容不要使用英文双引号，改用中文冒号或中文引号。"
                f"语言: {language}。视频元数据: duration={metadata.duration}, "
                f"size={metadata.width}x{metadata.height}, fps={metadata.fps}, has_audio={metadata.has_audio}。"
                f"场景候选: {[{'id': s.scene_id, 'start': s.start, 'end': s.end} for s in scenes]}。"
            ),
        }
        content: list[dict[str, object]] = [prompt]
        for scene in scenes[:8]:
            for frame in scene.frame_paths[:2]:
                content.append({"type": "text", "text": f"场景 {scene.scene_id} 参考帧: {frame.name}"})
                content.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{_b64(frame)}"},
                    }
                )
        if audio_path:
            content.append({"type": "text", "text": f"已抽取音频文件: {audio_path.name}。请只描述可从材料推断的声音信息。"})
        return content

    def _chat_completion(self, content: list[dict[str, object]]) -> str:
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": content}],
            "temperature": 0.2,
            "max_tokens": self.max_tokens,
        }
        if not self._is_ark_endpoint():
            payload["response_format"] = {"type": "json_object"}

        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"OpenAI provider 请求失败: {detail}") from exc
        except (urllib.error.URLError, socket.timeout, TimeoutError) as exc:
            raise RuntimeError(f"OpenAI provider 请求超时或网络失败，当前 timeout={self.timeout}s。") from exc
        return payload["choices"][0]["message"]["content"]

    def _is_ark_endpoint(self) -> bool:
        return "volces.com" in self.base_url or self.model.startswith("ep-")


def make_provider(name: str, mock: bool, model: str | None = None) -> AnalysisProvider:
    if mock:
        return MockProvider()
    if name == "openai":
        return OpenAIProvider(model=model)
    raise ValueError(f"未知 provider: {name}")


def _b64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode("ascii")


def _json_from_text(text: str) -> dict[str, object]:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:].strip()
    if not text.startswith("{"):
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            text = text[start : end + 1]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError("模型未返回合法 JSON。") from exc
    if not isinstance(data, dict):
        raise ValueError("模型 JSON 顶层必须是 object。")
    return data


def _coerce_objects(value: object, prefix: str, text_key: str) -> list[dict[str, object]]:
    if isinstance(value, dict):
        value = list(value.values())
    if not isinstance(value, list):
        value = [value]
    rows: list[dict[str, object]] = []
    for index, item in enumerate(value, start=1):
        if isinstance(item, dict):
            row = dict(item)
        else:
            row = {text_key: str(item)}
        row.setdefault("id", f"{prefix}_{index:03d}")
        row.setdefault("confidence", 0.5)
        rows.append(row)
    return rows


def _coerce_script_sections(value: object) -> list[dict[str, object]]:
    if isinstance(value, dict):
        value = [{"id": key, "lines": lines} for key, lines in value.items()]
    if not isinstance(value, list):
        value = [value]
    sections: list[dict[str, object]] = []
    for index, item in enumerate(value, start=1):
        if isinstance(item, dict):
            section = dict(item)
            lines = section.get("lines", [])
        else:
            section = {"id": f"1-{index}"}
            lines = item
        if isinstance(lines, str):
            lines = [line for line in lines.splitlines() if line.strip()]
        elif not isinstance(lines, list):
            lines = [str(lines)]
        section["id"] = str(section.get("id") or f"1-{index}")
        section["lines"] = lines
        sections.append(section)
    return sections


def _coerce_strings(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value]
    return [str(value)]
