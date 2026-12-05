# Dosing formats → Trial Conduct

| Trial Conduct | SDTM EX / EC | SDTM DA | FHIR MedicationAdministration | IRT CSV |
|---|---|---|---|---|
| `InvestigationalProduct`, `DosingRegimen` | | | | products.csv, regimens.csv |
| `doseId` | --SPID, else --SEQ | | identifier, else id | |
| `productGiven` | --TRT (product code or name) | | medication (R5 concept, R4 medicationCodeableConcept) | |
| `doseAmount`, `doseUnit` | --DOSE, --DOSU | | dosage.dose | |
| `doseStartOn`, `doseEndOn` | --STDTC, --ENDTC | | occurencePeriod or occurenceDateTime (R5), effective (R4) | |
| `doseStatus`, `doseReason` | --OCCUR, --ADJ or --REASOC | | status, statusReason | |
| `fromKit` | --REFID | | not mapped | |
| `DrugKit` (product, lot, expiry, quarantine) | | | | kits.csv |
| `AccountabilityRecord` | | DATESTCD DISPAMT and RETAMT, DAREFID (kit), DASTRESN, DADTC | | kit_movements.csv |

Unknown products, kits, subjects and unreadable numbers are listed in the load notes, never guessed. Not supported: SAS transport
(.xpt), planned dosing from USDM, infusions and weight-based dose calculation, dosing frequency, FHIR MedicationDispense,
temperature logs. Not yet tried on real exports. Load accountability from DA or from the IRT, not both: the same movement would count twice.

## Assumptions in the rules, for a clinical supply reviewer

| Rule | Assumption |
|---|---|
| all amount and product rules | The regimen in force is the latest protocol version effective on the dose's start (or dispensing) date, not the version the subject consented to. A dose with no product or amount is not checked against the plan |
| `compliance-out-of-range` | Units used = dispensed minus returned; units due = days from dispensing to return times units per day. The range comes from the regimen (80 to 120% in the synthetic study). Loss and drug holidays are not deducted |
| `dose-reduction-unexplained` | Explained by any earlier adverse event with 'dose reduced', or a study-drug deviation on the dose |
| `dose-after-drug-withdrawn` | Dosing that starts after the end date of an event with 'drug withdrawn' |
| `dose-after-withdrawal` | Withdrawal from the study also stops study drug |
| `kit-dispensed-wrong-site` | Kits are not transferred between sites (transfers are not modelled) |
| `kit-not-returned` | Due once the subject has completed or withdrawn |
