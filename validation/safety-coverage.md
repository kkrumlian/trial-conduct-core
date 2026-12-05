# Safety formats → Trial Conduct

| Trial Conduct | SDTM | FHIR R5 (AE Clinical Research IG 1.0.1) | CDASH item in ODM | Safety database CSV |
|---|---|---|---|---|
| `aeId` | AESPID, else AESEQ | identifier, else id | AESPID, AENO, else log row | ae_id |
| `verbatimTerm` / `preferredTerm` / `bodySystem` | AETERM / AEDECOD / AEBODSYS | code.text / code display / not mapped | AETERM / AEDECOD / AEBODSYS | |
| `eventCode` | not mapped | code.coding | not mapped | |
| `startedOn` / `endedOn` | AESTDTC / AEENDTC | occurrence | AESTDAT / AEENDAT | |
| `serious` | AESER | seriousness | AESER | |
| `seriousnessCriterion` | AESDTH, AESLIFE, AESHOSP, AESDISAB, AESCONG, AESMIE, AESINTV | seriousness-criteria where criterionPresent is true | the same | |
| `aeSeverity` / `toxicityGrade` | AESEV / AETOXGR | ae-severity / ae-grade | AESEV / AETOXGR | |
| `causality` | AEREL (sponsor-defined: common values mapped) | suspectEntity.causality.entityRelatedness (first) | AEREL | |
| `aeOutcome` / `actionTaken` | AEOUT / AEACN | outcome / not in the IG | AEOUT / AEACN | |
| `awareOn` | not in SDTM AE | detected | AEAWDAT (not a CDASH standard name) | aware_on |
| `expected` | not in SDTM AE | expectedInResearchStudy | not mapped | expected |
| `SafetyReport` | | | | safety_reports.csv |
| `ProtocolDeviation` | DV: DVTERM, DVDECOD, DVCAT, DVSTDTC | | | |

Values with no Trial Conduct code, partial dates and unknown subjects are listed in the load notes, never guessed. Not supported:
SAS transport (.xpt), SUPPAE, ICH E2B case reports, several causality assessments per event, and FHIR R4 AdverseEvent.
MedDRA is licensed and not included. Not yet tried on real exports.

## Assumptions in the rules, for a drug safety and a clinical operations reviewer

| Rule | Assumption |
|---|---|
| `sae-reported-late`, `sae-not-reported` | Sponsor within 24 hours. Dates carry no time, so only 2 or more calendar days are flagged |
| `susar-not-reported-in-time` | 7 calendar days if fatal or life-threatening, else 15, from the first report to the sponsor. Initial reports only; the 8-day follow-up rule and country differences are not modelled |
| `susar-not-reported-in-time`, `related-sae-no-expectedness` | Related = possible, probable, definite or related. Unlikely counts as not related. Applies to every arm, so placebo events count until unblinded |
| `important-deviation-open` | 30 days unresolved (our choice, not a regulation) |
| `ae-before-consent` | Events are collected from consent |
| `sae-late-no-deviation` | A late serious event report is itself a deviation |
