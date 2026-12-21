"""Remove people and contact details from raw ClinicalTrials.gov records.

We keep sites (facility, city, country, status) and organisations, but never
names, phone numbers or email addresses of people (see data-attribution.md).
"""

from __future__ import annotations

import copy
import re

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

_PERSON_FIELDS_RESPONSIBLE_PARTY = ("investigatorFullName", "investigatorTitle", "oldNameTitle")


def strip_contacts(raw: dict) -> dict:
    """Return a copy of ``raw`` with central contacts, officials, site contacts and investigator names removed."""
    cleaned = copy.deepcopy(raw)
    protocol = cleaned.get("protocolSection", {})

    contacts = protocol.get("contactsLocationsModule")
    if contacts:
        contacts.pop("centralContacts", None)
        contacts.pop("overallOfficials", None)
        for location in contacts.get("locations", []):
            location.pop("contacts", None)

    party = protocol.get("sponsorCollaboratorsModule", {}).get("responsibleParty")
    if party:
        for field in _PERSON_FIELDS_RESPONSIBLE_PARTY:
            party.pop(field, None)

    cleaned.pop("resultsSection", None)  # holds results point-of-contact details; we don't use results
    return _redact_emails(cleaned)


def _redact_emails(value):
    """Replace email addresses anywhere in free text (IPD statements, citations, descriptions)."""
    if isinstance(value, dict):
        return {k: _redact_emails(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact_emails(v) for v in value]
    if isinstance(value, str):
        return _EMAIL.sub("[email removed]", value)
    return value
