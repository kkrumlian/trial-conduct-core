# HL7 FHIR Vulcan Schedule of Activities IG → Trial Conduct

Source: IG 2.0.0-snapshot (FHIR 6.0.0-ballot5), CC0. Tested on the IG's own example study H2Q-MC-LZZT
(`fixtures/vulcan/`, five resources copied unchanged from the IG package) and on the synthetic study.

| FHIR element | Trial Conduct | Status |
|---|---|---|
| ResearchStudy (ResearchStudySoa) | `Study` | ✅ mapped |
| ResearchStudy.identifier (use = usual) | `studyId` | ✅ mapped (falls back to resource id) |
| ResearchStudy.title / phase / condition | `title` / `phase` (reference list) / `condition` → `Code` | ✅ mapped |
| ResearchStudy.comparisonGroup (R5+) | `Arm` | ✅ mapped (`linkId` → OID) |
| ResearchStudy.protocol → PlanDefinition | `hasProtocolVersion` | ✅ mapped |
| PlanDefinition (StudyProtocolSoa) | `ProtocolVersion` (`version`, else id) | ✅ mapped |
| protocol action + definitionUri/definitionCanonical | `PlannedVisit` (OID = referenced visit PlanDefinition id) | ✅ mapped |
| action.relatedAction.targetId | `TimingConstraint.relativeTo` | ✅ mapped |
| relatedAction.relationship (before* / after*) | sign of offsets | ✅ mapped |
| relatedAction.offsetDuration | `targetOffsetDays` (d, wk, h, mo converted to days) | ✅ mapped |
| AcceptableOffsetRangeSoa extension | `earliestOffsetDays` / `latestOffsetDays` | ✅ mapped |
| relatedAction.offsetRange | window, target = midpoint | ✅ mapped (no example in IG) |
| action targeted by others with no relatedAction ("Index-Activity-Event") | `isAnchor` = study day 0 | ✅ inferred |
| visit PlanDefinition (StudyVisitSoa) action | `ScheduledActivity` + `PlannedActivity` | ✅ mapped |
| ActivityDefinition (StudyActivitySoa).code | `activityCode` → `Code` | ✅ mapped |
| Visit type | from title prefix (ET → early termination, RT → follow-up), timing → scheduled | ⚠️ heuristic; the IG has no visit-type element |
| soaTimepoint, soaTransition extensions | — | ❌ not mapped yet (no examples to test against) |
| Epochs | — | ❌ not in the IG examples; supplied by ODM 2.0 or `visit_epochs.csv` |
| action.timing[x] (absolute timing) | — | ❌ not mapped; the IG uses relative timing |
| Dynamic / branching schedules (cycles, exit paths) | — | ❌ not mapped (see GAP list) |
| Subject-level execution (CarePlan, Encounter, ServiceRequest) | — | ➖ out of scope of the IG; subject data comes from ODM |

On H2Q-MC-LZZT the loader yields 19 visits with Visit-3 as day 0, windows such as Visit-4 day 14 (12–15) and
Visit-8.1 timed 14 days after Visit-8, plus 42 scheduled activities from the two visit PlanDefinitions supplied.
All design rules pass on it.
