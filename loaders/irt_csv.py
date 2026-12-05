"""Load study drug facts from IRT (randomization and trial supply) CSV exports in one folder, all optional:

  products.csv       study_id, product_code, product_name
  regimens.csv       study_id, version_id, arm_oid, product_code, planned_dose, dose_unit, units_per_day, min_compliance_pct, max_compliance_pct
  kits.csv           study_id, kit_number, product_code, site_id, lot_number, expires_on, quarantined_on, released_on
  kit_movements.csv  study_id, record_id, kit_number, type (RECEIVED, DISPENSED, RETURNED, LOST, DESTROYED), subject_key, recorded_on, units

Treatment codes reveal the blind: load these files only into a database whose users may be unblinded.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CT, Builder, iri, parse_date
from ctms_csv import rows
from rdflib.namespace import RDF
import dosing

FILES = ("products.csv", "regimens.csv", "kits.csv", "kit_movements.csv")


def load(folder, b=None):
    b, notes = b or Builder(), []
    num = lambda r, k, kind=int: dosing.number(r.get(k), f"regimen {r.get('arm_oid')}/{r.get('product_code')} {k}", notes, kind)
    for r in rows(folder, "products.csv"):
        b.node("InvestigationalProduct", f"IP|{r['study_id']}|{r['product_code']}", source="products.csv", productCode=r["product_code"], name=r.get("product_name"))
    for r in rows(folder, "regimens.csv"):
        sid = r["study_id"]
        g = b.node("DosingRegimen", f"REG|{sid}|{r['version_id']}|{r['arm_oid']}|{r['product_code']}", source="regimens.csv", plannedDose=num(r, "planned_dose", float),
                   doseUnit=r.get("dose_unit"), unitsPerDay=num(r, "units_per_day"), minCompliancePercent=num(r, "min_compliance_pct"),
                   maxCompliancePercent=num(r, "max_compliance_pct"))
        b.link(g, "regimenForArm", iri(f"ARM|{sid}|{r['arm_oid']}"))
        b.link(g, "regimenInVersion", iri(f"PV|{sid}|{r['version_id']}"))
        b.link(g, "regimenProduct", iri(f"IP|{sid}|{r['product_code']}"))
    for r in rows(folder, "kits.csv"):
        sid = r["study_id"]
        k = b.node("DrugKit", f"KIT|{sid}|{r['kit_number']}", source="kits.csv", kitNumber=r["kit_number"], lotNumber=r.get("lot_number"),
                   expiresOn=parse_date(r.get("expires_on")), quarantinedOn=parse_date(r.get("quarantined_on")), releasedOn=parse_date(r.get("released_on")))
        p = iri(f"IP|{sid}|{r['product_code']}")
        if (p, RDF.type, CT.InvestigationalProduct) in b.g:
            b.link(k, "kitProduct", p)
        else:
            notes.append(f"kit {r['kit_number']}: product {r['product_code']!r} is not loaded, link left out")
        b.link(k, "heldAt", iri(f"SITE|{r['site_id']}") if r.get("site_id") else None)
    n = 0
    for r in rows(folder, "kit_movements.csv"):
        n += dosing.movement(b, r["study_id"], r["record_id"], r["kit_number"], r["type"], r.get("subject_key"), r.get("recorded_on"), r.get("units"),
                             "kit_movements.csv", notes) is not None
    notes.append(f"{n} kit movements loaded")
    return b, notes
