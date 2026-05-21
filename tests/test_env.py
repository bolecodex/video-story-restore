from pathlib import Path

from video_story_restore.env import load_dotenv


def test_load_dotenv_does_not_override_existing_env(tmp_path: Path, monkeypatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("ARK_API_KEY=file-key\nOPENAI_MODEL='model-x'\n", encoding="utf-8")
    monkeypatch.setenv("ARK_API_KEY", "existing-key")
    load_dotenv(env_file)
    assert __import__("os").environ["ARK_API_KEY"] == "existing-key"
    assert __import__("os").environ["OPENAI_MODEL"] == "model-x"
