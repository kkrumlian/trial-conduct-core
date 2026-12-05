# OpenStudyBuilder ↔ Trial Conduct

[OpenStudyBuilder](https://openstudybuilder.com) (Novo Nordisk, open source) is a study definition repository on
Neo4j. It covers study design and standards; Trial Conduct adds what happens when the study runs (subjects, visits,
values, deviations, queries) and the rules that check one against the other. The two fit end to end:

```
OpenStudyBuilder ──USDM (DDF API)──▶ Trial Conduct design ◀──ODM / CTMS── EDC, CTMS
                 ◀──USDM 4 export──
```

## How the adapter works

`--in osb=<study id>` fetches `$OSB_API_URL/ddf/v3/studyDefinitions/<study id>` (path from OpenStudyBuilder's 2025
API training; override with `OSB_USDM_PATH`), sending `OSB_TOKEN` as a bearer token if set, and loads it with the
USDM importer. `--in osb=<file.json>` loads a USDM file saved from OpenStudyBuilder. There is no second mapping to
maintain: anything the USDM importer learns, the OpenStudyBuilder path gets too.

**Status:** tested with saved USDM files only. It has not yet been run against a live OpenStudyBuilder server, so
the endpoint path and the authentication flow (OpenStudyBuilder uses OAuth 2 JWTs from your identity provider) need
checking on a real installation.

Going the other way, OpenStudyBuilder has no public USDM import API that we know of, so `--export usdm=…` is the
hand-off: it gives any USDM-aware tool, OpenStudyBuilder's own tooling included, the design Trial Conduct holds.

## Concept alignment

OpenStudyBuilder names below are from its public documentation and API; check them against your release.

| OpenStudyBuilder | USDM (what flows between them) | Trial Conduct |
|---|---|---|
| Study (study number / study id) | Study, StudyIdentifier | `Study.studyId` |
| Study version / locked version | StudyVersion | `ProtocolVersion` |
| StudyArm, StudyBranchArm | StudyArm | `Arm` (branches not modelled) |
| StudyEpoch | StudyEpoch | `Epoch` |
| StudyElement, StudyDesignCell | StudyElement, StudyCell | — (not needed by current rules) |
| StudyVisit (short name, e.g. V1) | Encounter + ScheduledActivityInstance | `PlannedVisit` (OID = encounter name) |
| Global anchor visit | Timing "Fixed Reference" | `isAnchor` (study day 0) |
| Visit timing + min/max visit window | Timing value + windowLower/windowUpper | `TimingConstraint` |
| StudyActivity | Activity | `PlannedActivity` |
| StudyActivitySchedule | ScheduledActivityInstance.activityIds | `ScheduledActivity` |
| StudyCriteria (inclusion/exclusion) | EligibilityCriterion | `EligibilityCriterion` |
| StudyObjective, StudyEndpoint | Objective, Endpoint | `Objective` (endpoints not yet) |
| CRF library (ODM forms, item groups, items) | — (USDM uses biomedical concepts) | `FormDefinition`, `ItemDefinition` … via ODM |

**One thing to agree per study:** the visit identifier. EDC data arrives keyed by ODM StudyEventOID, and Trial Conduct
matches it to planned visits by OID. If the EDC build uses OpenStudyBuilder's visit short names as
StudyEventOIDs, USDM-loaded visits and ODM data line up with no extra mapping; otherwise add a mapping step.

Both systems are property graphs queried in Cypher (OpenStudyBuilder on Neo4j, Trial Conduct on ArcadeDB). A direct
graph-to-graph link (no USDM in between) is possible later but would tie Trial Conduct to OpenStudyBuilder's internal
schema, so the standard USDM path comes first.
