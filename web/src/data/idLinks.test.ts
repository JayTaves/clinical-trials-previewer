import { describe, expect, it } from "vitest";
import { idLink } from "./idLinks";

const id = (id: string, type: string | null = null, domain: string | null = null) => ({ id, type, domain });

describe("idLink", () => {
  it("links EudraCT numbers to the EU Clinical Trials Register", () => {
    expect(idLink(id("2019-004194-95", "EUDRACT_NUMBER"))).toBe(
      "https://www.clinicaltrialsregister.eu/ctr-search/search?query=2019-004194-95",
    );
  });

  it("links EU CTIS numbers, by type or by domain", () => {
    const ctis = "https://euclinicaltrials.eu/search-for-clinical-trials/?lang=en&EUCT=";
    expect(idLink(id("2025-523522-41-00", "CTIS"))).toBe(`${ctis}2025-523522-41-00`);
    expect(idLink(id("2023-505989-29", "OTHER", "EU CT Number"))).toBe(`${ctis}2023-505989-29`);
  });

  it("links NCI CTRP ids to cancer.gov", () => {
    expect(idLink(id("NCI-2019-05338", "REGISTRY", "CTRP (Clinical Trial Reporting Program)"))).toBe(
      "https://www.cancer.gov/research/participate/clinical-trials-search/v?id=NCI-2019-05338",
    );
  });

  it("leaves NIH grant numbers unlinked: RePORTER has no URL that opens a grant by its number", () => {
    expect(idLink(id("P30CA068485", "NIH"))).toBeNull();
  });

  it("leaves sponsor and IRB codes unlinked", () => {
    expect(idLink(id("S1827", "OTHER", "SWOG"))).toBeNull();
    expect(idLink(id("CPMC-IRB-7836"))).toBeNull();
  });
});
