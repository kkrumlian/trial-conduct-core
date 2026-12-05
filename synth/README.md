# Synthetic study SYN-NEURO-301

`generate.py` (seed 11, 260 subjects, as of 2026-11-27) writes the files real systems would export:

| Folder | Format | Content |
|---|---|---|
| `out/fhir/` | HL7 FHIR Vulcan SoA | ResearchStudy with 3 arms, protocol PlanDefinitions for v1 and the v2 amendment (12 visits, windows), visit PlanDefinitions, ActivityDefinitions |
| `out/odm/metadata.xml` | ODM 1.3.2 | both metadata versions: visits, 7 forms, 16 items, ranges, code lists, sites, investigators |
| `out/odm/clinical-S01..S06.xml` | ODM 1.3.2 transactional | visits, forms, values, updates with audit records |
| `out/odm/clinical-S07..S08.xml` | ODM 2.0 transactional | same, with ItemData `<Value>` elements and LocationRef |
| `out/ctms/*.csv` | CTMS/IRT exports | protocol effective dates, visit epochs and arm-specific visits, subject status and arm, consents, deviations, queries |
| `out/sdtm/ae.json` | CDISC Dataset-JSON 1.1 | SDTM AE for sites S01-S06 |
| `out/fhir-ae/` | HL7 FHIR R5 | AdverseEvent resources for sites S07-S08 |
| `out/safety/*.csv` | safety database | awareness and expectedness per serious event, reports to sponsor, regulator and ethics committee |
| `out/sdtm/ec.json`, `out/fhir-med/` | CDISC Dataset-JSON, FHIR R5 | doses as collected (S01-S06) and MedicationAdministration (S07-S08) |
| `out/irt/*.csv` | IRT exports | products, regimens, kits, kit movements |
| `out/truth.json` | | every planted problem, keyed the way the rules report it |

Planted: out-of-window visits (30, of which 16 unreported), unreported missed visits (12), visits before consent (5),
no re-consent after the amendment (6), PK visits for the wrong arm (4), duplicate visit records (2), a visit after
withdrawal (1), screen failures with a baseline visit (3), randomized subjects with no arm (2), missing forms (15),
missing mandatory items (12), values outside code lists (8) and ranges (20), changes without a reason (10), queries
open over 30 days (6). Adverse events: before consent (3), ending before they start (2), not assessed (8), duplicates (4),
outcome and end date disagreeing (4), serious without criteria (3) or awareness date (2), criteria but not serious (2),
fatal outcome mismatch (2), fatal but still enrolled (1), visit after death (1), serious events never reported (4) or
reported late (7, of which 4 with no deviation), related with no expectedness (3), SUSARs past their deadline (3).
Deviations: visit before consent with none (2), not classified (4), reported before they happened (2), important and open
over 30 days (3), contradicted by the visit (3 window, 2 missed). Doses: wrong product (5, 3 with no deviation), above plan (3), reduced without reason (3), other unit (2), reversed dates (2),
overlapping (3), missed with no reason (4), before consent (2), without an arm (2), after withdrawal (3), death (1) or
a drug-stopping event (2). Kits: wrong product (2), expired when dispensed (2) or used (4), quarantined (2), dispensed twice
(2), wrong site (3), not received (4), over-returned (2), not returned (5), compliance out of range (8, 5 with no deviation).
Clean look-alikes are included too: SUSARs reported
exactly on day 7 and day 15, expected related events, and a subject who died after their last visit.

```bash
python3 synth/generate.py
ARCADEDB_PASSWORD=ctdemo2026 ./synth/load.sh                 # into the ArcadeDB server from the main README
ARCADEDB_PASSWORD=ctdemo2026 python3 synth/verify.py   # expect ALL MATCH
```
