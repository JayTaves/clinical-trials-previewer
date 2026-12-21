"""A fake Anthropic client: records requests and returns canned parsed responses."""

from __future__ import annotations

from contextlib import contextmanager
from types import SimpleNamespace


def response(parsed=None, stop_reason="end_turn", input_tokens=1000, output_tokens=500, model="claude-opus-5-5",
             cache_creation_input_tokens=0, cache_read_input_tokens=0):
    return SimpleNamespace(
        parsed_output=parsed,
        stop_reason=stop_reason,
        model=model,
        usage=SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens,
                              cache_creation_input_tokens=cache_creation_input_tokens,
                              cache_read_input_tokens=cache_read_input_tokens),
        content=[SimpleNamespace(type="text", text=parsed.model_dump_json())] if parsed is not None else [],
    )


class FakeAnthropic:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls: list[dict] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))

    @contextmanager
    def _stream(self, **kwargs):
        final = self._next(kwargs)
        yield SimpleNamespace(get_final_message=lambda: final)

    def _next(self, kwargs):
        self.calls.append(kwargs)
        if not self._responses:
            raise AssertionError("FakeAnthropic: no more canned responses")
        r = self._responses.pop(0)
        if callable(r):
            return r(kwargs)
        return r
