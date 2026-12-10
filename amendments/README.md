# Amendments (What-If)

A draft protocol amendment is a **delta**: changes to a study's current protocol version, in
`open-ct-delta/1` format ([delta.schema.json](delta.schema.json)). Change types: visit window, add or
remove an activity at a visit, add or remove a visit, planned dose per arm, eligibility criterion, plus
the date the new version takes effect.

`loaders/amend.py` applies a delta to a study's data bundle. It copies the current version's planned
visits, timings, activities, schedule and regimens into a new `ProtocolVersion` that supersedes it,
applies each change, and writes a delta bundle: MERGE-only steps that layer on the study's bundle, plus
two sandbox stages.

- **Forward**: visits on or after the effective date are re-pointed at the new version's planned
  visits, by visit OID. This is the cost of the decision: new findings such as `consent-outdated`.
- **Hindsight**: window changes are written onto the same visit in every earlier version, so past
  visits are judged as if the change had always applied. This is evidence for the amendment ("would
  have avoided"), never a claim that live findings close. Amendments are not retroactive, so past
  visits keep their version (and the forms their data was collected on).

[impact.cypher](impact.cypher) holds the projections both the app and the verifier run on the
sandbox: subjects to re-consent (with their next visit) and remaining procedures per site, old version
against new.

## Planted deltas

`planted/` holds three deltas on SYN-NEURO-301 with their expected results (`expect`): findings opened
and closed per rule in each lens, re-consent per site, procedures per site.

```bash
python amendments/verify_amend.py --bundle ../app/src/main/resources/bundle/ct-graph.json.gz
ARCADEDB_PASSWORD=... ARCADEDB_DATABASE=ctscratch python amendments/verify_amend.py --bundle ... --db
```

The first checks the schema and the design `amend.py` builds. With `--db` (a scratch database: it is
wiped) the rules and impact queries run on ArcadeDB and must match `expect` exactly; visit-window
findings avoided and re-consent counts are also recomputed from the bundle without the database. After
a deliberate change, `--write-expected` stores new results for review. The app's sandbox runs the same
planted files and must match the same `expect` blocks.
