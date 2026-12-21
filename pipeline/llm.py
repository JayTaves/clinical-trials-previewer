"""Cached, validated Claude calls for the enrichment tasks.

Every call is streamed and uses structured outputs (a Pydantic schema), server-side refusal
fallbacks, and a repair loop: when a deterministic check fails, the request is
re-sent once or twice as a fresh single-turn request containing the previous
output and the specific errors. Results are cached per (task, study) keyed by an
input hash, so unchanged studies are never re-billed.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel

from pipeline.models import Provenance, ValidationStatus

DEFAULT_MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"

# Anthropic list prices, $ per million tokens (input, output). Bedrock prices differ.
PRICES: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
}

Check = Callable[[Any], list[str]]


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    def add(self, usage: Any) -> None:
        self.input_tokens += int(getattr(usage, "input_tokens", 0) or 0)
        self.output_tokens += int(getattr(usage, "output_tokens", 0) or 0)


@dataclass
class TaskResult:
    task: str
    nct_id: str
    output: BaseModel | None
    provenance: Provenance
    status: ValidationStatus
    errors: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    repairs: int = 0
    usage: Usage = field(default_factory=Usage)
    cost_usd: float = 0.0
    cached: bool = False


def input_hash(system: str, user: str, prompt_version: str, model: str, schema: type[BaseModel]) -> str:
    payload = json.dumps(
        {"system": system, "user": user, "prompt_version": prompt_version, "model": model,
         "schema": schema.model_json_schema()},
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def cost(model: str, usage: Usage) -> float:
    price_in, price_out = PRICES.get(model, PRICES[DEFAULT_MODEL])
    return (usage.input_tokens * price_in + usage.output_tokens * price_out) / 1_000_000


def _repair_prompt(user: str, previous: BaseModel, errors: list[str]) -> str:
    return (
        f"{user}\n\n---\nYour previous answer was:\n"
        f"{json.dumps(previous.model_dump(mode='json'), indent=2, ensure_ascii=False)}\n\n"
        "It failed these checks:\n" + "\n".join(f"- {e}" for e in errors) +
        "\n\nReturn a corrected answer that passes every check. Change only what the checks require."
    )


class LlmRunner:
    def __init__(
        self,
        client: Any,
        cache_dir: Path,
        models: dict[str, str] | None = None,
        effort: str = "low",
        max_tokens: int = 8000,
        max_repairs: int = 2,
    ) -> None:
        self.client = client
        self.cache_dir = Path(cache_dir)
        self.models = models or {}
        self.effort = effort
        self.max_tokens = max_tokens
        self.max_repairs = max_repairs

    def model_for(self, task: str) -> str:
        return self.models.get(task, DEFAULT_MODEL)

    def _cache_path(self, task: str, nct_id: str) -> Path:
        return self.cache_dir / task / f"{nct_id}.json"

    def cached(self, task: str, nct_id: str, schema: type[BaseModel]) -> TaskResult | None:
        """The cached result for (task, study), whatever its input hash (used by the build step)."""
        path = self._cache_path(task, nct_id)
        if not path.exists():
            return None
        data = json.loads(path.read_text())
        return TaskResult(
            task=task,
            nct_id=nct_id,
            output=schema.model_validate(data["output"]) if data.get("output") is not None else None,
            provenance=Provenance.model_validate(data["provenance"]),
            status=data["provenance"]["validation_status"],
            errors=data.get("errors", []),
            flags=data.get("flags", []),
            repairs=data.get("repairs", 0),
            usage=Usage(**data.get("usage", {})),
            cost_usd=data.get("cost_usd", 0.0),
            cached=True,
        )

    def _save(self, result: TaskResult) -> None:
        path = self._cache_path(result.task, result.nct_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "input_hash": result.provenance.input_hash,
            "provenance": result.provenance.model_dump(mode="json"),
            "output": result.output.model_dump(mode="json") if result.output is not None else None,
            "errors": result.errors,
            "flags": result.flags,
            "repairs": result.repairs,
            "usage": {"input_tokens": result.usage.input_tokens, "output_tokens": result.usage.output_tokens},
            "cost_usd": round(result.cost_usd, 6),
        }
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n")

    def run(
        self,
        task: str,
        nct_id: str,
        prompt_version: str,
        system: str,
        user: str,
        schema: type[BaseModel],
        validate: Check,
        flag: Check | None = None,
        max_tokens: int | None = None,
    ) -> TaskResult:
        model = self.model_for(task)
        digest = input_hash(system, user, prompt_version, model, schema)

        hit = self.cached(task, nct_id, schema)
        if hit is not None and hit.provenance.input_hash == digest:
            return hit

        usage = Usage()
        output: BaseModel | None = None
        errors: list[str] = []
        served_by = model
        status: ValidationStatus = "failed"
        prompt = user
        attempts = 0

        for attempts in range(self.max_repairs + 1):
            # Streamed: long structured outputs (eligibility) exceed the SDK's non-streaming time limit.
            with self.client.beta.messages.stream(
                model=model,
                max_tokens=max_tokens or self.max_tokens,
                betas=[FALLBACK_BETA],
                fallbacks="default",
                output_config={"effort": self.effort},
                output_format=schema,
                system=system,
                messages=[{"role": "user", "content": prompt}],
            ) as stream:
                response = stream.get_final_message()
            usage.add(response.usage)
            served_by = getattr(response, "model", None) or model
            if response.stop_reason == "refusal":
                status, output, errors = "refused", None, ["the model declined this request"]
                break
            if response.stop_reason == "max_tokens" or response.parsed_output is None:
                errors = [f"no complete structured output (stop_reason={response.stop_reason})"]
                continue  # nothing to repair from; retry the original prompt
            output = response.parsed_output
            errors = validate(output)
            if not errors:
                status = "passed"
                break
            prompt = _repair_prompt(user, output, errors)

        flags = (flag(output) if flag else []) if status == "passed" and output is not None else []
        if flags:
            status = "flagged"

        result = TaskResult(
            task=task,
            nct_id=nct_id,
            output=output,
            provenance=Provenance(
                model=served_by,
                prompt_version=prompt_version,
                input_hash=digest,
                generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                validation_status=status,
            ),
            status=status,
            errors=errors if status in ("failed", "refused") else [],
            flags=flags,
            repairs=attempts,
            usage=usage,
            cost_usd=cost(model, usage),
        )
        self._save(result)
        return result
