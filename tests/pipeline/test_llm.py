import json

import pytest
from pydantic import BaseModel

from pipeline.llm import LlmRunner, PartialRepair, input_hash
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
    assert call["system"] == [{"type": "text", "text": "sys", "cache_control": {"type": "ephemeral"}}]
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


def test_an_unpriced_model_is_an_error_not_priced_as_opus():
    from pipeline.enrich import estimate
    from pipeline.llm import Usage, cost
    with pytest.raises(ValueError, match="claude-typo"):
        cost("claude-typo", Usage(input_tokens=1))
    with pytest.raises(ValueError, match="claude-typo"):
        estimate([{"summary": 400}], "claude-typo")


def test_the_cache_key_changes_with_the_answer_schema():
    class Other(Out):
        extra: str = ""

    assert input_hash("s", "u", "v1", "m", Out) != input_hash("s", "u", "v1", "m", Other)


def test_cost_prices_cache_writes_and_reads(tmp_path):
    runner, _ = _runner(tmp_path, [response(Out(answer="ok"), input_tokens=100, output_tokens=500,
                                            cache_creation_input_tokens=1000, cache_read_input_tokens=2000)])
    result = _run(runner)
    # 100 x $4 + 1,000 x $5 (write, 1.25x) + 2,000 x $0.20 (read, 5%) + 500 x $20, per million
    assert result.cost_usd == pytest.approx(0.0158)
    saved = json.loads((tmp_path / "demo" / "NCT1.json").read_text())["usage"]
    assert saved == {"input_tokens": 100, "output_tokens": 500, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": 2000}


def test_old_cache_files_without_cache_fields_still_load(tmp_path):
    runner, _ = _runner(tmp_path, [response(Out(answer="ok"))])
    _run(runner)
    path = tmp_path / "demo" / "NCT1.json"
    data = json.loads(path.read_text()); data["usage"] = {"input_tokens": 1, "output_tokens": 2}
    path.write_text(json.dumps(data))
    assert runner.cached("demo", "NCT1", Out).usage.cache_read_input_tokens == 0


def test_partial_repair_sends_only_the_failing_part_and_merges(tmp_path):
    runner, fake = _runner(tmp_path, [response(Out(answer="bad part")), response(Out(answer="fixed part"))])
    hook = lambda out, errors: PartialRepair(prompt="fix only the part", merge=lambda new: Out(answer=new.answer + " merged"))
    result = runner.run(task="demo", nct_id="NCT1", prompt_version="v1", system="sys", user="u", schema=Out,
                        validate=lambda o: [] if o.answer.endswith("merged") else ["part is bad"], repair=hook)
    assert fake.calls[1]["messages"][-1]["content"] == "fix only the part"
    assert result.status == "passed" and result.output == Out(answer="fixed part merged") and result.repairs == 1
    saved = json.loads((tmp_path / "demo" / "NCT1.json").read_text())
    assert saved["repair_errors"] == [["part is bad"]]


def test_partial_repair_can_decline_and_fall_back_to_a_full_repair(tmp_path):
    runner, fake = _runner(tmp_path, [response(Out(answer="bad")), response(Out(answer="good"))])
    result = runner.run(task="demo", nct_id="NCT1", prompt_version="v1", system="sys", user="Question", schema=Out,
                        validate=lambda o: [] if o.answer == "good" else ["must be good"], repair=lambda o, e: None)
    assert "Question" in fake.calls[1]["messages"][-1]["content"] and result.status == "passed"


def test_an_answer_that_fails_schema_parsing_is_retried(tmp_path):
    def schema_failure(kwargs):
        Out.model_validate_json('{"wrong": 1}')  # raises, as the SDK does mid-stream on schema_enforcement_failed

    runner, fake = _runner(tmp_path, [schema_failure, response(Out(answer="ok"))])
    result = _run(runner)
    assert result.status == "passed" and len(fake.calls) == 2 and result.repairs == 1


def test_raw_answer_size_is_saved_per_attempt(tmp_path):
    runner, _ = _runner(tmp_path, [response(Out(answer="bad")), response(Out(answer="good"))])
    _run(runner, validate=lambda o: [] if o.answer == "good" else ["must be good"])
    saved = json.loads((tmp_path / "demo" / "NCT1.json").read_text())
    assert saved["output_chars"] == [len('{"answer":"bad"}'), len('{"answer":"good"}')]


def test_default_model_can_be_changed(tmp_path):
    fake = FakeAnthropic([response(Out(answer="ok"))])
    runner = LlmRunner(fake, cache_dir=tmp_path, default_model="claude-sonnet-5-6")
    runner.run(task="other", nct_id="NCT1", prompt_version="v1", system="s", user="u", schema=Out, validate=lambda o: [])
    assert fake.calls[0]["model"] == "claude-sonnet-5-6"


def test_a_truncated_answer_is_not_resent_unchanged(tmp_path):
    # The same prompt with the same max_tokens truncates again: retrying it only multiplies the bill.
    runner, fake = _runner(tmp_path, [response(None, stop_reason="max_tokens")] * 3)
    result = _run(runner)
    assert len(fake.calls) == 1
    assert result.status == "failed" and "max_tokens" in result.errors[0]


def test_a_cached_output_that_no_longer_fits_the_schema_is_rerun(tmp_path):
    from typing import Literal

    class Old(BaseModel):
        answer: Literal["x", "y"]

    class New(BaseModel):
        answer: Literal["x"]

    runner, fake = _runner(tmp_path, [response(Old(answer="y")), response(New(answer="x"))])
    runner.run(task="demo", nct_id="NCT1", prompt_version="v1", system="sys", user="u", schema=Old,
               validate=lambda o: [])
    result = runner.run(task="demo", nct_id="NCT1", prompt_version="v1", system="sys", user="u", schema=New,
                        validate=lambda o: [])
    assert result.output == New(answer="x") and len(fake.calls) == 2


def test_a_failed_cached_result_is_retried(tmp_path):
    runner, fake = _runner(tmp_path, [response(None, stop_reason="max_tokens"), response(Out(answer="ok"))])
    assert _run(runner).status == "failed"
    assert _run(runner).status == "passed"
    assert len(fake.calls) == 2
