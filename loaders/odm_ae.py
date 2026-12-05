"""Load adverse events from an ODM adverse event form that uses CDASH item names.

The ODM loader already keeps the AE form's raw item values, if it is collected on a visit. This step reads the same
files and turns each AE log row into a ct:AdverseEvent. A row is an ItemGroupData with an AETERM item. Item OIDs are
matched on their last dotted part (I.AE.AETERM -> AETERM), or by `item_map` {item OID: CDASH name}. Later values
(Update transactions) replace earlier ones; a Removed item is cleared.
"""
import os, sys
import xml.etree.ElementTree as ET
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import Builder
from odm import OdmLoader, kid, kids, ln
import safety

CDASH = {"AESTDAT": "AESTDTC", "AEENDAT": "AEENDTC", "AENO": "AESPID", "AEAWDAT": "AWAREDTC"}


def load(paths, b=None, study_id=None, item_map=None):
    b, notes, n = b or Builder(), [], 0
    names, item_map = {}, item_map or {}
    roots = [(p, ET.parse(p).getroot()) for p in paths]
    for _, root in roots:                                   # Study OID -> protocol name, as the ODM loader does
        for st in kids(root, "Study"):
            pn = kid(kid(st, "GlobalVariables"), "ProtocolName")
            names[st.get("OID")] = (st.get("ProtocolName") or (pn.text if pn is not None else None) or st.get("OID")).strip()
    for path, root in roots:
        rows = {}                                           # (study, subject, event, form repeat..., row) -> record, across transactions
        for cd in kids(root, "ClinicalData"):
            study = study_id or names.get(cd.get("StudyOID"), cd.get("StudyOID"))
            for sd in kids(cd, "SubjectData"):
                def walk(el, at):
                    for c in el:
                        t = ln(c)
                        if t in ("StudyEventData", "FormData", "ItemGroupData"):
                            rep = c.get(f"{t[:-4]}RepeatKey") or "1"
                            walk(c, at + ((c.get(f"{t[:-4]}OID"), rep),))
                        elif t == "ItemData":
                            var = item_map.get(c.get("ItemOID")) or c.get("ItemOID").split(".")[-1].upper()
                            rec = rows.setdefault((study, sd.get("SubjectKey"), at), {})
                            rec[CDASH.get(var, var)] = None if c.get("TransactionType") == "Remove" else OdmLoader.value_of(c)
                walk(sd, ())
        for (study, key, at), rec in rows.items():
            if not safety.text(rec.get("AETERM")):
                continue
            rec["USUBJID"] = key
            if not safety.text(rec.get("AESPID")):          # position in the log: the last repeat key that isn't 1, else 1
                rec["AESPID"] = next((r for _, r in reversed(at) if r != "1"), "1")
            n += safety.adverse_event(b, study, rec, f"{os.path.basename(path)}#{key}", notes) is not None
    notes.append(f"{n} adverse events from ODM AE forms")
    return b, notes
