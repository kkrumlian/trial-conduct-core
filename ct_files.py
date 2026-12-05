"""The one list of Trial Conduct model files. Every script imports this instead of keeping its own list.

ONTOLOGY  - schema: classes, properties, axioms
REFERENCE - reference data: statuses, visit types, code lists
SHAPES    - structural SHACL shapes (required fields, counts, datatypes)
RULES     - business rules, generated from rules/rules.yaml
EXAMPLES  - fictional sample data
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERSION = "0.1.0"
NS = "https://w3id.org/open-ct/ontology#"
MODULES = {"ct.ttl": "design", "ct-conduct.ttl": "conduct", "ct-safety.ttl": "safety", "ct-dosing.ttl": "dosing"}
ONTOLOGY = [ROOT / f for f in MODULES]
REFERENCE = [ROOT / "reference" / f"{m}-reference.ttl" for m in MODULES.values()]
SHAPES = [ROOT / "ct-shapes.ttl"]
RULES = [ROOT / "rules" / "rules-shacl.ttl"]
EXAMPLES = sorted((ROOT / "examples").glob("*.ttl"))


def load(*groups):
    """Parse the given file groups into one rdflib Graph, e.g. load(ONTOLOGY, REFERENCE)."""
    from rdflib import Graph
    g = Graph()
    for group in groups:
        for f in group:
            g.parse(f)
    return g
