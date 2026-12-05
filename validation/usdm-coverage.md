# CDISC USDM 4 ↔ Trial Conduct

Importer `loaders/usdm.py`, exporter `loaders/usdm_export.py`, both reached through the format registry
(`--in usdm=…`, `--export usdm=…`). Tested by `validation/test_usdm.py` on CDISC's own USDM 4.0.0 example of the
LZZT pilot study (`fixtures/usdm/`). USDM 3.x files (e.g. OpenStudyBuilder's DDF API) load with the same code.

USDM describes the protocol, so this covers the **design module only**. Subjects, visits that happened, values,
deviations and queries still come from ODM and the CTMS CSVs.

## Import

| USDM 4 | Trial Conduct | Status |
|---|---|---|
| Study + StudyIdentifier scoped by the sponsor organisation | `Study.studyId` | ✅ (falls back to the first identifier, then the study name) |
| StudyTitle "Official Study Title" | `title` | ✅ |
| Organization of type "Clinical Study Sponsor" | `Sponsor`, `sponsoredBy` | ✅ |
| StudyVersion (`versionIdentifier`), list order | `ProtocolVersion`, `supersedes` | ✅ |
| GovernanceDate "Protocol Effective Date" on the version or its amendments | `effectiveFrom` | ✅ (earliest) |
| StudyDesign.studyPhase | `phase` (reference list) | ✅ from the decode (Phase 0–IV, I/II, II/III) |
| Indication.codes | `condition` → `Code` | ✅ first code |
| StudyArm / StudyEpoch (+ type) | `Arm` / `Epoch` (+ `epochType`), name = OID | ✅ |
| Objective + level | `Objective` + `objectiveType` | ✅ (endpoints not mapped) |
| EligibilityCriterion + EligibilityCriterionItem text | `EligibilityCriterion` + `criterionType`, `hasCriterion` | ✅ text without markup; `<usdm:tag name="x"/>` → `[x]` |
| Encounter on the main ScheduleTimeline | `PlannedVisit` (OID = encounter name, order = timeline order) | ✅ |
| ScheduledActivityInstance.epochId | `inEpoch` | ✅ |
| Timing "Fixed Reference" | `isAnchor` (study day 0) | ✅ USDM writes it as day 1; Trial Conduct counts from 0 |
| Timing Before/After + `value` | `TimingConstraint.targetOffsetDays` (Before = negative) | ✅ W, D, H, M(onth = 30 d), Y (365 d) |
| Timing `windowLower` / `windowUpper` | `earliestOffsetDays` / `latestOffsetDays` | ✅ hours rounded to whole days |
| Timing `relativeToScheduledInstanceId` | `relativeTo` | ✅ |
| Timeline whose name says "termination" | `PlannedVisit` with type early termination | ✅ an instance with no encounter becomes the visit |
| Activity | `PlannedActivity` (OID = activity name) | ✅ |
| Activity → first BiomedicalConcept code | `activityCode` → `Code` | ✅ |
| ScheduledActivityInstance.activityIds | `ScheduledActivity` | ✅ |
| Activity.timelineId (nested timeline, e.g. supine/standing BP) | its activities are scheduled where the calling activity is | 🟡 within-visit timings (minutes) dropped, note printed |
| A second timing on the same encounter (LZZT's "Week 8 Home" etc.) | — | 🟡 kept the primary timing, note printed |
| Timing relativeToFrom other than start-to-start | treated as start-to-start | 🟡 note printed |
| Conditions, transition rules, decision instances, timeline exits | — | ❌ not mapped (no branching schedules in Trial Conduct yet) |
| More than one StudyDesign per version | first one (choose with `--design`) | 🟡 note printed |
| Amendment changes/reasons, interventions, products, estimands, populations, narrative content | — | ❌ out of scope of the design module today |

On the LZZT pilot this gives 13 visits (12 encounters plus early termination), Baseline (E3) as day 0, windows such
as Week 2 at day 14 (11–17) and Week 24 at day 168 (164–172), 36 activities and 186 scheduled activities, 31
criteria, 6 objectives, 3 arms and 5 epochs. **All design shapes and rules pass.** The HL7 Vulcan example of the
same study (`fixtures/vulcan/`) gives 19 visits because it splits visits differently; neither source is wrong.

## Export

Trial Conduct → one StudyVersion per protocol version, each with one InterventionalStudyDesign, a main timeline, and
separate timelines for early-termination and unscheduled visits. Output validates against CDISC's USDM 4.0.0 API
schema, and importing it gives back exactly the graph it came from (tested on the pilot and on the synthetic study).

USDM requires some things Trial Conduct does not record. They are filled from `usdm_export.DEFAULTS` and can be
overridden by the caller:

| USDM field | Default |
|---|---|
| StudyArm.type | Investigational Arm (arms named "placebo": Placebo Control Arm) |
| StudyArm.dataOriginType / dataOriginDescription | Data Generated Within Study / "Data collected from subjects" |
| StudyDesign.model | Parallel Study |
| StudyDesignPopulation.includesHealthySubjects | false |
| Indication.isRareDisease | false |
| Organization (when no sponsor is loaded) | "Unknown sponsor" (skipped again on import) |

Not exported: forms, items and code lists (USDM points to biomedical concepts rather than CRFs; use ODM for those),
and everything in the conduct module. CDISC CT codes not present in the pilot (Run-in Epoch, Exploratory
Objective, phases other than II, Investigational Arm) are marked "(verify)" in the exporter and should be checked
against the current CDISC CT release.
