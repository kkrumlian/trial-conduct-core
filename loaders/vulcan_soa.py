"""Load a schedule of activities expressed with the HL7 FHIR Vulcan Schedule of Activities IG.

Input: FHIR JSON resources (a folder of files, a list of files, or Bundles): ResearchStudy, the protocol
PlanDefinition (type clinical-protocol, profile StudyProtocolSoa), visit PlanDefinitions (StudyVisitSoa) and
ActivityDefinitions (StudyActivitySoa).

Mapping (see validation/vulcan-coverage.md for the full table):
  ResearchStudy                     -> ct:Study (studyId from identifier use=usual, else id), phase, condition,
                                       comparisonGroup -> ct:Arm, protocol -> the protocol PlanDefinition
  protocol PlanDefinition           -> ct:ProtocolVersion (versionId = PlanDefinition.version, else id)
  protocol action                   -> ct:PlannedVisit (OID = id of the visit PlanDefinition it points to)
  action.relatedAction              -> ct:TimingConstraint: targetId -> relativeTo; offsetDuration -> target;
                                       AcceptableOffsetRangeSoa extension or offsetRange -> window;
                                       'before*' relationships make offsets negative
  the action others are relative to and that has no relatedAction itself -> the anchor (study day 0)
  visit PlanDefinition action       -> ct:ScheduledActivity + ct:PlannedActivity (ActivityDefinition or PlanDefinition)
  ActivityDefinition.code           -> ct:Code on the activity

Visit type: titles starting 'ET' -> early termination, 'RT' -> follow-up/retrieval, visits with a timing
offset or the anchor -> scheduled, anything else -> unscheduled. Epochs are not carried by the IG examples;
supply them from ODM 2.0 or the CTMS visit-epoch file.
Usage as a script: python loaders/vulcan_soa.py fixtures/vulcan [--ttl out.ttl]
"""
import glob, json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CT, Builder, iri

EXT_WINDOW = "http://hl7.org/fhir/uv/vulcan-schedule/StructureDefinition/AcceptableOffsetRangeSoa"
UNIT_DAYS = {"d": 1, "day": 1, "days": 1, "wk": 7, "week": 7, "weeks": 7, "h": 1 / 24, "hour": 1 / 24, "mo": 30, "a": 365}
PHASE = {"early-phase-1": "PhaseEarly1", "phase-1": "Phase1", "phase-1-phase-2": "Phase1_2", "phase-2": "Phase2",
         "phase-2-phase-3": "Phase2_3", "phase-3": "Phase3", "phase-4": "Phase4"}


def resources(paths):
    for p in paths:
        files = sorted(glob.glob(os.path.join(p, "*.json"))) if os.path.isdir(p) else [p]
        for f in files:
            r = json.load(open(f))
            if r.get("resourceType") == "Bundle":
                for e in r.get("entry", []):
                    if "resource" in e:
                        yield e["resource"], f
            else:
                yield r, f


def ref_id(ref):
    """'PlanDefinition/X', a canonical URL or a bare id -> 'X' (version suffix dropped)."""
    return ref.split("|")[0].rstrip("/").split("/")[-1] if ref else None


def days(q):
    if not q or q.get("value") is None:
        return None
    return round(q["value"] * UNIT_DAYS.get(q.get("code") or q.get("unit") or "d", 1))


def load(paths, b=None, study_id=None):
    b = b or Builder()
    res = list(resources(paths))
    by_id = {(r["resourceType"], r.get("id")): (r, f) for r, f in res}
    notes = []
    studies = [(r, f) for r, f in res if r["resourceType"] == "ResearchStudy"]
    protocols = {}
    for rs, f in studies:
        sid = study_id or next((i["value"] for i in rs.get("identifier", []) if i.get("use") == "usual"), rs["id"])
        s = b.node("Study", f"STUDY|{sid}", source=f"{os.path.basename(f)}#ResearchStudy/{rs['id']}", studyId=sid, title=rs.get("title"))
        for c in (rs.get("phase") or {}).get("coding", []):
            if c.get("code") in PHASE:
                b.link(s, "phase", CT[PHASE[c["code"]]])
        for cond in rs.get("condition", []):
            for c in cond.get("coding", [])[:1]:
                b.link(s, "condition", b.node("Code", f"CODE|{c.get('system')}|{c.get('code')}", codeSystem=c.get("system"), codeValue=c.get("code")))
        for i, cg in enumerate(rs.get("comparisonGroup", []) or rs.get("arm", [])):
            oid = cg.get("linkId") or cg.get("name") or f"ARM{i+1}"
            b.link(s, "hasArm", b.node("Arm", f"ARM|{sid}|{oid}", oid=oid, name=cg.get("name"), text=cg.get("description")))
        for p in rs.get("protocol", []):
            protocols[ref_id(p.get("reference") or p.get("canonical"))] = (sid, s)
    for (rt, pid), (pd, f) in by_id.items():
        profiles = (pd.get("meta") or {}).get("profile", [])
        is_protocol = pid in protocols or any(p.endswith("/StudyProtocolSoa") for p in profiles)
        if rt != "PlanDefinition" or not is_protocol:
            continue
        sid, s = protocols.get(pid, (study_id or pid, None))
        if s is None:
            s = b.node("Study", f"STUDY|{sid}", studyId=sid)
        ver = pd.get("version") or pid
        pv = b.node("ProtocolVersion", f"PV|{sid}|{ver}", source=f"{os.path.basename(f)}#PlanDefinition/{pid}", versionId=ver)
        b.link(s, "hasProtocolVersion", pv)
        actions = pd.get("action", [])
        action_visit = {}
        for i, a in enumerate(actions):
            target = ref_id(a.get("definitionCanonical") or a.get("definitionUri"))
            oid = target or a.get("id") or f"ACTION{i+1}"
            action_visit[a.get("id") or f"#{i}"] = oid
            a["_oid"] = oid
        targeted = {ra.get("targetId") for a in actions for ra in a.get("relatedAction", [])}
        for i, a in enumerate(actions):
            oid, title = a["_oid"], a.get("title") or a["_oid"]
            rel = a.get("relatedAction", [])
            is_anchor = not rel and a.get("id") in targeted
            timed = any(r.get("offsetDuration") or r.get("offsetRange") for r in rel)
            vtype = ("VisitEarlyTermination" if title.upper().startswith("ET") else "VisitFollowUp" if title.upper().startswith("RT")
                     else "VisitScheduled" if (timed or is_anchor) else "VisitUnscheduled")
            v = b.node("PlannedVisit", f"VIS|{sid}|{ver}|{oid}", source=f"{os.path.basename(f)}#action[{i}]",
                       oid=oid, name=title, orderNumber=i + 1, isAnchor=True if is_anchor else None, visitType=CT[vtype])
            b.link(v, "inProtocolVersion", pv)
            for r in rel[:1]:
                if not (r.get("offsetDuration") or r.get("offsetRange")):
                    continue
                sign = -1 if str(r.get("relationship", "")).startswith("before") else 1
                if r.get("offsetDuration"):
                    tgt = days(r["offsetDuration"])
                    lo = hi = tgt
                    for e in r.get("extension", []):
                        if e.get("url") == EXT_WINDOW:
                            lo, hi = days(e["valueRange"].get("low")), days(e["valueRange"].get("high"))
                else:
                    lo, hi = days(r["offsetRange"].get("low")), days(r["offsetRange"].get("high"))
                    tgt = round((lo + hi) / 2)
                earliest, latest = sorted([sign * lo, sign * hi])
                rel_oid = action_visit.get(r.get("targetId"))
                if rel_oid is None:
                    notes.append(f"{oid}: relatedAction target {r.get('targetId')} not found"); continue
                t = b.node("TimingConstraint", f"TC|{sid}|{ver}|{oid}", source=f"{os.path.basename(f)}#action[{i}].relatedAction",
                           targetOffsetDays=sign * tgt, earliestOffsetDays=earliest, latestOffsetDays=latest)
                b.link(t, "constrains", v)
                b.link(t, "relativeTo", iri(f"VIS|{sid}|{ver}|{rel_oid}"))
            vpd = by_id.get(("PlanDefinition", oid))
            if not vpd:
                notes.append(f"visit {oid}: no visit PlanDefinition supplied, so its activities are unknown")
                continue
            for j, act in enumerate(vpd[0].get("action", [])):
                aref = act.get("definitionCanonical") or act.get("definitionUri")
                aoid = ref_id(aref) or f"{oid}-A{j+1}"
                pa = b.node("PlannedActivity", f"ACT|{sid}|{ver}|{aoid}", oid=aoid, name=act.get("title"))
                b.link(pa, "inProtocolVersion", pv)
                ad = by_id.get(("ActivityDefinition", aoid))
                if ad:
                    for c in (ad[0].get("code") or {}).get("coding", [])[:1]:
                        b.link(pa, "activityCode", b.node("Code", f"CODE|{c.get('system')}|{c.get('code')}", codeSystem=c.get("system"), codeValue=c.get("code")))
                sa = b.node("ScheduledActivity", f"SA|{sid}|{ver}|{oid}|{aoid}", required=True,
                            source=f"{os.path.basename(vpd[1])}#action[{j}]")
                b.link(sa, "atVisit", v)
                b.link(sa, "ofActivity", pa)
    return b, notes


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--ttl")
    a = ap.parse_args()
    b, notes = load(a.paths)
    print(f"{len(b.g)} triples")
    for n in notes:
        print("note:", n)
    if a.ttl:
        b.g.serialize(a.ttl, format="turtle")
