"""実際の画面スクリプトを動かすスモークテスト（Gemini 呼び出しのみ差し替え）。"""

from pathlib import Path

import pytest
from google.genai import errors
from streamlit.testing.v1 import AppTest

import gemini_client
from tools import TOOLS, build_prompt, build_refine_prompt, missing_required

APP = str(Path(__file__).parent.parent / "app.py")


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    calls = []

    def fake_stream(api_key, model, system_prompt, prompt, temperature):
        calls.append(prompt)
        yield f"生成{len(calls)}回目"

    monkeypatch.setattr(gemini_client, "stream_text", fake_stream)
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.calls = calls
    return at


def button(at, label):
    return next(b for b in at.button if b.label == label)


def test_every_tool_renders(app):
    for tool in TOOLS:
        app.sidebar.radio[0].set_value(tool).run()
        assert not app.exception
        assert tool.name in app.header[0].value


def test_required_field_blocks_generation(app):
    button(app, "生成する").click().run()
    assert "テーマ" in app.error[0].value
    assert app.calls == []


def test_generate_then_refine(app):
    app.text_input[0].set_value("在宅勤務")
    button(app, "生成する").click().run()
    assert not app.exception
    assert any("生成1回目" in m.value for m in app.markdown)
    assert "在宅勤務" in app.calls[0]

    next(t for t in app.text_input if t.label == "追加の修正指示").set_value("短く")
    button(app, "この結果を修正").click().run()
    assert not app.exception
    assert any("生成2回目" in m.value for m in app.markdown)
    assert "生成1回目" in app.calls[1] and "短く" in app.calls[1]


def test_api_error_is_shown_and_keeps_app_alive(app, monkeypatch):
    def failing(*args):
        raise errors.ClientError(429, {"error": {"message": "quota", "status": "RESOURCE_EXHAUSTED"}})
        yield

    monkeypatch.setattr(gemini_client, "stream_text", failing)
    app.text_input[0].set_value("在宅勤務")
    button(app, "生成する").click().run()
    assert not app.exception
    assert "利用上限" in app.error[0].value


def test_build_prompt_skips_blank_and_default():
    tool = next(t for t in TOOLS if t.id == "rewrite")
    prompt = build_prompt(tool, {"text": "本文 {波括弧}", "tone": "指定なし", "notes": " "})
    assert "本文 {波括弧}" in prompt
    assert "トーン" not in prompt and "その他" not in prompt


def test_missing_required_treats_whitespace_as_empty():
    tool = next(t for t in TOOLS if t.id == "summary")
    assert missing_required(tool, {"text": "  "}) == ["要約する文章"]


def test_refine_prompt_contains_all_parts():
    prompt = build_refine_prompt("依頼", "現在", "指示")
    assert all(part in prompt for part in ("依頼", "現在", "指示"))


def test_tool_definitions_are_consistent():
    assert len({t.id for t in TOOLS}) == len(TOOLS)
    for tool in TOOLS:
        for field in tool.fields:
            assert (field.kind == "select") == bool(field.options), field.key
