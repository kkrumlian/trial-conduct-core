"""Load the study-management facts that ODM doesn't carry, from CSV exports (CTMS / IRT / EDC reports).

Files (all optional, in one folder):
  protocol_versions.csv  study_id, version_id, effective_from, supersedes
  visit_epochs.csv       study_id, version_id, visit_oid, epoch_oid, epoch_name, epoch_type, arm_oids (';'-separated, blank = all)
  arms.csv               study_id, arm_oid, arm_name
  subjects.csv           study_id, subject_key, site_id, arm_oid, status, screened_on, withdrawn_on
  consents.csv           study_id, subject_key, version_id, signed_on
  deviations.csv         study_id, deviation_id, subject_key, category, visit_oid, visit_repeat, reported_on, text
                         optional: classification (IMPORTANT, NOT_IMPORTANT), occurred_on, resolved_on, corrective_action, ae_id,
                         dose_id, kit_number
                         (visit_repeat blank = about the planned visit, e.g. a missed visit)
  queries.csv            study_id, query_id, subject_key, visit_oid, visit_repeat, form_oid, item_group_oid,
                         item_group_repeat, item_oid, status, opened_on, closed_on, text
Statuses and categories use the reference codes (SCREENING, SCREEN_FAILED, ENROLLED, COMPLETED, WITHDRAWN;
DEV_VISIT_WINDOW, DEV_MISSED_VISIT, ...; QUERY_OPEN, QUERY_ANSWERED, QUERY_CLOSED).
"""
import csv, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CT, Builder, iri, parse_date

STATUS = {"SCREENING": "SubjectScreening", "SCREEN_FAILED": "SubjectScreenFailed", "ENROLLED": "SubjectEnrolled",
          "COMPLETED": "SubjectCompleted", "WITHDRAWN": "SubjectWithdrawn"}
DEV = {"DEV_VISIT_WINDOW": "DevVisitWindow", "DEV_MISSED_VISIT": "DevMissedVisit", "DEV_CONSENT": "DevConsent",
       "DEV_ELIGIBILITY": "DevEligibility", "DEV_PROCEDURE": "DevProcedure", "DEV_SAFETY_REPORTING": "DevSafetyReporting", "DEV_STUDY_DRUG": "DevStudyDrug",
       "DEV_OTHER": "DevOther"}
DEV_CLASS = {"IMPORTANT": "DevImportant", "NOT_IMPORTANT": "DevNotImportant"}
QSTAT = {"QUERY_OPEN": "QueryOpen", "QUERY_ANSWERED": "QueryAnswered", "QUERY_CLOSED": "QueryClosed"}
EPOCH = {"SCREENING": "EpochScreening", "RUN_IN": "EpochRunIn", "TREATMENT": "EpochTreatment", "FOLLOW_UP": "EpochFollowUp"}


def rows(folder, name):
    p = os.path.join(folder, name)
    return list(csv.DictReader(open(p))) if os.path.exists(p) else []


def load(folder, b=None):
    b = b or Builder()
    n = {}
    for r in rows(folder, "protocol_versions.csv"):
        sid, ver = r["study_id"], r["version_id"]
        pv = b.node("ProtocolVersion", f"PV|{sid}|{ver}", versionId=ver, effectiveFrom=parse_date(r.get("effective_from")))
        b.link(iri(f"STUDY|{sid}"), "hasProtocolVersion", pv)
        if r.get("supersedes"):
            b.link(pv, "supersedes", iri(f"PV|{sid}|{r['supersedes']}"))
    for r in rows(folder, "arms.csv"):
        b.link(iri(f"STUDY|{r['study_id']}"), "hasArm", b.node("Arm", f"ARM|{r['study_id']}|{r['arm_oid']}", oid=r["arm_oid"], name=r.get("arm_name")))
    for r in rows(folder, "visit_epochs.csv"):
        sid = r["study_id"]
        ep = b.node("Epoch", f"EP|{sid}|{r['epoch_oid']}", oid=r["epoch_oid"], name=r.get("epoch_name"),
                    epochType=CT[EPOCH[r["epoch_type"]]] if r.get("epoch_type") in EPOCH else None)
        b.link(iri(f"STUDY|{sid}"), "hasEpoch", ep)
        v = iri(f"VIS|{sid}|{r['version_id']}|{r['visit_oid']}")
        b.link(v, "inEpoch", ep)
        for arm in filter(None, (r.get("arm_oids") or "").split(";")):
            b.link(v, "forArm", iri(f"ARM|{sid}|{arm}"))
    for r in rows(folder, "subjects.csv"):
        sid, key = r["study_id"], r["subject_key"]
        s = b.node("StudySubject", f"SUBJ|{sid}|{key}", source="subjects.csv", studyId=sid, subjectKey=key,
                   subjectStatus=CT[STATUS[r["status"]]], screenedOn=parse_date(r.get("screened_on")),
                   withdrawnOn=parse_date(r.get("withdrawn_on")))
        b.link(s, "inStudy", iri(f"STUDY|{sid}"))
        b.link(s, "enrolledAt", iri(f"SITE|{r['site_id']}") if r.get("site_id") else None)
        b.link(s, "assignedArm", iri(f"ARM|{sid}|{r['arm_oid']}") if r.get("arm_oid") else None)
    for r in rows(folder, "consents.csv"):
        sid, key, ver = r["study_id"], r["subject_key"], r["version_id"]
        c = b.node("InformedConsent", f"IC|{sid}|{key}|{ver}", source="consents.csv", signedOn=parse_date(r["signed_on"]))
        b.link(c, "consentOf", iri(f"SUBJ|{sid}|{key}"))
        b.link(c, "consentedVersion", iri(f"PV|{sid}|{ver}"))
    # deviations and queries point at visits/values by their source identifiers; resolve to the planned visit of the
    # subject's occurrence when one exists, otherwise to the visit in the latest version that defines that OID
    visit_versions = {}
    from rdflib.namespace import RDF
    for v in sorted(b.g.subjects(RDF.type, CT.PlannedVisit)):
        visit_versions.setdefault(str(b.g.value(v, CT.oid)), []).append(v)
    for r in rows(folder, "deviations.csv"):
        sid, key = r["study_id"], r["subject_key"]
        d = b.node("ProtocolDeviation", f"DEV|{sid}|{r['deviation_id']}", source="deviations.csv",
                   deviationCategory=CT[DEV[r["category"]]], reportedOn=parse_date(r.get("reported_on")), text=r.get("text"),
                   occurredOn=parse_date(r.get("occurred_on")), resolvedOn=parse_date(r.get("resolved_on")), correctiveAction=r.get("corrective_action"),
                   deviationClass=CT[DEV_CLASS[r["classification"]]] if r.get("classification") else None)
        b.link(d, "deviationOf", iri(f"SUBJ|{sid}|{key}"))
        if r.get("ae_id"):
            b.link(d, "relatedAdverseEvent", iri(f"AE|{sid}|{key}|{r['ae_id']}"))
        if r.get("dose_id"):
            b.link(d, "relatedDose", iri(f"DOSE|{sid}|{key}|{r['dose_id']}"))
        if r.get("kit_number"):
            b.link(d, "relatedKit", iri(f"KIT|{sid}|{r['kit_number']}"))
        if r.get("visit_oid") and r.get("visit_repeat"):
            b.link(d, "relatedVisit", iri(f"VO|{sid}|{key}|{r['visit_oid']}|{r['visit_repeat']}"))
        elif r.get("visit_oid"):
            for v in visit_versions.get(r["visit_oid"], [])[:1] or [None]:
                b.link(d, "relatedPlannedVisit", v)
    for r in rows(folder, "queries.csv"):
        sid, key = r["study_id"], r["subject_key"]
        q = b.node("DataQuery", f"Q|{sid}|{r['query_id']}", source="queries.csv", queryStatus=CT[QSTAT[r["status"]]],
                   openedOn=parse_date(r["opened_on"]), closedOn=parse_date(r.get("closed_on")), text=r.get("text"))
        ivkey = (f"IV|{sid}|{key}|{r['visit_oid']}|{r['visit_repeat']}|{r['form_oid']}|{r['item_group_oid']}|"
                 f"{r.get('item_group_repeat') or '1'}|{r['item_oid']}")
        b.link(q, "raisedOn", iri(ivkey))
    return b
