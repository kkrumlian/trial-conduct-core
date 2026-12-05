"""Generate a synthetic clinical trial in the formats real systems export, with known problems planted.

  out/fhir/   schedule of activities as HL7 FHIR Vulcan SoA resources (ResearchStudy, protocol + visit
              PlanDefinitions for v1 and the v2 amendment, ActivityDefinitions)
  out/odm/    CDISC ODM: metadata.xml (1.3.2), clinical data per site (sites S01-S06 as ODM 1.3.2,
              S07-S08 as ODM 2.0), transactional with audit records for changed values
  out/sdtm/   CDISC SDTM AE as Dataset-JSON 1.1 (adverse events, sites S01-S06)
  out/fhir-ae/  HL7 FHIR R5 AdverseEvent resources (adverse events, sites S07-S08)
  out/sdtm/ec.json, out/fhir-med/  doses as SDTM EC (S01-S06) and FHIR R5 MedicationAdministration (S07-S08)
  out/irt/    IRT CSVs: products, regimens, kits, kit_movements
  out/safety/ safety database CSVs: safety_cases (awareness, expectedness), safety_reports (who was told, when)
  out/ctms/   CSV exports: protocol_versions, visit_epochs, subjects, consents, deviations, queries
  out/truth.json   how many of each problem were planted, per rule (checked by synth/verify.py)

Everything is fictional: study SYN-NEURO-301, sponsor, sites, investigators and subjects do not exist.
Usage: python synth/generate.py [--subjects 260] [--seed 11]
"""
import argparse, csv, json, random, shutil
from datetime import date, datetime, timedelta
from pathlib import Path
import xml.etree.ElementTree as ET

ap = argparse.ArgumentParser()
ap.add_argument("--subjects", type=int, default=260)
ap.add_argument("--seed", type=int, default=11)
ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "out"))
A = ap.parse_args()
R = random.Random(A.seed)
OUT = Path(A.out)
if OUT.exists():
    try:
        shutil.rmtree(OUT)
    except PermissionError:  # some folders don't allow deleting; files are overwritten instead
        pass
for d in ("fhir", "odm", "ctms", "sdtm", "fhir-ae", "safety", "fhir-med", "irt"):
    (OUT / d).mkdir(parents=True, exist_ok=True)

STUDY = "SYN-NEURO-301"
AS_OF = date(2026, 11, 27)
VERSIONS = [("v1", date(2025, 10, 1), ""), ("v2", date(2026, 6, 1), "v1")]
ARMS = [("ARM.PBO", "Placebo"), ("ARM.LOW", "Drug S 25 mg"), ("ARM.HIGH", "Drug S 50 mg")]
EPOCHS = {"EP.SCR": ("Screening", "SCREENING"), "EP.TRT": ("Treatment", "TREATMENT"), "EP.FU": ("Follow-up", "FOLLOW_UP")}
# oid, name, odm type, epoch, (target, earliest, latest) relative to baseline or None, forms, arm-only
VISITS = [
    ("SE.SCR", "Screening", "Scheduled", "EP.SCR", (-14, -21, -1), ["F.VIS", "F.DM", "F.VS", "F.LB", "F.ECG", "F.COG"], None),
    ("SE.BL", "Baseline", "Scheduled", "EP.TRT", None, ["F.VIS", "F.VS", "F.LB", "F.COG"], None),
    ("SE.W2", "Week 2", "Scheduled", "EP.TRT", (14, 12, 16), ["F.VIS", "F.VS"], None),
    ("SE.W4", "Week 4", "Scheduled", "EP.TRT", (28, 25, 31), ["F.VIS", "F.VS", "F.LB", "F.COG"], None),
    ("SE.PK", "Week 4 PK sampling", "Scheduled", "EP.TRT", (29, 28, 30), ["F.VIS", "F.PK"], "ARM.HIGH"),
    ("SE.W8", "Week 8", "Scheduled", "EP.TRT", (56, 52, 60), ["F.VIS", "F.VS"], None),
    ("SE.W12", "Week 12", "Scheduled", "EP.TRT", (84, 80, 88), ["F.VIS", "F.VS", "F.LB", "F.ECG", "F.COG"], None),
    ("SE.W16", "Week 16", "Scheduled", "EP.TRT", (112, 108, 116), ["F.VIS", "F.VS"], None),
    ("SE.W24", "Week 24", "Scheduled", "EP.TRT", (168, 161, 175), ["F.VIS", "F.VS", "F.LB", "F.ECG", "F.COG"], None),
    ("SE.FU", "Follow-up", "Scheduled", "EP.FU", (196, 189, 203), ["F.VIS", "F.VS"], None),
    ("SE.ET", "ET - Early termination", "Unscheduled", "EP.TRT", None, ["F.VIS", "F.VS", "F.LB"], None),
    ("SE.UNS", "Unscheduled visit", "Unscheduled", "EP.TRT", None, ["F.VIS", "F.VS"], None),
]
V = {v[0]: v for v in VISITS}
SCHEDULED = [v for v in VISITS if v[0] not in ("SE.ET", "SE.UNS")]
# item OID -> (form, name, ODM data type, code list, low, high, mandatory, normal generator)
ITEMS = {
    "I.VISDAT": ("F.VIS", "Visit date", "date", None, None, None, True, None),
    "I.VISDONE": ("F.VIS", "Visit done", "text", "CL.NY", None, None, False, lambda: "Y"),
    "I.AGE": ("F.DM", "Age", "integer", None, 50, 90, True, lambda: str(R.randint(55, 85))),
    "I.SEX": ("F.DM", "Sex", "text", "CL.SEX", None, None, True, lambda: R.choice("MF")),
    "I.SYSBP": ("F.VS", "Systolic BP", "integer", None, 70, 220, True, lambda: str(R.randint(105, 165))),
    "I.DIABP": ("F.VS", "Diastolic BP", "integer", None, 40, 130, True, lambda: str(R.randint(60, 95))),
    "I.PULSE": ("F.VS", "Pulse", "integer", None, 35, 150, True, lambda: str(R.randint(55, 95))),
    "I.WEIGHT": ("F.VS", "Weight", "float", None, 35, 180, False, lambda: f"{R.uniform(50, 110):.1f}"),
    "I.LBPERF": ("F.LB", "Labs collected", "text", "CL.NY", None, None, True, lambda: "Y"),
    "I.ALT": ("F.LB", "ALT", "float", None, 0, 500, False, lambda: f"{R.uniform(8, 45):.0f}"),
    "I.CREAT": ("F.LB", "Creatinine", "float", None, 0.2, 10, False, lambda: f"{R.uniform(0.6, 1.3):.2f}"),
    "I.HGB": ("F.LB", "Hemoglobin", "float", None, 5, 20, False, lambda: f"{R.uniform(11.5, 16.5):.1f}"),
    "I.QTCF": ("F.ECG", "QTcF", "integer", None, 300, 600, True, lambda: str(R.randint(380, 450))),
    "I.ECGINT": ("F.ECG", "ECG interpretation", "text", "CL.ECGINT", None, None, True, lambda: R.choice(["NORMAL"] * 8 + ["ABN_NCS"])),
    "I.ADASCOG": ("F.COG", "ADAS-Cog total", "integer", None, 0, 70, True, lambda: str(R.randint(12, 40))),
    "I.PKDONE": ("F.PK", "PK sample drawn", "text", "CL.NY", None, None, True, lambda: "Y"),
}
FORMS = {"F.VIS": "Visit", "F.DM": "Demographics", "F.VS": "Vital signs", "F.LB": "Laboratory", "F.ECG": "ECG",
         "F.COG": "Cognition (ADAS-Cog)", "F.PK": "Pharmacokinetics"}
CODELISTS = {"CL.NY": [("N", "No"), ("Y", "Yes")], "CL.SEX": [("M", "Male"), ("F", "Female")],
             "CL.ECGINT": [("NORMAL", "Normal"), ("ABN_NCS", "Abnormal, not clinically significant"), ("ABN_CS", "Abnormal, clinically significant")]}
ACTIVITIES = {"F.VIS": ("ACT.VISDAT", "Record visit date", None), "F.DM": ("ACT.DM", "Demographics", None),
              "F.VS": ("ACT.VS", "Vital signs", ("http://snomed.info/sct", "61746007")),
              "F.LB": ("ACT.LB", "Laboratory panel", ("http://snomed.info/sct", "15220000")),
              "F.ECG": ("ACT.ECG", "12-lead ECG", ("http://snomed.info/sct", "29303009")),
              "F.COG": ("ACT.COG", "ADAS-Cog", None), "F.PK": ("ACT.PK", "PK blood sample", None)}
SITES = [(f"S0{i}", f"Synthetic Neurology Site {i}") for i in range(1, 9)]
ODM20_SITES = {"S07", "S08"}
truth, planted = {}, {}


def plant(rule, focus):
    planted.setdefault(rule, set()).add(focus)


# ======================================================================= FHIR schedule
def fhir_write(r):
    (OUT / "fhir" / f"{r['resourceType']}-{r['id']}.json").write_text(json.dumps(r, indent=1))


fhir_write({"resourceType": "ResearchStudy", "id": STUDY,
            "meta": {"profile": ["http://hl7.org/fhir/uv/vulcan-schedule/StructureDefinition/ResearchStudySoa"]},
            "identifier": [{"use": "usual", "value": STUDY}], "title": "A fictional phase 3 study of drug S in a neurological condition",
            "status": "active", "phase": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/research-study-phase", "code": "phase-3"}]},
            "comparisonGroup": [{"linkId": a, "name": n} for a, n in ARMS],
            "protocol": [{"reference": f"PlanDefinition/{STUDY}-Protocol-{v}"} for v, _, _ in VERSIONS]})
for ver, eff, _ in VERSIONS:
    actions = []
    for oid, name, _t, _e, timing, _f, _arm in VISITS:
        a = {"title": name, "definitionCanonical": f"http://example.org/fhir/PlanDefinition/{oid}"}
        if oid == "SE.BL":
            a["id"] = "Index-Activity-Event"
        if timing:
            t, lo, hi = timing
            rel, sign = ("before", -1) if t < 0 else ("after", 1)
            a["relatedAction"] = [{"targetId": "Index-Activity-Event", "relationship": rel,
                                   "offsetDuration": {"value": abs(t), "system": "http://unitsofmeasure.org", "code": "d"},
                                   "extension": [{"url": "http://hl7.org/fhir/uv/vulcan-schedule/StructureDefinition/AcceptableOffsetRangeSoa",
                                                  "valueRange": {"low": {"value": min(abs(lo), abs(hi)), "code": "d"},
                                                                 "high": {"value": max(abs(lo), abs(hi)), "code": "d"}}}]}]
        elif oid == "SE.ET":
            a["relatedAction"] = [{"targetId": "Index-Activity-Event", "relationship": "after"}]
        actions.append(a)
    fhir_write({"resourceType": "PlanDefinition", "id": f"{STUDY}-Protocol-{ver}", "version": ver,
                "meta": {"profile": ["http://hl7.org/fhir/uv/vulcan-schedule/StructureDefinition/StudyProtocolSoa"]},
                "title": f"{STUDY} schedule of activities ({ver})", "status": "active", "date": eff.isoformat(),
                "type": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/plan-definition-type", "code": "clinical-protocol"}]},
                "action": actions})
for oid, name, _t, _e, _tm, forms, _arm in VISITS:
    fhir_write({"resourceType": "PlanDefinition", "id": oid, "title": name, "status": "active",
                "meta": {"profile": ["http://hl7.org/fhir/uv/vulcan-schedule/StructureDefinition/StudyVisitSoa"]},
                "action": [{"title": ACTIVITIES[f][1], "definitionCanonical": f"http://example.org/fhir/ActivityDefinition/{ACTIVITIES[f][0]}"} for f in forms]})
for f, (aoid, title, code) in ACTIVITIES.items():
    ad = {"resourceType": "ActivityDefinition", "id": aoid, "title": title, "status": "active", "kind": "ServiceRequest"}
    if code:
        ad["code"] = {"coding": [{"system": code[0], "code": code[1]}]}
    fhir_write(ad)

# ======================================================================= subjects and visits
subjects = []
start_lo, start_hi = date(2025, 10, 15), date(2026, 10, 20)
for n in range(A.subjects):
    site = SITES[n % len(SITES)][0]
    scr = start_lo + timedelta(days=R.randint(0, (start_hi - start_lo).days))
    s = {"key": f"{site}-{1001 + n // len(SITES):04d}", "site": site, "scr": scr, "visits": [], "consents": [],
         "status": None, "arm": None, "withdrawn": None}
    subjects.append(s)


def add_visit(s, oid, d, repeat="1", forms=None, done=True):
    s["visits"].append({"oid": oid, "date": d, "repeat": repeat, "forms": list(forms if forms is not None else V[oid][5]), "done": done,
                        "values": {}, "drop": set(), "audits": []})
    return s["visits"][-1]


for s in subjects:
    sf = R.random() < 0.2
    bl = s["scr"] + timedelta(days=R.randint(11, 17))
    add_visit(s, "SE.SCR", s["scr"])
    if sf or bl > AS_OF:
        s["status"] = "SCREEN_FAILED" if sf else "SCREENING"
        continue
    s["arm"] = R.choice(ARMS)[0]
    s["bl"] = bl
    add_visit(s, "SE.BL", bl)
    withdraw_after = R.choice(["SE.W4", "SE.W8", "SE.W12", "SE.W16"]) if R.random() < 0.1 else None
    s["status"] = "ENROLLED"
    for oid, _n, _t, _e, timing, forms, arm in SCHEDULED[2:]:
        if arm and arm != s["arm"]:
            continue
        t, lo, hi = timing
        d = bl + timedelta(days=t + R.randint(max(lo - t + 1, -2), min(hi - t - 1, 2)))
        if d > AS_OF:
            break
        add_visit(s, oid, d)
        if oid == withdraw_after:
            s["withdrawn"] = d + timedelta(days=2)
            if s["withdrawn"] + timedelta(days=1) <= AS_OF:
                add_visit(s, "SE.ET", s["withdrawn"] + timedelta(days=1))
            s["status"] = "WITHDRAWN"
            break
        if oid == "SE.FU":
            s["status"] = "COMPLETED"
    if R.random() < 0.08 and len(s["visits"]) > 3:
        u = s["visits"][2]["date"] + timedelta(days=3)
        if u <= AS_OF and (not s["withdrawn"] or u <= s["withdrawn"]):
            add_visit(s, "SE.UNS", u)

enrolled = [s for s in subjects if s["status"] == "ENROLLED"]
on_study = [s for s in subjects if s["status"] in ("ENROLLED", "COMPLETED")]
R.shuffle(on_study)
pool = iter(on_study)

# ---- planted visit problems
# out of window: 30 visits pushed 2-5 days past their window; 14 of them get a visit-window deviation
oow = []
for s in on_study:
    for v in s["visits"]:
        if v["oid"] in ("SE.W4", "SE.W8", "SE.W12", "SE.W16") and len(oow) < 30:
            t, lo, hi = V[v["oid"]][4]
            nd = s["bl"] + timedelta(days=hi + R.randint(2, 5))
            later = [x["date"] for x in s["visits"] if x["date"] > v["date"]]
            if nd <= AS_OF and (not later or nd < min(later)):
                v["date"] = nd
                oow.append((s, v))
                break
for i, (s, v) in enumerate(oow):
    plant("visit-out-of-window", f"VO|{STUDY}|{s['key']}|{v['oid']}|1")
    if i < 14:
        v["deviation"] = True
    else:
        plant("out-of-window-not-reported", f"VO|{STUDY}|{s['key']}|{v['oid']}|1")
oow_subjects = {id(s) for s, _ in oow}

# missed visits: enrolled subjects drop a past visit whose window has closed; 12 with no deviation, 8 reported
missed = []
for s in enrolled:
    if id(s) in oow_subjects or len(missed) >= 20:
        continue
    cands = [v for v in s["visits"] if v["oid"] in ("SE.W2", "SE.W8", "SE.W16") and (s["bl"] + timedelta(days=V[v["oid"]][4][2])) < AS_OF]
    if cands:
        v = R.choice(cands)
        s["visits"].remove(v)
        missed.append((s, v["oid"]))
for i, (s, oid) in enumerate(missed):
    if i < 12:
        plant("missed-visit-not-reported", f"{STUDY}|{s['key']}")
    else:
        s.setdefault("missed_reported", []).append(oid)
used = oow_subjects | {id(s) for s, _ in missed}
avail = [s for s in on_study if id(s) not in used]
R.shuffle(avail)
take = lambda k: [avail.pop() for _ in range(k)]

for s in take(4):  # wrong arm: a PK visit for a subject not on the high-dose arm
    if s["arm"] == "ARM.HIGH":
        s["arm"] = "ARM.LOW"
        s["visits"] = [v for v in s["visits"] if v["oid"] != "SE.PK"]
    d = s["bl"] + timedelta(days=29)
    if d <= AS_OF:
        add_visit(s, "SE.PK", d)
        plant("visit-wrong-arm", f"VO|{STUDY}|{s['key']}|SE.PK|1")
for s in take(5):  # duplicate week-2 record
    w2 = next((v for v in s["visits"] if v["oid"] == "SE.W2"), None)
    if w2 and w2["date"] - s["bl"] <= timedelta(days=14):
        add_visit(s, "SE.W2", w2["date"] + timedelta(days=1), repeat="2")
        plant("duplicate-visit-occurrence", f"VO|{STUDY}|{s['key']}|SE.W2|2")
for s in take(5):  # screening visit before consent
    s["late_consent"] = True
    plant("data-before-consent", f"VO|{STUDY}|{s['key']}|SE.SCR|1")
for s in take(2):  # randomized but arm missing from the IRT export
    s["arm_blank"] = True
    s["visits"] = [v for v in s["visits"] if v["oid"] != "SE.PK"]
    plant("randomized-without-arm", f"{STUDY}|{s['key']}")
withdrawn = [s for s in subjects if s["status"] == "WITHDRAWN"]
for s in withdrawn[:4]:  # a scheduled visit recorded after withdrawal
    last = max(v["date"] for v in s["visits"] if v["oid"] != "SE.ET")
    nxt = next(x for x in SCHEDULED[2:] if x[4][0] > (last - s["bl"]).days and not x[6])
    d = s["bl"] + timedelta(days=nxt[4][0])
    if d <= AS_OF and d > s["withdrawn"]:
        add_visit(s, nxt[0], d)
        plant("visit-after-withdrawal", f"VO|{STUDY}|{s['key']}|{nxt[0]}|1")
for s in [x for x in subjects if x["status"] == "SCREEN_FAILED"][:3]:  # screen failure with a baseline visit
    d = s["scr"] + timedelta(days=14)
    if d <= AS_OF:
        add_visit(s, "SE.BL", d)
        plant("screen-failure-with-treatment-visit", f"{STUDY}|{s['key']}")

# ---- values
for s in subjects:
    for v in s["visits"]:
        for f in v["forms"]:
            for ioid, (form, *_rest) in ITEMS.items():
                if form != f:
                    continue
                gen = ITEMS[ioid][7]
                v["values"][(f, ioid)] = v["date"].isoformat() if ioid == "I.VISDAT" else gen()
completed_visits = [(s, v) for s in avail for v in s["visits"] if v["done"]]
R.shuffle(completed_visits)
cv = iter(completed_visits)
n = 0
for s, v in cv:  # missing expected form
    opt = [f for f in v["forms"] if f in ("F.LB", "F.COG")]
    if opt and n < 15:
        f = R.choice(opt)
        v["forms"].remove(f)
        v["values"] = {k: x for k, x in v["values"].items() if k[0] != f}
        plant("missing-expected-form", f"VO|{STUDY}|{s['key']}|{v['oid']}|{v['repeat']}")
        n += 1
    if n >= 15:
        break


def iv_key(s, v, f, ioid):
    return f"IV|{STUDY}|{s['key']}|{v['oid']}|{v['repeat']}|{f}|IG.{f[2:]}|1|{ioid}"


n = 0
for s, v in cv:  # mandatory pulse missing
    if ("F.VS", "I.PULSE") in v["values"] and n < 12:
        del v["values"][("F.VS", "I.PULSE")]
        plant("mandatory-item-missing", f"FI|{STUDY}|{s['key']}|{v['oid']}|{v['repeat']}|F.VS|1")
        n += 1
    if n >= 12:
        break
n = 0
for s, v in cv:  # value outside its code list
    for f, ioid, bad in (("F.ECG", "I.ECGINT", "ABNORMAL"), ("F.DM", "I.SEX", "U")):
        if (f, ioid) in v["values"] and n < 8:
            v["values"][(f, ioid)] = bad
            plant("value-not-in-codelist", iv_key(s, v, f, ioid))
            n += 1
    if n >= 8:
        break
n = 0
for s, v in cv:  # implausible numeric values
    for f, ioid, bad in (("F.VS", "I.SYSBP", lambda: str(R.randint(240, 280))), ("F.VS", "I.WEIGHT", lambda: f"{R.uniform(190, 230):.1f}"),
                         ("F.LB", "I.ALT", lambda: f"{R.uniform(600, 900):.0f}")):
        if (f, ioid) in v["values"] and n < 20:
            v["values"][(f, ioid)] = bad()
            plant("value-out-of-range", iv_key(s, v, f, ioid))
            n += 1
            break
    if n >= 20:
        break
n = 0
for s, v in cv:  # value updates with an audit trail; 10 without a reason
    if ("F.VS", "I.DIABP") in v["values"] and n < 70:
        reason = None if n < 10 else R.choice(["Transcription error", "Source document verified", "Unit corrected"])
        old = v["values"][("F.VS", "I.DIABP")]
        v["audits"].append(("F.VS", "I.DIABP", old, str(int(old) + R.choice([-4, -2, 2, 4])), reason, v["date"] + timedelta(days=R.randint(2, 20))))
        if reason is None:
            plant("change-without-reason", f"AUDIT|{iv_key(s, v, 'F.VS', 'I.DIABP')}")
        n += 1
    if n >= 70:
        break

# ---- consent
for s in subjects:
    first = "v2" if s["scr"] >= VERSIONS[1][1] else "v1"
    signed = s["scr"] + timedelta(days=2) if s.get("late_consent") else s["scr"] - timedelta(days=R.randint(1, 5))
    s["consents"].append((first, signed))
outdated = 0
for s in subjects:
    if s["consents"][0][0] == "v1" and any(v["date"] >= VERSIONS[1][1] for v in s["visits"]):
        if outdated < 6 and s["status"] == "ENROLLED" and not s.get("late_consent"):
            outdated += 1
            plant("consent-outdated", f"{STUDY}|{s['key']}")
            continue
        first_after = min(v["date"] for v in s["visits"] if v["date"] >= VERSIONS[1][1])
        s["consents"].append(("v2", first_after - timedelta(days=R.randint(0, 3))))

# ---- queries and deviations
queries = []
values = [(s, v, f, ioid) for s in subjects for v in s["visits"] for (f, ioid) in v["values"] if ioid not in ("I.VISDAT",)]
R.shuffle(values)
for i, (s, v, f, ioid) in enumerate(values[:60]):
    if i < 35: st, op = "QUERY_CLOSED", v["date"] + timedelta(days=R.randint(3, 10))
    elif i < 45: st, op = "QUERY_ANSWERED", AS_OF - timedelta(days=R.randint(5, 60))
    elif i < 52: st, op = "QUERY_OPEN", AS_OF - timedelta(days=R.randint(1, 30))
    else: st, op = "QUERY_OPEN", AS_OF - timedelta(days=R.randint(35, 120))
    op = max(op, v["date"])
    if st == "QUERY_OPEN" and (AS_OF - op).days > 30:
        plant("query-open-too-long", f"Q|{STUDY}|Q{i+1:04d}")
    queries.append({"study_id": STUDY, "query_id": f"Q{i+1:04d}", "subject_key": s["key"], "visit_oid": v["oid"], "visit_repeat": v["repeat"],
                    "form_oid": f, "item_group_oid": f"IG.{f[2:]}", "item_group_repeat": "1", "item_oid": ioid, "status": st,
                    "opened_on": op.isoformat(), "closed_on": (op + timedelta(days=R.randint(2, 14))).isoformat() if st == "QUERY_CLOSED" else "",
                    "text": "Please verify this value against source."})
devs = []
for s in subjects:
    for v in s["visits"]:
        if v.get("deviation"):
            devs.append((s, "DEV_VISIT_WINDOW", v["oid"], "1", v["date"] + timedelta(days=3), "Visit outside protocol window"))
    for oid in s.get("missed_reported", []):
        devs.append((s, "DEV_MISSED_VISIT", oid, "", s["bl"] + timedelta(days=V[oid][4][2] + 3), "Subject did not attend visit"))
for s in R.sample(on_study, 10):
    devs.append((s, "DEV_PROCEDURE", "", "", s["bl"] + timedelta(days=20), "Procedure not done per protocol"))

# ======================================================================= adverse events and deviation follow-up
# A separate random stream (R2), so everything planted above stays identical whatever happens here.
R2 = random.Random(A.seed + 1000)
TERMS = [("Headache", "Nervous system disorders"), ("Dizziness", "Nervous system disorders"), ("Nausea", "Gastrointestinal disorders"),
         ("Diarrhoea", "Gastrointestinal disorders"), ("Fatigue", "General disorders"), ("Insomnia", "Psychiatric disorders"),
         ("Back pain", "Musculoskeletal disorders"), ("Nasopharyngitis", "Infections"), ("Rash", "Skin disorders"), ("Fall", "Injury")]
SERIOUS_TERMS = [("Syncope", "Nervous system disorders"), ("Pneumonia", "Infections"), ("Atrial fibrillation", "Cardiac disorders"),
                 ("Hip fracture", "Injury"), ("Acute kidney injury", "Renal disorders"), ("Seizure", "Nervous system disorders")]
aes, reports = [], []          # every adverse event and safety report
dspan = lambda d, k: d + timedelta(days=k)
late_ids = {id(s) for s in subjects if s.get("late_consent")}


def add_ae(s, term, start, **kw):
    n = 1 + sum(1 for a in aes if a["s"] is s)
    a = {"s": s, "id": f"{n:02d}", "term": term[0], "body": term[1], "start": start, "end": dspan(start, R2.randint(1, 9)), "sev": "MILD",
         "rel": "NOT RELATED", "out": "RECOVERED/RESOLVED", "acn": "DOSE NOT CHANGED", "ser": False, "crit": [], "aware": None, "expected": None, **kw}
    aes.append(a)
    return a


def key_of(a):
    return f"AE|{STUDY}|{a['s']['key']}|{a['id']}"


def report(a, to, day, typ="INITIAL"):
    reports.append({"a": a, "to": to, "day": day, "type": typ})


def window(s):
    """Dates an event can start without tripping another rule: after consent, at least 45 days before the as-of date."""
    lo = max(min(d for _, d in s["consents"]), s["scr"]) + timedelta(days=3)
    return lo, min(AS_OF - timedelta(days=45), max(v["date"] for v in s["visits"]))


def pick_start(s):
    lo, hi = window(s)
    return lo + timedelta(days=R2.randint(0, (hi - lo).days)) if hi > lo else None


# ordinary events: about 1.3 per randomized subject, never the same term twice
for s in [x for x in subjects if x.get("bl") and id(x) not in late_ids]:
    for term in R2.sample(TERMS, R2.choice([0, 0, 1, 1, 1, 2, 2, 3])):
        st_ = pick_start(s)
        if st_ is None:
            continue
        a = add_ae(s, term, st_, sev=R2.choice(["MILD"] * 6 + ["MODERATE"] * 3 + ["SEVERE"]),
                   rel=R2.choice(["NOT RELATED", "UNLIKELY", "POSSIBLE", "PROBABLE"]), aware=dspan(st_, R2.randint(0, 5)))
        if R2.random() < 0.12:
            a.update(end=None, out=R2.choice(["NOT RECOVERED/NOT RESOLVED", "RECOVERING/RESOLVING"]))
        elif R2.random() < 0.1:
            a["acn"] = R2.choice(["DRUG INTERRUPTED", "DOSE REDUCED"])
ordinary = list(aes)
R2.shuffle(ordinary)
opool = iter(ordinary)


def sae(s, term=None, **kw):
    """A serious event, unrelated unless told otherwise, reported to the sponsor the next day."""
    st_ = pick_start(s)
    a = add_ae(s, term or R2.choice(SERIOUS_TERMS), st_, **{"sev": "SEVERE", "ser": True, "crit": ["AESHOSP"], "aware": dspan(st_, R2.randint(0, 3)), **kw})
    if a["aware"]:
        a["aware"] = max(a["aware"], a["start"])
    return a


# subjects for serious events: one each, so no serious event overlaps another
cand = [s for s in subjects if s["status"] in ("ENROLLED", "COMPLETED") and s.get("bl") and id(s) not in late_ids and pick_start(s)]
R2.shuffle(cand)
spool = iter(cand)
for _ in range(10):                                      # clean: unrelated, reported on time, with a follow-up
    a = sae(next(spool)); report(a, "SPONSOR", dspan(a["aware"], 1)); report(a, "SPONSOR", dspan(a["aware"], 14), "FOLLOW_UP")
for crit, k in (("AESHOSP", 14), ("AESHOSP", 15), ("AESLIFE", 7), ("AESLIFE", 5)):   # clean SUSARs, at or inside their deadline
    a = sae(next(spool), crit=[crit], rel="PROBABLE", expected=False)
    t0 = dspan(a["aware"], 1); report(a, "SPONSOR", t0); report(a, "REGULATOR", dspan(t0, k)); report(a, "ETHICS", dspan(t0, k))
for _ in range(3):                                       # clean: related but expected, so no regulator report needed
    a = sae(next(spool), rel="POSSIBLE", expected=True); report(a, "SPONSOR", a["aware"])
for _ in range(4):
    a = sae(next(spool)); plant("sae-not-reported", key_of(a))
late = []
for i in range(7):                                       # reported 2 to 9 days after awareness; 3 have a deviation
    a = sae(next(spool)); report(a, "SPONSOR", dspan(a["aware"], 2 + i)); late.append(a)
    plant("sae-reported-late", key_of(a))
    if i >= 3:
        plant("sae-late-no-deviation", key_of(a))
for crit, sent in ((["AESLIFE"], 10), (["AESHOSP"], 22), (["AESHOSP"], None)):   # day 10 is late only for the 7-day limit
    a = sae(next(spool), crit=crit, rel="PROBABLE", expected=False)
    t0 = dspan(a["aware"], 1); report(a, "SPONSOR", t0)
    if sent:
        report(a, "REGULATOR", dspan(t0, sent))
    plant("susar-not-reported-in-time", key_of(a))
for _ in range(3):
    a = sae(next(spool), rel="POSSIBLE"); report(a, "SPONSOR", dspan(a["aware"], 1)); plant("related-sae-no-expectedness", key_of(a))
for _ in range(2):
    a = sae(next(spool), aware=None); report(a, "SPONSOR", dspan(a["start"], 2)); plant("sae-aware-date-missing", key_of(a))
for _ in range(3):
    a = sae(next(spool), crit=[]); report(a, "SPONSOR", dspan(a["aware"], 1)); plant("sae-without-criteria", key_of(a))
for _ in range(2):                                       # hospitalized but not marked serious
    a = sae(next(spool), ser=False); plant("seriousness-mismatch", key_of(a))
for _ in range(2):                                       # death criterion, outcome recovered
    a = sae(next(spool), crit=["AESDTH"]); report(a, "SPONSOR", dspan(a["aware"], 1)); plant("fatal-outcome-mismatch", key_of(a))


def fatal(s, died):
    a = add_ae(s, ("Myocardial infarction", "Cardiac disorders"), dspan(died, -1), end=died, sev="SEVERE", ser=True, crit=["AESDTH", "AESHOSP"],
               out="FATAL", acn="NOT APPLICABLE", aware=died)
    report(a, "SPONSOR", dspan(died, 1))


gone = [s for s in withdrawn if id(s) not in late_ids and all(v["date"] <= AS_OF - timedelta(days=10) for v in s["visits"])
        and f"{STUDY}|{s['key']}" not in {x.rsplit("|", 3)[0][3:] for x in planted.get("visit-after-withdrawal", ())}]
fatal(gone[0], max(v["date"] for v in gone[0]["visits"]))                        # clean: withdrawn, died on the day of the last visit
v = max((v for v in gone[1]["visits"]), key=lambda v: v["date"])                  # last visit recorded after death
fatal(gone[1], v["date"] - timedelta(days=1)); plant("visit-after-death", f"VO|{STUDY}|{gone[1]['key']}|{v['oid']}|{v['repeat']}")
s = next(x for x in cand if x["status"] == "ENROLLED" and not any(a["s"] is x and a["ser"] for a in aes)
         and max(v["date"] for v in x["visits"]) <= AS_OF - timedelta(days=5))
fatal(s, dspan(max(v["date"] for v in s["visits"]), 2)); plant("fatal-ae-subject-active", f"{STUDY}|{s['key']}")

for _ in range(5):
    a = next(opool); a["rel"] = ""; plant("ae-not-assessed", key_of(a))
for _ in range(3):
    a = next(opool); a["sev"] = ""; plant("ae-not-assessed", key_of(a))
n = 0
for a in opool:                                          # recovered with no end date; dates reversed; overlapping duplicate
    if a["end"] is None:
        continue
    if n < 4:
        a["end"] = None; plant("ae-outcome-date-mismatch", key_of(a))
    elif n < 6:
        a["end"] = dspan(a["start"], -2); plant("ae-ends-before-start", key_of(a))
    elif n < 10:
        b_ = add_ae(a["s"], (a["term"], a["body"]), a["end"], sev=a["sev"], rel=a["rel"], aware=a["end"])
        plant("duplicate-ae", key_of(b_))
    else:
        break
    n += 1
for s in [x for x in subjects if x.get("bl") and id(x) not in late_ids][5:8]:     # started before the first consent
    a = add_ae(s, ("Arthralgia", "Musculoskeletal disorders"), min(d for _, d in s["consents"]) - timedelta(days=10))
    plant("ae-before-consent", key_of(a))

# ---- deviations: what happened when, how it was classified and whether it was resolved
DEV_IMPORTANT = {"DEV_CONSENT", "DEV_SAFETY_REPORTING"}
dev_rows = []                                            # dicts; the planted ones are changed below


def add_dev(s, cat, oid, rep, reported, txt, occurred, ae_id=""):
    dev_rows.append({"s": s, "cat": cat, "oid": oid, "rep": rep, "reported": reported, "text": txt, "occurred": occurred, "ae": ae_id,
                     "cls": "IMPORTANT" if cat in DEV_IMPORTANT else "NOT_IMPORTANT",
                     "resolved": min(dspan(reported, R2.randint(3, 25)), AS_OF), "fix": "Site reminded of the protocol requirement"})
    return dev_rows[-1], f"DEV|{STUDY}|D{len(dev_rows):04d}"


for (s, cat, oid, rep, d, txt) in devs:
    when = d - timedelta(days=3) if cat != "DEV_PROCEDURE" else d - timedelta(days=2)
    add_dev(s, cat, oid, rep, d, txt, when)
for i, (s, oid, rep) in enumerate((s, "SE.SCR", "1") for s in subjects if s.get("late_consent")):
    if i < 3:                                            # 3 of the 5 visits before consent have a consent deviation
        add_dev(s, "DEV_CONSENT", oid, rep, dspan(s["scr"], 5), "Screening procedures done before consent was signed", s["scr"])
    else:
        plant("pre-consent-visit-not-reported", f"VO|{STUDY}|{s['key']}|{oid}|{rep}")
for a in late[:3]:
    add_dev(a["s"], "DEV_SAFETY_REPORTING", "", "", dspan(a["aware"], 12), "Serious adverse event reported to the sponsor late", dspan(a["aware"], 2), a["id"])
fresh = [i for i, r in enumerate(dev_rows) if r["cat"] == "DEV_PROCEDURE"]
for i in fresh[:4]:
    dev_rows[i]["cls"] = ""; plant("deviation-not-classified", f"DEV|{STUDY}|D{i + 1:04d}")
for i in fresh[4:6]:
    dev_rows[i]["occurred"] = dspan(dev_rows[i]["reported"], 4); plant("deviation-reported-before-it-happened", f"DEV|{STUDY}|D{i + 1:04d}")
for s in [x for x in on_study if id(x) not in late_ids][:5]:      # eligibility deviations, important; 3 never resolved, 1 recent, 1 resolved
    k = sum(r["cat"] == "DEV_ELIGIBILITY" for r in dev_rows)
    rep_on = AS_OF - timedelta(days=20) if k == 3 else AS_OF - timedelta(days=60 + 10 * k)
    r, dk = add_dev(s, "DEV_ELIGIBILITY", "", "", max(rep_on, dspan(s["bl"], 2)) if k == 3 else rep_on, "Subject randomized without meeting a criterion", min(s["bl"], rep_on))
    r["cls"] = "IMPORTANT"
    if k != 4:
        r["resolved"] = None
    if k < 3:
        plant("important-deviation-open", dk)
in_win = [(s, v) for s in on_study for v in s["visits"] if v["oid"] == "SE.W2" and v["repeat"] == "1"
          and V["SE.W2"][4][1] <= (v["date"] - s["bl"]).days <= V["SE.W2"][4][2]]
for s, v in in_win[:3]:
    _, dk = add_dev(s, "DEV_VISIT_WINDOW", "SE.W2", "1", dspan(v["date"], 3), "Visit outside protocol window", v["date"])
    plant("window-deviation-but-in-window", dk)
for s, v in in_win[3:5]:
    _, dk = add_dev(s, "DEV_MISSED_VISIT", "SE.W2", "", dspan(v["date"], 3), "Subject did not attend visit", v["date"])
    plant("missed-deviation-but-visit-done", dk)

# ======================================================================= dosing and drug accountability
# Third random stream (R3). One capsule a day; a kit of 100 is dispensed at baseline, weeks 4, 8, 12 and 16 and returned at the next one.
R3 = random.Random(A.seed + 2000)
PRODUCTS = {"PBO": "Placebo capsule", "DS25": "Drug S 25 mg capsule", "DS50": "Drug S 50 mg capsule"}
REGIMEN = {"ARM.PBO": ("PBO", 0.0), "ARM.LOW": ("DS25", 25.0), "ARM.HIGH": ("DS50", 50.0)}
kits, moves, doses = [], [], []
drug_devs = []


def new_kit(site, prod, received):
    kits.append({"num": f"K{len(kits) + 1:05d}", "prod": prod, "site": site, "lot": f"LOT-{prod}-{R3.randint(1, 4)}", "exp": date(2027, 12, 31), "q": None, "rel": None,
                 "recv": received, "users": []})
    return kits[-1]


def move(k, typ, s, day, units):
    moves.append({"k": k, "type": typ, "s": s, "day": day, "units": units})
    return moves[-1]


def add_dose(s, k, start, end, prod, amt, given=True, reason=""):
    n = 1 + sum(1 for d in doses if d["s"] is s)
    doses.append({"s": s, "id": f"{n:02d}", "k": k, "start": start, "end": end, "prod": prod, "amt": amt, "unit": "mg", "given": given, "reason": reason})
    return doses[-1]


dkey = lambda d: f"DOSE|{STUDY}|{d['s']['key']}|{d['id']}"
kkey = lambda k: f"KIT|{STUDY}|{k['num']}"
death = {id(a["s"]): a["end"] for a in aes if a["out"] == "FATAL" and a["ser"]}
course = []                                              # one per dispensed kit: subject, kit, dose, dispense and return movements
for s in subjects:
    if not s.get("bl") or s.get("arm_blank") or s["status"] not in ("ENROLLED", "COMPLETED", "WITHDRAWN"):
        continue
    prod, amt = REGIMEN[s["arm"]]
    stop = min([d for d in (s["withdrawn"], death.get(id(s)), AS_OF) if d])
    seen = {v["oid"]: v["date"] for v in s["visits"] if v["repeat"] == "1"}
    days = [seen[o] for o in ("SE.BL", "SE.W4", "SE.W8", "SE.W12", "SE.W16") if o in seen and seen[o] < stop]
    final = seen.get("SE.W24")
    for i, d0 in enumerate(days):
        d1 = days[i + 1] if i + 1 < len(days) else (final if final and final <= stop else stop if s["status"] != "ENROLLED" or id(s) in death else None)
        k = new_kit(s["site"], prod, dspan(d0, -R3.randint(5, 30)))
        disp = move(k, "DISPENSED", s, d0, 100)
        ret = None
        if d1:
            ret = move(k, "RETURNED", s, d1, max(0, 100 - (d1 - d0).days + (R3.choice([0, 0, 0, 1]) if (d1 - d0).days > 20 else 0)))
        course.append({"s": s, "k": k, "dose": add_dose(s, k, d0, dspan(d1, -1) if d1 else None, prod, amt), "disp": disp, "ret": ret})
for site, _ in SITES:                                    # stock on the shelf, never dispensed
    for prod in PRODUCTS:
        for _i in range(3):
            new_kit(site, prod, AS_OF - timedelta(days=30))
pack = [c for c in course if c["ret"] and 21 <= (c["ret"]["day"] - c["disp"]["day"]).days <= 60 and id(c["s"]) not in late_ids and id(c["s"]) not in death
        and c["s"]["status"] in ("ENROLLED", "COMPLETED")]
R3.shuffle(pack)
cseen = set()
cpool = iter([c for c in pack if not (id(c["s"]) in cseen or cseen.add(id(c["s"])))])   # one planted problem per subject


def drug_dev(c, dose_=None, kit_=None):
    drug_devs.append((c, dose_, kit_))


for i in range(5):                                       # the wrong product; 2 have a deviation (the kit stays right, the dose record names another product)
    c = next(cpool)
    c["dose"]["prod"], c["dose"]["amt"] = next((p, a) for arm, (p, a) in REGIMEN.items() if arm != c["s"]["arm"])
    c["dose"]["k"] = None
    plant("dose-wrong-product", dkey(c["dose"]))
    if i < 2: drug_dev(c, dose_=c["dose"])
    else: plant("dose-error-no-deviation", dkey(c["dose"]))
for _ in range(2):                                       # kit for another arm dispensed
    c = next(cpool); c["k"]["prod"] = next(p for arm, (p, _a) in REGIMEN.items() if arm != c["s"]["arm"]); plant("kit-wrong-product", kkey(c["k"]))
active_arm = lambda: next(c for c in cpool if c["s"]["arm"] != "ARM.PBO")   # placebo has no dose to change
for _ in range(3):
    c = active_arm(); c["dose"]["amt"] *= 2; plant("dose-above-planned", dkey(c["dose"]))
for _ in range(3):
    c = active_arm(); c["dose"]["amt"] /= 2; plant("dose-reduction-unexplained", dkey(c["dose"]))
c = active_arm(); c["dose"]["amt"] /= 2; drug_dev(c, dose_=c["dose"])       # clean: reduced, with a deviation
for _ in range(2):
    c = active_arm(); c["dose"]["amt"], c["dose"]["unit"] = c["dose"]["amt"] / 1000, "g"; plant("dose-unit-differs", dkey(c["dose"]))
for _ in range(2):
    c = next(cpool); c["dose"]["end"] = dspan(c["dose"]["start"], -3); plant("dose-dates-reversed", dkey(c["dose"]))
for _ in range(3):                                       # a second record of the same period
    c = next(cpool); d = add_dose(c["s"], None, dspan(c["dose"]["end"], -2), c["dose"]["end"], c["dose"]["prod"], c["dose"]["amt"])
    plant("dose-periods-overlap", dkey(d))
for i in range(10):                                      # missed days: 4 with no reason
    c = next(cpool); d0 = dspan(c["dose"]["start"], 5)
    d = add_dose(c["s"], None, d0, d0, c["dose"]["prod"], None, given=False, reason="" if i < 4 else R3.choice(["Subject forgot", "Held while unwell"]))
    if i < 4: plant("missed-dose-no-reason", dkey(d))
for _ in range(2):                                       # expired when dispensed, so dosing from it is out of date too
    c = next(cpool); c["k"]["exp"] = dspan(c["disp"]["day"], -4)
    plant("expired-kit-dispensed", kkey(c["k"])); plant("expired-kit-dosed", dkey(c["dose"]))
for _ in range(2):                                       # expired while in use
    c = next(cpool); c["k"]["exp"] = dspan(c["disp"]["day"], 10); plant("expired-kit-dosed", dkey(c["dose"]))
c = next(cpool); c["k"]["exp"] = c["dose"]["end"]        # clean: last dose on the day it expires
for _ in range(2):
    c = next(cpool); c["k"]["q"] = dspan(c["disp"]["day"], -3); plant("quarantined-kit-dispensed", kkey(c["k"]))
c = next(cpool); c["k"]["q"], c["k"]["rel"] = dspan(c["disp"]["day"], -3), dspan(c["disp"]["day"], -1)    # clean: released before use
for _ in range(2):                                       # a returned kit handed to a second subject at the same site on the same arm, who lost it
    c = next(cpool)
    o = next(x for x in pack if x["s"]["site"] == c["s"]["site"] and x["s"]["arm"] == c["s"]["arm"] and x["s"] is not c["s"])
    move(c["k"], "DISPENSED", o["s"], dspan(c["ret"]["day"], 2), c["ret"]["units"]); move(c["k"], "LOST", o["s"], dspan(c["ret"]["day"], 5), c["ret"]["units"])
    plant("kit-dispensed-twice", kkey(c["k"]))
for _ in range(3):
    c = next(cpool); c["k"]["site"] = next(x for x, _n in SITES if x != c["s"]["site"]); plant("kit-dispensed-wrong-site", kkey(c["k"]))
for i in range(4):                                       # never received, or received after it was dispensed
    c = next(cpool); c["k"]["recv"] = None if i < 2 else dspan(c["disp"]["day"], 6); plant("kit-dispensed-not-received", kkey(c["k"]))
for _ in range(2):
    c = next(cpool); c["ret"]["units"] = 110; plant("kit-over-returned", kkey(c["k"]))
for i in range(8):                                       # took too few (5) or too many (3); 3 have a deviation
    c = next(cpool); n = (c["ret"]["day"] - c["disp"]["day"]).days
    c["ret"]["units"] = 100 - (int(n * 0.6) if i < 5 else int(n * 1.5)); plant("compliance-out-of-range", kkey(c["k"]))
    if i in (0, 1, 5): drug_dev(c, kit_=c["k"])
    else: plant("compliance-no-deviation", kkey(c["k"]))
n_ret = 0
for c in cpool:                                          # never returned, subject finished; and 2 clean ones recorded as lost
    if c["s"]["status"] != "COMPLETED":
        continue
    moves.remove(c["ret"])
    if n_ret < 5: plant("kit-not-returned", kkey(c["k"]))
    else: move(c["k"], "LOST", c["s"], c["ret"]["day"], 40)
    n_ret += 1
    if n_ret == 7:
        break
late_stop = [c for c in course if c["s"]["status"] == "WITHDRAWN" and c["ret"] and c["ret"]["day"] == c["s"]["withdrawn"] and id(c["s"]) not in death]
for c in late_stop[:2]:                                  # kept dosing after withdrawing
    c["dose"]["end"] = dspan(c["s"]["withdrawn"], 4); plant("dose-after-withdrawal", dkey(c["dose"]))
dead = next(x for x in course[::-1] if id(x["s"]) in death and x["s"] is gone[1])
dead["dose"]["end"] = dspan(death[id(gone[1])], 1); plant("dose-after-death", dkey(dead["dose"]))
if dead["dose"]["end"] > gone[1]["withdrawn"]:
    plant("dose-after-withdrawal", dkey(dead["dose"]))
for s in [x for x in subjects if x.get("arm_blank")]:    # dosed although the IRT has no arm for them
    d = add_dose(s, None, s["bl"], dspan(s["bl"], 27), "DS25", 25.0); plant("dose-without-arm", dkey(d))
for c in [x for x in course if x["dose"]["start"] == x["s"]["bl"] and id(x["s"]) not in late_ids and x["s"]["status"] == "COMPLETED"][-2:]:
    d0 = min(d for _, d in c["s"]["consents"]) - timedelta(days=2)                  # a run-in dose given before consent
    d = add_dose(c["s"], None, d0, d0, c["dose"]["prod"], c["dose"]["amt"]); plant("dose-before-consent", dkey(d))
stopped = 0
planted_aes = {x for r in planted for x in planted[r] if x.startswith("AE|")}
for a in aes:                                            # study drug stopped for an event, yet later kits were still used
    if stopped == 2: break
    if a["ser"] or a["end"] is None or key_of(a) in planted_aes or a["s"]["site"] in ODM20_SITES or a["s"]["status"] != "COMPLETED": continue
    after = [d for d in doses if d["s"] is a["s"] and d["given"] and d["start"] > a["end"]]
    if not after: continue
    a["acn"] = "DRUG WITHDRAWN"; stopped += 1
    for d in after: plant("dose-after-drug-withdrawn", dkey(d))
for c, d_, k_ in drug_devs:
    r, _dk = add_dev(c["s"], "DEV_STUDY_DRUG", "", "", dspan(c["ret"]["day"], 3), "Study drug not taken as planned", c["ret"]["day"])
    r["dose"], r["kit"] = d_["id"] if d_ else "", k_["num"] if k_ else ""

EX_VARS = [("STUDYID", "Study Identifier"), ("DOMAIN", "Domain Abbreviation"), ("USUBJID", "Unique Subject Identifier"), ("ECSEQ", "Sequence Number"), ("ECSPID", "Sponsor-Defined Identifier"),
           ("ECREFID", "Reference ID"), ("ECTRT", "Name of Treatment"), ("ECOCCUR", "Occurrence"), ("ECREASOC", "Reason for Occur Value"), ("ECDOSE", "Dose"),
           ("ECDOSU", "Dose Units"), ("ECSTDTC", "Start Date/Time of Treatment"), ("ECENDTC", "End Date/Time of Treatment")]
ec = [[STUDY, "EC", f"{STUDY}-{d['s']['key']}", int(d["id"]), d["id"], d["k"]["num"] if d["k"] else "", d["prod"], "Y" if d["given"] else "N", d["reason"], d["amt"],
       d["unit"], d["start"].isoformat(), d["end"].isoformat() if d["end"] else ""] for d in doses if d["s"]["site"] not in ODM20_SITES]
(OUT / "sdtm" / "ec.json").write_text(json.dumps({
    "datasetJSONCreationDateTime": "2026-11-27T06:00:00", "datasetJSONVersion": "1.1.0", "fileOID": f"{STUDY}.EC", "originator": "Trial Conduct synthetic generator",
    "studyOID": STUDY, "metaDataVersionOID": "MDV.SDTM", "itemGroupOID": "IG.EC", "records": len(ec), "name": "EC", "label": "Exposure as Collected",
    "columns": [{"itemOID": f"IT.EC.{v}", "name": v, "label": lab, "dataType": {"ECSEQ": "integer", "ECDOSE": "double"}.get(v, "string")} for v, lab in EX_VARS],
    "rows": ec}, indent=0))
meds = []
for d in [x for x in doses if x["s"]["site"] in ODM20_SITES]:
    period = {"start": d["start"].isoformat(), **({"end": d["end"].isoformat()} if d["end"] else {})}
    m = {"resourceType": "MedicationAdministration", "id": f"{d['s']['key']}-{d['id']}", "identifier": [{"value": d["id"]}],
         "status": "not-done" if not d["given"] else "completed" if d["end"] else "in-progress",
         "medication": {"concept": {"coding": [{"code": d["prod"], "display": PRODUCTS[d["prod"]]}]}}, "subject": {"identifier": {"value": d["s"]["key"]}},
         "supportingInformation": [{"type": "ResearchStudy", "identifier": {"value": STUDY}}], "occurencePeriod": period}
    if d["reason"]: m["statusReason"] = [{"text": d["reason"]}]
    if d["amt"] is not None: m["dosage"] = {"dose": {"value": d["amt"], "unit": d["unit"]}}
    meds.append({"resource": m})
    d["fhir"] = True
(OUT / "fhir-med" / "Bundle-doses.json").write_text(json.dumps({"resourceType": "Bundle", "type": "collection", "entry": meds}, indent=1))
planted["expired-kit-dosed"] = {x for x in planted["expired-kit-dosed"] if not any(dkey(d) == x and d.get("fhir") for d in doses)}   # FHIR doses carry no kit number
for k in kits:
    if k["recv"]: move(k, "RECEIVED", None, k["recv"], 100)
moves.sort(key=lambda m: (m["day"], m["k"]["num"]))

# SDTM AE as Dataset-JSON (sites S01-S06) and FHIR R5 AdverseEvent (S07-S08), the way two different EDCs would deliver them
AE_VARS = [("STUDYID", "Study Identifier"), ("DOMAIN", "Domain Abbreviation"), ("USUBJID", "Unique Subject Identifier"), ("AESEQ", "Sequence Number"),
           ("AESPID", "Sponsor-Defined Identifier"), ("AETERM", "Reported Term for the Adverse Event"), ("AEDECOD", "Dictionary-Derived Term"),
           ("AEBODSYS", "Body System or Organ Class"), ("AESEV", "Severity/Intensity"), ("AESER", "Serious Event"), ("AEACN", "Action Taken with Study Treatment"),
           ("AEREL", "Causality"), ("AEOUT", "Outcome of Adverse Event"), ("AESCONG", "Congenital Anomaly or Birth Defect"),
           ("AESDISAB", "Persist or Signif Disability/Incapacity"), ("AESDTH", "Results in Death"), ("AESHOSP", "Requires or Prolongs Hospitalization"),
           ("AESLIFE", "Is Life Threatening"), ("AESMIE", "Other Medically Important Serious Event"), ("AESTDTC", "Start Date/Time of Adverse Event"),
           ("AEENDTC", "End Date/Time of Adverse Event")]
sdtm_rows = []
for a in [x for x in aes if x["s"]["site"] not in ODM20_SITES]:
    rec = {"STUDYID": STUDY, "DOMAIN": "AE", "USUBJID": f"{STUDY}-{a['s']['key']}", "AESEQ": int(a["id"]), "AESPID": a["id"], "AETERM": a["term"].lower(),
           "AEDECOD": a["term"], "AEBODSYS": a["body"], "AESEV": a["sev"], "AESER": "Y" if a["ser"] else "N", "AEACN": a["acn"], "AEREL": a["rel"],
           "AEOUT": a["out"], "AESTDTC": a["start"].isoformat(), "AEENDTC": a["end"].isoformat() if a["end"] else ""}
    for c in ("AESCONG", "AESDISAB", "AESDTH", "AESHOSP", "AESLIFE", "AESMIE"):
        rec[c] = "Y" if c in a["crit"] else "N"
    sdtm_rows.append([rec[v] for v, _ in AE_VARS])
(OUT / "sdtm" / "ae.json").write_text(json.dumps({
    "datasetJSONCreationDateTime": "2026-11-27T06:00:00", "datasetJSONVersion": "1.1.0", "fileOID": f"{STUDY}.AE", "originator": "Trial Conduct synthetic generator",
    "studyOID": STUDY, "metaDataVersionOID": "MDV.SDTM", "itemGroupOID": "IG.AE", "records": len(sdtm_rows), "name": "AE", "label": "Adverse Events",
    "columns": [{"itemOID": f"IT.AE.{v}", "name": v, "label": lab, "dataType": "integer" if v == "AESEQ" else "string"} for v, lab in AE_VARS],
    "rows": sdtm_rows}, indent=0))
IG_AE, NCI = "http://hl7.org/fhir/uv/ae-research-ig/StructureDefinition", "http://ncicb.nci.nih.gov/xml/owl/EVS/Thesaurus.owl"
NCI_CRIT = {"AESDTH": "C48275", "AESLIFE": "C84266", "AESHOSP": "C83052"}
NCI_OUT = {"RECOVERED/RESOLVED": "C49498", "RECOVERING/RESOLVING": "C49496", "NOT RECOVERED/NOT RESOLVED": "C49494", "FATAL": "C48275"}
bundle = []
for a in [x for x in aes if x["s"]["site"] in ODM20_SITES]:
    r = {"resourceType": "AdverseEvent", "id": f"{a['s']['key']}-{a['id']}", "meta": {"profile": [f"{IG_AE}/AdverseEvent-clinical-research"]},
         "extension": [{"url": f"{IG_AE}/seriousness-criteria", "extension": [
             {"url": "criterionCode", "valueCodeableConcept": {"coding": [{"system": NCI, "code": c}]}},
             {"url": "criterionPresent", "valueBoolean": k in a["crit"]}]} for k, c in NCI_CRIT.items() if a["ser"] or a["crit"]],
         "identifier": [{"value": a["id"]}], "status": "completed", "actuality": "actual", "code": {"coding": [{"display": a["term"]}], "text": a["term"].lower()},
         "subject": {"identifier": {"value": a["s"]["key"]}}, "occurrencePeriod": {"start": a["start"].isoformat()}, "study": [{"identifier": {"value": STUDY}}],
         "seriousness": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/adverse-event-seriousness", "code": "serious" if a["ser"] else "non-serious"}]},
         "outcome": [{"coding": [{"system": NCI, "code": NCI_OUT[a["out"]]}]}]}
    if a["end"]: r["occurrencePeriod"]["end"] = a["end"].isoformat()
    if a["aware"]: r["detected"] = a["aware"].isoformat()
    if a["expected"] is not None: r["expectedInResearchStudy"] = a["expected"]
    if a["sev"]: r["extension"].append({"url": f"{IG_AE}/ae-severity", "valueCodeableConcept": {"coding": [
        {"system": "http://terminology.hl7.org/CodeSystem/adverse-event-severity", "code": a["sev"].lower()}]}})
    if a["rel"]: r["suspectEntity"] = [{"instanceCodeableConcept": {"text": "Drug S"}, "causality": {"entityRelatedness": {"text": a["rel"].capitalize()}}}]
    if not r["extension"]: del r["extension"]
    bundle.append({"resource": r})
(OUT / "fhir-ae" / "Bundle-adverse-events.json").write_text(json.dumps({"resourceType": "Bundle", "type": "collection", "entry": bundle}, indent=1))

# ======================================================================= ODM
# Both versions are written to validate against the official CDISC schemas (checked by validation/check_odm_schema.py).
# ODM 1.3.2: FormDef/FormRef/FormData. ODM 2.0: no forms; a form is an ItemGroupDef of Type="Form", visits hold
# ItemGroupData directly, StudyEventGroupDef carries arm and epoch, timing sits in Protocol/StudyTimings.
NS13, NS20 = "http://www.cdisc.org/ns/odm/v1.3", "http://www.cdisc.org/ns/odm/v2.0"
NOW = datetime(2026, 11, 27, 6, 0).isoformat()


def el(parent, tag, **attrs):
    return ET.SubElement(parent, tag, {k: str(v) for k, v in attrs.items() if v is not None})


def tt(parent, tag, text):
    e = el(parent, tag)
    el(e, "TranslatedText", **{"xml:lang": "en"}).text = text
    return e


def odm_root(ns, version, ftype, tag):
    return ET.Element("ODM", {"xmlns": ns, "ODMVersion": version, "FileType": ftype, "FileOID": f"{STUDY}-{tag}",
                              "CreationDateTime": NOW})


UNIT = {"I.SYSBP": "MU.MMHG", "I.DIABP": "MU.MMHG", "I.PULSE": "MU.BPM", "I.WEIGHT": "MU.KG", "I.ALT": "MU.UL", "I.CREAT": "MU.MGDL",
        "I.HGB": "MU.GDL", "I.QTCF": "MU.MS"}


def admin(root, v20):
    ad = el(root, "AdminData", StudyOID=STUDY)
    for i, (sid, _n) in enumerate(SITES):  # Users first, then Locations (schema order)
        u = el(ad, "User", OID=f"INV.{sid}", UserType="Investigator")
        if v20:
            el(u, "FullName").text = f"Synthetic Investigator {i+1}"
        else:
            el(u, "FirstName").text = "Synthetic"; el(u, "LastName").text = f"Investigator {i+1}"
    for sid, sname in SITES:
        loc = el(ad, "Location", OID=sid, Name=sname, **({} if v20 else {"LocationType": "Site"}))
        for ver, eff, _ in VERSIONS:  # which protocol version applies at this site, from when
            el(loc, "MetaDataVersionRef", StudyOID=STUDY, MetaDataVersionOID=ver, EffectiveDate=eff.isoformat())


# ---- ODM 1.3.2 metadata
root = odm_root(NS13, "1.3.2", "Snapshot", "metadata-1.3.2")
st = el(root, "Study", OID=STUDY)
gv = el(st, "GlobalVariables")
el(gv, "StudyName").text = STUDY; el(gv, "StudyDescription").text = "A fictional phase 3 study of drug S"; el(gv, "ProtocolName").text = STUDY
bd = el(st, "BasicDefinitions")
for oid, sym in (("MU.MMHG", "mmHg"), ("MU.BPM", "beats/min"), ("MU.KG", "kg"), ("MU.UL", "U/L"), ("MU.MGDL", "mg/dL"), ("MU.GDL", "g/dL"), ("MU.MS", "ms")):
    tt(el(bd, "MeasurementUnit", OID=oid, Name=sym), "Symbol", sym)
for ver, eff, _ in VERSIONS:
    mdv = el(st, "MetaDataVersion", OID=ver, Name=f"Protocol {ver}")
    pr = el(mdv, "Protocol")
    for i, v in enumerate(VISITS):
        el(pr, "StudyEventRef", StudyEventOID=v[0], OrderNumber=i + 1, Mandatory="No" if v[2] == "Unscheduled" else "Yes")
    for oid, name, typ, _e, _t, forms, _arm in VISITS:
        se = el(mdv, "StudyEventDef", OID=oid, Name=name, Repeating="Yes" if oid == "SE.UNS" else "No", Type=typ)
        for f in forms:
            el(se, "FormRef", FormOID=f, Mandatory="Yes")
    for f, fname in FORMS.items():
        el(el(mdv, "FormDef", OID=f, Name=fname, Repeating="No"), "ItemGroupRef", ItemGroupOID=f"IG.{f[2:]}", Mandatory="Yes")
    for f, fname in FORMS.items():
        ig = el(mdv, "ItemGroupDef", OID=f"IG.{f[2:]}", Name=fname, Repeating="No")
        for k, (ioid, it) in enumerate([(i, x) for i, x in ITEMS.items() if x[0] == f]):
            el(ig, "ItemRef", ItemOID=ioid, OrderNumber=k + 1, Mandatory="Yes" if it[6] else "No")
    for ioid, (f, name, dt, cl, lo, hi, mand, _g) in ITEMS.items():
        idf = el(mdv, "ItemDef", OID=ioid, Name=name, DataType=dt)
        tt(idf, "Question", name)
        if ioid in UNIT: el(idf, "MeasurementUnitRef", MeasurementUnitOID=UNIT[ioid])
        for comp, val in (("GE", lo), ("LE", hi)):
            if val is not None:
                el(el(idf, "RangeCheck", Comparator=comp, SoftHard="Soft"), "CheckValue").text = str(val)
        if cl: el(idf, "CodeListRef", CodeListOID=cl)
    for cl, items in CODELISTS.items():
        c = el(mdv, "CodeList", OID=cl, Name=cl, DataType="text")
        for code, dec in items:
            tt(el(c, "CodeListItem", CodedValue=code), "Decode", dec)
admin(root, False)
ET.ElementTree(root).write(OUT / "odm" / "metadata.xml", encoding="UTF-8", xml_declaration=True)

# ---- ODM 2.0 metadata: the same design, plus arms, epochs and visit timing (which 1.3.2 can't carry)
root = odm_root(NS20, "2.0", "Snapshot", "metadata-2.0")
st = el(root, "Study", OID=STUDY, StudyName=STUDY, ProtocolName=STUDY)
EPOCH_SEQ = {e: i + 1 for i, e in enumerate(EPOCHS)}
for ver, eff, _ in VERSIONS:
    mdv = el(st, "MetaDataVersion", OID=ver, Name=f"Protocol {ver}")
    pr = el(mdv, "Protocol")
    ss = el(pr, "StudyStructure")
    for a, n in ARMS:
        el(ss, "Arm", OID=a, Name=n)
    for e, (n, _type) in EPOCHS.items():
        el(ss, "Epoch", OID=e, Name=n, SequenceNumber=EPOCH_SEQ[e])
    tms = el(el(pr, "StudyTimings"), "StudyTiming", OID="ST.MAIN", Name="Visit schedule")
    for oid, name, _t, _e, timing, _f, _arm in VISITS:
        if timing and timing[0] > 0:  # windows after day 0, relative to baseline
            t, lo, hi = timing
            el(tms, "RelativeTimingConstraint", OID=f"RTC.{oid}", Name=f"{name} window", PredecessorOID="SE.BL", SuccessorOID=oid,
               Type="StartToStart", TimepointRelativeTarget=f"P{t}D", TimepointPreWindow=f"P{t - lo}D", TimepointPostWindow=f"P{hi - t}D")
    groups = {}
    for oid, _n, _t, ep, _tm, _f, arm in VISITS:
        groups.setdefault((ep, arm), []).append(oid)
    for (ep, arm), _oids in groups.items():
        el(pr, "StudyEventGroupRef", StudyEventGroupOID=f"SEG.{ep[3:]}{'.' + arm[4:] if arm else ''}", Mandatory="Yes")
    for (ep, arm), oids in groups.items():
        g = el(mdv, "StudyEventGroupDef", OID=f"SEG.{ep[3:]}{'.' + arm[4:] if arm else ''}", Name=f"{EPOCHS[ep][0]}{' (' + arm + ')' if arm else ''}",
               EpochOID=ep, **({"ArmOID": arm} if arm else {}))
        for o in oids:
            el(g, "StudyEventRef", StudyEventOID=o, OrderNumber=[v[0] for v in VISITS].index(o) + 1, Mandatory="No" if V[o][2] == "Unscheduled" else "Yes")
    for oid, name, typ, _e, _t, forms, _arm in VISITS:
        se = el(mdv, "StudyEventDef", OID=oid, Name=name, Repeating="Yes" if oid == "SE.UNS" else "No", Type=typ)
        for f in forms:
            el(se, "ItemGroupRef", ItemGroupOID=f, Mandatory="Yes")
    for f, fname in FORMS.items():
        el(el(mdv, "ItemGroupDef", OID=f, Name=fname, Repeating="No", Type="Form"), "ItemGroupRef", ItemGroupOID=f"IG.{f[2:]}", Mandatory="Yes")
    for f, fname in FORMS.items():
        ig = el(mdv, "ItemGroupDef", OID=f"IG.{f[2:]}", Name=fname, Repeating="No", Type="Section")
        for k, (ioid, it) in enumerate([(i, x) for i, x in ITEMS.items() if x[0] == f]):
            el(ig, "ItemRef", ItemOID=ioid, OrderNumber=k + 1, Mandatory="Yes" if it[6] else "No")
    for ioid, (f, name, dt, cl, lo, hi, mand, _g) in ITEMS.items():
        idf = el(mdv, "ItemDef", OID=ioid, Name=name, DataType=dt)
        tt(idf, "Question", name)
        for comp, val in (("GE", lo), ("LE", hi)):
            if val is not None:
                el(el(idf, "RangeCheck", Comparator=comp, SoftHard="Soft"), "CheckValue").text = str(val)
        if cl: el(idf, "CodeListRef", CodeListOID=cl)
    for cl, items in CODELISTS.items():
        c = el(mdv, "CodeList", OID=cl, Name=cl, DataType="text")
        for code, dec in items:
            tt(el(c, "CodeListItem", CodedValue=code), "Decode", dec)
admin(root, True)
for e in root.iter("TranslatedText"):
    e.set("Type", "text/plain")  # required in ODM 2.0
ET.ElementTree(root).write(OUT / "odm" / "metadata-odm2.xml", encoding="UTF-8", xml_declaration=True)

# ---- clinical data, one file per site
QSTATE = {"QUERY_OPEN": "Open", "QUERY_ANSWERED": "Answered", "QUERY_CLOSED": "Closed"}
odm_queries = {}  # (subject, visit, repeat, form, item) -> query, for the ODM 2.0 sites (native Query elements)
for qy in queries:
    s_site = qy["subject_key"].split("-")[0]
    if s_site in ODM20_SITES:
        odm_queries[(qy["subject_key"], qy["visit_oid"], qy["visit_repeat"], qy["form_oid"], qy["item_oid"])] = qy
queries = [qy for qy in queries if qy["subject_key"].split("-")[0] not in ODM20_SITES]


def audit_record(parent, sid, who, when, why):
    ar = el(parent, "AuditRecord")
    el(ar, "UserRef", UserOID=who); el(ar, "LocationRef", LocationOID=sid)
    el(ar, "DateTimeStamp").text = when
    if why: el(ar, "ReasonForChange").text = why


for sid, _ in SITES:
    v20 = sid in ODM20_SITES
    root = odm_root(NS20 if v20 else NS13, "2.0" if v20 else "1.3.2", "Transactional", f"clinical-{sid}")
    blocks = {}
    for s in [x for x in subjects if x["site"] == sid]:
        for v in s["visits"]:
            ver = "v2" if v["date"] >= VERSIONS[1][1] else "v1"
            if ver not in blocks:
                blocks[ver] = el(root, "ClinicalData", StudyOID=STUDY, MetaDataVersionOID=ver)
            key = (ver, s["key"])
            sd = blocks.get(key)
            if sd is None:
                sd = el(blocks[ver], "SubjectData", SubjectKey=s["key"], TransactionType="Insert")
                el(sd, "SiteRef", LocationOID=sid)
                blocks[key] = sd
            se = el(sd, "StudyEventData", StudyEventOID=v["oid"], StudyEventRepeatKey=v["repeat"])
            for f in v["forms"]:
                if v20:  # the form is an item group; its section is a nested item group
                    ig = el(el(se, "ItemGroupData", ItemGroupOID=f, ItemGroupRepeatKey="1"), "ItemGroupData", ItemGroupOID=f"IG.{f[2:]}", ItemGroupRepeatKey="1")
                else:
                    ig = el(el(se, "FormData", FormOID=f, FormRepeatKey="1"), "ItemGroupData", ItemGroupOID=f"IG.{f[2:]}", ItemGroupRepeatKey="1")
                for (ff, ioid), val in list(v["values"].items()):
                    if ff != f:
                        continue
                    audits = [a for a in v["audits"] if a[0] == f and a[1] == ioid]
                    first = audits[0][2] if audits else val
                    idt = el(ig, "ItemData", ItemOID=ioid, TransactionType="Insert", **({} if v20 else {"Value": first}))
                    if v20: el(idt, "Value").text = first
                    for (_f, _i, old, new, why, when) in audits:
                        idt = el(ig, "ItemData", ItemOID=ioid, TransactionType="Update", **({} if v20 else {"Value": new}))
                        if v20: el(idt, "Value").text = new
                        audit_record(idt, sid, f"U.{sid}.CRC", datetime.combine(when, datetime.min.time()).replace(hour=10).isoformat(), why)
                        v["values"][(f, ioid)] = new
                    qy = odm_queries.get((s["key"], v["oid"], v["repeat"], f, ioid)) if v20 else None
                    if qy:
                        st_ = QSTATE[qy["status"]]
                        last = qy["closed_on"] or qy["opened_on"]
                        qe = el(idt, "Query", OID=qy["query_id"], Source="Data Management", Type="Manual", State=st_,
                                LastUpdateDatetime=f"{last}T09:00:00")
                        el(qe, "Value").text = qy["text"]
                        audit_record(qe, sid, "U.DM", f"{qy['opened_on']}T09:00:00", None)
    ET.ElementTree(root).write(OUT / "odm" / f"clinical-{sid}.xml", encoding="UTF-8", xml_declaration=True)

# ======================================================================= CTMS CSVs
def write_csv(name, header, rows):
    with open(OUT / "ctms" / name, "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(header); w.writerows(rows)


write_csv("protocol_versions.csv", ["study_id", "version_id", "effective_from", "supersedes"],
          [(STUDY, v, e.isoformat(), sup) for v, e, sup in VERSIONS])
write_csv("visit_epochs.csv", ["study_id", "version_id", "visit_oid", "epoch_oid", "epoch_name", "epoch_type", "arm_oids"],
          [(STUDY, ver, oid, ep, EPOCHS[ep][0], EPOCHS[ep][1], arm or "") for ver, _, _ in VERSIONS for oid, _n, _t, ep, _tm, _f, arm in VISITS])
write_csv("subjects.csv", ["study_id", "subject_key", "site_id", "arm_oid", "status", "screened_on", "withdrawn_on"],
          [(STUDY, s["key"], s["site"], "" if s.get("arm_blank") else (s["arm"] or ""), s["status"], s["scr"].isoformat(),
            s["withdrawn"].isoformat() if s["withdrawn"] else "") for s in subjects])
write_csv("consents.csv", ["study_id", "subject_key", "version_id", "signed_on"],
          [(STUDY, s["key"], ver, d.isoformat()) for s in subjects for ver, d in s["consents"]])
write_csv("deviations.csv", ["study_id", "deviation_id", "subject_key", "category", "visit_oid", "visit_repeat", "reported_on", "text",
                             "classification", "occurred_on", "resolved_on", "corrective_action", "ae_id", "dose_id", "kit_number"],
          [(STUDY, f"D{i+1:04d}", r["s"]["key"], r["cat"], r["oid"], r["rep"], r["reported"].isoformat(), r["text"], r["cls"], r["occurred"].isoformat(),
            r["resolved"].isoformat() if r["resolved"] else "", r["fix"] if r["resolved"] else "", r["ae"], r.get("dose", ""), r.get("kit", "")) for i, r in enumerate(dev_rows)])
for name, header, rows_ in (
        ("safety_cases.csv", ["study_id", "subject_key", "ae_id", "aware_on", "expected"],
         [(STUDY, a["s"]["key"], a["id"], a["aware"].isoformat() if a["aware"] else "", "" if a["expected"] is None else "Y" if a["expected"] else "N")
          for a in aes if a["ser"]]),
        ("safety_reports.csv", ["study_id", "report_id", "subject_key", "ae_id", "recipient", "report_type", "submitted_on"],
         [(STUDY, f"SR{i+1:04d}", r["a"]["s"]["key"], r["a"]["id"], r["to"], r["type"], r["day"].isoformat()) for i, r in enumerate(reports)])):
    write_csv("../safety/" + name, header, rows_)
iso = lambda d: d.isoformat() if d else ""
for name, header, rows_ in (
        ("products.csv", ["study_id", "product_code", "product_name"], [(STUDY, c, n) for c, n in PRODUCTS.items()]),
        ("regimens.csv", ["study_id", "version_id", "arm_oid", "product_code", "planned_dose", "dose_unit", "units_per_day", "min_compliance_pct", "max_compliance_pct"],
         [(STUDY, ver, arm, p, a, "mg", 1, 80, 120) for ver, _, _ in VERSIONS for arm, (p, a) in REGIMEN.items()]),
        ("kits.csv", ["study_id", "kit_number", "product_code", "site_id", "lot_number", "expires_on", "quarantined_on", "released_on"],
         [(STUDY, k["num"], k["prod"], k["site"], k["lot"], iso(k["exp"]), iso(k["q"]), iso(k["rel"])) for k in kits]),
        ("kit_movements.csv", ["study_id", "record_id", "kit_number", "type", "subject_key", "recorded_on", "units"],
         [(STUDY, f"M{i+1:05d}", m["k"]["num"], m["type"], m["s"]["key"] if m["s"] else "", m["day"].isoformat(), m["units"]) for i, m in enumerate(moves)])):
    write_csv("../irt/" + name, header, rows_)
write_csv("queries.csv", list(queries[0].keys()), [list(q.values()) for q in queries])

truth = {"as_of": AS_OF.isoformat(), "study": STUDY, "seed": A.seed,
         "counts": {"subjects": len(subjects), "visits": sum(len(s["visits"]) for s in subjects),
                    "values": sum(len(v["values"]) for s in subjects for v in s["visits"]),
                    "adverse_events": len(aes), "serious_adverse_events": sum(a["ser"] for a in aes), "safety_reports": len(reports),
                    "deviations": len(dev_rows), "doses": len(doses), "kits": len(kits), "kit_movements": len(moves),
                    "by_status": {k: sum(1 for s in subjects if s["status"] == k) for k in ("SCREENING", "SCREEN_FAILED", "ENROLLED", "COMPLETED", "WITHDRAWN")}},
         "planted": {k: sorted(v) for k, v in sorted(planted.items())}}
(OUT / "truth.json").write_text(json.dumps(truth, indent=1))
print(json.dumps(truth["counts"]))
for k, v in truth["planted"].items():
    print(f"  {k:38s} {len(v)}")
