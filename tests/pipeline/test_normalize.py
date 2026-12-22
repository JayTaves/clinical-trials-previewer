import json
from pathlib import Path

import pytest

from pipeline.normalize import normalize, parse_age, parse_date, phase_info

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def _raw(nct):
    return json.loads((FIXTURES / "raw" / f"{nct}.json").read_text())


# --- phase -----------------------------------------------------------------

def test_combined_phase_rank_is_highest():
    info = phase_info(["PHASE1", "PHASE2"], "INTERVENTIONAL")
    assert info.rank == 2
    assert info.label == "Phase 1/2"
    assert info.missing is None


def test_early_phase1_ranks_below_phase1():
    assert phase_info(["EARLY_PHASE1"], "INTERVENTIONAL").rank == 0
    assert phase_info(["EARLY_PHASE1"], "INTERVENTIONAL").label == "Early Phase 1"


def test_na_phase_vs_missing_phase():
    na = phase_info(["NA"], "INTERVENTIONAL")
    assert (na.rank, na.label, na.missing) == (None, "Not phased", "not_applicable")
    obs = phase_info(None, "OBSERVATIONAL")
    assert (obs.rank, obs.label, obs.missing) == (None, "Observational", "not_applicable")
    ea = phase_info(None, "EXPANDED_ACCESS")
    assert (ea.label, ea.missing) == ("Expanded access", "not_applicable")
    unreported = phase_info(None, "INTERVENTIONAL")
    assert (unreported.label, unreported.missing) == ("Phase not reported", "not_reported")


# --- dates and ages --------------------------------------------------------

def test_month_precision_date_kept():
    d = parse_date({"date": "2025-03", "type": "ESTIMATED"})
    assert (d.value, d.precision, d.type) == ("2025-03", "month", "ESTIMATED")
    assert parse_date({"date": "2025-03-14", "type": "ACTUAL"}).precision == "day"
    assert parse_date({"date": "2025"}).precision == "year"
    assert parse_date({"date": "2025"}).type is None
    assert parse_date(None) is None


@pytest.mark.parametrize(
    "raw,years",
    [("18 Years", 18.0), ("6 Months", 0.5), ("2 Weeks", 14 / 365.25), ("1 Day", 1 / 365.25), (None, None)],
)
def test_age_parsing(raw, years):
    age = parse_age(raw)
    assert age.raw == raw
    assert age.years == (pytest.approx(years) if years is not None else None)


# --- whole records ---------------------------------------------------------

def test_unknown_status_marks_stale():
    study = normalize(_raw("NCT00993538"))
    assert study.status.overall == "UNKNOWN"
    assert study.status.stale is True


def test_terminated_keeps_why_stopped():
    study = normalize(_raw("NCT06421636"))
    assert study.status.overall == "TERMINATED"
    assert study.status.why_stopped


def test_observational_future_start():
    study = normalize(_raw("NCT07760649"))
    assert study.study_type == "OBSERVATIONAL"
    assert study.phase.missing == "not_applicable"
    assert study.dates.start.value.startswith("2027")


def test_locations_summarised():
    study = normalize(_raw("NCT01941563"))
    assert study.locations.site_count >= 1
    assert study.locations.countries == sorted(set(study.locations.countries))


def test_contacts_dropped():
    raw = _raw("NCT06590857")
    raw["protocolSection"].setdefault("contactsLocationsModule", {})["centralContacts"] = [
        {"name": "Desk", "phone": "555-0100", "email": "desk@example.org"}
    ]
    text = json.dumps(normalize(raw).model_dump(mode="json"))
    for key in ('"email"', '"phone"', '"centralContacts"', "desk@example.org"):
        assert key not in text


def test_escaped_markdown_unescaped():
    raw = _raw("NCT07853703")
    raw["protocolSection"]["eligibilityModule"]["eligibilityCriteria"] = "* Age \\>= 18\\. years"
    assert normalize(raw).eligibility.criteria_text == "* Age >= 18. years"


@pytest.mark.parametrize("raw_path", sorted((FIXTURES / "raw").glob("*.json")), ids=lambda p: p.stem)
def test_golden_fixtures(raw_path):
    expected = json.loads((FIXTURES / "normalized" / raw_path.name).read_text())
    assert normalize(json.loads(raw_path.read_text())).model_dump(mode="json") == expected


def test_intervention_mesh_ancestors_kept():
    s = normalize(_raw("NCT00993538"))
    assert len(s.intervention_mesh_ancestors) == 7 and s.intervention_mesh_ancestors[0].term
