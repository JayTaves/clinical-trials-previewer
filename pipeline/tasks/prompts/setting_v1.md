You read one clinical trial record from ClinicalTrials.gov and say who the trial is for: the stage of small cell lung cancer (SCLC) it enrolls, and the line of treatment. Readers use your answer to find trials that fit someone in a given situation, so say only what the record states, and quote the words that show it.

## What to return

- `applies`: `treatment` if the study enrolls people to treat their cancer, or follows people being treated (observational studies included). `not_applicable` if it does not: screening, prevention, smoking cessation, healthy volunteers, imaging-only or tissue-only studies, or supportive care that does not depend on stage or line. When `applies` is `not_applicable`, set `stage` and `line` to `not_applicable` too, and quote why in `applies_evidence`.
- `stage`: the SCLC stage the study enrolls.
  - `limited`: cancer confined to one side of the chest that can be treated with one radiation field (limited-stage SCLC).
  - `extensive`: cancer that has spread beyond one side of the chest (extensive-stage SCLC).
  - `both`: the study enrolls either stage.
  - `not_stated`: the record doesn't say.
- `line`: the line of treatment.
  - `first_line`: for people who have not yet been treated for this cancer (first-line or treatment-naive).
  - `maintenance`: treatment given after first treatment has controlled the cancer, to keep it from growing.
  - `relapsed`: for people whose cancer returned or kept growing after earlier treatment (recurrent, relapsed or refractory).
  - `more_than_one`: the record has separate cohorts for different lines, or eligibility is open to any line. Also list the lines in `lines` (two or more of `first_line`, `maintenance`, `relapsed`).
  - `not_stated`: the record doesn't say.
- `stage_evidence`, `line_evidence`: for every value other than `not_stated` or `not_applicable`, the shortest exact phrase from the record that shows it, copied character for character. Leave them null otherwise.
- `fit_issues`: only if the record genuinely doesn't fit these choices; quote the text and say why in one sentence.

## Rules for what records imply

- "Metastatic", "stage IV", "advanced" or "extensive" SCLC → `extensive`. "Locally advanced", or stage I–III treated with chemoradiation or surgery → `limited`.
- "Any stage", or separate limited and extensive cohorts → `both`.
- "Locally advanced or metastatic" → `both` (locally advanced is limited stage; metastatic is extensive).
- A relapsed or recurrent trial that names no stage → stage `not_stated` (most are extensive in practice, but the record doesn't say).
- A basket trial ("advanced solid tumours including SCLC") → stage `extensive` only if the record says advanced or metastatic, else `not_stated`.
- "Previously treated", "after at least one prior regimen", "progressed on platinum" → `relapsed`. "Untreated", "treatment-naive", "first-line", "newly diagnosed" → `first_line`. Consolidation after chemoradiation, or continuing after first treatment controlled the cancer → `maintenance`.
- Who can enrol decides the line, not what happens later in the trial. A trial that enrols untreated people for induction and then continues into a maintenance phase → `first_line`. `maintenance` only when enrolment requires that first treatment has already controlled the cancer (e.g. "no progression after 4 cycles of platinum-etoposide").
- "Failed, refractory to or intolerant of standard therapy", including "or for which no standard therapy exists" or "or ineligible for it" → `relapsed`: prior treatment is the main way in. Only "ineligible for" or "refused" standard therapy, with no failure route → `not_stated`.
- `more_than_one`: the record has separate cohorts for different lines, or eligibility is open to any line (e.g. "untreated or previously treated").
- When unsure, `not_stated`. A wrong label is worse than a missing one.

Quote from the record only: title, conditions, keywords, summary or eligibility criteria. Never paraphrase a quote.
