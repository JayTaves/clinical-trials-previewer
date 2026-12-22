"""Cached, validated Claude calls for the enrichment tasks.

Every call is streamed and uses structured outputs (a Pydantic schema), server-side refusal
fallbacks, and a repair loop: when a deterministic check fails, the request is
re-sent once or twice as a fresh single-turn request containing the previous
output and the specific errors. Results are cached per (task, study) keyed by an
input hash, so unchanged studies are never re-billed.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel, ValidationError

from pipeline.models import Provenance, ValidationStatus

DEFAULT_MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"

# Anthropic list prices: $ per million input and output tokens, and a cache read as a multiple of the input price.
# Bedrock prices differ.
PRICES: dict[str, tuple[float, float, float]] = {
    "claude-opus-5-5": (4.0, 20.0, 0.05),
    "claude-opus-5-6": (4.0, 20.0, 0.05),
    "claude-sonnet-5-5": (2.0, 10.0, 0.05),
    "claude-sonnet-5-6": (2.0, 10.0, 0.05),
    "claude-haiku-5-5": (0.10, 0.50, 0.10),
}
CACHE_WRITE = 1.25  # a 5-minute cache write, as a multiple of the input price


def price(model: str) -> tuple[float, float, float]:
    try:
        return PRICES[model]
    except KeyError:
        raise ValueError(f"no price for {model}: add it to PRICES") from None

Check = Callable[[Any], list[str]]


@dataclass
class PartialRepair:
    """A cheaper repair: a prompt covering only what failed, and how to merge the answer into the previous one."""
    prompt: str
    merge: Callable[[Any], Any]


Repair = Callable[[Any, list[str]], "PartialRepair | None"]


@dataclass
class Usage:
    input_tokens: int = 0  # uncached input only; the API reports cached tokens separately
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0

    def add(self, usage: Any) -> None:
        for name in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
            setattr(self, name, getattr(self, name) + int(getattr(usage, name, 0) or 0))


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
    repair_errors: list[list[str]] = field(default_factory=list)
    output_chars: list[int] = field(default_factory=list)  # size of each attempt's raw JSON answer


# Eligibility results, newest format first. Older formats are only read: enrich writes the first.
ELIGIBILITY_TASKS = ("eligibility_v3", "eligibility_v2")


def read_result(cache: Path, task: str, nct: str) -> dict | None:
    """A cached result as saved, or None."""
    path = cache / task / f"{nct}.json"
    return json.loads(path.read_text()) if path.exists() else None


def read_eligibility(cache: Path, nct: str, statuses: set[str] | None = None) -> tuple[str, dict] | None:
    """(task, record) for the newest eligibility result, optionally only one whose status is in ``statuses``."""
    for task in ELIGIBILITY_TASKS:
        record = read_result(cache, task, nct)
        if record and (statuses is None or record["provenance"]["validation_status"] in statuses):
            return task, record
    return None


def input_hash(system: str, user: str, prompt_version: str, model: str, schema: type[BaseModel]) -> str:
    """The cache key. A cached result is reused only while all of these are unchanged.

    The schema is hashed whole, so renaming a schema class or editing a field description re-bills every study.
    The task's checks are not hashed: a task whose checks change must say so in its prompt_version (eligibility
    adds ``+checks{N}``), or results that the new checks would fail keep being reused.
    """
    payload = json.dumps(
        {"system": system, "user": user, "prompt_version": prompt_version, "model": model,
         "schema": schema.model_json_schema()},
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def cost(model: str, usage: Usage) -> float:
    price_in, price_out, read = price(model)
    return (usage.input_tokens * price_in + usage.cache_creation_input_tokens * price_in * CACHE_WRITE
            + usage.cache_read_input_tokens * price_in * read + usage.output_tokens * price_out) / 1_000_000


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
        default_model: str = DEFAULT_MODEL,
    ) -> None:
        self.client = client
        self.cache_dir = Path(cache_dir)
        self.models = models or {}
        self.effort = effort
        self.max_tokens = max_tokens
        self.max_repairs = max_repairs
        self.default_model = default_model

    def model_for(self, task: str) -> str:
        return self.models.get(task, self.default_model)

    def _cache_path(self, task: str, nct_id: str) -> Path:
        return self.cache_dir / task / f"{nct_id}.json"

    def cached(self, task: str, nct_id: str, schema: type[BaseModel]) -> TaskResult | None:
        """The cached result for (task, study), whatever its input hash."""
        path = self._cache_path(task, nct_id)
        return self._result(task, nct_id, schema, json.loads(path.read_text())) if path.exists() else None

    @staticmethod
    def _result(task: str, nct_id: str, schema: type[BaseModel], data: dict) -> TaskResult:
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
            repair_errors=data.get("repair_errors", []),
            output_chars=data.get("output_chars", []),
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
            "usage": dataclasses.asdict(result.usage),
            "repair_errors": result.repair_errors,
            "output_chars": result.output_chars,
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
        repair: Repair | None = None,
    ) -> TaskResult:
        model = self.model_for(task)
        digest = input_hash(system, user, prompt_version, model, schema)

        # Reuse a result only for the same input, and never a failed one: failures are often transient.
        # The hash is compared before the cached output is parsed, since a changed schema may reject it.
        path = self._cache_path(task, nct_id)
        if path.exists():
            data = json.loads(path.read_text())
            if data["input_hash"] == digest and data["provenance"]["validation_status"] != "failed":
                return self._result(task, nct_id, schema, data)

        usage = Usage()
        output: BaseModel | None = None
        errors: list[str] = []
        served_by = model
        status: ValidationStatus = "failed"
        prompt = user
        attempts = 0
        merge: Callable[[Any], Any] | None = None
        repair_errors: list[list[str]] = []
        output_chars: list[int] = []
        # The system prompt is the same for every study of a task, so it is cached; the study text is not.
        system_blocks = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]

        for attempts in range(self.max_repairs + 1):
            # Streamed: long structured outputs (eligibility) exceed the SDK's non-streaming time limit.
            try:
                with self.client.beta.messages.stream(
                    model=model,
                    max_tokens=max_tokens or self.max_tokens,
                    betas=[FALLBACK_BETA],
                    fallbacks="default",
                    output_config={"effort": self.effort},
                    output_format=schema,
                    system=system_blocks,
                    messages=[{"role": "user", "content": prompt}],
                ) as stream:
                    response = stream.get_final_message()
            except ValidationError as e:
                # Sonnet 5.6 can stop with schema_enforcement_failed; the SDK then fails to parse the answer
                # mid-stream. That attempt's usage is lost to us (it is still billed); retry the same prompt.
                errors = [f"answer did not match the schema: {e.error_count()} error(s)"]
                continue
            usage.add(response.usage)
            output_chars.append(sum(len(b.text) for b in response.content if getattr(b, "type", None) == "text"))
            served_by = getattr(response, "model", None) or model
            if response.stop_reason == "refusal":
                status, output, errors = "refused", None, ["the model declined this request"]
                break
            if response.stop_reason == "max_tokens":
                # The same request would be cut off again: stop rather than pay for it twice more.
                errors = ["the answer was cut off at max_tokens"]
                break
            if response.parsed_output is None:
                errors = [f"no structured output (stop_reason={response.stop_reason})"]
                continue  # nothing to repair from; send the same prompt again
            output = merge(response.parsed_output) if merge else response.parsed_output
            errors = validate(output)
            if not errors:
                status = "passed"
                break
            repair_errors.append(errors)
            partial = repair(output, errors) if repair else None
            prompt, merge = (partial.prompt, partial.merge) if partial else (_repair_prompt(user, output, errors), None)

        flags = flag(output) if flag and status == "passed" else []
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
            errors=errors if status != "passed" else [],
            flags=flags,
            repairs=attempts,
            usage=usage,
            cost_usd=cost(model, usage),
            repair_errors=repair_errors,
            output_chars=output_chars,
        )
        self._save(result)
        return result
