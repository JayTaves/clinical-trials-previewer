"""``python -m pipeline review``: a Markdown report on the latest enrichment results."""

from __future__ import annotations

import argparse
import collections
import re
from datetime import date
from pathlib import Path

from pipeline.enrich import CACHE_DIR, SAMPLE_FILE, read_sample_ids
from pipeline.llm import read_eligibility, read_result

TASKS = ("summary", "judge", "eligibility", "tagging")
STATUSES = ("passed", "flagged", "failed", "refused")
ESTIMATE_PER_STUDY = 0.132  # measured on the cost test: Opus summary + eligibility, Sonnet tagging + judge, list prices


def load_results(ids: list[str], cache_dir: Path = CACHE_DIR) -> dict[str, dict[str, dict]]:
    """{task: {nct: cached record}} for every cached result of the given studies."""
    out: dict[str, dict[str, dict]] = {t: {} for t in TASKS}
    for nct in ids:
        for task in TASKS:
            found = read_eligibility(cache_dir, nct) if task == "eligibility" else read_result(cache_dir, task, nct)
            record = found[1] if task == "eligibility" and found else found
            if record:
                out[task][nct] = record
    return out


def _norm(label: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", label.lower())).strip()


def cluster_labels(labels: list[str]) -> list[tuple[str, int, list[str]]]:
    groups: dict[str, list[str]] = collections.defaultdict(list)
    for label in labels:
        groups[_norm(label)].append(label)
    return sorted(((k, len(v), v) for k, v in groups.items()), key=lambda x: (-x[1], x[0]))


def render_review(results: dict[str, dict[str, dict]], ids: list[str]) -> str:
    lines = [f"# Enrichment review, {date.today().isoformat()}", "", f"{len(ids)} studies in the sample.", ""]

    lines += ["## Status by task", "", "| Task | Results | Passed | Flagged | Failed | Refused | Repaired |",
              "|---|---|---|---|---|---|---|"]
    for task in TASKS:
        recs = results[task].values()
        counts = collections.Counter(r["provenance"]["validation_status"] for r in recs)
        repaired = sum(1 for r in recs if r.get("repairs", 0) > 0)
        lines.append(f"| {task} | {len(recs)} | " + " | ".join(str(counts[s]) for s in STATUSES) + f" | {repaired} |")
    lines.append("")

    missing = [f"{nct}: missing {task}" for nct in ids for task in ("summary", "eligibility", "tagging")
               if nct not in results[task]]
    if missing:
        lines += ["Missing results:", "", *[f"- {m}" for m in missing], ""]

    total = sum(r.get("cost_usd", 0) for task in TASKS for r in results[task].values())
    lines += ["## Cost", "", "| Task | Cost | Input tokens | Cached input tokens | Output tokens |", "|---|---|---|---|---|"]
    for task in TASKS:
        recs = list(results[task].values())
        lines.append(f"| {task} | ${sum(r.get('cost_usd', 0) for r in recs):.4f} | "
                     f"{sum(r['usage']['input_tokens'] for r in recs):,} | "
                     f"{sum(r['usage'].get('cache_read_input_tokens', 0) + r['usage'].get('cache_creation_input_tokens', 0) for r in recs):,} | "
                     f"{sum(r['usage']['output_tokens'] for r in recs):,} |")
    per_study = total / len(ids) if ids else 0
    lines += ["", f"Total ${total:.4f} for {len(ids)} studies: ${per_study:.4f} per study, "
              f"against an estimate of ${ESTIMATE_PER_STUDY:.3f} ({per_study / ESTIMATE_PER_STUDY:.1f}x).", ""]

    judge_scores = collections.Counter(r["output"].get("faithful") for r in results["judge"].values() if r.get("output"))
    if judge_scores:
        lines += ["## Judge faithfulness", "", " · ".join(f"{k}/5: {v}" for k, v in sorted(judge_scores.items())), ""]

    lines += ["## Flags and errors", ""]
    for task in TASKS:
        for nct, r in sorted(results[task].items()):
            for msg in r.get("flags", []) + r.get("errors", []):
                lines.append(f"- {task} {nct}: {msg}")
    lines.append("")

    fit = []
    for task in TASKS:
        for nct, r in sorted(results[task].items()):
            for issue in (r.get("output") or {}).get("fit_issues", []):
                fit.append((task, issue["issue"], nct, issue["item"], issue["note"]))
    lines += ["## Fit issues", "", f"{len(fit)} reported.", ""]
    by_kind = collections.Counter((t, k) for t, k, *_ in fit)
    for (task, kind), n in by_kind.most_common():
        lines.append(f"### {task}: {kind} ({n})")
        lines += [f"- {nct}: \"{item[:100]}\": {note}" for t, k, nct, item, note in fit if (t, k) == (task, kind)]
        lines.append("")

    proposals = [(nct, p) for nct, r in results["tagging"].items() for p in (r.get("output") or {}).get("proposals", [])]
    lines += ["## Proposed tags", "", f"{len(proposals)} proposals.", ""]
    for key, n, variants in cluster_labels([p["label"] for _, p in proposals]):
        studies = sorted({nct for nct, p in proposals if _norm(p["label"]) == key})
        lines.append(f"- **{variants[0]}** x{n} ({', '.join(sorted(set(variants)))}) in {', '.join(studies)}")
    lines.append("")

    tag_counts = collections.Counter(t["tag_id"] for r in results["tagging"].values() for t in (r.get("output") or {}).get("tags", []))
    lines += ["## Tags assigned", "", " · ".join(f"{k} {v}" for k, v in tag_counts.most_common()), ""]
    return "\n".join(lines)


def render_setting_review(ids: list[str], cache_dir: Path, unresolved: collections.Counter, seed: int = 20261221) -> str:
    """Report on the setting task: counts, what failed, where it disagrees with tagging, a sample to spot-check,
    and the drug names that resolve nowhere (the gaps in "Other or unclassified drug")."""
    import random

    from pipeline.tasks.setting import SETTING_TAG_IDS, SettingOut, setting_tags

    shown, missing = {}, []
    for nct in ids:
        r = read_result(cache_dir, "setting", nct)
        if r and r["provenance"]["validation_status"] in ("passed", "flagged"):
            shown[nct] = SettingOut(**r["output"])
        else:
            missing.append(f"{nct} ({r['provenance']['validation_status'] if r else 'no result'})")
    lines = [f"# Setting review ({len(shown)} of {len(ids)} studies)", "", "## Counts", ""]
    for field in ("applies", "stage", "line"):
        c = collections.Counter(getattr(o, field) for o in shown.values())
        lines.append(f"- {field}: " + " · ".join(f"{k} {v}" for k, v in c.most_common()))
    lines += ["", "## Failed or missing", "", *(f"- {m}" for m in missing), ""]
    lines += ["## Disagreements with tags", "", "| Study | Tagging said | Setting says |", "|---|---|---|"]
    for nct, o in shown.items():
        t = read_result(cache_dir, "tagging", nct)
        if not t:
            continue
        before = sorted({x["tag_id"] for x in (t.get("output") or {}).get("tags", [])} & set(SETTING_TAG_IDS))
        after = sorted({tid for tid, _ in setting_tags(o)})
        if before != after:
            lines.append(f"| {nct} | {', '.join(before) or '-'} | {', '.join(after) or '-'} |")
    lines += ["", "## Sample for spot check", "", "| Study | Stage | Stage quote | Line | Line quote |", "|---|---|---|---|---|"]
    for nct in sorted(random.Random(seed).sample(sorted(shown), min(20, len(shown)))):
        o = shown[nct]
        lines.append(f"| {nct} | {o.stage} | {o.stage_evidence or o.applies_evidence or ''} | "
                     f"{o.line}{' (' + ', '.join(o.lines) + ')' if o.lines else ''} | {o.line_evidence or ''} |")
    lines += ["", "## Unresolved drug names", "", "| Name | Studies |", "|---|---|",
              *(f"| {n} | {c} |" for n, c in unresolved.most_common(50)), ""]
    return "\n".join(lines)


def configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--ids", type=Path, default=SAMPLE_FILE)
    parser.add_argument("--out", type=Path, default=Path("reports"))
    parser.add_argument("--setting", action="store_true", help="report on the setting task over the SCLC set")


def run(args: argparse.Namespace) -> int:
    if args.setting:
        import json

        from pipeline.drug_classes import unresolved_drug_names
        from pipeline.drugs import load_drug_codes
        from pipeline.enrich import load_study

        raw = Path("data/raw/ctgov")
        universe = {r["protocolSection"]["identificationModule"]["nctId"]
                    for r in json.loads((raw / "universe.json").read_text())["studies"]}
        ids = [n for n in json.loads((raw / "manifest.json").read_text())["cached_ids"] if n in universe]
        report = render_setting_review(ids, CACHE_DIR, unresolved_drug_names([load_study(n) for n in ids], load_drug_codes()))
        args.out.mkdir(parents=True, exist_ok=True)
        path = args.out / "setting-review.md"
        path.write_text(report)
        print(f"wrote {path}")
        return 0
    ids = read_sample_ids(args.ids)
    report = render_review(load_results(ids), ids)
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"review-{date.today().isoformat()}.md"
    path.write_text(report)
    print(f"wrote {path}")
    return 0
