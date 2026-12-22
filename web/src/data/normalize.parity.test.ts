import { readdirSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { normalize } from "./normalize";

const FIXTURES = resolve("../tests/fixtures"); // tests run from web/
const read = (path: string) => JSON.parse(readFileSync(join(FIXTURES, path), "utf8"));

describe("parity with the Python normalizer", () => {
  const files = readdirSync(join(FIXTURES, "raw")).filter((f) => f.endsWith(".json"));
  it("has fixtures", () => expect(files.length).toBeGreaterThanOrEqual(7));
  for (const file of files) {
    it(`normalize(raw) deep-equals the Python golden output: ${file}`, () => {
      expect(normalize(read(`raw/${file}`))).toEqual(read(`normalized/${file}`));
    });
  }

  it("redacts emails and drops contacts", () => {
    const raw = read(`raw/${files[0]}`);
    raw.protocolSection.descriptionModule.briefSummary = "Write to trials@example.org for details.";
    raw.protocolSection.contactsLocationsModule = { centralContacts: [{ name: "A" }], locations: [{ country: "US", contacts: [{ name: "B" }] }] };
    const study = normalize(raw);
    expect(study.brief_summary).toBe("Write to [email removed] for details.");
    expect(JSON.stringify(study)).not.toContain('"B"');
  });

  // The same cases as tests/pipeline/test_privacy.py.
  const sponsorInvestigator = (lead: string, affiliation: string) => {
    const raw = read(`raw/${files[0]}`);
    raw.protocolSection.sponsorCollaboratorsModule = {
      leadSponsor: { name: lead },
      responsibleParty: { type: "SPONSOR_INVESTIGATOR", investigatorAffiliation: affiliation },
    };
    raw.protocolSection.contactsLocationsModule = { overallOfficials: [{ name: "Ann Smith, MD" }] };
    raw.protocolSection.descriptionModule.briefSummary = `Run at ${affiliation} by ${lead}. Dr. Ann Smith leads it.`;
    return normalize(raw);
  };

  it("names a sponsor-investigator's institution, and removes the names of stripped people from text", () => {
    const study = sponsorInvestigator("Meng Rui", "Union Hospital, Tongji Medical College");
    expect(study.lead_sponsor?.name).toBe("Union Hospital, Tongji Medical College");
    expect(study.brief_summary).toBe("Run at Union Hospital, Tongji Medical College by [name removed]. Dr. [name removed] leads it.");
  });

  it("doesn't use an affiliation that is the person's own name", () => {
    const study = sponsorInvestigator("Antonio Calles Blanco", "Blanco, Dr Antonio Calles MD");
    expect(study.lead_sponsor?.name).toBe("Sponsor-investigator");
    expect(JSON.stringify(study)).not.toContain("Calles");
  });
});
