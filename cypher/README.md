# Cypher

The property graph side of Trial Conduct, in openCypher. The app runs it on embedded ArcadeDB; the Python tools run it
on an ArcadeDB server over Bolt (see [../graphdb.py](../graphdb.py)).

Everything here except `load.py`, `run_checks.py` and `owl_to_cypher.py` is generated: run `python3 cypher/owl_to_cypher.py`
(and `python3 rules/build_rules.py` for `checks.cypher`).

| File | What |
|---|---|
| `graph-model.yaml` / `.json` | the property graph model: labels, business keys, properties, relationships, carried SHACL rules |
| `schema.cypher` | uniqueness constraints on business keys |
| `import-reference.cypher`, `reference-codes.csv` | the reference code lists |
| `import-examples.cypher` | reference data + `examples/` (small demo graph: `python3 cypher/load.py`) |
| `checks.cypher` | the 69 business rules (from `rules/rules.yaml`); each row is severity, rule, focus, detail and evidence (keys of the other records the rule matched) |
| `checks-keys.cypher` | nodes missing their business key |
| `conversion-report.md` | what mapped cleanly and what didn't |

Nodes with several labels (a reference code is `:Reference` and its list, a site is `:Site:Organization`) get all of
them in the `MERGE` that creates them: ArcadeDB stores each label combination as its own type, so adding a label later
with `SET n:Label` would have to move the record.

Run the rules against loaded data: `ARCADEDB_PASSWORD=... python3 cypher/run_checks.py --as-of 2026-11-27`.
