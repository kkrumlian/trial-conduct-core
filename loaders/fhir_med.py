"""Load FHIR MedicationAdministration resources (R5; R4 names for the date and the medication also accepted) into Trial Conduct.

  identifier[0].value, else id                      -> doseId
  status completed, in-progress, stopped / not-done -> given / not given (others are skipped and reported)
  statusReason                                      -> doseReason
  medication.concept (R5), medicationCodeableConcept (R4): a coding's code, display or the text -> productGiven
  occurencePeriod / occurenceDateTime (R5 spells it with one r), effectivePeriod / effectiveDateTime (R4) -> doseStartOn, doseEndOn
  dosage.dose                                       -> doseAmount, doseUnit
The resource has no study element. The study is a ResearchStudy in supportingInformation if there is one, else the one
loaded study that has the subject. Kits are not mapped (no standard element carries a kit number).
"""
import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CT, Builder, iri
from vulcan_soa import resources
from fhir_ae import ids
from safety import subject_iri
from rdflib.namespace import RDF
import dosing

GIVEN, NOT_GIVEN = {"completed", "in-progress", "stopped"}, {"not-done"}


def load(paths, b=None, study_id=None):
    b, notes, n = b or Builder(), [], 0
    loaded = sorted(str(b.g.value(s, CT.studyId)) for s in b.g.subjects(RDF.type, CT.Study))
    for r, f in resources(paths):
        if r.get("resourceType") != "MedicationAdministration":
            continue
        src = f"{os.path.basename(f)}#MedicationAdministration/{r.get('id')}"
        if r.get("status") not in GIVEN | NOT_GIVEN:
            notes.append(f"{src}: skipped, status {r.get('status')!r}")
            continue
        refs = [x for s in r.get("supportingInformation", []) if s.get("type") == "ResearchStudy" or (s.get("reference") or "").startswith("ResearchStudy/") for x in ids(s)]
        subj = ids(r.get("subject"))
        places = [(st, x) for st in ([study_id] if study_id else [x for x in refs if x in loaded] or loaded) for x in subj if subject_iri(b, st, x)[0] is not None]
        if len({st for st, _ in places}) != 1:
            notes.append(f"{src}: skipped, the subject is in {len({st for st, _ in places})} loaded studies")
            continue
        study, who = places[0]
        when = next((r[k] for k in ("occurencePeriod", "effectivePeriod") if k in r), {})
        day = next((r[k] for k in ("occurenceDateTime", "effectiveDateTime") if k in r), None)
        cc = (r.get("medication") or {}).get("concept") or r.get("medicationCodeableConcept") or {}
        names = [v for c in cc.get("coding", []) for v in (c.get("code"), c.get("display")) if v] + ([cc["text"]] if cc.get("text") else [])
        trt = next((x for x in names if dosing.product(b, study, x) is not None), names[0] if names else "")
        qty = (r.get("dosage") or {}).get("dose") or {}
        reason = next((c.get("text") or next((k.get("display") or k.get("code") for k in c.get("coding", [])), "") for c in r.get("statusReason") or []), "") if isinstance(
            r.get("statusReason"), list) else ""
        rec = {"USUBJID": who, "EXSPID": next((i["value"] for i in r.get("identifier", []) if i.get("value")), None) or r.get("id"), "EXTRT": trt,
               "EXDOSE": qty.get("value"), "EXDOSU": qty.get("unit") or qty.get("code"), "EXSTDTC": when.get("start") or day,
               "EXENDTC": when.get("end") or day, "EXOCCUR": "N" if r["status"] in NOT_GIVEN else "Y", "EXADJ": reason}
        n += dosing.dose(b, study, rec, src, notes) is not None
    notes.append(f"{n} FHIR medication administrations loaded")
    return b, notes
