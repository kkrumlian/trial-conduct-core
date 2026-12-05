"""Adapters for the formats Trial Conduct shipped with before the registry: FHIR Vulcan SoA, CDISC ODM, CTMS CSVs, Turtle.
Each wraps the existing loader module unchanged."""
import glob, os, re
from .base import Importer, Exporter, register, STAGE_DESIGN, STAGE_CLINICAL, STAGE_OPERATIONS


def _expand(paths):
    out = []
    for p in paths:
        out += sorted(glob.glob(p)) if any(c in p for c in "*?[") else [p]
    return out


def _head(path, n=4096):
    try:
        with open(path, errors="ignore") as f:
            return f.read(n)
    except OSError:
        return ""


@register
class FhirVulcan(Importer):
    name, title, stage = "fhir", "HL7 FHIR Vulcan Schedule of Activities (JSON resources, folders or Bundles)", STAGE_DESIGN

    def sniff(self, path):
        files = glob.glob(os.path.join(path, "*.json")) if os.path.isdir(path) else [path]
        heads = [_head(f) for f in files[:5] if f.endswith(".json")]  # AdverseEvent and MedicationAdministration have their own formats
        return any('"resourceType"' in h and not re.search(r'"resourceType"\s*:\s*"(AdverseEvent|MedicationAdministration)"', h) for h in heads)

    def load(self, paths, builder, study_id=None, **_):
        import vulcan_soa
        _, notes = vulcan_soa.load(_expand(paths), builder, study_id=study_id)
        return notes


@register
class Odm(Importer):
    name, title, stage = "odm", "CDISC ODM 1.3.x / 2.0 XML (metadata and clinical data)", STAGE_CLINICAL

    def sniff(self, path):
        return os.path.isfile(path) and path.lower().endswith(".xml") and "<ODM" in _head(path)

    def load(self, paths, builder, **options):
        import odm
        L = odm.OdmLoader(builder, **{k: v for k, v in options.items() if k in ("visit_date_item", "visit_done_item", "study_id")})
        for f in _expand(paths):
            L.load(f)
        return [f"ODM: {L.stats}"]


@register
class CtmsCsv(Importer):
    name, title, stage = "ctms", "CTMS / IRT CSV exports (subjects, consents, deviations, queries, epochs)", STAGE_OPERATIONS
    FILES = ("protocol_versions.csv", "visit_epochs.csv", "arms.csv", "subjects.csv", "consents.csv", "deviations.csv", "queries.csv")

    def sniff(self, path):
        return os.path.isdir(path) and any(os.path.exists(os.path.join(path, f)) for f in self.FILES)

    def load(self, paths, builder, **_):
        import ctms_csv
        for p in _expand(paths):
            ctms_csv.load(p, builder)
        return []


@register
class Turtle(Exporter):
    name, title, extension = "ttl", "RDF Turtle of the whole loaded graph", ".ttl"

    def export(self, graph, out, **_):
        graph.serialize(out, format="turtle")
        return []
