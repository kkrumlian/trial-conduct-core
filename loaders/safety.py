"""Shared mapping of adverse event and deviation records into Trial Conduct, used by the SDTM, ODM (CDASH) and FHIR loaders.

A record is a dict keyed by SDTM variable name. Values are matched to reference codes case-insensitively, by CDISC
submission value, decode or NCI Thesaurus code. A value no code matches is reported in the notes and left out, so
nothing is guessed. Keys: AE|study|subject|aeId, SR|study|reportId.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CT, Builder, iri, parse_date
from rdflib.namespace import RDF

SEVERITY = {"MILD": "SevMild", "MODERATE": "SevModerate", "SEVERE": "SevSevere"}
CRITERIA = {"AESDTH": "SerDeath", "AESLIFE": "SerLifeThreatening", "AESHOSP": "SerHospitalization", "AESDISAB": "SerDisability",
            "AESCONG": "SerCongenital", "AESMIE": "SerMedImportant", "AESINTV": "SerIntervention"}
CRITERIA_NCI = {"C48275": "SerDeath", "C84266": "SerLifeThreatening", "C83052": "SerHospitalization", "C11338": "SerDisability",
                "C83117": "SerCongenital", "C82521": "SerMedImportant", "C201939": "SerIntervention"}
CAUSALITY = {"NOT RELATED": "CausNotRelated", "UNRELATED": "CausNotRelated", "NONE": "CausNotRelated", "N": "CausNotRelated",
             "UNLIKELY": "CausUnlikely", "UNLIKELY RELATED": "CausUnlikely", "REMOTE": "CausUnlikely",
             "POSSIBLE": "CausPossible", "POSSIBLY RELATED": "CausPossible", "PROBABLE": "CausProbable", "PROBABLY RELATED": "CausProbable",
             "DEFINITE": "CausDefinite", "DEFINITELY RELATED": "CausDefinite", "RELATED": "CausRelated", "Y": "CausRelated", "C53260": "CausRelated"}
OUTCOME = {"RECOVERED/RESOLVED": "OutRecovered", "RECOVERED": "OutRecovered", "RESOLVED": "OutRecovered", "C49498": "OutRecovered",
           "RECOVERED/RESOLVED WITH SEQUELAE": "OutSequelae", "C49495": "OutSequelae",
           "RECOVERING/RESOLVING": "OutRecovering", "RECOVERING": "OutRecovering", "C49496": "OutRecovering",
           "NOT RECOVERED/NOT RESOLVED": "OutNotRecovered", "NOT RECOVERED": "OutNotRecovered", "ONGOING": "OutNotRecovered", "C49494": "OutNotRecovered",
           "FATAL": "OutFatal", "C48275": "OutFatal", "UNKNOWN": "OutUnknown", "C17998": "OutUnknown"}
ACTION = {"DOSE NOT CHANGED": "ActNotChanged", "DOSE REDUCED": "ActReduced", "DOSE INCREASED": "ActIncreased",
          "DRUG INTERRUPTED": "ActInterrupted", "DRUG WITHDRAWN": "ActWithdrawn", "NOT APPLICABLE": "ActNotApplicable", "UNKNOWN": "ActUnknown"}
RECIPIENT = {"SPONSOR": "RecipientSponsor", "REGULATOR": "RecipientRegulator", "ETHICS": "RecipientEthics", "IRB": "RecipientEthics"}
REPORT_TYPE = {"INITIAL": "ReportInitial", "FOLLOW_UP": "ReportFollowUp", "FOLLOW-UP": "ReportFollowUp"}
DEV_CLASS = {"IMPORTANT": "DevImportant", "MAJOR": "DevImportant", "NOT_IMPORTANT": "DevNotImportant", "NOT IMPORTANT": "DevNotImportant",
             "MINOR": "DevNotImportant"}
DEV_CATEGORY = {"DEV_VISIT_WINDOW": "DevVisitWindow", "DEV_MISSED_VISIT": "DevMissedVisit", "DEV_CONSENT": "DevConsent",
                "DEV_ELIGIBILITY": "DevEligibility", "DEV_PROCEDURE": "DevProcedure", "DEV_SAFETY_REPORTING": "DevSafetyReporting", "DEV_STUDY_DRUG": "DevStudyDrug",
                "DEV_OTHER": "DevOther"}
YES, NO = {"Y", "YES", "TRUE", "1"}, {"N", "NO", "FALSE", "0"}


def text(v):
    return "" if v is None else str(v).strip()


def yes_no(v):
    u = text(v).upper()
    return True if u in YES else False if u in NO else None


def coded(table, v, what, notes):
    u = text(v).upper()
    if not u:
        return None
    if u in table:
        return CT[table[u]]
    notes.append(f"{what}: no Trial Conduct code for {text(v)!r}, left out")
    return None


def subject_iri(b, study, *candidates):
    """The already-loaded subject matching one of the identifiers; USUBJID may carry a '<study>-' prefix. None if unknown."""
    for c in filter(None, map(text, candidates)):
        for key in (c, c[len(study) + 1:] if c.startswith(study + "-") else None):
            if key:
                s = iri(f"SUBJ|{study}|{key}")
                if (s, RDF.type, CT.StudySubject) in b.g:
                    return s, key
    return None, None


def date_of(v, what, notes):
    d = parse_date(text(v))
    if d is None and text(v):
        notes.append(f"{what}: partial date {text(v)!r} left out")
    return d


def adverse_event(b, study, rec, source, notes):
    """One AE record (SDTM variable names) -> ct:AdverseEvent. Returns its IRI, or None if it can't be placed."""
    subj, key = subject_iri(b, study, rec.get("USUBJID"), rec.get("SUBJID"))
    aid = text(rec.get("AESPID")) or text(rec.get("AESEQ"))
    if subj is None or not aid:
        notes.append(f"{source}: adverse event skipped, " + ("no AESPID or AESEQ" if subj is not None else f"subject {text(rec.get('USUBJID'))!r} is not loaded"))
        return None
    w = f"AE {key}/{aid}"
    grade = text(rec.get("AETOXGR"))
    e = b.node("AdverseEvent", f"AE|{study}|{key}|{aid}", source=source, aeId=aid, verbatimTerm=text(rec.get("AETERM")),
               preferredTerm=text(rec.get("AEDECOD")), bodySystem=text(rec.get("AEBODSYS")),
               startedOn=date_of(rec.get("AESTDTC"), w + " start", notes), endedOn=date_of(rec.get("AEENDTC"), w + " end", notes),
               awareOn=date_of(rec.get("AWAREDTC"), w + " awareness", notes), toxicityGrade=int(grade) if grade in "12345" and grade else None)
    for prop, v in (("serious", yes_no(rec.get("AESER"))), ("expected", yes_no(rec.get("EXPECTED")))):
        if v is not None:
            b.node("AdverseEvent", f"AE|{study}|{key}|{aid}", **{prop: v})
    b.link(e, "experiencedBy", subj)
    for prop, table, var in (("aeSeverity", SEVERITY, "AESEV"), ("causality", CAUSALITY, "AEREL"), ("aeOutcome", OUTCOME, "AEOUT"), ("actionTaken", ACTION, "AEACN")):
        o = coded(table, rec.get(var), f"{w} {var}", notes)
        if o is not None:
            b.g.set((e, CT[prop], o))
    for var, c in CRITERIA.items():
        if yes_no(rec.get(var)):
            b.link(e, "seriousnessCriterion", CT[c])
    return e


def deviation(b, study, rec, source, notes):
    """One SDTM DV record -> ct:ProtocolDeviation (DVCAT is the class; DVDECOD the category when it is a Trial Conduct code)."""
    subj, key = subject_iri(b, study, rec.get("USUBJID"), rec.get("SUBJID"))
    did = text(rec.get("DVSPID")) or (f"{key}-{text(rec.get('DVSEQ'))}" if text(rec.get("DVSEQ")) else "")
    if subj is None or not did:
        notes.append(f"{source}: deviation skipped, " + ("no DVSPID or DVSEQ" if subj is not None else f"subject {text(rec.get('USUBJID'))!r} is not loaded"))
        return None
    cat = DEV_CATEGORY.get(text(rec.get("DVDECOD")).upper())
    if cat is None:
        notes.append(f"DV {did}: category {text(rec.get('DVDECOD'))!r} loaded as DEV_OTHER")
    d = b.node("ProtocolDeviation", f"DEV|{study}|{did}", source=source, text=text(rec.get("DVTERM")),
               occurredOn=date_of(rec.get("DVSTDTC"), f"DV {did}", notes))
    b.g.set((d, CT.deviationCategory, CT[cat or "DevOther"]))
    cls = coded(DEV_CLASS, rec.get("DVCAT"), f"DV {did} DVCAT", notes)
    if cls is not None:
        b.g.set((d, CT.deviationClass, cls))
    b.link(d, "deviationOf", subj)
    return d
