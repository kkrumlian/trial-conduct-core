"""Level 3d: dosing importers (IRT CSVs, SDTM EX/EC/DA, FHIR MedicationAdministration R5 and R4).
Expected results are written out here by hand, not taken from the loaders. Usage: python validation/test_dosing.py
"""
import contextlib, io, json, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "loaders")); sys.path.insert(0, str(ROOT / "validation"))
from rdflib.namespace import RDF
from common import CT
import fhir_med, formats, irt_csv, sdtm
failures = []


def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not ok else ""))
    if not ok:
        failures.append(name)


import importlib.util
spec = importlib.util.spec_from_file_location("ts", ROOT / "validation" / "test_safety.py")
ts = importlib.util.module_from_spec(spec)
try:
    with contextlib.redirect_stdout(io.StringIO()):   # reuse its helpers; its own checks run separately
        spec.loader.exec_module(ts)
except SystemExit:
    pass
builder, facts, shapes_ok = ts.builder, ts.facts, ts.shapes_ok
djson = lambda name, cols, rows: json.dumps({"datasetJSONCreationDateTime": "2026-01-01T00:00:00", "datasetJSONVersion": "1.1.0", "itemGroupOID": f"IG.{name}",
    "name": name, "label": name, "records": len(rows), "columns": [{"itemOID": c, "name": c, "label": c, "dataType": "string"} for c in cols], "rows": rows})

with tempfile.TemporaryDirectory() as d:
    irt, sd, med = (Path(d) / x for x in ("irt", "sdtm", "med"))
    for x in (irt, sd, med):
        x.mkdir()
    (irt / "products.csv").write_text("study_id,product_code,product_name\nT-1,P1,Drug S 25 mg capsule\n")
    (irt / "regimens.csv").write_text("study_id,version_id,arm_oid,product_code,planned_dose,dose_unit,units_per_day,min_compliance_pct,max_compliance_pct\n"
                                      "T-1,v1,A,P1,25,mg,1,80,120\n")
    (irt / "kits.csv").write_text("study_id,kit_number,product_code,site_id,lot_number,expires_on,quarantined_on,released_on\nT-1,K1,P1,S1,L1,2027-01-01,2026-02-01,\n")
    (irt / "kit_movements.csv").write_text("study_id,record_id,kit_number,type,subject_key,recorded_on,units\nT-1,1,K1,RECEIVED,,2026-01-01,30\n"
        "T-1,2,K1,DISPENSED,1001,2026-02-01,30\nT-1,3,K9,DISPENSED,1001,2026-02-01,30\nT-1,4,K1,RETURNED,9999,2026-03-01,5\nT-1,5,K1,RETURNED,1001,2026-03-01,2.5\n")
    b = builder()
    _, notes = irt_csv.load(str(irt), b)
    check("irt: regimen", facts(b, "REG|T-1|v1|A|P1") == {"plannedDose": "25.0", "doseUnit": "mg", "unitsPerDay": "1", "minCompliancePercent": "80",
          "maxCompliancePercent": "120", "regimenForArm": "https://w3id.org/open-ct/data/ARM/T-1/A", "regimenInVersion": "https://w3id.org/open-ct/data/PV/T-1/v1",
          "regimenProduct": "https://w3id.org/open-ct/data/IP/T-1/P1"}, facts(b, "REG|T-1|v1|A|P1"))
    k = facts(b, "KIT|T-1|K1")
    check("irt: kit", (k["kitNumber"], k["lotNumber"], k["expiresOn"], k["quarantinedOn"], "releasedOn" in k) == ("K1", "L1", "2027-01-01", "2026-02-01", False))
    check("irt: unknown kit and subject skipped, fractional units left out, all reported", len(set(b.g.subjects(RDF.type, CT.AccountabilityRecord))) == 3
          and "units" not in facts(b, "ACCT|T-1|5") and all(any(x in n for n in notes) for x in ("K9", "9999", "2.5")), notes)

    (sd / "ex.json").write_text(djson("EX", ["STUDYID", "DOMAIN", "USUBJID", "EXSEQ", "EXTRT", "EXDOSE", "EXDOSU", "EXSTDTC", "EXENDTC", "EXREFID"],
        [["T-1", "EX", "T-1-1001", 1, "DRUG S 25 MG CAPSULE", 25, "mg", "2026-02-01", "2026-02-28", "K1"],
         ["T-1", "EX", "T-1-1001", 2, "Mystery", "lots", "mg", "2026-03-01", "", "K9"]]))
    (sd / "ec.json").write_text(djson("EC", ["STUDYID", "DOMAIN", "USUBJID", "ECSEQ", "ECSPID", "ECTRT", "ECOCCUR", "ECREASOC", "ECSTDTC"],
        [["T-1", "EC", "T-1-1001", 1, "E1", "P1", "N", "Forgot", "2026-03-05"]]))
    (sd / "da.json").write_text(djson("DA", ["STUDYID", "DOMAIN", "USUBJID", "DASEQ", "DAREFID", "DATESTCD", "DASTRESN", "DADTC"],
        [["T-1", "DA", "T-1-1001", 1, "K1", "RETAMT", 4, "2026-03-01"]]))
    notes = sdtm.load([str(sd / x) for x in ("ex.json", "ec.json", "da.json")], b)[1]
    x = facts(b, "DOSE|T-1|1001|1")
    check("sdtm EX: dose, product matched by name, kit", (x["doseAmount"], x["doseUnit"], x["doseStartOn"], x["doseEndOn"], x["doseStatus"], x["productGiven"].split("/")[-1],
          x["fromKit"].split("/")[-1]) == ("25.0", "mg", "2026-02-01", "2026-02-28", "DoseGiven", "P1", "K1"), x)
    check("sdtm EX: unknown product, kit and dose left out and reported", set(facts(b, "DOSE|T-1|1001|2")) == {"doseId", "doseUnit", "doseStartOn", "doseStatus", "dosedSubject"}
          and all(any(t in n for n in notes) for t in ("Mystery", "K9", "lots")), (facts(b, "DOSE|T-1|1001|2"), notes))
    x = facts(b, "DOSE|T-1|1001|E1")
    check("sdtm EC: dose not given, with reason", (x["doseStatus"], x["doseReason"]) == ("DoseNotGiven", "Forgot"))
    x = facts(b, "ACCT|T-1|T-1-1001-1")
    check("sdtm DA: returned amount", (x["accountabilityType"], x["units"], x["recordedOn"]) == ("AcctReturned", "4", "2026-03-01"))
    before = set(b.g)
    irt_csv.load(str(irt), b); sdtm.load([str(sd / x) for x in ("ex.json", "ec.json", "da.json")], b)
    check("loading twice changes nothing", set(b.g) == before)
    ok, msgs = shapes_ok(b)
    check("irt + sdtm: passes all structural shapes", ok, msgs)

    base = {"resourceType": "MedicationAdministration", "subject": {"reference": "Patient/1001"}}
    (med / "r5.json").write_text(json.dumps({**base, "id": "m1", "status": "completed", "medication": {"concept": {"coding": [{"code": "P1"}]}},
        "occurencePeriod": {"start": "2026-04-01", "end": "2026-04-09"}, "dosage": {"dose": {"value": 25, "unit": "mg"}}}))
    (med / "r4.json").write_text(json.dumps({**base, "id": "m2", "status": "not-done", "statusReason": [{"text": "Unwell"}], "medicationCodeableConcept": {"text": "drug s 25 mg capsule"},
        "effectiveDateTime": "2026-04-10T08:00:00Z"}))
    (med / "bad.json").write_text(json.dumps({**base, "id": "m3", "status": "entered-in-error", "occurenceDateTime": "2026-04-11"}))
    notes = fhir_med.load([str(med)], b)[1]
    x, y = facts(b, "DOSE|T-1|1001|m1"), facts(b, "DOSE|T-1|1001|m2")
    check("fhir-med: R5 period", (x["doseStatus"], x["doseStartOn"], x["doseEndOn"], x["doseAmount"], x["productGiven"].split("/")[-1]) == ("DoseGiven", "2026-04-01", "2026-04-09", "25.0", "P1"), x)
    check("fhir-med: R4 names, not done with reason", (y["doseStatus"], y["doseReason"], y["doseStartOn"], y["productGiven"].split("/")[-1]) == ("DoseNotGiven", "Unwell", "2026-04-10", "P1"), y)
    check("fhir-med: entered-in-error skipped and reported", facts(b, "DOSE|T-1|1001|m3") == {} and any("entered-in-error" in n for n in notes))
    two = builder("T-2"); one = builder("T-1"); one.g += two.g
    notes = fhir_med.load([str(med / "r5.json")], one)[1]
    check("fhir-med: a subject key in two loaded studies is not guessed", not set(one.g.subjects(RDF.type, CT.DoseAdministration)) and any("2 loaded studies" in n for n in notes), notes)
    check("registry: auto-detects", [formats.detect(str(p)) for p in (irt, sd, med)] == ["irt", "sdtm", "fhir-med"], [formats.detect(str(p)) for p in (irt, sd, med)])

print(f"\n{'All dosing checks pass' if not failures else f'{len(failures)} failed: ' + ', '.join(failures)}")
sys.exit(1 if failures else 0)
