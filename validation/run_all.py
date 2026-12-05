"""Run every validation level: rule build, reasoner, quality report and budgets, rule tests, competency questions,
and (with a scratch ArcadeDB database) SHACL/Cypher parity.  Usage: python validation/run_all.py"""
import subprocess, sys
from pathlib import Path
here = Path(__file__).parent
import os
steps = [("Build rules from rules/rules.yaml", ["../rules/build_rules.py"]),
         ("Reasoner (consistency)", ["check_reasoner.py"]), ("Quality report and budgets", ["quality_report.py"]),
         ("Rule regression tests", ["run_tests.py"]), ("Competency questions", ["run_competency.py"]),
         ("ODM files against the CDISC schemas", ["check_odm_schema.py"]),
         ("USDM 4 import/export, OpenStudyBuilder, format registry", ["test_usdm.py"]),
         ("Safety importers (SDTM, FHIR, ODM AE forms, safety database)", ["test_safety.py"]),
         ("Dosing importers (IRT, SDTM, FHIR)", ["test_dosing.py"])]
if os.environ.get("ARCADEDB_PASSWORD"):  # needs a scratch ArcadeDB database; it is wiped for each test file
    steps.append(("SHACL/Cypher parity (ArcadeDB)", ["../rules/run_parity.py"]))
else:
    print("(skipping SHACL/Cypher parity: set ARCADEDB_PASSWORD and ARCADEDB_DATABASE for a scratch ArcadeDB database to include it)")
results = []
for name, args in steps:
    print(f"\n===== {name} =====", flush=True)
    rc = subprocess.call([sys.executable, str(here / args[0])])
    results.append((name, rc))
print("\n===== Summary =====")
for name, rc in results:
    print(f"{'PASS' if rc == 0 else 'FAIL'}  {name}")
sys.exit(max(rc for _, rc in results))
