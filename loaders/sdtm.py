"""Load CDISC SDTM datasets into Trial Conduct: AE (adverse events), DV (protocol deviations), EX and EC
(doses) and DA (drug accountability).

Reads CDISC Dataset-JSON 1.1 (one dataset per file) and CSV with SDTM variable names as the header (domain from the
DOMAIN column, else the file name). SAS transport (.xpt) is not read: convert it to Dataset-JSON first.
Subjects must already be loaded (from ODM or CTMS); records for unknown subjects are skipped and listed in the notes.
The variables read are listed in validation/safety-coverage.md. SDTM AE has no variable for the date the site became
aware or for expectedness; those come from the safety database export (loaders/safety_csv.py).
"""
import csv, json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import Builder
import dosing, safety

DOMAINS = {"AE": safety.adverse_event, "DV": safety.deviation, "EX": dosing.dose, "DA": dosing.accountability,
           "EC": lambda b, study, rec, source, notes: dosing.dose(b, study, rec, source, notes, prefix="EC")}


def read(path):
    """(domain, study OID or None, [record dicts]) for a Dataset-JSON or CSV file."""
    stem = os.path.splitext(os.path.basename(path))[0].upper()
    if str(path).lower().endswith(".csv"):
        with open(path, newline="") as fh:
            rows = [{(k or "").strip().upper(): v for k, v in r.items()} for r in csv.DictReader(fh)]
        return (rows[0].get("DOMAIN") if rows and rows[0].get("DOMAIN") else stem), None, rows
    doc = json.load(open(path))
    if "datasetJSONVersion" not in doc:
        raise ValueError(f"{path} is not CDISC Dataset-JSON")
    names = [c["name"].upper() for c in doc["columns"]]
    return doc["name"].upper(), doc.get("studyOID"), [dict(zip(names, r)) for r in doc.get("rows") or []]


def sniff(path):
    p = str(path).lower()
    if not os.path.isfile(path):
        return False
    with open(path, errors="ignore") as fh:
        head = fh.read(4096)
    if p.endswith(".json"):
        return '"datasetJSONVersion"' in head
    return p.endswith(".csv") and {"USUBJID", "STUDYID"} <= {x.strip().strip('"').upper() for x in head.split("\n")[0].split(",")}


def load(paths, b=None, study_id=None):
    b, notes = b or Builder(), []
    for path in paths:
        dom, oid, rows = read(path)
        fn = DOMAINS.get(str(dom).upper())
        if fn is None:
            notes.append(f"{os.path.basename(path)}: domain {dom} is not loaded (only {', '.join(DOMAINS)})")
            continue
        n = 0
        for r in rows:
            study = study_id or safety.text(r.get("STUDYID")) or oid
            n += fn(b, study, r, f"{os.path.basename(path)}#{safety.text(r.get('USUBJID'))}", notes) is not None
        notes.append(f"{os.path.basename(path)}: {n} of {len(rows)} {dom} records loaded")
    return b, notes
