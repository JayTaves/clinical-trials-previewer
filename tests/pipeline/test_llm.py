import json

import pytest
from pydantic import BaseModel

from pipeline.llm import PRICES, LlmRunner, input_hash
from tests.pipeline.fakes import FakeAnthropic, response


class Out(BaseModel):
    answer: str


def _runner(tmp_path, responses, **kw):
    fake = FakeAnthropic(responses)
    runner = LlmRunner(fake, cache_dir=tmp_path, models={"demo": "claude-opus-5-5"}, **kw)
    return runner, fake


def _run(runner, user="Question about NCT1", validate=lambda o: [], flag=lambda o: []):
    return runner.run(task="demo", nct_id="NCT1", prompt_version="v1", system="sys", user=user,
                      schema=Out, validate=validate, flag=flag)


def test_request_shape(tmp_path):
    runner, fake = _runner(tmp_path, [response(Out(answer="ok"))])
    result = _run(runner)
    call = fake.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["betas"] == ["server-side-fallback-2026-07-01"]
    assert call["fallbacks"] == "default"
    assert call["output_config"] == {"effort": "low"}
    assert call["output_format"] is Out
    assert call["system"] == "sys"
    assert call["messages"] == [{"role": "user", "content": "Question about NCT1"}]
    assert result.status == "passed" and result.output == Out(answer="ok")


def test_cache_hit_skips_call(tmp_path):
    runner, fake = _runner(tmp_path, [response(Out(answer="ok"))])
    first = _run(runner)
    second = _run(runner)
    assert len(fake.calls) == 1
    assert second.output == first.output and second.cached is True
    cached = json.loads((tmp_path / "demo" / "NCT1.json").read_text())
    assert cached["input_hash"] == first.provenance.input_hash
    assert cached["provenance"]["validation_status"] == "passed"


def test_changed_input_misses_cache(tmp_path):
    runner, fake = _runner(tmp_path, [response(Out(answer="a")), response(Out(answer="b"))])
    _run(runner, user="first")
    assert _run(runner, user="second").output == Out(answer="b")
    assert len(fake.calls) == 2


def test_input_hash_depends_on_everything():
    base = input_hash("s", "u", "v1", "m", Out)
    assert base != input_hash("s2", "u", "v1", "m", Out)
    assert base != input_hash("s", "u", "v2", "m", Out)
    assert base != input_hash("s", "u", "v1", "m2", Out)
    assert base == input_hash("s", "u", "v1", "m", Out)


def test_repair_loop_sends_errors_back(tmp_path):
    runner, fake = _runner(tmp_path, [response(Out(answer="bad")), response(Out(answer="good"))])
    result = _run(runner, validate=lambda o: [] if o.answer == "good" else ["answer must be 'good'"])
    assert result.status == "passed" and result.repairs == 1
    repair_prompt = fake.calls[1]["messages"][-1]["content"]
    assert "answer must be 'good'" in repair_prompt
    assert '"answer": "bad"' in repair_prompt
    assert "Question about NCT1" in repair_prompt
    assert result.usage.input_tokens == 2000  # usage summed over attempts


def test_gives_up_after_max_repairs(tmp_path):
    runner, fake = _runner(tmp_path, [response(Out(answer="bad"))] * 3)
    result = _run(runner, validate=lambda o: ["still bad"])
    assert result.status == "failed" and result.repairs == 2 and len(fake.calls) == 3
    assert result.output == Out(answer="bad")  # kept for review
    assert result.errors == ["still bad"]


def test_refusal_is_not_parsed(tmp_path):
    runner, _ = _runner(tmp_path, [response(Out(answer="x"), stop_reason="refusal")])
    result = _run(runner)
    assert result.status == "refused" and result.output is None


def test_truncated_output_is_an_error(tmp_path):
    runner, _ = _runner(tmp_path, [response(None, stop_reason="max_tokens")] * 3)
    result = _run(runner)
    assert result.status == "failed"
    assert "max_tokens" in result.errors[0]


def test_flags_mark_flagged(tmp_path):
    runner, _ = _runner(tmp_path, [response(Out(answer="ok"))])
    result = _run(runner, flag=lambda o: ["fit issue reported"])
    assert result.status == "flagged" and result.flags == ["fit issue reported"]


def test_cost_from_usage(tmp_path):
    runner, _ = _runner(tmp_path, [response(Out(answer="ok"), input_tokens=1000, output_tokens=500)])
    assert _run(runner).cost_usd == pytest.approx(0.014)
    assert PRICES["claude-opus-5-5"] == (4.0, 20.0)
