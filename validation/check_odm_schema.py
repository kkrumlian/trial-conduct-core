"""Validate ODM files against the official CDISC XML schemas (ODM 1.3.2 and 2.0).

The schemas come from the odmlib package (pip install odmlib lxml), which bundles the CDISC XSDs.
Usage: python validation/check_odm_schema.py [files...]      (default: synth/out/odm/*.xml)
"""
import glob, sys
from pathlib import Path
try:
    import odmlib
    from lxml import etree
except ImportError:
    print("SKIP: pip install odmlib lxml to validate against the CDISC schemas"); sys.exit(0)

S = Path(odmlib.__file__).parent / "schemas" / "odm"
SCHEMAS = {"1.3": etree.XMLSchema(etree.parse(str(S / "1.3.2" / "ODM1-3-2.xsd"))),
           "2.0": etree.XMLSchema(etree.parse(str(S / "2.0" / "ODM.xsd")))}
files = sys.argv[1:] or sorted(glob.glob(str(Path(__file__).resolve().parent.parent / "synth" / "out" / "odm" / "*.xml")))
bad = 0
for f in files:
    doc = etree.parse(f)
    v = "2.0" if (doc.getroot().nsmap.get(None) or "").endswith("v2.0") else "1.3"
    ok = SCHEMAS[v].validate(doc)
    bad += not ok
    print(f"{'VALID  ' if ok else 'INVALID'} {Path(f).name} (ODM {'2.0' if v == '2.0' else '1.3.2'})")
    for e in list(SCHEMAS[v].error_log)[:5]:
        print(f"    line {e.line}: {e.message[:200]}")
print(f"\n{bad} invalid file(s)" if bad else "\nall files valid against the CDISC schemas")
sys.exit(1 if bad else 0)
