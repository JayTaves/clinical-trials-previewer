"""``python -m pipeline enrich``: run the three enrichment tasks (plus the judge) on the sample."""

from __future__ import annotations

import argparse
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from pipeline.criteria import split_criteria
from pipeline.llm import DEFAULT_MODEL, LlmRunner, TaskResult, Usage, cost, price
from pipeline.models import Study
from pipeline.normalize import normalize
from pipeline.tags import Taxonomy, load_taxonomy
from pipeline.tasks import eligibility, setting, summary, tagging

SAMPLE_FILE = Path("pipeline/config/enrich_sample.txt")
STUDIES_DIR = Path("data/raw/ctgov/studies")
CACHE_DIR = Path("data/llm-cache")
# Output tokens per call, thinking included, measured on the cost test (eligibility includes its line-only repairs).
EXPECTED_OUTPUT = {"summary": 130, "judge": 210, "eligibility": 3950, "tagging": 680, "setting": 150}  # setting: estimated, not yet measured


# Tagging and the judge give nearly the same answers on Sonnet 5.6 (24 of 27 tags agreed on the cost test) at half the
# price, and a different model judging Opus's summaries is the better check. Summaries and eligibility stay on Opus.
TASK_MODELS = {"tagging": "claude-sonnet-5-6", "judge": "claude-sonnet-5-6"}


def make_runner(client, args: argparse.Namespace) -> LlmRunner:
    """--model given: every task on that model. Otherwise Opus, with TASK_MODELS for tagging and the judge."""
    if args.model:
        price(args.model)  # an unknown model fails here, before any call
    models = {} if args.model else dict(TASK_MODELS)
    return LlmRunner(client, cache_dir=args.cache_dir, default_model=args.model or DEFAULT_MODEL, models=models)


def read_sample_ids(path: Path = SAMPLE_FILE) -> list[str]:
    ids = []
    for line in path.read_text().splitlines():
        token = line.split("#", 1)[0].strip()
        if token:
            ids.append(token)
    return ids


def load_study(nct: str, studies_dir: Path = STUDIES_DIR) -> Study:
    return normalize(json.loads((studies_dir / f"{nct}.json").read_text()))


def input_chars(study: Study, taxonomy: Taxonomy) -> dict[str, int]:
    record = summary.study_input(study)
    lines = split_criteria(study.eligibility.criteria_text)
    prompts = summary.PROMPTS
    return {
        "summary": len((prompts / f"{summary.SUMMARY_VERSION}.md").read_text()) + len(record),
        "judge": len((prompts / f"{summary.JUDGE_VERSION}.md").read_text()) + len(record) + EXPECTED_OUTPUT["summary"] * 4,  # plus the summary it judges
        "eligibility": len((prompts / f"{eligibility.ELIGIBILITY_VERSION}.md").read_text())
        + len(eligibility.eligibility_input(study, lines)),
        "tagging": len((prompts / f"{tagging.TAGGING_VERSION}.md").read_text())
        + len(tagging.taxonomy_prompt(taxonomy)) + len(tagging.tagging_input(study)),
        "setting": len((prompts / f"{setting.SETTING_VERSION}.md").read_text()) + len(setting.setting_input(study)),
    }


def estimate(chars_per_study: list[dict[str, int]], model: str, task_models: dict[str, str] | None = None) -> dict[str, float]:
    """Rough token and cost estimate: ~4 characters per input token, measured output per call, each task priced on
    its own model. Ignores prompt caching, so it runs high on input (caching cut the cost test by about a fifth)."""
    tokens_in = tokens_out = 0
    dollars = 0.0
    for chars in chars_per_study:
        for task, c in chars.items():
            usage = Usage(input_tokens=c // 4, output_tokens=EXPECTED_OUTPUT[task])
            tokens_in += usage.input_tokens
            tokens_out += usage.output_tokens
            dollars += cost((task_models or {}).get(task, model), usage)
    return {"input_tokens": tokens_in, "output_tokens": tokens_out, "cost_usd": dollars}


def run_enrich(ids: list[str], runner: LlmRunner, max_cost: float = 10.0, workers: int = 4) -> list[TaskResult]:
    studies = [load_study(nct) for nct in ids]
    taxonomy = load_taxonomy()
    def jobs_for(s):
        return [lambda s=s: list(summary.run_summary(runner, s)),
                lambda s=s: [eligibility.run_eligibility(runner, s)],
                lambda s=s: [tagging.run_tagging(runner, s, taxonomy)],
                lambda s=s: [setting.run_setting(runner, s)]]

    results: list[TaskResult] = []
    spent = 0.0
    error: BaseException | None = None
    stop = threading.Event()  # set when spend passes the cap or a job raises; queued jobs then do nothing

    def guarded(job):
        return [] if stop.is_set() else job()

    def collect(futures):  # runs on the main thread only
        nonlocal spent, error
        for future in as_completed(futures):
            try:
                done = future.result()
            except Exception as e:  # e.g. an API error after the SDK's retries
                print(f"Stopping: {type(e).__name__}: {e}", file=sys.stderr)
                stop.set()
                error = error or e
                continue
            for r in filter(None, done):
                results.append(r)
                if not r.cached:
                    spent += r.cost_usd
                print(f"{r.nct_id} {r.task:<11} {r.status:<8} ${r.cost_usd:.4f}"
                      f"{' (cached)' if r.cached else ''}  total ${spent:.2f}", flush=True)
                if spent > max_cost and not stop.is_set():
                    stop.set()
                    print(f"Stopping: spent ${spent:.2f} > --max-cost ${max_cost:.2f}", file=sys.stderr)

    # Each task's system prompt is cached by the API once a call with it has finished, so the first study runs
    # alone; the rest then read those prompts from the cache instead of paying for them in full.
    with ThreadPoolExecutor(max_workers=workers) as pool:
        if studies:
            collect([pool.submit(guarded, job) for job in jobs_for(studies[0])])
        collect([pool.submit(guarded, job) for s in studies[1:] for job in jobs_for(s)])
    if error:
        raise error  # finished results are already saved, so a rerun pays only for what is left
    return results


def configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--ids", type=Path, default=SAMPLE_FILE, help="file of NCT IDs, one per line")
    parser.add_argument("--dry-run", action="store_true", help="print a token and cost estimate; make no calls")
    parser.add_argument("--max-cost", type=float, default=10.0, help="stop scheduling new work above this spend (USD)")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--model", default=None, help=f"model for every task (default: {DEFAULT_MODEL}, tagging and judge on Sonnet)")
    parser.add_argument("--cache-dir", type=Path, default=CACHE_DIR, help="where results are saved and reused")


def run(args: argparse.Namespace) -> int:
    ids = read_sample_ids(args.ids)
    if args.dry_run:
        taxonomy = load_taxonomy()
        est = estimate([input_chars(load_study(nct), taxonomy) for nct in ids], args.model or DEFAULT_MODEL,
                       None if args.model else TASK_MODELS)
        print(f"{len(ids)} studies x 4 calls on {args.model or f'{DEFAULT_MODEL} (tagging and judge on Sonnet)'}: ~{est['input_tokens']:,} input + "
              f"~{est['output_tokens']:,} output tokens = ~${est['cost_usd']:.2f} (list prices, no caching)")
        return 0
    import anthropic

    runner = make_runner(anthropic.Anthropic(max_retries=4), args)
    results = run_enrich(ids, runner, max_cost=args.max_cost, workers=args.workers)
    fresh = [r for r in results if not r.cached]
    print(f"done: {len(results)} results ({len(fresh)} new), new spend ${sum(r.cost_usd for r in fresh):.2f}")
    return 0
