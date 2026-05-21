from typer.testing import CliRunner

from video_story_restore.cli import app


def test_cli_exposes_analyze_subcommand() -> None:
    result = CliRunner().invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "analyze" in result.output

