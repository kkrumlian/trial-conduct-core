"""Level 3: USDM 4 import/export, OpenStudyBuilder adapter and the format registry.

  1. CDISC's USDM 4 example (LZZT pilot) loads with the expected visits, windows, anchor and activities
  2. the loaded design passes every structural shape and business rule
  3. the USDM export validates against CDISC's USDM 4.0.0 API schema (needs jsonschema)
  4. round trip: import(export(import(pilot))) == import(pilot)
  5. the synthetic study's FHIR design survives FHIR -> Trial Conduct -> USDM -> Trial Conduct with nothing lost
  6. the registry lists every built-in format, auto-detects fixtures, and a broken plugin does not break the rest
  7. ISO 8601 durations and phase decodes parse as expected
Usage: python validation/test_usdm.py
"""
import importlib.util, json, os, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "loaders"))
import ct_files as F
import pyshacl
from rdflib import Graph, Literal
from rdflib.namespace import RDF, XSD
from common import CT, Builder
import usdm, usdm_export, vulcan_soa, formats

PILOT = ROOT / "fixtures" / "usdm" / "CDISC_Pilot_Study.json"
SCHEMA = ROOT / "fixtures" / "usdm" / "USDM_API.json"
failures = []


def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        failures.append(name)


def no_source(g):
    h = Graph()
    for t in g:
        if t[1] != CT.sourceRef:
            h.add(t)
    return h


def visits(g):
    out = {}
    for v in g.subjects(CT.oid, None):
        if (v, None, CT.PlannedVisit) in g or g.value(v, CT.visitType) is not None:
            tc = next(g.subjects(CT.constrains, v), None)
            out[str(g.value(v, CT.oid))] = (bool(g.value(v, CT.isAnchor)), None if tc is None else
                                            tuple(g.value(tc, CT[p]).toPython() for p in ("targetOffsetDays", "earliestOffsetDays", "latestOffsetDays")),
                                            str(g.value(v, CT.visitType)).split("#")[-1])
    return out


# 1. import
b, notes = usdm.load([str(PILOT)])
g = b.g
v = visits(g)
count = lambda cls: len(set(g.subjects(None, CT[cls])))
check("pilot: 13 visits (12 encounters + early termination)", len(v) == 13, f"{len(v)}")
check("pilot: E3 (Baseline) is the anchor", v.get("E3", (False,))[0] and sum(x[0] for x in v.values()) == 1)
check("pilot: Week 2 window is day 14 (11..17)", v.get("E4", (0, None))[1] == (14, 11, 17), f"{v.get('E4')}")
check("pilot: Screening 1 is 2 weeks before baseline", v.get("E1", (0, None))[1] == (-14, -14, -14), f"{v.get('E1')}")
check("pilot: early termination visit ET", v.get("ET", (0, 0, ""))[2] == "VisitEarlyTermination")
check("pilot: 36 activities, 186 scheduled", (count("PlannedActivity"), count("ScheduledActivity")) == (36, 186),
      f"{count('PlannedActivity')}, {count('ScheduledActivity')}")
check("pilot: 3 arms, 5 epochs, 6 objectives, 31 criteria",
      (count("Arm"), count("Epoch"), count("Objective"), count("EligibilityCriterion")) == (3, 5, 6, 31))
pv = next(g.subjects(RDF.type, CT.ProtocolVersion))
check("pilot: study H2Q-MC-LZZT, phase 2, effective 2006-06-01",
      str(next(g.objects(None, CT.studyId))) == "H2Q-MC-LZZT" and (None, CT.phase, CT.Phase2) in g
      and str(g.value(pv, CT.effectiveFrom)) == "2006-06-01")
check("pilot: unmapped parts are reported as notes", any("more than one timing" in n for n in notes) and any("nested" in n for n in notes))

# 2. shapes and rules
subprocess.run([sys.executable, str(ROOT / "rules" / "build_rules.py")], check=True, stdout=subprocess.DEVNULL)
full = g + F.load(F.ONTOLOGY, F.REFERENCE)
full.add((CT.AsOf, CT.asOfDate, Literal("2026-11-27", datatype=XSD.date)))
conforms, _, text = pyshacl.validate(full, shacl_graph=F.load(F.SHAPES, F.RULES), inference="rdfs", advanced=True)
msgs = sorted({l.strip()[9:] for l in text.splitlines() if l.strip().startswith("Message:")})
check("pilot: design passes all shapes and rules", conforms, "; ".join(msgs[:3]))

# 3. schema
doc = usdm_export.export(g)
if importlib.util.find_spec("jsonschema"):
    import jsonschema
    api = json.load(open(SCHEMA))
    val = jsonschema.Draft202012Validator({"$ref": "#/components/schemas/Wrapper-Input", "components": api["components"]})
    errs = list(val.iter_errors(doc))
    check("export: valid against the CDISC USDM 4.0.0 API schema", not errs, "; ".join(f"{e.json_path}: {e.message[:80]}" for e in errs[:3]))
    errs = list(val.iter_errors(json.load(open(PILOT))))
    check("fixture: CDISC pilot itself is valid against the same schema", not errs)
else:
    print("SKIP  export schema check: pip install jsonschema")

# 4. round trip
with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, "rt.json")
    json.dump(doc, open(p, "w"))
    b2, _ = usdm.load([p])
    a1, a2 = no_source(g), no_source(b2.g)
    check("round trip: pilot -> USDM -> Trial Conduct is identical", len(a1 - a2) == 0 and len(a2 - a1) == 0,
          f"{len(a1 - a2)} lost, {len(a2 - a1)} added")

# 5. synthetic study design through USDM
fhir = ROOT / "synth" / "out" / "fhir"
if fhir.exists():
    bf, _ = vulcan_soa.load([str(fhir)])
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "synth.json")
        usdm_export.write(bf.g, p)
        bu, _ = usdm.load([p])
    lost = no_source(bf.g) - no_source(bu.g)
    check("synthetic design: FHIR -> USDM -> Trial Conduct loses nothing", len(lost) == 0, f"{len(lost)} triples lost")
else:
    print("SKIP  synthetic design round trip: run synth/generate.py first")

# 6. registry
imp, exp = formats.importers(), formats.exporters()
check("registry: importers fhir, odm, ctms, usdm, osb", {"fhir", "odm", "ctms", "usdm", "osb"} <= set(imp), ", ".join(sorted(imp)))
check("registry: exporters usdm, ttl", {"usdm", "ttl"} <= set(exp))
check("registry: auto-detects USDM and FHIR fixtures",
      formats.detect(str(PILOT)) == "usdm" and formats.detect(str(ROOT / "fixtures" / "vulcan")) == "fhir")
r = subprocess.run([sys.executable, str(ROOT / "loaders" / "load_dataset.py"), "--list-formats"], capture_output=True, text=True,
                   env={**os.environ, "OPEN_CT_FORMATS": "no_such_plugin_module"})
check("registry: a broken plugin is reported, the rest still load", r.returncode == 0 and "no_such_plugin_module" in r.stdout and "usdm" in r.stdout)
b3 = Builder()
formats.get_importer("osb").load([str(PILOT)], b3)
check("osb: a saved OpenStudyBuilder USDM file loads through the USDM importer", len(b3.g) == len(g))

# 7. parsers
cases = {"P2W": 14, "P3D": 3, "PT4H": 4 / 24, "P1M": 30, "P1Y2W": 379, "P0D": 0}
check("durations", all(abs(usdm.duration_days(k) - x) < 1e-9 for k, x in cases.items()))
ph = {"Phase II Trial": "Phase2", "Phase I/II Trial": "Phase1_2", "Phase II/III Trial": "Phase2_3", "Phase 3": "Phase3",
      "Phase 0 Trial": "PhaseEarly1", "Phase IV Trial": "Phase4", "Not Applicable": None}
check("phase decodes", all(usdm.phase_of({"standardCode": {"decode": k}}) == x for k, x in ph.items()),
      str({k: usdm.phase_of({"standardCode": {"decode": k}}) for k in ph}))

print(f"\n{'All USDM checks pass' if not failures else f'{len(failures)} failed: ' + ', '.join(failures)}")
sys.exit(1 if failures else 0)
