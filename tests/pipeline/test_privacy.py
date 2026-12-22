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


def test_a_sponsor_investigator_is_named_by_their_institution():
    raw = {"protocolSection": {"sponsorCollaboratorsModule": {
        "leadSponsor": {"name": "Jane Doe, MD", "class": "OTHER"},
        "responsibleParty": {"type": "SPONSOR_INVESTIGATOR", "investigatorFullName": "Jane Doe",
                             "investigatorAffiliation": "Example University"}}}}
    module = strip_contacts(raw)["protocolSection"]["sponsorCollaboratorsModule"]
    assert module["leadSponsor"]["name"] == "Example University"
    assert "Jane Doe" not in json.dumps(module)


def test_a_sponsor_investigator_with_no_affiliation_is_not_named():
    raw = {"protocolSection": {"sponsorCollaboratorsModule": {
        "leadSponsor": {"name": "Jane Doe"}, "responsibleParty": {"type": "SPONSOR_INVESTIGATOR"}}}}
    assert strip_contacts(raw)["protocolSection"]["sponsorCollaboratorsModule"]["leadSponsor"]["name"] == "Sponsor-investigator"


def test_names_of_stripped_people_are_removed_from_free_text_too():
    raw = {"protocolSection": {
        "contactsLocationsModule": {"overallOfficials": [{"name": "Ann Smith, MD", "role": "PRINCIPAL_INVESTIGATOR"}]},
        "sponsorCollaboratorsModule": {"leadSponsor": {"name": "Jane Doe"},
                                       "responsibleParty": {"type": "SPONSOR_INVESTIGATOR", "investigatorAffiliation": "U"}},
        "ipdSharingStatementModule": {"description": "Requests may be directed to: Jane Doe, PhD. Dr. Ann Smith leads it."}}}
    text = strip_contacts(raw)["protocolSection"]["ipdSharingStatementModule"]["description"]
    assert "Jane Doe" not in text and "Ann Smith" not in text and "[name removed]" in text


def _sponsor_investigator(lead, affiliation):
    return {"protocolSection": {
        "sponsorCollaboratorsModule": {"leadSponsor": {"name": lead},
                                       "responsibleParty": {"type": "SPONSOR_INVESTIGATOR", "investigatorAffiliation": affiliation}},
        "descriptionModule": {"briefSummary": f"Run at {affiliation} by {lead}."}}}


def test_stripping_twice_changes_nothing_more():
    once = strip_contacts(_sponsor_investigator("Meng Rui", "Union Hospital, Tongji Medical College"))
    assert once["protocolSection"]["sponsorCollaboratorsModule"]["leadSponsor"]["name"] == "Union Hospital, Tongji Medical College"
    assert strip_contacts(once) == once


def test_an_affiliation_that_is_the_person_is_not_used():
    once = strip_contacts(_sponsor_investigator("Antonio Calles Blanco", "Blanco, Dr Antonio Calles MD"))
    assert "Calles" not in json.dumps(once)
    assert once["protocolSection"]["sponsorCollaboratorsModule"]["leadSponsor"]["name"] == "Sponsor-investigator"
    assert strip_contacts(once) == once
