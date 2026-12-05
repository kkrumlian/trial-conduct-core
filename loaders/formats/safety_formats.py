"""Safety formats: CDISC SDTM AE/DV, FHIR R5 AdverseEvent, CDASH adverse event forms in ODM, safety database CSVs.
They load after subjects exist (ODM, CTMS), and the safety database after the events it refers to."""
import os
from .base import Importer, register, STAGE_OPERATIONS
from .builtin import _expand, _head

STAGE_EVENTS, STAGE_SAFETY_DB = STAGE_OPERATIONS + 10, STAGE_OPERATIONS + 20


def _files(paths, ext):
    out = []
    for p in _expand(paths):
        out += sorted(os.path.join(p, f) for f in os.listdir(p) if f.lower().endswith(ext)) if os.path.isdir(p) else [p]
    return out


@register
class Sdtm(Importer):
    name, title, stage = "sdtm", "CDISC SDTM AE, DV, EX, EC and DA (Dataset-JSON 1.1 or CSV)", STAGE_EVENTS

    def sniff(self, path):
        import sdtm
        files = _files([path], (".json", ".csv")) if os.path.isdir(path) else [path]
        return bool(files) and all(sdtm.sniff(f) for f in files[:3])

    def load(self, paths, builder, study_id=None, **_):
        import sdtm
        return sdtm.load(_files(paths, (".json", ".csv")), builder, study_id=study_id)[1]


@register
class FhirAdverseEvent(Importer):
    name, title, stage = "fhir-ae", "HL7 FHIR R5 AdverseEvent (Adverse Event Clinical Research IG)", STAGE_EVENTS

    def sniff(self, path):
        import re
        files = _files([path], ".json") if os.path.isdir(path) else [path]
        return bool(files) and all(f.endswith(".json") and re.search(r'"resourceType"\s*:\s*"AdverseEvent"', _head(f)) for f in files[:5])

    def load(self, paths, builder, study_id=None, **_):
        import fhir_ae
        return fhir_ae.load(_expand(paths), builder, study_id=study_id)[1]


@register
class OdmAdverseEvents(Importer):
    """No sniff(): an ODM file is detected as `odm`; name this one explicitly to read its AE form as adverse events too."""
    name, title, stage = "odm-ae", "Adverse events from CDASH AE forms in CDISC ODM", STAGE_EVENTS

    def load(self, paths, builder, study_id=None, **_):
        import odm_ae
        return odm_ae.load(_files(paths, ".xml"), builder, study_id=study_id)[1]


@register
class SafetyDatabase(Importer):
    name, title, stage = "safety", "Safety database CSV exports (safety_cases, safety_reports)", STAGE_SAFETY_DB

    def sniff(self, path):
        import safety_csv
        return os.path.isdir(path) and any(os.path.exists(os.path.join(path, f)) for f in safety_csv.FILES)

    def load(self, paths, builder, **_):
        import safety_csv
        return [n for p in _expand(paths) for n in safety_csv.load(p, builder)[1]]
