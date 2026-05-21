from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer

from .env import load_dotenv
from .pipeline import analyze_video

app = typer.Typer(help="视频拆解、设定还原与中文短剧剧本还原工具。")


@app.callback()
def main() -> None:
    """视频拆解、设定还原与中文短剧剧本还原工具。"""


@app.command()
def analyze(
    video: Path = typer.Argument(..., exists=True, readable=True, help="输入视频路径。"),
    out: Path = typer.Option(Path("video_story_restore_out"), "--out", "-o", help="输出目录。"),
    provider: str = typer.Option("openai", "--provider", help="分析 provider，目前支持 openai。"),
    language: str = typer.Option("zh", "--language", help="输出语言，默认中文。"),
    model: Optional[str] = typer.Option(None, "--model", help="云端模型名，默认 gpt-4.1-mini。"),
    mock: bool = typer.Option(False, "--mock", help="使用 mock provider，不需要 API key。"),
    frame_interval: float = typer.Option(2.0, "--frame-interval", help="抽帧间隔秒数。"),
    scene_window: float = typer.Option(8.0, "--scene-window", help="固定场景候选窗口秒数。"),
) -> None:
    """分析视频并输出资产 JSON、script.md 与 report.md。"""
    load_dotenv()
    output = analyze_video(
        video_path=video,
        out_dir=out,
        provider_name=provider,
        language=language,
        mock=mock,
        model=model,
        frame_interval=frame_interval,
        scene_window=scene_window,
    )
    typer.echo(f"完成：{output}")


if __name__ == "__main__":
    app()
