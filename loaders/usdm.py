"""Load a study definition in CDISC USDM 4 JSON (the DDF API "Wrapper": {"study": ..., "usdmVersion": "4.0.0"}).

USDM describes the protocol, so this loader fills the design module only. Conduct data still comes from ODM and
the CTMS CSVs. Tested on CDISC's own USDM 4 example of the LZZT pilot study (fixtures/usdm/, MIT / CC-BY 4.0),
which is the same study as the HL7 Vulcan example in fixtures/vulcan/. Full table: validation/usdm-coverage.md.

Mapping
  Study + StudyIdentifier (scope = sponsor org)          -> ct:Study (studyId), official title -> title
  Organization type "Clinical Study Sponsor"             -> ct:Sponsor, sponsoredBy
  StudyVersion                                           -> ct:ProtocolVersion (versionIdentifier); list order -> supersedes;
                                                            GovernanceDate of type '*Effective*' (on the version or its
                                                            amendments) -> effectiveFrom
  StudyDesign.studyPhase / indications                   -> phase (reference list) / condition -> ct:Code
  StudyArm / StudyEpoch                                  -> ct:Arm / ct:Epoch (name = OID, epoch type from its decode)
  Objective (level) / EligibilityCriterion (+ item text) -> ct:Objective / ct:EligibilityCriterion (hasCriterion)
  Encounter on the main ScheduleTimeline                 -> ct:PlannedVisit (OID = encounter name), inEpoch from its instance
  Timing type "Fixed Reference"                          -> the anchor visit (study day 0)
  Timing Before/After + value + windowLower/windowUpper  -> ct:TimingConstraint (days; Before = negative)
  Activity / ScheduledActivityInstance.activityIds       -> ct:PlannedActivity / ct:ScheduledActivity
  Activity's first BiomedicalConcept code                -> activityCode -> ct:Code
Visit type: an encounter on the main timeline is scheduled; a visit that only appears on a timeline whose name says
"termination" is early termination (an instance there with no encounter becomes the visit, OID = instance name);
anything else is unscheduled. A timeline called by an activity (Activity.timelineId, e.g. a supine/standing blood
pressure sequence) is nested: its activities are scheduled wherever the calling activity is.
Not mapped (reported as notes): within-visit timings of nested timelines, a second timing on the same visit,
timings that are not start-to-start, conditional branches and exits, more than one study design per version,
amendment change details, interventions, estimands.

Usage as a script: python loaders/usdm.py study.json [--design NAME] [--ttl out.ttl]
"""
import json, os, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CT, Builder, iri, parse_date

SUPPORTED_MAJOR = ("4", "3")   # 3.x files (e.g. older OpenStudyBuilder exports) share every element used here
_DUR = re.compile(r"^-?P(?:(\d+(?:\.\d+)?)Y)?(?:(\d+(?:\.\d+)?)M)?(?:(\d+(?:\.\d+)?)W)?(?:(\d+(?:\.\d+)?)D)?"
                  r"(?:T(?:(\d+(?:\.\d+)?)H)?(?:(\d+(?:\.\d+)?)M)?(?:(\d+(?:\.\d+)?)S)?)?$")


def duration_days(s):
    """ISO 8601 duration -> days as a float (months = 30 days, years = 365, as in the Vulcan loader). None if blank."""
    if not s:
        return None
    m = _DUR.match(s.strip().upper())
    if not m:
        raise ValueError(f"not an ISO 8601 duration: {s!r}")
    y, mo, w, d, h, mi, sec = (float(x) if x else 0.0 for x in m.groups())
    return y * 365 + mo * 30 + w * 7 + d + h / 24 + mi / 1440 + sec / 86400


def decode(code):
    """Decode text of a Code or AliasCode (or '')."""
    if not code:
        return ""
    if code.get("standardCode"):
        code = code["standardCode"]
    return code.get("decode") or ""


def std_code(code):
    if code and code.get("standardCode"):
        return code["standardCode"]
    return code


def phase_of(alias):
    d = decode(alias).upper().replace("PHASE", " ").replace("TRIAL", " ")
    d = re.sub(r"\bIV\b", "4", re.sub(r"\bIII\b", "3", re.sub(r"\bII\b", "2", re.sub(r"\bI\b", "1", d))))
    nums = re.findall(r"[0-4]", d)
    if "EARLY" in d or nums == ["0"]:
        return "PhaseEarly1"
    if len(nums) >= 2 and {nums[0], nums[1]} in ({"1", "2"}, {"2", "3"}):
        return f"Phase{min(nums[:2])}_{max(nums[:2])}"
    return f"Phase{nums[0]}" if nums and nums[0] in "1234" else None


def epoch_type(code):
    d = decode(code).lower()
    for word, ref in (("screen", "EpochScreening"), ("run-in", "EpochRunIn"), ("run in", "EpochRunIn"),
                      ("treatment", "EpochTreatment"), ("follow", "EpochFollowUp")):
        if word in d:
            return ref
    return None


def plain(html):
    """Narrative text without markup; <usdm:tag name="x"/> parameters become [x]."""
    if not html:
        return None
    t = re.sub(r'<usdm:tag\s+name="([^"]+)"\s*/>', r"[\1]", html)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", t).strip() or None


def timeline_order(tl):
    """Instances of a timeline in schedule order: follow defaultConditionId from the entry, then any left over."""
    by_id = {i["id"]: i for i in tl.get("instances", [])}
    seen, out, cur = set(), [], tl.get("entryId")
    while cur in by_id and cur not in seen:
        seen.add(cur); out.append(by_id[cur]); cur = by_id[cur].get("defaultConditionId")
    return out + [i for i in tl.get("instances", []) if i["id"] not in seen]


def read(path):
    with open(path) as f:
        doc = json.load(f)
    if "study" not in doc:
        raise ValueError(f"{path}: not a USDM wrapper (no 'study' key)")
    ver = str(doc.get("usdmVersion", ""))
    if ver.split(".")[0] not in SUPPORTED_MAJOR:
        raise ValueError(f"{path}: USDM version {ver!r} is not supported (expected 4.x or 3.x)")
    return doc


def sniff(path):
    """True if the file looks like a USDM wrapper (cheap check used for format auto-detection)."""
    if not str(path).lower().endswith(".json") or not os.path.isfile(path):
        return False
    with open(path) as f:
        head = f.read(4096)
    return '"usdmVersion"' in head or ('"study"' in head and '"versions"' in head and '"studyDesigns"' in head) \
        or ('"study"' in head and '"instanceType"' in head and "Study" in head)


def load(paths, b=None, study_id=None, design=None, effective_date_type="effective"):
    """Load one or more USDM files into the Builder. Returns (builder, notes)."""
    b = b or Builder()
    notes = []
    for path in paths:
        notes += _load_file(path, b, study_id, design, effective_date_type)
    return b, notes


def _load_file(path, b, study_id, design_sel, effective_date_type):
    doc, notes = read(path), []
    src = os.path.basename(path)
    study = doc["study"]
    versions = study.get("versions", [])
    if not versions:
        return [f"{src}: study has no versions, nothing loaded"]
    v0 = versions[0]
    orgs = {o["id"]: o for v in versions for o in v.get("organizations", [])}
    sponsors = [o for o in orgs.values() if "sponsor" in decode(o.get("type")).lower()]
    ids = v0.get("studyIdentifiers", [])
    sid_rec = next((i for i in ids if i.get("scopeId") in {o["id"] for o in sponsors}), ids[0] if ids else None)
    sid = study_id or (sid_rec["text"] if sid_rec else None) or study.get("name") or study.get("id")
    titles = v0.get("titles", [])
    title = next((t["text"] for t in titles if "official" in decode(t.get("type")).lower()), titles[0]["text"] if titles else None)
    s = b.node("Study", f"STUDY|{sid}", source=f"{src}#{study.get('id') or 'study'}", studyId=sid, title=title)
    for o in [o for o in sponsors if (o.get("identifierScheme"), o.get("identifier")) != ("Trial Conduct", "unknown")][:1]:  # skip export placeholder
        sp = b.node("Sponsor", f"ORG|{o.get('identifierScheme') or 'USDM'}|{o.get('identifier') or o['name']}",
                    source=f"{src}#{o['id']}", name=o.get("label") or o["name"])
        b.link(s, "sponsoredBy", sp)

    prev = None
    for v in versions:
        ver = str(v.get("versionIdentifier") or v["id"])
        pv = b.node("ProtocolVersion", f"PV|{sid}|{ver}", source=f"{src}#{v['id']}", versionId=ver)
        b.link(s, "hasProtocolVersion", pv)
        if prev is not None:
            b.link(pv, "supersedes", prev)
        prev = pv
        dates = v.get("dateValues", []) + [d for am in v.get("amendments", []) for d in am.get("dateValues", [])]
        eff = [parse_date(d.get("dateValue")) for d in dates
               if effective_date_type.lower() in (decode(d.get("type")) + " " + (d.get("name") or "")).lower()]
        eff = [d for d in eff if d]
        if eff:
            b.node("ProtocolVersion", f"PV|{sid}|{ver}", effectiveFrom=min(eff))
        designs = v.get("studyDesigns", [])
        if not designs:
            notes.append(f"{src}: version {ver} has no study design"); continue
        sd = next((d for d in designs if design_sel in (d.get("id"), d.get("name"))), None) if design_sel else designs[0]
        if sd is None:
            raise ValueError(f"{src}: no study design named {design_sel!r} in version {ver}")
        if len(designs) > 1:
            notes.append(f"{src}: version {ver} has {len(designs)} study designs; loaded {sd.get('name')!r} (choose with design=)")
        notes += _load_design(src, b, s, pv, sid, ver, v, sd)
    return notes


def _load_design(src, b, s, pv, sid, ver, v, sd):
    notes = []
    ph = phase_of(sd.get("studyPhase"))
    if ph:
        b.link(s, "phase", CT[ph])
    for ind in sd.get("indications", []):
        for c in ind.get("codes", [])[:1]:
            b.link(s, "condition", b.node("Code", f"CODE|{c.get('codeSystem')}|{c.get('code')}", codeSystem=c.get("codeSystem"),
                                          codeValue=c.get("code"), name=c.get("decode")))
    for arm in sd.get("arms", []):
        b.link(s, "hasArm", b.node("Arm", f"ARM|{sid}|{arm['name']}", source=f"{src}#{arm['id']}", oid=arm["name"],
                                   name=arm.get("label") or arm["name"], text=arm.get("description")))
    epochs = {}
    for n, ep in enumerate(sd.get("epochs", []), 1):
        et = epoch_type(ep.get("type"))
        e = b.node("Epoch", f"EP|{sid}|{ep['name']}", source=f"{src}#{ep['id']}", oid=ep["name"], name=ep.get("label") or ep["name"],
                   orderNumber=n, epochType=CT[et] if et else None)
        b.link(s, "hasEpoch", e)
        epochs[ep["id"]] = e
    for n, ob in enumerate(sd.get("objectives", []), 1):
        lvl = decode(ob.get("level")).lower()
        ot = "ObjectivePrimary" if "primary" in lvl else "ObjectiveSecondary" if "secondary" in lvl else "ObjectiveExploratory" if "explor" in lvl else None
        o = b.node("Objective", f"OBJ|{sid}|{ob.get('name') or n}", source=f"{src}#{ob['id']}", text=plain(ob.get("text")),
                   name=ob.get("name"), objectiveType=CT[ot] if ot else None)
        b.link(s, "hasObjective", o)
    items = {i["id"]: i for i in v.get("eligibilityCriterionItems", [])}
    crits = sd.get("eligibilityCriteria", []) or v.get("criteria", [])
    for c in crits:
        cat = decode(c.get("category")).lower()
        ctype = "Inclusion" if "inclusion" in cat else "Exclusion" if "exclusion" in cat else None
        text = plain((items.get(c.get("criterionItemId")) or {}).get("text") or c.get("text")) or c.get("label")
        cr = b.node("EligibilityCriterion", f"CRIT|{sid}|{ver}|{c.get('name') or c['id']}", source=f"{src}#{c['id']}",
                    name=c.get("name"), text=text, criterionType=CT[ctype] if ctype else None)
        b.link(pv, "hasCriterion", cr)

    # activities
    bcs = {x["id"]: x for x in v.get("biomedicalConcepts", [])}
    acts = {}
    for a in sd.get("activities", []):
        aoid = a.get("name") or a["id"]
        pa = b.node("PlannedActivity", f"ACT|{sid}|{ver}|{aoid}", source=f"{src}#{a['id']}", oid=aoid, name=a.get("label") or aoid)
        b.link(pa, "inProtocolVersion", pv)
        for bc_id in a.get("biomedicalConceptIds", [])[:1]:
            c = std_code((bcs.get(bc_id) or {}).get("code"))
            if c and c.get("code"):
                b.link(pa, "activityCode", b.node("Code", f"CODE|{c.get('codeSystem')}|{c.get('code')}", codeSystem=c.get("codeSystem"),
                                                  codeValue=c.get("code"), name=c.get("decode")))
        acts[a["id"]] = (aoid, pa, a.get("timelineId"))

    # schedule
    timelines = sd.get("scheduleTimelines", [])
    main = next((t for t in timelines if t.get("mainTimeline")), timelines[0] if timelines else None)
    if main is None:
        notes.append(f"{src}: design {sd.get('name')} has no schedule timeline"); return notes
    encounters = {e["id"]: e for e in sd.get("encounters", [])}
    main_inst = timeline_order(main)
    inst_by_id = {i["id"]: i for t in timelines for i in t.get("instances", [])}
    visit_of_enc, visit_iri, first_inst = {}, {}, {}
    order = 0
    for i in main_inst:
        eid = i.get("encounterId")
        if not eid or eid in visit_of_enc:
            continue
        enc = encounters.get(eid, {"id": eid, "name": eid})
        order += 1
        oid = enc.get("name") or eid
        vis = b.node("PlannedVisit", f"VIS|{sid}|{ver}|{oid}", source=f"{src}#{eid}", oid=oid, name=enc.get("label") or oid,
                     orderNumber=order, visitType=CT.VisitScheduled)
        b.link(vis, "inProtocolVersion", pv)
        b.link(vis, "inEpoch", epochs.get(i.get("epochId")))
        visit_of_enc[eid], visit_iri[eid], first_inst[eid] = oid, vis, i["id"]
    # visits only reachable from other timelines (early termination, unscheduled). An instance there with no
    # encounter becomes a visit only on a termination timeline (OID = instance name), as the ET visit in the Vulcan IG.
    called = {a.get("timelineId") for a in sd.get("activities", []) if a.get("timelineId")}
    for t in timelines:
        if t is main or t["id"] in called:
            continue
        is_et = "termination" in (t.get("name", "") + " " + (t.get("label") or "")).lower()
        for i in t.get("instances", []):
            eid = i.get("encounterId") or (i["id"] if is_et and i.get("instanceType") == "ScheduledActivityInstance" else None)
            if not eid or eid in visit_of_enc:
                continue
            enc = encounters.get(eid, {"id": eid, "name": i.get("name") or eid, "label": i.get("label")})
            oid = enc.get("name") or eid
            order += 1
            vis = b.node("PlannedVisit", f"VIS|{sid}|{ver}|{oid}", source=f"{src}#{eid}", oid=oid, name=enc.get("label") or oid,
                         orderNumber=order, visitType=CT["VisitEarlyTermination" if is_et else "VisitUnscheduled"])
            b.link(vis, "inProtocolVersion", pv)
            b.link(vis, "inEpoch", epochs.get(i.get("epochId")))
            visit_of_enc[eid], visit_iri[eid], first_inst[eid] = oid, vis, i["id"]
            i["_visit"] = eid
    if called:
        notes.append(f"{src}: activities of {len(called)} nested timeline(s) are scheduled at the visits of the activity that calls "
                     f"them; their own within-visit timings (e.g. minutes after supine) are not kept")

    # timings: one constraint per visit, from the timing whose 'from' instance is that visit's instance
    timings = main.get("timings", [])
    enc_of_inst = {i["id"]: i.get("encounterId") for i in inst_by_id.values()}
    chosen = {}
    for tm in timings:
        eid = enc_of_inst.get(tm.get("relativeFromScheduledInstanceId"))
        if eid not in visit_iri:
            continue
        kind = decode(tm.get("type")).lower()
        if "fixed" in kind:
            b.node("PlannedVisit", f"VIS|{sid}|{ver}|{visit_of_enc[eid]}", isAnchor=True)
            continue
        pref = (encounters.get(eid, {}).get("scheduledAtId") == tm["id"], tm.get("relativeFromScheduledInstanceId") == first_inst[eid])
        if eid not in chosen or pref > chosen[eid][0]:
            if eid in chosen:
                notes.append(f"{src}: visit {visit_of_enc[eid]} has more than one timing; kept {tm['id']}, ignored {chosen[eid][1]['id']}")
            chosen[eid] = (pref, tm)
        else:
            notes.append(f"{src}: visit {visit_of_enc[eid]} has more than one timing; kept {chosen[eid][1]['id']}, ignored {tm['id']} "
                         f"({tm.get('label') or tm.get('name')}, {tm.get('value')} from instance {tm.get('relativeFromScheduledInstanceId')})")
    for eid, (_, tm) in chosen.items():
        kind = decode(tm.get("type")).lower()
        if "before" not in kind and "after" not in kind:
            notes.append(f"{src}: timing {tm['id']} has type {decode(tm.get('type'))!r}; not mapped"); continue
        rtf = decode(tm.get("relativeToFrom")).lower()
        if rtf and rtf != "start to start":
            notes.append(f"{src}: timing {tm['id']} is {decode(tm.get('relativeToFrom'))!r}; treated as start to start")
        to_eid = enc_of_inst.get(tm.get("relativeToScheduledInstanceId"))
        if to_eid not in visit_iri:
            notes.append(f"{src}: timing {tm['id']} is relative to an instance with no visit; not mapped"); continue
        sign = -1 if "before" in kind else 1
        tgt = sign * duration_days(tm.get("value"))
        lo, hi = duration_days(tm.get("windowLower")) or 0.0, duration_days(tm.get("windowUpper")) or 0.0
        oid = visit_of_enc[eid]
        t = b.node("TimingConstraint", f"TC|{sid}|{ver}|{oid}", source=f"{src}#{tm['id']}", targetOffsetDays=round(tgt),
                   earliestOffsetDays=round(tgt - lo), latestOffsetDays=round(tgt + hi))
        b.link(t, "constrains", visit_iri[eid])
        b.link(t, "relativeTo", visit_iri[to_eid])

    # scheduled activities: every instance that sits on a visit, plus the activities of any nested timeline that
    # one of its activities calls (recursively)
    tl_by_id = {t["id"]: t for t in timelines}

    def expand(aids, seen=()):
        for aid in aids:
            yield aid
            tl = acts.get(aid, (None, None, None))[2]
            if tl in tl_by_id and tl not in seen:
                for i in tl_by_id[tl].get("instances", []):
                    yield from expand(i.get("activityIds", []), seen + (tl,))

    for i in inst_by_id.values():
        eid = i.get("_visit") or i.get("encounterId")
        if eid not in visit_iri:
            continue
        for aid in expand(i.get("activityIds", [])):
            if aid not in acts:
                notes.append(f"{src}: instance {i['id']} schedules unknown activity {aid}"); continue
            aoid, pa, _ = acts[aid]
            sa = b.node("ScheduledActivity", f"SA|{sid}|{ver}|{visit_of_enc[eid]}|{aoid}", source=f"{src}#{i['id']}", required=True)
            b.link(sa, "atVisit", visit_iri[eid])
            b.link(sa, "ofActivity", pa)
    return notes


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--design")
    ap.add_argument("--ttl")
    a = ap.parse_args()
    b, notes = load(a.paths, design=a.design)
    print(f"{len(b.g)} triples")
    for n in notes:
        print("note:", n)
    if a.ttl:
        b.g.serialize(a.ttl, format="turtle")
