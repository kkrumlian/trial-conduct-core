"""Export a loaded dataset as a data bundle for the Java app's embedded ArcadeDB.

The bundle holds exactly the statements loaders/graph_writer.py runs (schema, reference data, then batched node and
relationship MERGEs), so the Java app ends up with the same graph the Python pipeline and synth/verify.py check.
Dates and timestamps are encoded as {"$date": ...} / {"$datetime": ...} because JSON has no date type.

Usage: python loaders/export_bundle.py [--fhir ... --odm ... --ctms ...] [--usdm protocol.json ...] [--in FORMAT=PATH ...]
                                       [--out ../app/src/main/resources/bundle/ct-graph.json.gz]
       (defaults to the synthetic study in synth/out)
"""
import argparse, datetime, gzip, json, os, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "loaders"))
from common import Builder, compute_study_days
import vulcan_soa, odm, ctms_csv, usdm, graph_writer, formats
import glob

# The app lives next to this repo: trial-conduct/app, with this repo mounted at trial-conduct/core. Set CT_APP_DIR to override.
APP = Path(os.environ.get("CT_APP_DIR", ROOT.parent / "app"))

ap = argparse.ArgumentParser()
ap.add_argument("--fhir", nargs="*", default=[str(ROOT / "synth/out/fhir")])
ap.add_argument("--odm", nargs="*", default=[str(ROOT / "synth/out/odm/*.xml")])
ap.add_argument("--ctms", default=str(ROOT / "synth/out/ctms"))
ap.add_argument("--usdm", nargs="*", default=[], help="USDM 4 study definitions to add (design only), e.g. fixtures/usdm/CDISC_Pilot_Study.json")
ap.add_argument("--in", dest="inputs", nargs="*", metavar="FORMAT=PATH", help="further inputs in any registered format, loaded last",
                default=[f"irt={ROOT / 'synth/out/irt'}", f"sdtm={ROOT / 'synth/out/sdtm'}", f"fhir-ae={ROOT / 'synth/out/fhir-ae'}",
                         f"fhir-med={ROOT / 'synth/out/fhir-med'}", f"safety={ROOT / 'synth/out/safety'}"])
ap.add_argument("--out", default=str(APP / "src/main/resources/bundle/ct-graph.json.gz"))
ap.add_argument("--sources-out", default=str(APP / "src/main/resources/sources/odm"),
                help="where to copy the ODM files (shown in the app's ODM tab) with a manifest.json")
a = ap.parse_args()


def enc(v):
    if isinstance(v, datetime.datetime):
        return {"$datetime": v.isoformat()}
    if isinstance(v, datetime.date):
        return {"$date": v.isoformat()}
    if isinstance(v, dict):
        return {k: enc(x) for k, x in v.items()}
    if isinstance(v, list):
        return [enc(x) for x in v]
    return v


t0 = time.time()
b = Builder()
if a.usdm:
    usdm.load(a.usdm, b)
vulcan_soa.load(a.fhir, b)
L = odm.OdmLoader(b)
for f in sorted(x for pat in a.odm for x in glob.glob(pat)):
    L.load(f)
ctms_csv.load(a.ctms, b)
extra = [(formats.get_importer(x.split('=', 1)[0]), x.split('=', 1)[1]) for x in a.inputs]
for imp, path in sorted(extra, key=lambda x: x[0].stage):
    print(*imp.load([path], b), sep="\n")
compute_study_days(b.g)
steps = graph_writer.plan(b.g)
bundle = {"format": "open-ct-bundle/1", "created": datetime.datetime.now(datetime.timezone.utc).isoformat(),
          "setup": graph_writer.setup_statements(),
          "steps": [{"cypher": q, "kind": kind, "rows": enc(rows)} for q, rows, kind in steps],
          "counts": {"nodes": sum(len(r) for _, r, k in steps if k == "nodes"), "relationships": sum(len(r) for _, r, k in steps if k == "relationships")}}
out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
with gzip.open(out, "wt", encoding="utf-8") as fh:
    json.dump(bundle, fh, separators=(",", ":"))
print(f"wrote {out} ({out.stat().st_size / 1e6:.1f} MB): {bundle['counts']} in {time.time() - t0:.1f}s")


# ---- copy the ODM source files for the app's "ODM files" tab, with a summary of each
import shutil
import xml.etree.ElementTree as ET


def odm_summary(path):
    root = ET.parse(path).getroot()
    ln = lambda e: e.tag.split("}")[-1]
    count = lambda name: sum(1 for e in root.iter() if ln(e) == name)
    attrs = lambda name, a: sorted({e.get(a) for e in root.iter() if ln(e) == name and e.get(a)})
    clinical = count("ClinicalData") > 0
    return {"name": Path(path).name, "bytes": Path(path).stat().st_size,
            "odmVersion": root.get("ODMVersion"), "fileType": root.get("FileType"), "fileOID": root.get("FileOID"),
            "created": root.get("CreationDateTime"), "kind": "clinical" if clinical else "metadata",
            "studies": attrs("Study", "OID") or attrs("ClinicalData", "StudyOID"),
            "metaDataVersions": attrs("MetaDataVersion", "OID") or attrs("ClinicalData", "MetaDataVersionOID"),
            "sites": sorted(set(attrs("SiteRef", "LocationOID") + attrs("LocationRef", "LocationOID"))) if clinical else attrs("Location", "OID"),
            "counts": {k: count(k) for k in (["StudyEventDef", "FormDef", "ItemDef", "CodeList"] if not clinical else
                                             ["SubjectData", "StudyEventData", "FormData", "ItemData", "AuditRecord"])}}


src_out = Path(a.sources_out); src_out.mkdir(parents=True, exist_ok=True)
files = sorted(x for pat in a.odm for x in glob.glob(pat))
manifest = []
for f in files:
    shutil.copyfile(f, src_out / Path(f).name)
    s = odm_summary(f)
    if s["kind"] == "clinical":  # a subject's data can sit in several ClinicalData blocks (one per protocol version)
        root = ET.parse(f).getroot()
        s["counts"]["SubjectData"] = len({e.get("SubjectKey") for e in root.iter() if e.tag.split("}")[-1] == "SubjectData"})
    if s["kind"] == "metadata":  # ODM 2.0 forms are ItemGroupDefs of Type="Form"
        root = ET.parse(f).getroot()
        s["counts"]["FormDef"] += sum(1 for e in root.iter() if e.tag.split("}")[-1] == "ItemGroupDef" and e.get("Type") == "Form")
    else:
        s["counts"]["Query"] = sum(1 for e in ET.parse(f).getroot().iter() if e.tag.split("}")[-1] == "Query")
    manifest.append(s)
(src_out / "manifest.json").write_text(json.dumps({"files": manifest}, indent=1))
print(f"copied {len(files)} ODM files to {src_out} with manifest.json")
