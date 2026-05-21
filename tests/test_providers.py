from video_story_restore.providers import _coerce_objects, _coerce_script_sections


def test_coerce_objects_wraps_strings() -> None:
    rows = _coerce_objects(["灰发青年"], "char", "description")
    assert rows == [{"description": "灰发青年", "id": "char_001", "confidence": 0.5}]


def test_coerce_script_sections_accepts_mapping() -> None:
    sections = _coerce_script_sections({"1-1": "全景-城市。\n音效：雨声。"})
    assert sections == [{"id": "1-1", "lines": ["全景-城市。", "音效：雨声。"]}]

