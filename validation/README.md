# Validation

`python3 validation/run_all.py` runs every level; set `ARCADEDB_PASSWORD` and `ARCADEDB_DATABASE` (a scratch database on
the ArcadeDB server) to include parity (it wipes that database for each test file).

| Level | Checks | Files | Status (0.1.0) |
|---|---|---|---|
| 1a. Reasoner | Ontology is consistent, no unsatisfiable classes; deliberately inconsistent data is caught | `check_reasoner.py`, `tests/inconsistent/` | ✅ consistent; subject-also-site detected |
| 1b. Quality + budgets | Labels, definitions, typos, schema/data separation, punning, module size and depth; ratchets on untested classes and unexercised properties | `quality_report.py`, `budgets.yaml` → `quality-report.md` | ✅ all budgets met; 0 untested classes, 1 unexercised property (`sourceRef`, set by loaders) |
| 1c. Rule tests | Each bad fixture triggers its rule; good fixtures trigger nothing | `run_tests.py`, `tests/bad/`, `tests/good/` (regenerate with `tests/build_tests.py`) | ✅ 85 bad, 9 good |
| 2. Competency questions | The model answers the questions it's for | `competency-questions.yaml`, `cq-fixtures.ttl` → `competency-results.md` | ✅ 29/29, 3 documented gaps |
| 2b. Parity | SHACL and Cypher versions of every rule agree | `../rules/run_parity.py` | ✅ 95/95 files |
| 3. Coverage | Real formats map onto the model | `odm-coverage.md`, `vulcan-coverage.md`, `usdm-coverage.md`, `osb-alignment.md` | 🟡 ODM 1.3.2 core and Vulcan core mapped; ODM 2.0 timing unverified against the XSD |
| 3b. USDM | CDISC's LZZT USDM 4 example loads and passes the design rules; exports pass the CDISC schema; lossless round trips; format registry | `test_usdm.py`, `../fixtures/usdm/` | ✅ 21/21 (OpenStudyBuilder tested with saved files only) |
| 3c. Safety | SDTM AE/DV, FHIR R5 AdverseEvent (the IG's own example), CDASH AE forms in ODM and safety database CSVs load as expected; unmapped values are reported | `test_safety.py`, `safety-coverage.md`, `../fixtures/fhir-ae/` | ✅ 14/14 |
| 3d. Dosing | IRT CSVs, SDTM EX/EC/DA and FHIR MedicationAdministration (R5, R4) load as expected | `test_dosing.py`, `dosing-coverage.md` | ✅ 14/14 |
| 4. Planted truth at scale | Rules find exactly what was planted in a realistic dataset | `../synth/verify.py` | ✅ 70/70 checks match (260 subjects, 16k values, 302 adverse events, 919 doses, 974 kits) |

`xsd:date` ranges are outside the OWL 2 DL datatype map. The reasoner check swaps them for `xsd:dateTime` in
memory; the quality report lists them as INFO.

Next: expert review of the visit-window, consent, safety-reporting, deviation and drug supply rules with clinical operations, drug safety and supply leads; test the ODM 2.0
loader on vendor exports; model eligibility assessments.
