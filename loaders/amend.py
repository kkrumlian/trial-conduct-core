"""Apply a draft protocol amendment (a design delta) to a study, for Amendment What-If.

A delta (amendments/delta.schema.json) describes a new protocol version as changes to the study's current one: visit
windows widened or narrowed, activities added to or removed from a visit, visits added or removed, a planned dose
changed, eligibility criteria added or removed, and the date the new version takes effect.

apply() reads the study's design from a data bundle (the open-ct-bundle/1 file the app and export_bundle.py load),
copies the current version's planned visits, timings, activities, schedule and regimens into a new ProtocolVersion that
supersedes it, applies each change, and returns:
  steps    MERGE-only bundle steps (same shapes as graph_writer.plan) that layer the new version on the study's bundle
  rebind   the two sandbox stages, each a list of rows for one Cypher statement:
             forward    visits on or after the effective date, re-pointed at the new version's planned visits by OID:
                        what the data would look like had the new version been in force from that date (amendments
                        are not retroactive, so earlier visits stay under the version they ran under)
             hindsight  the window changes written onto the same visit in every earlier version: the "would have
                        avoided" lens, for the sandbox only, never for live data
  report   the version made, each change in words, and notes about changes that could not be applied

Nothing here touches a database. The app runs this through app/importer/import_study.py --amend; tests run it from
amendments/verify_amend.py.

Usage: python loaders/amend.py --bundle study.json.gz --delta delta.json --out delta-bundle.json.gz --report report.json
"""
import argparse, contextlib, datetime, gzip, io, json, sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "loaders"))
from rdflib import URIRef
from common import Builder, CT, lit

FORMAT = "open-ct-delta/1"
CHANGE_TYPES = ("window", "addActivity", "removeActivity", "addVisit", "removeVisit", "dose", "eligibility")
VISIT_SCHEDULED = str(CT.VisitScheduled)
# design records copied into the new version, by key prefix; their keys are PREFIX|study|version|...
COPIED = ("VIS", "TC", "ACT", "SA", "REG")


def _graph_writer():
    """graph_writer imports cypher/owl_to_cypher.py, which rewrites the files in cypher/ and prints a summary. Keep the
    core read-only here (it may be owned by another user in the app's container)."""
    if "graph_writer" in sys.modules:
        return sys.modules["graph_writer"]
    cy = str((ROOT / "cypher").resolve())
    real = Path.write_text
    Path.write_text = lambda self, *x, **k: None if str(self.resolve()).startswith(cy) else real(self, *x, **k)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            import graph_writer
    finally:
        Path.write_text = real
    return graph_writer


# ------------------------------------------------------------------ reading a bundle
def _dec(v):
    if isinstance(v, dict):
        if len(v) == 1 and "$date" in v:
            return datetime.date.fromisoformat(v["$date"])
        if len(v) == 1 and "$datetime" in v:
            return datetime.datetime.fromisoformat(v["$datetime"])
        return {k: _dec(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_dec(x) for x in v]
    return v


def _idk(idv):
    return json.dumps(idv, sort_keys=True)


class Bundle:
    """The records of a data bundle, indexed: nodes by label and id, relationships by type."""

    def __init__(self, data):
        if data.get("format") != "open-ct-bundle/1":
            raise ValueError("not a Trial Conduct data bundle")
        self.nodes = {}                      # id key -> (label, id, props)
        self.by_key = {}                     # ct:key -> id key
        self.out = defaultdict(list)         # id key -> [(rel type, target id dict)]
        self.inc = defaultdict(list)         # id key -> [(rel type, source id dict)]
        for st in data["steps"]:
            q = st["cypher"]
            if st["kind"] == "nodes":
                label = q.split("MERGE (n:", 1)[1].split(" ", 1)[0].split(":", 1)[0].split("{", 1)[0]
                for r in st["rows"]:
                    k = _idk(r["id"])
                    old = self.nodes.get(k)
                    props = _dec(r["props"]) if old is None else {**old[2], **_dec(r["props"])}
                    self.nodes[k] = (label, r["id"], props)
                    if props.get("key"):
                        self.by_key[props["key"]] = k
            else:
                rtype = q.split("[:", 1)[1].split("]", 1)[0]
                for r in st["rows"]:
                    self.out[_idk(r["a"])].append((rtype, r["b"]))
                    self.inc[_idk(r["b"])].append((rtype, r["a"]))

    @classmethod
    def read(cls, path):
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            return cls(json.load(fh))

    def props(self, key):
        k = self.by_key.get(key)
        return self.nodes[k][2] if k else None

    def targets(self, key, rtype):
        k = self.by_key.get(key) or key
        return [b for t, b in self.out.get(k, []) if t == rtype]

    def sources(self, key, rtype):
        k = self.by_key.get(key) or key
        return [a for t, a in self.inc.get(k, []) if t == rtype]

    def keys(self, label):
        return [p["key"] for (lab, _, p) in self.nodes.values() if lab == label and p.get("key")]


# ------------------------------------------------------------------ the delta
def validate(delta):
    """Problems with a delta, in words (empty when it can be applied). Mirrors amendments/delta.schema.json."""
    errs = []
    if not isinstance(delta, dict):
        return ["the delta must be a JSON object"]
    for f in ("studyId", "newVersion", "effectiveFrom"):
        if not str(delta.get(f) or "").strip():
            errs.append(f"{f} is required")
    try:
        datetime.date.fromisoformat(str(delta.get("effectiveFrom") or ""))
    except ValueError:
        errs.append("effectiveFrom must be a date (YYYY-MM-DD)")
    ch = delta.get("changes")
    if not isinstance(ch, list) or not ch:
        errs.append("changes must list at least one change")
        return errs
    need = {"window": ("visit",), "addActivity": ("visit", "activity"), "removeActivity": ("visit", "activity"),
            "addVisit": ("visit", "day"), "removeVisit": ("visit",), "dose": ("arm", "plannedDose"),
            "eligibility": ("criterion", "action")}
    for i, c in enumerate(ch, 1):
        t = c.get("type") if isinstance(c, dict) else None
        if t not in CHANGE_TYPES:
            errs.append(f"change {i}: type must be one of {', '.join(CHANGE_TYPES)}")
            continue
        for f in need[t]:
            if c.get(f) in (None, ""):
                errs.append(f"change {i} ({t}): {f} is required")
        for f in ("day", "before", "after"):
            if c.get(f) not in (None, "") and not isinstance(c.get(f), (int, float)):
                errs.append(f"change {i} ({t}): {f} must be a number of days")
        for f in ("before", "after"):
            if isinstance(c.get(f), (int, float)) and c[f] < 0:
                errs.append(f"change {i} ({t}): {f} can't be negative")
        if t == "window" and all(c.get(f) in (None, "") for f in ("day", "before", "after")):
            errs.append(f"change {i} (window): give day, before or after")
        if t == "eligibility" and c.get("action") not in (None, "", "add", "remove"):
            errs.append(f"change {i} (eligibility): action must be add or remove")
        if t == "dose" and c.get("plannedDose") not in (None, "") and not isinstance(c.get("plannedDose"), (int, float)):
            errs.append(f"change {i} (dose): plannedDose must be a number")
    return errs


def describe_change(c):
    """One change in words, for the draft panel and the report."""
    t = c["type"]
    if t == "window":
        bits = []
        if c.get("day") not in (None, ""):
            bits.append(f"target day {c['day']}")
        if c.get("before") not in (None, "") or c.get("after") not in (None, ""):
            bits.append(f"window -{c.get('before', '?')}/+{c.get('after', '?')} days")
        return f"{c['visit']}: " + ", ".join(bits)
    if t == "addActivity":
        return f"{c['visit']}: add {c.get('name') or c['activity']}"
    if t == "removeActivity":
        return f"{c['visit']}: remove {c['activity']}"
    if t == "addVisit":
        return f"add visit {c.get('name') or c['visit']} on day {c['day']} (-{c.get('before', 0)}/+{c.get('after', 0)})"
    if t == "removeVisit":
        return f"remove visit {c['visit']}"
    if t == "dose":
        return f"{c['arm']}: planned dose {c['plannedDose']}{' ' + c['doseUnit'] if c.get('doseUnit') else ''}"
    return f"eligibility: {c['action']} {c['criterion']}" + (f" ({c['text']})" if c.get("text") else "")


# ------------------------------------------------------------------ applying it
def versions(bd, sid):
    """The study's protocol versions: [(key, versionId, effectiveFrom)]."""
    out = []
    for b in bd.targets(_idk({"studyId": sid}), "HAS_PROTOCOL_VERSION"):
        p = bd.props(b.get("key"))
        if p:
            out.append((p["key"], p.get("versionId"), p.get("effectiveFrom")))
    return out


def current_version(bd, sid):
    """The version no other version supersedes (the latest effective date breaks a tie)."""
    vs = versions(bd, sid)
    superseded = {b["key"] for k, _, _ in vs for b in bd.targets(k, "SUPERSEDES")}
    live = [v for v in vs if v[0] not in superseded] or vs
    if not live:
        return None
    return sorted(live, key=lambda v: (v[2] or datetime.date.min, v[1] or ""))[-1]


def _newkey(key, sid, old, new):
    seg = key.split("|")
    if len(seg) >= 3 and seg[1] == sid and seg[2] == old:
        seg[2] = new
        return "|".join(seg)
    return f"{seg[0]}|{sid}|{new}|" + "|".join(seg[1:])


def _camel(rtype):
    a = rtype.lower().split("_")
    return a[0] + "".join(x.title() for x in a[1:])


def apply(bd, delta):
    """See the module docstring. Raises ValueError when the delta doesn't fit the study."""
    errs = validate(delta)
    if errs:
        raise ValueError("; ".join(errs))
    gw = _graph_writer()
    sid, new = delta["studyId"].strip(), delta["newVersion"].strip()
    eff = datetime.date.fromisoformat(delta["effectiveFrom"])
    if _idk({"studyId": sid}) not in bd.nodes:
        raise ValueError(f"study {sid} is not in this bundle")
    vs = versions(bd, sid)
    if delta.get("baseVersion"):
        base = next((v for v in vs if v[1] == delta["baseVersion"]), None)
        if base is None:
            raise ValueError(f"{sid} has no protocol version {delta['baseVersion']}")
    else:
        base = current_version(bd, sid)
        if base is None:
            raise ValueError(f"{sid} has no protocol version to amend")
    if any(v[1] == new for v in vs):
        raise ValueError(f"{sid} already has a protocol version {new}")
    if base[2] and eff <= base[2]:
        raise ValueError(f"the effective date {eff} must be after {base[1]}'s ({base[2]})")
    bkey, bver = base[0], base[1]
    notes, applied = [], []

    # ---- the base version's design, keyed by visit OID
    visits = {}                                    # oid -> base PlannedVisit key
    for a in bd.sources(bkey, "IN_PROTOCOL_VERSION"):
        p = bd.props(a.get("key"))
        if p and a["key"].startswith("VIS|"):
            visits[p.get("oid")] = a["key"]
    tcs = {}                                       # visit oid -> base TimingConstraint key
    for oid, vk in visits.items():
        for a in bd.sources(vk, "CONSTRAINS"):
            tcs[oid] = a["key"]
    sched = defaultdict(dict)                      # visit oid -> {activity oid: base ScheduledActivity key}
    acts = {}                                      # activity oid -> base PlannedActivity key
    for oid, vk in visits.items():
        for a in bd.sources(vk, "AT_VISIT"):
            for b in bd.targets(a["key"], "OF_ACTIVITY"):
                ap = bd.props(b["key"])
                if ap:
                    sched[oid][ap.get("oid")] = a["key"]
                    acts[ap.get("oid")] = b["key"]
    for a in bd.sources(bkey, "IN_PROTOCOL_VERSION"):
        if a.get("key", "").startswith("ACT|"):
            ap = bd.props(a["key"])
            acts.setdefault(ap.get("oid"), a["key"])
    regs = {}                                      # (arm oid, product) -> base DosingRegimen key
    for a in bd.sources(bkey, "REGIMEN_IN_VERSION"):
        arm = next((bd.props(b["key"]) for b in bd.targets(a["key"], "REGIMEN_FOR_ARM")), None) or {}
        regs[(arm.get("oid"), a["key"])] = a["key"]
    anchor = next((o for o, k in visits.items() if (bd.props(k) or {}).get("isAnchor")), None)

    # ---- what the new version holds: start from a copy, then apply each change
    plan_visits = {o: {"from": k, "props": {}, "window": None} for o, k in visits.items()}
    plan_sched = {o: dict(s) for o, s in sched.items()}       # visit oid -> {activity oid: base SA key or None (new)}
    new_acts = {}                                              # activity oid -> name (activities new to the study design)
    dose = {}                                                  # base regimen key -> {plannedDose, doseUnit}
    crit_add, crit_remove = {}, set()
    for o in plan_visits:
        plan_sched.setdefault(o, {})
    for i, c in enumerate(delta["changes"], 1):
        t, words = c["type"], describe_change(c)
        v = c.get("visit")
        if t == "window":
            if v not in plan_visits:
                notes.append(f"change {i}: visit {v} is not in {bver}; not applied"); continue
            if v == anchor:
                notes.append(f"change {i}: {v} is the day-0 visit, so it has no window; not applied"); continue
            tp = bd.props(tcs[v]) if v in tcs else None
            day = c.get("day") if c.get("day") not in (None, "") else (tp or {}).get("targetOffsetDays")
            if day is None:
                notes.append(f"change {i}: {v} has no window in {bver}, so give its target day; not applied"); continue
            before = c.get("before") if c.get("before") not in (None, "") else (day - (tp or {}).get("earliestOffsetDays", day))
            after = c.get("after") if c.get("after") not in (None, "") else ((tp or {}).get("latestOffsetDays", day) - day)
            plan_visits[v]["window"] = (day, before, after)
        elif t == "addActivity":
            if v not in plan_visits:
                notes.append(f"change {i}: visit {v} is not in {bver}; not applied"); continue
            a = c["activity"]
            if a in plan_sched[v]:
                notes.append(f"change {i}: {a} is already scheduled at {v}; nothing to add"); continue
            plan_sched[v][a] = None
            if a not in acts:
                new_acts[a] = c.get("name") or a
        elif t == "removeActivity":
            if v not in plan_visits or c["activity"] not in plan_sched.get(v, {}):
                notes.append(f"change {i}: {c['activity']} is not scheduled at {v} in {bver}; not applied"); continue
            del plan_sched[v][c["activity"]]
        elif t == "addVisit":
            if v in plan_visits:
                notes.append(f"change {i}: visit {v} is already in {bver}; use a window change instead"); continue
            if anchor is None:
                notes.append(f"change {i}: {bver} has no day-0 visit to time {v} from; not applied"); continue
            plan_visits[v] = {"from": None, "window": (c["day"], c.get("before") or 0, c.get("after") or 0),
                              "props": {"oid": v, "name": c.get("name") or v, "repeating": False}, "epoch": c.get("epoch"),
                              "arm": c.get("arm")}
            plan_sched[v] = {a: None for a in (c.get("activities") or [])}
            for a in c.get("activities") or []:
                if a not in acts:
                    new_acts[a] = a
        elif t == "removeVisit":
            if v not in plan_visits:
                notes.append(f"change {i}: visit {v} is not in {bver}; not applied"); continue
            if v == anchor:
                notes.append(f"change {i}: {v} is the day-0 visit and can't be removed; not applied"); continue
            del plan_visits[v]
            plan_sched.pop(v, None)
        elif t == "dose":
            hit = [k for (arm, k) in regs if arm == c["arm"]]
            if not hit:
                notes.append(f"change {i}: {bver} has no regimen for arm {c['arm']}; not applied"); continue
            for k in hit:
                dose[k] = {"plannedDose": float(c["plannedDose"]), **({"doseUnit": c["doseUnit"]} if c.get("doseUnit") else {})}
        elif t == "eligibility":
            ck = f"CRIT|{sid}|{new}|{c['criterion']}"
            if c["action"] == "add":
                crit_add[c["criterion"]] = (ck, c.get("text") or c["criterion"], c.get("category"))
            else:
                crit_remove.add(c["criterion"])
        applied.append({"change": i, "type": t, "text": words})

    # ---- build the new version's records
    b = Builder()
    stubs = set()

    def stub(label, idv):
        """A record the new version links to but does not change (left out of the node steps)."""
        key = idv.get("key") or "STUB|" + _idk(idv)
        s = b.node(label, key, **{p: x for p, x in idv.items() if p != "key"})
        stubs.add((label, _idk(idv)))
        return s

    def target(idv):
        if "uri" in idv and len(idv) == 1:
            return URIRef(idv["uri"])
        k = _idk(idv)
        if k not in bd.nodes:
            return None
        return stub(bd.nodes[k][0], idv)

    src = "amendment delta"
    study = stub("Study", {"studyId": sid})
    basepv = stub("ProtocolVersion", {"key": bkey})
    pv = b.node("ProtocolVersion", f"PV|{sid}|{new}", source=src, versionId=new, name=delta.get("name") or f"Protocol {new}",
                effectiveFrom=eff)
    b.link(study, "hasProtocolVersion", pv)
    b.link(pv, "supersedes", basepv)
    # criteria: the base version's, less those removed, plus those added
    for cb in bd.targets(bkey, "HAS_CRITERION"):
        cp = bd.props(cb.get("key")) or {}
        if cp.get("oid") in crit_remove or cb.get("key", "").split("|")[-1] in crit_remove:
            continue
        b.link(pv, "hasCriterion", target(cb))
    for oid, (ck, text, cat) in crit_add.items():
        b.link(pv, "hasCriterion", b.node("EligibilityCriterion", ck, source=src, oid=oid, name=text, text=text, category=cat))

    def copy_node(label, key, extra=None):
        p = dict(bd.props(key) or {})
        nk = _newkey(key, sid, bver, new)
        props = {k: x for k, x in p.items() if k not in ("key", "sourceRef", "name")}
        if p.get("name") and p.get("name") != key:
            props["name"] = p["name"]
        props.update(extra or {})
        return nk, b.node(label, nk, source=src, **props)

    SKIP = {"IN_PROTOCOL_VERSION", "REGIMEN_IN_VERSION", "CONSTRAINS", "RELATIVE_TO", "AT_VISIT", "OF_ACTIVITY"}

    def copy_links(key, s):
        for rtype, tid in bd.out.get(bd.by_key[key], []):
            if rtype not in SKIP:
                b.link(s, _camel(rtype), target(tid))

    vnodes = {}
    for o, pl in plan_visits.items():
        if pl["from"]:
            nk, s = copy_node("PlannedVisit", pl["from"])
            copy_links(pl["from"], s)
        else:
            nk = f"VIS|{sid}|{new}|{o}"
            s = b.node("PlannedVisit", nk, source=src, **pl["props"])
            b.link(s, "visitType", CT.VisitScheduled)
            if pl.get("epoch"):
                b.link(s, "inEpoch", target({"key": f"EP|{sid}|{pl['epoch']}"}) or stub("Epoch", {"key": f"EP|{sid}|{pl['epoch']}"}))
            if pl.get("arm"):
                b.link(s, "forArm", target({"key": f"ARM|{sid}|{pl['arm']}"}) or stub("Arm", {"key": f"ARM|{sid}|{pl['arm']}"}))
        b.link(s, "inProtocolVersion", pv)
        vnodes[o] = (nk, s)
    # visit order: added visits slot in by target day
    days = {}
    for o, pl in plan_visits.items():
        if pl["window"]:
            days[o] = pl["window"][0]
        elif o in tcs:
            days[o] = (bd.props(tcs[o]) or {}).get("targetOffsetDays")
        elif o == anchor:
            days[o] = 0
    if any(pl["from"] is None for pl in plan_visits.values()):
        ranked = sorted(plan_visits, key=lambda o: (
            days.get(o) if days.get(o) is not None else 10 ** 6,
            (bd.props(visits[o]) or {}).get("orderNumber", 10 ** 6) if o in visits else 10 ** 6, o))
        for n, o in enumerate(ranked, 1):
            b.g.set((vnodes[o][1], CT.orderNumber, lit(n)))
    # timings: each copied or changed, relative to the same visit OID in the new version
    for o, pl in plan_visits.items():
        if o in tcs and pl["from"]:
            ref_oid = next(((bd.props(r["key"]) or {}).get("oid") for r in bd.targets(tcs[o], "RELATIVE_TO")), None)
            extra = None
            if pl["window"]:
                d, bf, af = pl["window"]
                extra = {"targetOffsetDays": d, "earliestOffsetDays": d - bf, "latestOffsetDays": d + af}
            nk, s = copy_node("TimingConstraint", tcs[o], extra)
            b.g.remove((s, CT.name, None))
        elif pl["window"]:
            d, bf, af = pl["window"]
            ref_oid = anchor
            s = b.node("TimingConstraint", f"TC|{sid}|{new}|{o}", source=src, targetOffsetDays=d,
                       earliestOffsetDays=d - bf, latestOffsetDays=d + af)
        else:
            continue
        b.link(s, "constrains", vnodes[o][1])
        if ref_oid in vnodes:
            b.link(s, "relativeTo", vnodes[ref_oid][1])
        else:
            notes.append(f"{o} was timed from {ref_oid}, which the new version removes, so it has no reference visit")
    # activities and the schedule
    anodes = {}
    used = {a for s in plan_sched.values() for a in s}
    for a in sorted(used):
        if a in acts:
            nk, s = copy_node("PlannedActivity", acts[a])
            copy_links(acts[a], s)
        else:
            s = b.node("PlannedActivity", f"ACT|{sid}|{new}|{a}", source=src, oid=a, name=new_acts.get(a) or a)
        b.link(s, "inProtocolVersion", pv)
        anodes[a] = s
    for o, sa in plan_sched.items():
        if o not in vnodes:
            continue
        for a, old in sa.items():
            if old:
                nk, s = copy_node("ScheduledActivity", old)
            else:
                s = b.node("ScheduledActivity", f"SA|{sid}|{new}|{o}|{a}", source=src, required=True)
            b.g.remove((s, CT.name, None))
            b.link(s, "atVisit", vnodes[o][1])
            b.link(s, "ofActivity", anodes[a])
    # dosing regimens
    for (arm, k) in regs:
        nk, s = copy_node("DosingRegimen", k, dose.get(k))
        b.g.remove((s, CT.name, None))
        copy_links(k, s)
        b.link(s, "regimenInVersion", pv)

    # ---- the bundle steps: new records and their links; records only linked to are left as they are
    with contextlib.redirect_stdout(io.StringIO()):
        steps = gw.plan(b.g)
    out_steps = []
    for q, rows, kind in steps:
        if kind == "nodes":
            label = q.split("MERGE (n:", 1)[1].split(" ", 1)[0].split(":", 1)[0].split("{", 1)[0]
            rows = [r for r in rows if (label, _idk(r["id"])) not in stubs]
            if not rows:
                continue
        out_steps.append((q, rows, kind))

    # ---- forward: visits on or after the effective date re-pointed at the new version's planned visits, by OID
    forward = []
    for o, (nk, _) in vnodes.items():
        if o not in visits:
            continue
        for vk in [k for k in bd.keys("PlannedVisit") if k.startswith(f"VIS|{sid}|") and (bd.props(k) or {}).get("oid") == o]:
            for occ in bd.sources(vk, "OCCURRENCE_OF"):
                d = (bd.props(occ["key"]) or {}).get("visitDate")
                if d is not None and d >= eff:
                    forward.append({"o": occ["key"], "v": nk, "was": vk})
    forward.sort(key=lambda r: r["o"])
    # ---- hindsight: the window changes applied to the same visit in every earlier version, as if they had always been
    # in force. Visits stay bound to the version they ran under (its forms are the ones their data was collected on);
    # only their windows move. Added or removed visits and activities change no past finding, so they are left out.
    hindsight = []
    for o, pl in plan_visits.items():
        if not pl["window"] or o not in visits:
            continue
        d, bf, af = pl["window"]
        for vk in [k for k in bd.keys("PlannedVisit") if k.startswith(f"VIS|{sid}|") and (bd.props(k) or {}).get("oid") == o]:
            for a in bd.sources(vk, "CONSTRAINS"):
                hindsight.append({"t": a["key"], "target": d, "earliest": d - bf, "latest": d + af})
    hindsight.sort(key=lambda r: r["t"])

    report = {"studyId": sid, "baseVersion": bver, "newVersion": new, "effectiveFrom": eff.isoformat(),
              "changes": applied, "notes": notes,
              "counts": {"visits": len(vnodes), "timings": sum(1 for o in plan_visits if o in tcs or plan_visits[o]["window"]),
                         "activities": len(anodes), "scheduledActivities": sum(len(s) for o, s in plan_sched.items() if o in vnodes),
                         "regimens": len(regs), "forward": len(forward), "hindsightTimings": len(hindsight)}}
    return out_steps, {"forward": forward, "hindsight": hindsight}, report


HINDSIGHT = ("UNWIND $rows AS r MATCH (t:TimingConstraint {key: r.t}) "
             "SET t.targetOffsetDays = r.target, t.earliestOffsetDays = r.earliest, t.latestOffsetDays = r.latest")
REBIND = ("UNWIND $rows AS r MATCH (o:VisitOccurrence {key: r.o})-[x:OCCURRENCE_OF]->() DELETE x "
          "WITH DISTINCT r, o MATCH (v:PlannedVisit {key: r.v}) MERGE (o)-[:OCCURRENCE_OF]->(v)")


def _enc(v):
    if isinstance(v, datetime.datetime):
        return {"$datetime": v.isoformat()}
    if isinstance(v, datetime.date):
        return {"$date": v.isoformat()}
    if isinstance(v, dict):
        return {k: _enc(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_enc(x) for x in v]
    return v


def delta_bundle(steps, rebind, delta, report):
    """The delta as a bundle: steps that load like any bundle, plus the rebind lists the sandbox applies in two stages."""
    return {"format": "open-ct-bundle/1", "created": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "setup": [], "steps": [{"cypher": q, "kind": k, "rows": _enc(r)} for q, r, k in steps],
            "counts": {"nodes": sum(len(r) for _, r, k in steps if k == "nodes"),
                       "relationships": sum(len(r) for _, r, k in steps if k == "relationships")},
            "amendment": {"format": FORMAT, "delta": delta, "report": report,
                          "forward": {"cypher": REBIND, "rows": rebind["forward"]},
                          "hindsight": {"cypher": HINDSIGHT, "rows": rebind["hindsight"]}}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", required=True, help="the study's data bundle (.json.gz)")
    ap.add_argument("--delta", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--report")
    a = ap.parse_args()
    delta = json.loads(Path(a.delta).read_text())
    steps, rebind, report = apply(Bundle.read(a.bundle), delta)
    with gzip.open(a.out, "wt", encoding="utf-8") as fh:
        json.dump(delta_bundle(steps, rebind, delta, report), fh, separators=(",", ":"))
    if a.report:
        Path(a.report).write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
