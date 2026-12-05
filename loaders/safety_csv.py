"""Load the safety database's case facts, which SDTM AE does not carry, from CSV exports in one folder:

  safety_cases.csv    study_id, subject_key, ae_id, aware_on, expected (Y/N/blank)
  safety_reports.csv  study_id, report_id, subject_key, ae_id, recipient (SPONSOR, REGULATOR, ETHICS), report_type (INITIAL, FOLLOW_UP), submitted_on

ae_id is the event's ID within the subject (SDTM AESPID). Rows for events that are not loaded are skipped and listed.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CT, Builder, iri, parse_date
from ctms_csv import rows
from rdflib.namespace import RDF
import safety

FILES = ("safety_cases.csv", "safety_reports.csv")


def load(folder, b=None):
    b, notes = b or Builder(), []

    def event(r):
        key = f"AE|{r['study_id']}|{r['subject_key']}|{r['ae_id']}"
        if (iri(key), RDF.type, CT.AdverseEvent) not in b.g:
            notes.append(f"{key}: adverse event not loaded, safety row skipped")
            return None
        return key
    for r in rows(folder, "safety_cases.csv"):
        key = event(r)
        if key:
            b.node("AdverseEvent", key, awareOn=parse_date(r.get("aware_on")))
            exp = safety.yes_no(r.get("expected"))
            if exp is not None:
                b.node("AdverseEvent", key, expected=exp)
    for r in rows(folder, "safety_reports.csv"):
        key = event(r)
        to = safety.coded(safety.RECIPIENT, r.get("recipient"), f"report {r['report_id']}", notes)
        if not key or to is None:
            continue
        s = b.node("SafetyReport", f"SR|{r['study_id']}|{r['report_id']}", source="safety_reports.csv", submittedOn=parse_date(r.get("submitted_on")))
        b.link(s, "reportOf", iri(key))
        b.g.set((s, CT.reportRecipient, to))
        typ = safety.coded(safety.REPORT_TYPE, r.get("report_type"), f"report {r['report_id']}", notes)
        if typ is not None:
            b.g.set((s, CT.reportType, typ))
    return b, notes
