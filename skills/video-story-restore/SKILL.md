---
name: video-story-restore
description: Restore story settings and scripts from video files. Use this skill when the user provides or references a video and asks to decompose characters, costumes, scenes, props, character voices, sound effects, background music, plot, short-drama scripts, shot-by-shot breakdowns, or Chinese screenplay restoration.
---

# 视频剧本设定还原

## Overview

使用本技能处理“给定视频，拆解设定并还原为中文短剧剧本”的任务。必须先完成可审核设定资产包，再基于设定生成剧本；优先调用仓库内 CLI 完成确定性媒体处理、结构化输出和素材裁剪。

## 快速流程

1. 读取 `references/script-format.md`，确认目标剧本格式。
2. 读取 `references/analysis-workflow.md`，按任务复杂度决定串行或 spawn 并行拆解。
3. 若用户给出视频路径，运行 CLI：

```bash
video-story-restore analyze <video> --out <output-dir> --provider openai --language zh
```

4. 如果没有 API key 或只需验证流程，使用：

```bash
video-story-restore analyze <video> --out <output-dir> --mock
```

5. 检查输出：
   - `assets/*.json`：角色、服装、场景、道具、角色声音、音效、背景音乐。
   - `asset_packs/<category>/<asset_id>/`：每个资产的截图、短音频、metadata、review。
   - `script.md`：中文短剧剧本。
   - `report.md`：摘要、置信度线索、待人工确认项。

## 并行拆解

复杂视频应显式 spawn 子任务，先并行、再汇总：

- 画面设定：场景、时间、空间、镜头景别、动作线。
- 人物服装：角色身份、外观、服装、妆造、关系。
- 声音资产：角色声音、音效、环境声、背景音乐。
- 剧情剧本：剧情推进、对白、旁白、OS、分场编号。

每个子任务只返回结构化结果和证据时间段。主 Agent 负责 fan-in：去重、统一命名、标注低置信内容，并按 `script-format.md` 输出剧本。

## 资产包要求

每个角色、服装、场景、道具、角色声音、音效、BGM 都必须有独立审核文件夹：

- `metadata.json`：单资产结构化设定、置信度、时间证据、关联资产。
- `review.md`：给人工审核看的中文说明。
- `images/`：该资产对应的视频截图证据。
- `audio/`：声音、音效、BGM 或相关片段；无音频时保留空目录并说明。

汇总 JSON 中每条资产必须包含 `asset_dir`、`image_evidence`、`audio_evidence`、`time_ranges`、`review_status`。

## 输出要求

- 不把无法确认的内容写成事实；放入 `report.md` 的待人工确认。
- 保留视频原有剧情顺序，不为了戏剧性重排。
- 角色名未知时使用“角色A/待命名主角”，并在资产 JSON 中记录证据。
- 剧本必须使用中文，分场编号形如 `1-1`、`1-2`。
- 镜头描述优先使用“全景/中景/近景/特写/黑屏/旁白/OS/音效”。
- 剧本必须具体：写出角色说话情绪、动作细节、道具特写、声音变化和 BGM 情绪，不能只写概括。

## 参考文件

- `references/script-format.md`：剧本格式规范。
- `references/analysis-workflow.md`：视频拆解与并行汇总流程。
- `assets/output_schema.json`：CLI JSON 输出字段契约。
