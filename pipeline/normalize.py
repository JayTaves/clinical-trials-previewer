"""Turn a raw ClinicalTrials.gov API v2 record into a ``Study``.

Keep this module simple and literal: ``web/src/data/normalize.ts`` is a
line-by-line port, and a parity test holds the two to identical output.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from pipeline.models import (
    Age,
    Arm,
    Design,
    Eligibility,
    Enrollment,
    FlexDate,
    Intervention,
    Locations,
    MeshTerm,
    PhaseInfo,
    SecondaryId,
    Sponsor,
    StatusInfo,
    Study,
    StudyDates,
)
from pipeline.privacy import strip_contacts

PHASE_RANK = {"EARLY_PHASE1": 0, "PHASE1": 1, "PHASE2": 2, "PHASE3": 3, "PHASE4": 4}

STATUS_LABELS = {
    "NOT_YET_RECRUITING": "Not yet recruiting",
    "RECRUITING": "Recruiting",
    "ENROLLING_BY_INVITATION": "Enrolling by invitation",
    "ACTIVE_NOT_RECRUITING": "Active, not recruiting",
    "SUSPENDED": "Suspended",
    "TERMINATED": "Terminated",
    "COMPLETED": "Completed",
    "WITHDRAWN": "Withdrawn",
    "UNKNOWN": "Unknown status",
    "AVAILABLE": "Available",
    "NO_LONGER_AVAILABLE": "No longer available",
    "TEMPORARILY_NOT_AVAILABLE": "Temporarily not available",
    "APPROVED_FOR_MARKETING": "Approved for marketing",
    "WITHHELD": "Withheld",
}

STATUS_GROUPS = {
    "NOT_YET_RECRUITING": "Not yet recruiting",
    "RECRUITING": "Recruiting",
    "ENROLLING_BY_INVITATION": "Recruiting",
    "ACTIVE_NOT_RECRUITING": "Active, not recruiting",
    "COMPLETED": "Completed",
    "TERMINATED": "Stopped early",
    "WITHDRAWN": "Stopped early",
    "SUSPENDED": "Stopped early",
    "UNKNOWN": "Unknown status",
    "AVAILABLE": "Expanded access",
    "NO_LONGER_AVAILABLE": "Expanded access",
    "TEMPORARILY_NOT_AVAILABLE": "Expanded access",
    "APPROVED_FOR_MARKETING": "Expanded access",
    "WITHHELD": "Expanded access",
}
STATUS_ORDER = ["Not yet recruiting", "Recruiting", "Active, not recruiting", "Completed", "Stopped early",
                "Unknown status", "Expanded access"]

AGE_UNITS_IN_YEARS = {
    "year": 1.0,
    "month": 1 / 12,
    "week": 7 / 365.25,
    "day": 1 / 365.25,
    "hour": 1 / (24 * 365.25),
    "minute": 1 / (60 * 24 * 365.25),
}

_MARKDOWN_ESCAPE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!<>=~|])")


def unescape(text: str | None) -> str | None:
    """Remove the backslash escapes ClinicalTrials.gov adds to Markdown text (``\\>=`` -> ``>=``)."""
    if text is None:
        return None
    return _MARKDOWN_ESCAPE.sub(r"\1", text)


def phase_info(phases: list[str] | None, study_type: str) -> PhaseInfo:
    phases = phases or []
    ranked = [PHASE_RANK[p] for p in phases if p in PHASE_RANK]
    if ranked:
        if phases == ["EARLY_PHASE1"]:
            label = "Early Phase 1"
        else:
            label = "Phase " + "/".join(p.removeprefix("PHASE") for p in phases if p.startswith("PHASE"))
        return PhaseInfo(phases=phases, rank=max(ranked), label=label, missing=None)
    if phases == ["NA"]:
        return PhaseInfo(phases=phases, rank=None, label="Not phased", missing="not_applicable")
    if study_type == "OBSERVATIONAL":
        return PhaseInfo(phases=phases, rank=None, label="Observational", missing="not_applicable")
    if study_type == "EXPANDED_ACCESS":
        return PhaseInfo(phases=phases, rank=None, label="Expanded access", missing="not_applicable")
    return PhaseInfo(phases=phases, rank=None, label="Phase not reported", missing="not_reported")


def parse_date(struct: dict | None) -> FlexDate | None:
    if not struct or not struct.get("date"):
        return None
    value = struct["date"]
    precision = {1: "year", 2: "month", 3: "day"}[len(value.split("-"))]
    return FlexDate(value=value, precision=precision, type=struct.get("type"))


def parse_age(raw: str | None) -> Age:
    if not raw:
        return Age(raw=None, years=None)
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s+([A-Za-z]+?)s?\s*", raw)
    if not match or match.group(2).lower() not in AGE_UNITS_IN_YEARS:
        return Age(raw=raw, years=None)
    return Age(raw=raw, years=float(match.group(1)) * AGE_UNITS_IN_YEARS[match.group(2).lower()])


def _mesh(browse: dict | None, key: str = "meshes") -> list[MeshTerm]:
    return [MeshTerm(id=m["id"], term=m["term"]) for m in (browse or {}).get(key, [])]


def normalize(raw: dict) -> Study:
    raw = strip_contacts(raw)
    p = raw.get("protocolSection", {})
    ident = p.get("identificationModule", {})
    status = p.get("statusModule", {})
    sponsors = p.get("sponsorCollaboratorsModule", {})
    conditions = p.get("conditionsModule", {})
    design = p.get("designModule", {})
    arms = p.get("armsInterventionsModule", {})
    elig = p.get("eligibilityModule", {})
    locations = p.get("contactsLocationsModule", {}).get("locations", [])
    descr = p.get("descriptionModule", {})
    derived = raw.get("derivedSection", {})

    nct = ident["nctId"]
    study_type = design.get("studyType", "INTERVENTIONAL")
    overall = status.get("overallStatus", "UNKNOWN")
    enrollment = design.get("enrollmentInfo", {})
    lead = sponsors.get("leadSponsor")
    design_info = design.get("designInfo", {})

    return Study(
        nct_id=nct,
        url=f"https://clinicaltrials.gov/study/{nct}",
        brief_title=ident.get("briefTitle", nct),
        official_title=ident.get("officialTitle"),
        acronym=ident.get("acronym"),
        study_type=study_type,
        phase=phase_info(design.get("phases"), study_type),
        status=StatusInfo(
            overall=overall,
            label=STATUS_LABELS.get(overall, overall.replace("_", " ").capitalize()),
            last_known=status.get("lastKnownStatus"),
            why_stopped=status.get("whyStopped"),
            group=STATUS_GROUPS.get(overall, "Unknown status"),
            stale=overall == "UNKNOWN",
        ),
        dates=StudyDates(
            start=parse_date(status.get("startDateStruct")),
            primary_completion=parse_date(status.get("primaryCompletionDateStruct")),
            completion=parse_date(status.get("completionDateStruct")),
            first_posted=parse_date(status.get("studyFirstPostDateStruct")),
            last_update_posted=parse_date(status.get("lastUpdatePostDateStruct")),
        ),
        enrollment=Enrollment(
            count=enrollment.get("count"),
            type=enrollment.get("type"),
            missing=None if enrollment.get("count") is not None else "not_reported",
        ),
        lead_sponsor=Sponsor(name=lead["name"], sponsor_class=lead.get("class")) if lead else None,
        collaborators=[c["name"] for c in sponsors.get("collaborators", [])],
        conditions=conditions.get("conditions", []),
        condition_mesh=_mesh(derived.get("conditionBrowseModule")),
        keywords=conditions.get("keywords", []),
        interventions=[
            Intervention(type=i.get("type", "OTHER"), name=i["name"], other_names=i.get("otherNames", []))
            for i in arms.get("interventions", [])
        ],
        intervention_mesh=_mesh(derived.get("interventionBrowseModule")),
        intervention_mesh_ancestors=_mesh(derived.get("interventionBrowseModule"), "ancestors"),
        arms=[
            Arm(label=a["label"], type=a.get("type"), intervention_names=a.get("interventionNames", []))
            for a in arms.get("armGroups", [])
        ],
        design=Design(
            allocation=design_info.get("allocation"),
            intervention_model=design_info.get("interventionModel"),
            primary_purpose=design_info.get("primaryPurpose"),
            masking=design_info.get("maskingInfo", {}).get("masking"),
            observational_model=design_info.get("observationalModel"),
            time_perspective=design_info.get("timePerspective"),
            patient_registry=design.get("patientRegistry"),
        ),
        eligibility=Eligibility(
            criteria_text=unescape(elig.get("eligibilityCriteria")),
            minimum_age=parse_age(elig.get("minimumAge")),
            maximum_age=parse_age(elig.get("maximumAge")),
            sex=elig.get("sex"),
            healthy_volunteers=elig.get("healthyVolunteers"),
            std_ages=elig.get("stdAges", []),
        ),
        locations=Locations(
            countries=sorted({loc["country"] for loc in locations if loc.get("country")}),
            site_count=len(locations),
        ),
        brief_summary=unescape(descr.get("briefSummary")),
        detailed_description=unescape(descr.get("detailedDescription")),
        secondary_ids=[
            SecondaryId(id=s["id"], type=s.get("type"), domain=s.get("domain"))
            for s in ident.get("secondaryIdInfos", [])
        ],
        has_results=bool(raw.get("hasResults", False)),
    )


def write_fixtures(fixtures: Path) -> None:
    """Regenerate tests/fixtures/normalized from tests/fixtures/raw. Review the diff before committing."""
    out = fixtures / "normalized"
    out.mkdir(parents=True, exist_ok=True)
    for raw_path in sorted((fixtures / "raw").glob("*.json")):
        study = normalize(json.loads(raw_path.read_text()))
        (out / raw_path.name).write_text(
            json.dumps(study.model_dump(mode="json"), indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Regenerate normalized golden fixtures")
    parser.add_argument("--write-fixtures", type=Path, required=True, help="path to tests/fixtures")
    write_fixtures(parser.parse_args().write_fixtures)
