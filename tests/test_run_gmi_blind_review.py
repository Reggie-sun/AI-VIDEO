import json

from scripts.run_gmi_blind_review import _extract_json, build_prompt


def test_extracts_json_from_gmi_envelope_response():
    envelope = {"response": "结论如下\n```json\n{\"verdict\":\"FAIL\"}\n```"}
    payload = _extract_json(envelope["response"])
    assert payload == {"verdict": "FAIL"}


def test_prompt_excludes_context_and_requires_assembled_scope():
    prompt = build_prompt()
    assert "只看视频本身" in prompt
    assert "不要提出优化方案" in prompt
    assert "review_scope=assembled" in prompt
    assert "旧报告" in prompt
