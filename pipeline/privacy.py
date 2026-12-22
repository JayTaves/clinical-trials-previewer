"""Remove people and contact details from raw ClinicalTrials.gov records.

We keep sites (facility, city, country, status) and organisations, but never
names, phone numbers or email addresses of people (see the README).
"""

from __future__ import annotations

import re

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

_PERSON_FIELDS_RESPONSIBLE_PARTY = ("investigatorFullName", "investigatorTitle", "oldNameTitle")


def strip_contacts(raw: dict) -> dict:
    """A copy of ``raw`` without contacts, officials, investigator names or results, and with email addresses and
    the names of those people removed from free text as well."""
    investigator = _sponsor_investigator(raw.get("protocolSection", {}))
    raw_affiliation = raw.get("protocolSection", {}).get("sponsorCollaboratorsModule", {}).get("responsibleParty", {}).get("investigatorAffiliation")
    names = _person_names(raw.get("protocolSection", {}), investigator)
    cleaned = _redact(raw, re.compile("|".join(map(re.escape, names))) if names else None)
    protocol = cleaned.get("protocolSection", {})

    contacts = protocol.get("contactsLocationsModule")
    if contacts:
        contacts.pop("centralContacts", None)
        contacts.pop("overallOfficials", None)
        for location in contacts.get("locations", []):
            location.pop("contacts", None)

    sponsors = protocol.get("sponsorCollaboratorsModule", {})
    party = sponsors.get("responsibleParty")
    if party:
        if investigator:  # the lead sponsor is the investigator, by name: name their institution instead
            if _is_person(investigator, raw_affiliation):  # some "affiliations" are the person's own name
                party.pop("investigatorAffiliation", None)
            sponsors["leadSponsor"]["name"] = party.get("investigatorAffiliation") or "Sponsor-investigator"
        for field in _PERSON_FIELDS_RESPONSIBLE_PARTY:
            party.pop(field, None)

    cleaned.pop("resultsSection", None)  # holds results point-of-contact details; we don't use results
    return cleaned


def _is_person(investigator: str, affiliation: str | None) -> bool:
    words = lambda name: set(re.findall(r"\w+", name.lower()))
    return bool(affiliation) and words(investigator) <= words(affiliation)


def _sponsor_investigator(protocol: dict) -> str | None:
    """The lead sponsor's name when it is a person: a sponsor-investigator not yet replaced by their institution."""
    sponsors = protocol.get("sponsorCollaboratorsModule", {})
    party, lead = sponsors.get("responsibleParty", {}), sponsors.get("leadSponsor", {}).get("name")
    if party.get("type") != "SPONSOR_INVESTIGATOR" or not lead:
        return None
    return None if lead in ("Sponsor-investigator", party.get("investigatorAffiliation")) else lead


def _person_names(protocol: dict, investigator: str | None) -> list[str]:
    """Names of the people this record lists, without degrees ("Ann Smith, MD" -> "Ann Smith"), longest first."""
    contacts = protocol.get("contactsLocationsModule", {})
    sponsors = protocol.get("sponsorCollaboratorsModule", {})
    party = sponsors.get("responsibleParty", {})
    found = [c.get("name") for c in contacts.get("centralContacts", []) + contacts.get("overallOfficials", [])]
    found += [c.get("name") for loc in contacts.get("locations", []) for c in loc.get("contacts", [])]
    found += [party.get("investigatorFullName"), investigator]
    names = {n.split(",")[0].strip() for n in found if n}
    affiliation = party.get("investigatorAffiliation")
    if investigator and _is_person(investigator, affiliation):
        names.add(affiliation)  # the "affiliation" is the person's own name
    return sorted((n for n in names if len(n.split()) >= 2), key=len, reverse=True)


def _redact(value, names: re.Pattern | None):
    """A copy of ``value`` with email addresses, and any of ``names``, replaced in every string."""
    if isinstance(value, dict):
        return {k: _redact(v, names) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v, names) for v in value]
    if isinstance(value, str):
        value = _EMAIL.sub("[email removed]", value)
        return names.sub("[name removed]", value) if names else value
    return value
