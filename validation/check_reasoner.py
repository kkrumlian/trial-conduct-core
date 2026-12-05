"""Level 1a: logical consistency with the HermiT OWL reasoner (via owlready2; needs Java).

Checks: (1) the ontology alone is consistent and has no unsatisfiable classes, (2) the ontology plus every
example is consistent, (3) each file in tests/inconsistent/ is detected as inconsistent.

HermiT only supports the OWL 2 datatype map, which excludes xsd:date. For this check only, xsd:date is swapped
for xsd:dateTime in memory (see quality_report.py, which flags it as a profile issue).

Usage: pip install owlready2 rdflib && python validation/check_reasoner.py
"""
import glob, os, sys, tempfile
from pathlib import Path
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ct_files as F  # the one list of model files
import owlready2
from rdflib import Graph, Literal
from rdflib.namespace import OWL, XSD

ROOT = Path(__file__).resolve().parent.parent


def merged(extra=()):
    g = Graph()
    for f in list(F.ONTOLOGY) + list(F.REFERENCE) + list(extra):
        g.parse(f)
    g.remove((None, OWL.imports, None))
    for s, p, o in list(g):
        if o == XSD.date:
            g.remove((s, p, o)); g.add((s, p, XSD.dateTime))
        elif isinstance(o, Literal) and o.datatype == XSD.date:
            g.remove((s, p, o)); g.add((s, p, Literal(f"{o}T00:00:00Z", datatype=XSD.dateTime)))
    return g


def reason(g):
    fd, path = tempfile.mkstemp(suffix=".owl"); os.close(fd)
    g.serialize(path, format="xml")
    w = owlready2.World()
    onto = w.get_ontology("file://" + path).load()
    try:
        with onto:
            owlready2.sync_reasoner(w, infer_property_values=False, debug=0)
        return True, [c.name for c in w.inconsistent_classes()]
    except owlready2.OwlReadyInconsistentOntologyError:
        return False, []
    finally:
        os.remove(path)


ok = True
cons, unsat = reason(merged())
print(f"ontology alone: {'consistent' if cons else 'INCONSISTENT'}; unsatisfiable classes: {unsat or 'none'}")
ok &= cons and not unsat
examples = F.EXAMPLES
cons, unsat = reason(merged(examples))
print(f"ontology + {len(examples)} examples: {'consistent' if cons else 'INCONSISTENT'}; unsatisfiable: {unsat or 'none'}")
ok &= cons and not unsat
for f in sorted(glob.glob(str(Path(__file__).parent / "tests" / "inconsistent" / "*.ttl"))):
    cons, _ = reason(merged([f]))
    print(f"expected inconsistent: {Path(f).name}: {'DETECTED' if not cons else 'MISSED'}")
    ok &= not cons
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
