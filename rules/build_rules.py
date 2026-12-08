"""Generate rules/rules-shacl.ttl (SHACL-SPARQL) and cypher/checks.cypher from rules/rules.yaml.

Usage: python rules/build_rules.py
"""
import re
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent
rules = yaml.safe_load((ROOT / "rules" / "rules.yaml").read_text())["rules"]
ids = [r["id"] for r in rules]
assert len(ids) == len(set(ids)), "duplicate rule ids"
for r in rules:
    assert re.fullmatch(r"[a-z][a-z0-9-]*", r["id"]), r["id"]
    assert r["severity"] in ("Violation", "Warning"), r["id"]
    assert "$this" in r["sparql"] and "{header}" in r["cypher"], r["id"]
    assert isinstance(r.get("evidence"), str) and r["evidence"].strip(), f"{r['id']}: evidence missing (use '[]' for none)"
    assert not re.search(r"\b(ORDER BY|SKIP|LIMIT|UNION)\b", r["cypher"].rsplit("RETURN", 1)[-1]), \
        f"{r['id']}: the Cypher must end with its RETURN list, so the evidence column can be appended"


def ttl_str(s):
    return '"""' + s.replace("\\", "\\\\").replace('"""', '\\"\\"\\"') + '"""'


shacl = ["# GENERATED from rules/rules.yaml by rules/build_rules.py. Do not edit.",
         "@prefix ct:      <https://w3id.org/open-ct/ontology#> .",
         "@prefix ctrule:  <https://w3id.org/open-ct/rules#> .",
         "@prefix sh:      <http://www.w3.org/ns/shacl#> .",
         "@prefix xsd:     <http://www.w3.org/2001/XMLSchema#> .", "",
         "ctrule:prefixes a sh:PrefixDeclaration ;",
         '    sh:declare [ sh:prefix "ct" ; sh:namespace "https://w3id.org/open-ct/ontology#"^^xsd:anyURI ] ,',
         '               [ sh:prefix "xsd" ; sh:namespace "http://www.w3.org/2001/XMLSchema#"^^xsd:anyURI ] .', ""]
for r in rules:
    shacl += [f"ctrule:{r['id']} a sh:NodeShape ;",
              f"    sh:name {ttl_str(r['title'])} ;",
              f"    sh:targetClass ct:{r['target']} ;",
              f"    sh:severity sh:{r['severity']} ;",
              "    sh:sparql [",
              f"        sh:message {ttl_str(r['message'])} ;",
              "        sh:prefixes ctrule:prefixes ;",
              f"        sh:select {ttl_str(r['sparql'])} ] .", ""]
(ROOT / "rules" / "rules-shacl.ttl").write_text("\n".join(shacl))

cy = ["// GENERATED from rules/rules.yaml by rules/build_rules.py. Do not edit.",
      "// One query per business rule; each returns severity, rule, focus, detail, evidence (one row per problem).",
      "// evidence is a list of the keys of the other records the rule matched (the timing constraint, the subject, ...).",
      "// Reference nodes (states, statuses, code lists) are matched by code; see cypher/reference-codes.csv.",
      "// Pass the evaluation date as the parameter $asOf (a date), e.g. with cypher/run_checks.py --as-of 2026-11-27.", ""]
for r in rules:
    header = f"'{r['severity']}' AS severity, '{r['id']}' AS rule, "
    ev = r["evidence"].strip()
    evidence = ",\n       " + ("[]" if ev == "[]" else f"[ek IN {ev} WHERE ek IS NOT NULL]") + " AS evidence"
    cy += [f"// {r['id']}: {r['title']}", r["cypher"].strip().replace("{header}", header) + evidence + ";", ""]
(ROOT / "cypher" / "checks.cypher").write_text("\n".join(cy))
print(f"{len(rules)} rules -> rules/rules-shacl.ttl, cypher/checks.cypher")
