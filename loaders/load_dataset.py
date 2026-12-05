"""Load a clinical trial dataset into Trial Conduct from any registered format, then validate, write to the graph database or export.

Usage:
  python loaders/load_dataset.py --in usdm=protocol.json --in odm="data/*.xml" --in ctms=data/ctms --db
  python loaders/load_dataset.py --in auto=some/file.json --export usdm=out.json --export ttl=out.ttl
  python loaders/load_dataset.py --list-formats
  The original flags still work: --fhir <folder> --odm <files> --ctms <folder> --ttl out.ttl
  ARCADEDB_URI / ARCADEDB_USER / ARCADEDB_PASSWORD / ARCADEDB_DATABASE select the ArcadeDB server for --db (see graphdb.py).

Formats come from the registry in loaders/formats/ (USDM, OpenStudyBuilder, FHIR Vulcan, ODM, CTMS CSV, Turtle,
plus any plugins). Inputs are loaded in stage order whatever the command-line order: design first (USDM, FHIR,
OpenStudyBuilder), then clinical data (ODM), then CTMS facts; study days are computed last.
"""
import argparse, datetime, os, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "loaders"))
from common import Builder, CT, compute_study_days
import formats


def pair(s):
    if "=" not in s:
        raise argparse.ArgumentTypeError(f"expected FORMAT=PATH, got {s!r}")
    return tuple(s.split("=", 1))


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--in", dest="inputs", action="append", type=pair, default=[], metavar="FORMAT=PATH",
                help="input in a registered format (repeatable; FORMAT 'auto' detects it; globs allowed)")
ap.add_argument("--export", action="append", type=pair, default=[], metavar="FORMAT=OUT", help="write the result (repeatable)")
ap.add_argument("--list-formats", action="store_true")
ap.add_argument("--study", help="study ID to use or select (USDM, FHIR, export)")
ap.add_argument("--design", help="USDM study design name or id, when a version has more than one")
ap.add_argument("--fhir", nargs="*", default=[])
ap.add_argument("--odm", nargs="*", default=[])
ap.add_argument("--ctms")
ap.add_argument("--ttl")
ap.add_argument("--validate", action="store_true", help="run SHACL shapes and rules on the loaded graph (small data only)")
ap.add_argument("--db", action="store_true", help="write the graph to the ArcadeDB server")
ap.add_argument("--reset", action="store_true", help="delete everything in the database first")
ap.add_argument("--as-of", default=datetime.date.today().isoformat())
a = ap.parse_args()

if a.list_formats:
    for kind, table in (("import", formats.importers()), ("export", formats.exporters())):
        print(f"{kind}:")
        for name, cls in sorted(table.items()):
            miss = cls.missing()
            print(f"  {name:<6} {cls.title}" + (f"  [unavailable: pip install {' '.join(miss)}]" if miss else ""))
    for mod, err in formats.base.load_errors().items():
        print(f"  (plugin {mod} failed to load: {err})")
    sys.exit(0)

inputs = list(a.inputs) + [("fhir", p) for p in a.fhir] + [("odm", p) for p in a.odm] + ([("ctms", a.ctms)] if a.ctms else [])
exports = list(a.export) + ([("ttl", a.ttl)] if a.ttl else [])
resolved = []
for fmt, path in inputs:
    if fmt == "auto":
        fmt = formats.detect(path)
        if fmt is None:
            sys.exit(f"could not tell the format of {path}; name it, e.g. --in usdm={path} (see --list-formats)")
        print(f"{path}: detected {fmt}")
    resolved.append((formats.get_importer(fmt), path))
exps = [(formats.get_exporter(fmt), out) for fmt, out in exports]   # fail on a bad name before loading anything

t0 = time.time()
b = Builder()
groups = {}
for imp, path in resolved:
    groups.setdefault(imp.name, (imp, []))[1].append(path)
for imp, paths in sorted(groups.values(), key=lambda x: x[0].stage):
    before = len(b.g)
    notes = imp.load(paths, b, study_id=a.study, design=a.design)
    print(f"{imp.name}: +{len(b.g) - before} triples")
    for n in notes:
        print("   note:", n)
n = compute_study_days(b.g)
print(f"graph: {len(b.g)} triples; study day set on {n} visits ({time.time() - t0:.1f}s)")
for exp, out in exps:
    for note in exp.export(b.g, out, study_id=a.study):
        print("   note:", note)
    print(f"wrote {out} ({exp.name})")
if a.validate:
    import pyshacl, ct_files as F
    from rdflib import Literal
    from rdflib.namespace import XSD
    g = b.g + F.load(F.ONTOLOGY, F.REFERENCE)
    g.add((CT.AsOf, CT.asOfDate, Literal(a.as_of, datatype=XSD.date)))
    conforms, _, text = pyshacl.validate(g, shacl_graph=F.load(F.SHAPES, F.RULES), inference="rdfs", advanced=True)
    msgs = [l.strip()[9:] for l in text.splitlines() if l.strip().startswith("Message:")]
    print(f"SHACL conforms: {conforms}; {len(msgs)} findings")
    for m in sorted(set(msgs))[:40]:
        print("  ", m)
if a.db:
    import graphdb, graph_writer
    drv = graphdb.driver()
    graph_writer.write(b.g, drv, reset=a.reset)
    drv.close()
print(f"done in {time.time() - t0:.1f}s")
