/**
 * Line-by-line port of pipeline/normalize.py, used for studies fetched live from ClinicalTrials.gov, with the part
 * of pipeline/privacy.py that can reach its output. normalize.parity.test.ts holds it to the Python golden outputs.
 */
import type { Age, FlexDate, MeshTerm, PhaseInfo, Study } from "./types";

type Raw = Record<string, any>;

const PHASE_RANK: Record<string, number> = { EARLY_PHASE1: 0, PHASE1: 1, PHASE2: 2, PHASE3: 3, PHASE4: 4 };

const STATUS_LABELS: Record<string, string> = {
  NOT_YET_RECRUITING: "Not yet recruiting",
  RECRUITING: "Recruiting",
  ENROLLING_BY_INVITATION: "Enrolling by invitation",
  ACTIVE_NOT_RECRUITING: "Active, not recruiting",
  SUSPENDED: "Suspended",
  TERMINATED: "Terminated",
  COMPLETED: "Completed",
  WITHDRAWN: "Withdrawn",
  UNKNOWN: "Unknown status",
  AVAILABLE: "Available",
  NO_LONGER_AVAILABLE: "No longer available",
  TEMPORARILY_NOT_AVAILABLE: "Temporarily not available",
  APPROVED_FOR_MARKETING: "Approved for marketing",
  WITHHELD: "Withheld",
};

const STATUS_GROUPS: Record<string, string> = {
  NOT_YET_RECRUITING: "Not yet recruiting",
  RECRUITING: "Recruiting",
  ENROLLING_BY_INVITATION: "Recruiting",
  ACTIVE_NOT_RECRUITING: "Active, not recruiting",
  COMPLETED: "Completed",
  TERMINATED: "Stopped early",
  WITHDRAWN: "Stopped early",
  SUSPENDED: "Stopped early",
  UNKNOWN: "Unknown status",
  AVAILABLE: "Expanded access",
  NO_LONGER_AVAILABLE: "Expanded access",
  TEMPORARILY_NOT_AVAILABLE: "Expanded access",
  APPROVED_FOR_MARKETING: "Expanded access",
  WITHHELD: "Expanded access",
};

const AGE_UNITS_IN_YEARS: Record<string, number> = {
  year: 1.0,
  month: 1 / 12,
  week: 7 / 365.25,
  day: 1 / 365.25,
  hour: 1 / (24 * 365.25),
  minute: 1 / (60 * 24 * 365.25),
};

const MARKDOWN_ESCAPE = /\\([\\`*_{}[\]()#+\-.!<>=~|])/g;
const EMAIL = /[\p{L}\p{N}_.+-]+@[\p{L}\p{N}_-]+(?:\.[\p{L}\p{N}_-]+)+/gu;

function unescape(text: string | null | undefined): string | null {
  if (text == null) return null;
  return text.replace(MARKDOWN_ESCAPE, "$1");
}

function phaseInfo(phases: string[] | null | undefined, studyType: string): PhaseInfo {
  const list = (phases ?? []) as PhaseInfo["phases"];
  const ranked = list.filter((p) => p in PHASE_RANK).map((p) => PHASE_RANK[p]);
  if (ranked.length) {
    const label =
      list.length === 1 && list[0] === "EARLY_PHASE1"
        ? "Early Phase 1"
        : "Phase " + list.filter((p) => p.startsWith("PHASE")).map((p) => p.slice("PHASE".length)).join("/");
    return { phases: list, rank: Math.max(...ranked), label, missing: null };
  }
  if (list.length === 1 && list[0] === "NA")
    return { phases: list, rank: null, label: "Not phased", missing: "not_applicable" };
  if (studyType === "OBSERVATIONAL")
    return { phases: list, rank: null, label: "Observational", missing: "not_applicable" };
  if (studyType === "EXPANDED_ACCESS")
    return { phases: list, rank: null, label: "Expanded access", missing: "not_applicable" };
  return { phases: list, rank: null, label: "Phase not reported", missing: "not_reported" };
}

function parseDate(struct: Raw | null | undefined): FlexDate | null {
  if (!struct?.date) return null;
  const value: string = struct.date;
  const precision = ({ 1: "year", 2: "month", 3: "day" } as const)[value.split("-").length as 1 | 2 | 3];
  return { value, precision, type: struct.type ?? null };
}

function parseAge(raw: string | null | undefined): Age {
  if (!raw) return { raw: null, years: null };
  const match = /^\s*(\d+(?:\.\d+)?)\s+([A-Za-z]+?)s?\s*$/.exec(raw);
  if (!match || !(match[2].toLowerCase() in AGE_UNITS_IN_YEARS)) return { raw, years: null };
  return { raw, years: Number(match[1]) * AGE_UNITS_IN_YEARS[match[2].toLowerCase()] };
}

function mesh(browse: Raw | null | undefined, key: "meshes" | "ancestors" = "meshes"): MeshTerm[] {
  return (browse?.[key] ?? []).map((m: Raw) => ({ id: m.id, term: m.term }));
}

function redact(value: unknown, names: RegExp | null): unknown {
  if (Array.isArray(value)) return value.map((v) => redact(v, names));
  if (value && typeof value === "object")
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, redact(v, names)]));
  if (typeof value === "string") {
    const text = value.replace(EMAIL, "[email removed]");
    return names ? text.replace(names, "[name removed]") : text;
  }
  return value;
}

const words = (name: string) => new Set(name.toLowerCase().match(/[\p{L}\p{N}_]+/gu) ?? []);
/** True when every word of the investigator's name is in the "affiliation": some affiliations are the person. */
const isPerson = (investigator: string, affiliation: string | undefined) =>
  !!affiliation && [...words(investigator)].every((w) => words(affiliation).has(w));

/** The lead sponsor's name when it is a person: a sponsor-investigator not yet replaced by their institution. */
function sponsorInvestigator(protocol: Raw): string | null {
  const sponsors = protocol.sponsorCollaboratorsModule ?? {};
  const party = sponsors.responsibleParty ?? {};
  const lead: string | undefined = sponsors.leadSponsor?.name;
  if (party.type !== "SPONSOR_INVESTIGATOR" || !lead) return null;
  return lead === "Sponsor-investigator" || lead === party.investigatorAffiliation ? null : lead;
}

/** Names of the people the record lists, without degrees ("Ann Smith, MD" -> "Ann Smith"), longest first. */
function personNames(protocol: Raw, investigator: string | null): string[] {
  const contacts = protocol.contactsLocationsModule ?? {};
  const party = protocol.sponsorCollaboratorsModule?.responsibleParty ?? {};
  const found: (string | undefined)[] = [
    ...[...(contacts.centralContacts ?? []), ...(contacts.overallOfficials ?? [])].map((c: Raw) => c.name),
    ...(contacts.locations ?? []).flatMap((l: Raw) => (l.contacts ?? []).map((c: Raw) => c.name)),
    party.investigatorFullName,
    investigator ?? undefined,
  ];
  const names = new Set(found.filter((n): n is string => !!n).map((n) => n.split(",")[0].trim()));
  if (investigator && isPerson(investigator, party.investigatorAffiliation)) names.add(party.investigatorAffiliation);
  return [...names].filter((n) => n.split(/\s+/).length >= 2).sort((a, b) => b.length - a.length);
}

/**
 * privacy.strip_contacts, as far as it can change the output: normalize never reads the contacts, officials,
 * investigator names or results that the Python version deletes, so what remains is to remove emails and those
 * people's names from the text it keeps, and to name a sponsor-investigator's institution as the lead sponsor.
 * Returns a copy.
 */
function stripContacts(raw: Raw): Raw {
  const protocol = raw.protocolSection ?? {};
  const investigator = sponsorInvestigator(protocol);
  const names = personNames(protocol, investigator);
  const escape = (n: string) => n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const cleaned = redact(raw, names.length ? new RegExp(names.map(escape).join("|"), "g") : null) as Raw;
  const sponsors = cleaned.protocolSection?.sponsorCollaboratorsModule;
  if (investigator && sponsors?.leadSponsor) {
    // The lead sponsor is the investigator, by name: name their institution instead.
    const affiliation: string | undefined = protocol.sponsorCollaboratorsModule.responsibleParty.investigatorAffiliation;
    sponsors.leadSponsor.name = affiliation && !isPerson(investigator, affiliation) ? affiliation : "Sponsor-investigator";
  }
  return cleaned;
}

function capitalize(s: string): string {
  return s.charAt(0).toUpperCase() + s.slice(1).toLowerCase();
}

export function normalize(input: unknown): Study {
  const raw = stripContacts(input as Raw);
  const p = raw.protocolSection ?? {};
  const ident = p.identificationModule ?? {};
  const status = p.statusModule ?? {};
  const sponsors = p.sponsorCollaboratorsModule ?? {};
  const conditions = p.conditionsModule ?? {};
  const design = p.designModule ?? {};
  const arms = p.armsInterventionsModule ?? {};
  const elig = p.eligibilityModule ?? {};
  const locations: Raw[] = p.contactsLocationsModule?.locations ?? [];
  const descr = p.descriptionModule ?? {};
  const derived = raw.derivedSection ?? {};

  const nct: string = ident.nctId;
  const studyType = design.studyType ?? "INTERVENTIONAL";
  const overall: string = status.overallStatus ?? "UNKNOWN";
  const enrollment = design.enrollmentInfo ?? {};
  const lead = sponsors.leadSponsor;
  const designInfo = design.designInfo ?? {};

  return {
    nct_id: nct,
    url: `https://clinicaltrials.gov/study/${nct}`,
    brief_title: ident.briefTitle ?? nct,
    official_title: ident.officialTitle ?? null,
    acronym: ident.acronym ?? null,
    study_type: studyType,
    phase: phaseInfo(design.phases, studyType),
    status: {
      overall,
      label: STATUS_LABELS[overall] ?? capitalize(overall.replaceAll("_", " ")),
      last_known: status.lastKnownStatus ?? null,
      why_stopped: status.whyStopped ?? null,
      group: STATUS_GROUPS[overall] ?? "Unknown status",
      stale: overall === "UNKNOWN",
    },
    dates: {
      start: parseDate(status.startDateStruct),
      primary_completion: parseDate(status.primaryCompletionDateStruct),
      completion: parseDate(status.completionDateStruct),
      first_posted: parseDate(status.studyFirstPostDateStruct),
      last_update_posted: parseDate(status.lastUpdatePostDateStruct),
    },
    enrollment: {
      count: enrollment.count ?? null,
      type: enrollment.type ?? null,
      missing: enrollment.count != null ? null : "not_reported",
    },
    lead_sponsor: lead ? { name: lead.name, sponsor_class: lead.class ?? null } : null,
    collaborators: (sponsors.collaborators ?? []).map((c: Raw) => c.name),
    conditions: conditions.conditions ?? [],
    condition_mesh: mesh(derived.conditionBrowseModule),
    keywords: conditions.keywords ?? [],
    interventions: (arms.interventions ?? []).map((i: Raw) => ({
      type: i.type ?? "OTHER",
      name: i.name,
      other_names: i.otherNames ?? [],
    })),
    intervention_mesh: mesh(derived.interventionBrowseModule),
    intervention_mesh_ancestors: mesh(derived.interventionBrowseModule, "ancestors"),
    arms: (arms.armGroups ?? []).map((a: Raw) => ({
      label: a.label,
      type: a.type ?? null,
      intervention_names: a.interventionNames ?? [],
    })),
    design: {
      allocation: designInfo.allocation ?? null,
      intervention_model: designInfo.interventionModel ?? null,
      primary_purpose: designInfo.primaryPurpose ?? null,
      masking: designInfo.maskingInfo?.masking ?? null,
      observational_model: designInfo.observationalModel ?? null,
      time_perspective: designInfo.timePerspective ?? null,
      patient_registry: design.patientRegistry ?? null,
    },
    eligibility: {
      criteria_text: unescape(elig.eligibilityCriteria),
      minimum_age: parseAge(elig.minimumAge),
      maximum_age: parseAge(elig.maximumAge),
      sex: elig.sex ?? null,
      healthy_volunteers: elig.healthyVolunteers ?? null,
      std_ages: elig.stdAges ?? [],
    },
    locations: {
      countries: [...new Set(locations.filter((l) => l.country).map((l) => l.country as string))].sort(),
      site_count: locations.length,
    },
    brief_summary: unescape(descr.briefSummary),
    detailed_description: unescape(descr.detailedDescription),
    secondary_ids: (ident.secondaryIdInfos ?? []).map((s: Raw) => ({
      id: s.id,
      type: s.type ?? null,
      domain: s.domain ?? null,
    })),
    has_results: Boolean(raw.hasResults),
  };
}
