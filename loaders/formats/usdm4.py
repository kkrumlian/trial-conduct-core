"""CDISC USDM 4 (Digital Data Flow) study definitions: import and export of the design module."""
import glob, os
from .base import Importer, Exporter, register, STAGE_DESIGN


def _files(paths):
    out = []
    for p in paths:
        if os.path.isdir(p):
            out += sorted(glob.glob(os.path.join(p, "*.json")))
        elif any(c in p for c in "*?["):
            out += sorted(glob.glob(p))
        else:
            out.append(p)
    return out


@register
class UsdmImporter(Importer):
    name, title, stage = "usdm", "CDISC USDM 4 JSON (also 3.x) study definition: design only", STAGE_DESIGN

    def sniff(self, path):
        import usdm
        files = _files([path])
        return bool(files) and all(usdm.sniff(f) for f in files[:3])

    def load(self, paths, builder, study_id=None, design=None, **_):
        import usdm
        _, notes = usdm.load(_files(paths), builder, study_id=study_id, design=design)
        return notes


@register
class UsdmExporter(Exporter):
    name, title, extension = "usdm", "CDISC USDM 4 JSON of the design module (validates against the CDISC API schema)", ".json"

    def export(self, graph, out, study_id=None, defaults=None, **_):
        import usdm_export
        usdm_export.write(graph, out, study_id=study_id, defaults=defaults)
        return [f"defaults used for fields Trial Conduct does not record: {sorted(usdm_export.DEFAULTS)}"]
