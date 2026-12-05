"""Level 3c: safety importers (SDTM AE/DV, FHIR R5 AdverseEvent, CDASH AE forms in ODM, safety database CSVs).
Expected results are written out here by hand, not taken from the loaders. Usage: python validation/test_safety.py
"""
import json, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "loaders"))
import ct_files as F
import pyshacl
from rdflib import Literal
from rdflib.namespace import RDF, XSD
from common import CT, Builder, iri
import fhir_ae, formats, odm_ae, safety_csv, sdtm

failures = []


def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not ok else ""))
    if not ok:
        failures.append(name)


def builder(study="T-1", subjects=("1001",)):
    b = Builder()
    st = b.node("Study", f"STUDY|{study}", studyId=study)
    site = b.node("Site", "SITE|S1", siteId="S1")
    pv = b.node("ProtocolVersion", f"PV|{study}|v1", versionId="v1")
    b.link(st, "hasProtocolVersion", pv)
    for k in subjects:
        s = b.node("StudySubject", f"SUBJ|{study}|{k}", studyId=study, subjectKey=k, subjectStatus=CT.SubjectCompleted)
        b.link(s, "inStudy", st); b.link(s, "enrolledAt", site); b.link(s, "assignedArm", b.node("Arm", f"ARM|{study}|A", oid="A"))
        c = b.node("InformedConsent", f"IC|{study}|{k}|v1", signedOn=__import__("datetime").date(1900, 1, 1))
        b.link(c, "consentOf", s); b.link(c, "consentedVersion", pv)
    return b


def facts(b, key):
    """A record's facts as {property: value or reference local name}; repeated links become a sorted list."""
    out = {}
    for p, o in b.g.predicate_objects(iri(key)):
        out.setdefault(str(p).split("#")[-1], []).append(str(o).split("#")[-1])
    return {k: v[0] if len(v) == 1 else sorted(v) for k, v in out.items() if k not in ("key", "sourceRef", "type", "experiencedBy", "deviationOf")}


def shapes_ok(b):
    g = b.g + F.load(F.ONTOLOGY, F.REFERENCE)
    g.add((CT.AsOf, CT.asOfDate, Literal("2026-11-27", datatype=XSD.date)))
    ok, _, text = pyshacl.validate(g, shacl_graph=F.load(F.SHAPES), inference="rdfs", advanced=True)
    return ok, [l.strip()[9:] for l in text.splitlines() if l.strip().startswith("Message:")]


with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    # 1. SDTM
    cols = ["STUDYID", "DOMAIN", "USUBJID", "AESEQ", "AESPID", "AETERM", "AEDECOD", "AESEV", "AESER", "AEREL", "AEOUT", "AEACN", "AESHOSP", "AESLIFE",
            "AESTDTC", "AEENDTC", "AETOXGR"]
    rows = [["T-1", "AE", "T-1-1001", 1, "E7", "passed out", "Syncope", "SEVERE", "Y", "PROBABLE", "RECOVERED/RESOLVED", "DRUG INTERRUPTED", "Y", "N",
             "2026-03-05T08:00", "2026-03-06", "3"],
            ["T-1", "AE", "T-1-1001", 2, "", "rash", "Rash", "MILD", "N", "MAYBE", "", "", "", "", "2026-03", "", ""],
            ["T-1", "AE", "T-1-9999", 1, "", "x", "X", "MILD", "N", "", "", "", "", "", "2026-03-01", "", ""]]
    (d / "ae.json").write_text(json.dumps({"datasetJSONCreationDateTime": "2026-01-01T00:00:00", "datasetJSONVersion": "1.1.0", "itemGroupOID": "IG.AE", "name": "AE",
        "label": "Adverse Events", "records": 3, "columns": [{"itemOID": c, "name": c, "label": c, "dataType": "string"} for c in cols], "rows": rows}))
    (d / "dv.csv").write_text("STUDYID,DOMAIN,USUBJID,DVSEQ,DVTERM,DVDECOD,DVCAT,DVSTDTC\nT-1,DV,T-1-1001,1,Wrong lab kit,DEV_PROCEDURE,MAJOR,2026-03-07\n"
                              "T-1,DV,T-1-1001,2,Other thing,Something else,MINOR,2026-03-08\n")
    b = builder()
    _, notes = sdtm.load([str(d / "ae.json"), str(d / "dv.csv")], b)
    check("sdtm: serious event", facts(b, "AE|T-1|1001|E7") == {
        "aeId": "E7", "verbatimTerm": "passed out", "preferredTerm": "Syncope", "startedOn": "2026-03-05", "endedOn": "2026-03-06", "serious": "true",
        "toxicityGrade": "3", "aeSeverity": "SevSevere", "causality": "CausProbable", "aeOutcome": "OutRecovered", "actionTaken": "ActInterrupted",
        "seriousnessCriterion": "SerHospitalization"}, facts(b, "AE|T-1|1001|E7"))
    check("sdtm: unknown causality and partial date are left out and reported", facts(b, "AE|T-1|1001|2") == {
        "aeId": "2", "verbatimTerm": "rash", "preferredTerm": "Rash", "serious": "false", "aeSeverity": "SevMild"}
        and any("MAYBE" in n for n in notes) and any("2026-03" in n and "partial" in n for n in notes), (facts(b, "AE|T-1|1001|2"), notes))
    check("sdtm: a subject that isn't loaded is skipped and reported", len(set(b.g.subjects(RDF.type, CT.AdverseEvent))) == 2 and any("9999" in n for n in notes))
    check("sdtm: DV class, category and fallback", facts(b, "DEV|T-1|1001-1") == {"text": "Wrong lab kit", "occurredOn": "2026-03-07",
          "deviationCategory": "DevProcedure", "deviationClass": "DevImportant"} and facts(b, "DEV|T-1|1001-2")["deviationCategory"] == "DevOther")
    before = set(b.g)
    sdtm.load([str(d / "ae.json"), str(d / "dv.csv")], b)
    check("sdtm: loading twice changes nothing", set(b.g) == before)

    # 2. safety database
    (d / "safety_cases.csv").write_text("study_id,subject_key,ae_id,aware_on,expected\nT-1,1001,E7,2026-03-06,N\nT-1,1001,E8,2026-03-06,Y\n")
    (d / "safety_reports.csv").write_text("study_id,report_id,subject_key,ae_id,recipient,report_type,submitted_on\nT-1,R1,1001,E7,SPONSOR,INITIAL,2026-03-07\n"
                                          "T-1,R2,1001,E7,POSTMAN,INITIAL,2026-03-07\n")
    _, notes = safety_csv.load(str(d), b)
    e = facts(b, "AE|T-1|1001|E7")
    check("safety db: awareness, expectedness and report", (e["awareOn"], e["expected"]) == ("2026-03-06", "false")
          and facts(b, "SR|T-1|R1")["reportRecipient"] == "RecipientSponsor" and facts(b, "SR|T-1|R1")["submittedOn"] == "2026-03-07")
    check("safety db: unknown event and recipient are skipped and reported", any("E8" in n for n in notes) and any("POSTMAN" in n for n in notes)
          and len(set(b.g.subjects(RDF.type, CT.SafetyReport))) == 1)
    ok, msgs = shapes_ok(b)
    check("sdtm + safety db: passes all structural shapes", ok, msgs)

    # 3. ODM CDASH form: log rows, an update, a removed item, configurable item names
    def row(key, **items):
        return f'<ItemGroupData ItemGroupOID="IG.AE" ItemGroupRepeatKey="{key}">' + "".join(
            f'<ItemData ItemOID="{k.replace("__", ".")}" TransactionType="{t}" Value="{v}"/>' for k, (t, v) in items.items()) + "</ItemGroupData>"
    I, U, X = "Insert", "Update", "Remove"
    body = (row(1, I__AETERM=(I, "dizzy"), I__AESTDAT=(I, "2026-03-05"), I__AESER=(I, "N"), I__AESEV=(I, "MILD"), I__AEREL=(I, "POSSIBLE"), I__AEENDAT=(I, "2026-03-09"))
            + row(2, I__AETERM=(I, "fall"), I__AESTDAT=(I, "2026-04-01"), I__AESER=(I, "Y"), I__AESHOSP=(I, "Y"), I__MYTOX=(I, "2"))
            + row(1, I__AESEV=(U, "MODERATE"), I__AEENDAT=(X, "")))
    (d / "odm.xml").write_text('<ODM xmlns="http://www.cdisc.org/ns/odm/v1.3" ODMVersion="1.3.2"><Study OID="S.1"><GlobalVariables><ProtocolName>T-1</ProtocolName>'
        '</GlobalVariables></Study><ClinicalData StudyOID="S.1" MetaDataVersionOID="v1"><SubjectData SubjectKey="1001"><StudyEventData StudyEventOID="SE.LOG">'
        f'<FormData FormOID="F.AE">{body}</FormData></StudyEventData></SubjectData></ClinicalData></ODM>')
    b = builder()
    odm_ae.load([str(d / "odm.xml")], b, item_map={"I.MYTOX": "AETOXGR"})
    check("odm-ae: log rows with update and removal", facts(b, "AE|T-1|1001|1") == {"aeId": "1", "verbatimTerm": "dizzy", "startedOn": "2026-03-05",
          "serious": "false", "aeSeverity": "SevModerate", "causality": "CausPossible"}, facts(b, "AE|T-1|1001|1"))
    check("odm-ae: second row, mapped item name", facts(b, "AE|T-1|1001|2") == {"aeId": "2", "verbatimTerm": "fall", "startedOn": "2026-04-01", "serious": "true",
          "seriousnessCriterion": "SerHospitalization", "toxicityGrade": "2"}, facts(b, "AE|T-1|1001|2"))

    # 4. FHIR: the IG's own example
    fx = ROOT / "fixtures" / "fhir-ae"
    b = builder("NCT1010101", ("ClinicalTrialSubject5",))
    fhir_ae.load([str(fx)], b)
    got = facts(b, "AE|NCT1010101|ClinicalTrialSubject5|ClinicalTrialSignificantAdverseEvent")
    check("fhir-ae: the IG's example (only criteria marked present)", got.get("seriousnessCriterion") == ["SerHospitalization", "SerIntervention", "SerLifeThreatening"]
          and (got["serious"], got["awareOn"], got["aeSeverity"], got["aeOutcome"], got["causality"]) ==
          ("true", "1905-08-23", "SevSevere", "OutRecovering", "CausRelated") and "eventCode" in got, got)
    ok, msgs = shapes_ok(b)
    check("fhir-ae: the IG's example passes all structural shapes", ok, msgs)

    # 5. registry
    check("registry: sdtm, fhir-ae, odm-ae, safety", {"sdtm", "fhir-ae", "odm-ae", "safety"} <= set(formats.importers()))
    check("registry: auto-detects each format", [formats.detect(str(x)) for x in (d / "ae.json", fx, d, ROOT / "fixtures" / "vulcan", d / "odm.xml")]
          == ["sdtm", "fhir-ae", "safety", "fhir", "odm"], [formats.detect(str(x)) for x in (d / "ae.json", fx, d, ROOT / "fixtures" / "vulcan", d / "odm.xml")])

print(f"\n{'All safety checks pass' if not failures else f'{len(failures)} failed: ' + ', '.join(failures)}")
sys.exit(1 if failures else 0)
