"""Load FHIR R5 AdverseEvent resources (HL7 Adverse Event Clinical Research IG 1.0.1) into Trial Conduct.

  identifier[0].value, else id           -> aeId              study[].identifier / reference / display -> the study
  subject (identifier or reference id)   -> the subject       code.text / coding -> verbatimTerm / preferredTerm, eventCode
  occurrencePeriod, occurrenceDateTime   -> startedOn, endedOn
  detected                               -> awareOn           expectedInResearchStudy -> expected
  seriousness, seriousness-criteria ext. -> serious, seriousnessCriterion (criterionPresent = true only)
  ae-severity, ae-grade extensions       -> aeSeverity, toxicityGrade
  outcome[0]                             -> aeOutcome         suspectEntity.causality.entityRelatedness -> causality
Not mapped: action taken with study drug (the IG has only free-form mitigatingAction references), resultingEffect,
contributing factors, bodySite. Resources with status entered-in-error or actuality other than actual are skipped.
"""
import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CT, Builder, iri
from vulcan_soa import ref_id, resources
from rdflib.namespace import RDF
import safety

IG = "http://hl7.org/fhir/uv/ae-research-ig/StructureDefinition/"


def ext(r, name):
    return [e for e in r.get("extension", []) if e.get("url") == IG + name]


def codings(cc):
    return (cc or {}).get("coding", [])


def match(cc, table, what, notes):
    """The source value that has an entry in table: a coding's code or display, or the text."""
    vals = [v for c in codings(cc) for v in (c.get("code"), c.get("display")) if v] + ([cc["text"]] if cc and cc.get("text") else [])
    for v in vals:
        if v.upper() in table:
            return v
        if v.upper().replace("-", " ").replace("_", " ") in table:
            return v.upper().replace("-", " ").replace("_", " ")
    if vals:
        notes.append(f"{what}: no Trial Conduct code for {vals}, left out")
    return None


def ids(ref):
    """Identifiers a Reference offers, most specific first."""
    ref = ref or {}
    return [x for x in ((ref.get("identifier") or {}).get("value"), ref_id(ref.get("reference")), ref.get("display")) if x]


def load(paths, b=None, study_id=None):
    b, notes, n = b or Builder(), [], 0
    for r, f in resources(paths):
        if r.get("resourceType") != "AdverseEvent":
            continue
        src = f"{os.path.basename(f)}#AdverseEvent/{r.get('id')}"
        if r.get("status") == "entered-in-error" or r.get("actuality", "actual") != "actual":
            notes.append(f"{src}: skipped ({r.get('status')}, {r.get('actuality')})")
            continue
        studies = [x for s in (r.get("study") if isinstance(r.get("study"), list) else [r.get("study")]) for x in ids(s)]
        study = study_id or next((x for x in studies if (iri(f"STUDY|{x}"), RDF.type, CT.Study) in b.g), studies[0] if studies else None)
        if not study:
            notes.append(f"{src}: skipped, no study")
            continue
        period = r.get("occurrencePeriod") or {}
        cc = r.get("code") or {}
        display = next((c["display"] for c in codings(cc) if c.get("display")), None)
        serious = next((c.get("code") for c in codings(r.get("seriousness"))), None)
        outcome = r.get("outcome") or []
        caus = next(((s.get("causality") or {}).get("entityRelatedness") for s in r.get("suspectEntity", []) if s.get("causality")), None)
        subj_ids = ids(r.get("subject"))
        grade_cc = next((e.get("valueCodeableConcept") for e in ext(r, "ae-grade")), None)
        grade = "".join(ch for c in codings(grade_cc) for ch in (c.get("display") or c.get("code") or "") if ch.isdigit())[:1]
        rec = {"AESPID": next((i["value"] for i in r.get("identifier", []) if i.get("value")), None) or r.get("id"),
               "AETERM": cc.get("text") or display, "AEDECOD": display, "AESTDTC": period.get("start") or r.get("occurrenceDateTime"),
               "AEENDTC": period.get("end"), "AWAREDTC": r.get("detected"), "AETOXGR": grade,
               "AESER": {"serious": "Y", "non-serious": "N"}.get(serious, ""),
               "EXPECTED": {True: "Y", False: "N"}.get(r.get("expectedInResearchStudy"), ""),
               "AESEV": match(next((e.get("valueCodeableConcept") for e in ext(r, "ae-severity")), None), safety.SEVERITY, src, notes),
               "AEOUT": match(outcome[0] if isinstance(outcome, list) and outcome else outcome or None, safety.OUTCOME, src, notes),
               "AEREL": match(caus, safety.CAUSALITY, src, notes)}
        subj = next((x for x in subj_ids if safety.subject_iri(b, study, x)[0] is not None), subj_ids[0] if subj_ids else None)
        e = safety.adverse_event(b, study, {**rec, "USUBJID": subj}, src, notes)
        if e is None:
            continue
        n += 1
        for x in ext(r, "seriousness-criteria"):
            parts = {p.get("url"): p for p in x.get("extension", [])}
            if (parts.get("criterionPresent") or {}).get("valueBoolean") is not True:
                continue
            hit = match((parts.get("criterionCode") or {}).get("valueCodeableConcept"), safety.CRITERIA_NCI, src, notes)
            if hit:
                b.link(e, "seriousnessCriterion", CT[safety.CRITERIA_NCI[hit.upper()]])
        for c in codings(cc):
            if c.get("system") and c.get("code"):
                b.link(e, "eventCode", b.node("Code", f"CODE|{c['system']}|{c['code']}", codeSystem=c["system"], codeValue=c["code"]))
    notes.append(f"{n} FHIR adverse events loaded")
    return b, notes
