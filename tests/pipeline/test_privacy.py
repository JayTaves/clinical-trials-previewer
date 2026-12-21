import json

from pipeline.privacy import strip_contacts


def _raw_with_contacts():
    return {
        "protocolSection": {
            "identificationModule": {"nctId": "NCT09999999"},
            "sponsorCollaboratorsModule": {
                "leadSponsor": {"name": "Acme Oncology", "class": "INDUSTRY"},
                "responsibleParty": {
                    "type": "PRINCIPAL_INVESTIGATOR",
                    "investigatorFullName": "Dr Jane Example",
                    "investigatorTitle": "Professor",
                    "investigatorAffiliation": "Example University",
                },
            },
            "contactsLocationsModule": {
                "centralContacts": [{"name": "Study Desk", "phone": "555-0100", "email": "desk@example.org"}],
                "overallOfficials": [{"name": "Dr Jane Example", "affiliation": "Example University", "role": "PRINCIPAL_INVESTIGATOR"}],
                "locations": [
                    {
                        "facility": "Example Hospital",
                        "city": "Springfield",
                        "country": "United States",
                        "status": "RECRUITING",
                        "contacts": [{"name": "Site Nurse", "role": "CONTACT", "email": "nurse@example.org", "phone": "555-0101"}],
                    }
                ],
            },
        },
        "hasResults": False,
    }


def test_strip_contacts_removes_people_and_contact_details():
    cleaned = strip_contacts(_raw_with_contacts())
    text = json.dumps(cleaned)
    for leaked in ("desk@example.org", "555-0100", "nurse@example.org", "Site Nurse", "Dr Jane Example", "Study Desk"):
        assert leaked not in text


def test_strip_contacts_keeps_locations_and_sponsor():
    cleaned = strip_contacts(_raw_with_contacts())
    module = cleaned["protocolSection"]["contactsLocationsModule"]
    assert module["locations"][0]["facility"] == "Example Hospital"
    assert module["locations"][0]["country"] == "United States"
    party = cleaned["protocolSection"]["sponsorCollaboratorsModule"]["responsibleParty"]
    assert party["type"] == "PRINCIPAL_INVESTIGATOR"
    assert party["investigatorAffiliation"] == "Example University"


def test_strip_contacts_does_not_mutate_input():
    raw = _raw_with_contacts()
    strip_contacts(raw)
    assert raw["protocolSection"]["contactsLocationsModule"]["centralContacts"]


def test_strip_contacts_redacts_emails_in_free_text():
    raw = _raw_with_contacts()
    raw["protocolSection"]["ipdSharingStatementModule"] = {"description": "Requests to data.office@example.org within 6 months."}
    raw["protocolSection"]["referencesModule"] = {"references": [{"citation": "Smith J. Contact: j.smith@uni.example.ac.uk"}]}
    cleaned = strip_contacts(raw)
    text = json.dumps(cleaned)
    assert "@" not in text
    assert "Requests to [email removed] within 6 months." == cleaned["protocolSection"]["ipdSharingStatementModule"]["description"]
