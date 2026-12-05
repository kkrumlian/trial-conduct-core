"""Dosing formats: IRT supply CSVs and FHIR MedicationAdministration. SDTM EX, EC and DA load through `sdtm`.
The IRT export loads before doses and accountability records, which point at its products and kits."""
import os, re
from .base import Importer, register, STAGE_OPERATIONS
from .builtin import _expand, _head
from .safety_formats import STAGE_EVENTS, _files


@register
class Irt(Importer):
    name, title, stage = "irt", "IRT supply CSV exports (products, regimens, kits, kit movements)", STAGE_OPERATIONS + 5

    def sniff(self, path):
        import irt_csv
        return os.path.isdir(path) and any(os.path.exists(os.path.join(path, f)) for f in irt_csv.FILES)

    def load(self, paths, builder, **_):
        import irt_csv
        return [n for p in _expand(paths) for n in irt_csv.load(p, builder)[1]]


@register
class FhirMedicationAdministration(Importer):
    name, title, stage = "fhir-med", "HL7 FHIR MedicationAdministration (R5, R4)", STAGE_EVENTS

    def sniff(self, path):
        files = _files([path], ".json") if os.path.isdir(path) else [path]
        return bool(files) and all(f.endswith(".json") and re.search(r'"resourceType"\s*:\s*"MedicationAdministration"', _head(f)) for f in files[:5])

    def load(self, paths, builder, study_id=None, **_):
        import fhir_med
        return fhir_med.load(_expand(paths), builder, study_id=study_id)[1]
