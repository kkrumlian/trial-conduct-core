"""Export the design module of a Trial Conduct graph as CDISC USDM 4 JSON (the DDF API "Wrapper").

The output validates against CDISC's USDM 4.0.0 API schema (fixtures/usdm/USDM_API.json, checked by
validation/test_usdm.py), so it can go to any tool that reads USDM: OpenStudyBuilder's USDM tooling, the CDISC
USDM viewer, CDISC CORE, or an M11 protocol generator. Re-importing it with loaders/usdm.py gives back the same
design graph (round-trip test in validation/test_usdm.py).

One StudyVersion per ct:ProtocolVersion, each with one InterventionalStudyDesign:
  PlannedVisit -> Encounter + ScheduledActivityInstance on the main timeline (early-termination and unscheduled
  visits go on their own timelines); anchor -> Timing "Fixed Reference"; TimingConstraint -> Timing Before/After
  with windowLower/windowUpper; PlannedActivity -> Activity (+ BiomedicalConcept carrying its activity code);
  ScheduledActivity -> the instance's activityIds; Arm, Epoch, Objective, EligibilityCriterion, Sponsor, phase and
  condition as the importer reads them.
USDM requires a few things Trial Conduct does not record (arm type, data origin, design model, population, whether healthy
subjects are included, rare-disease flag). They get the DEFAULTS below, which callers can override; the coverage
table lists them (validation/usdm-coverage.md).

Usage as a script: python loaders/usdm_export.py graph.ttl [...] -o study.usdm.json
"""
import json, sys
from collections import defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from rdflib import Graph, URIRef
from rdflib.namespace import RDF
from common import CT

USDM_VERSION = "4.0.0"
CDISC, CT_VERSION = "http://www.cdisc.org", "2024-09-27"
# CDISC Controlled Terminology codes used on export. Codes marked (verify) are not in the CDISC pilot example.
TIMING = {"before": ("C201357", "Before"), "after": ("C201356", "After"), "fixed": ("C201358", "Fixed Reference")}
START_TO_START = ("C201355", "Start to Start")
VISIT = ("C25716", "Visit")
EPOCH = {"EpochScreening": ("C202487", "Screening Epoch"), "EpochTreatment": ("C101526", "Treatment Epoch"),
         "EpochFollowUp": ("C202578", "Follow-Up Epoch"), "EpochRunIn": ("C98779", "Run-in Epoch")}  # run-in (verify)
PHASE = {"PhaseEarly1": ("C54721", "Phase 0 Trial"), "Phase1": ("C15600", "Phase I Trial"), "Phase2": ("C15601", "Phase II Trial"),
         "Phase3": ("C15602", "Phase III Trial"), "Phase4": ("C15603", "Phase IV Trial"),
         "Phase1_2": ("C15693", "Phase I/II Trial"), "Phase2_3": ("C15694", "Phase II/III Trial")}  # all but Phase2 (verify)
OBJECTIVE = {"ObjectivePrimary": ("C85826", "Primary Objective"), "ObjectiveSecondary": ("C85827", "Secondary Objective"),
             "ObjectiveExploratory": ("C163559", "Exploratory Objective")}  # exploratory (verify)
CRITERION = {"Inclusion": ("C25532", "Inclusion Criteria"), "Exclusion": ("C25370", "Exclusion Criteria")}
TITLE_OFFICIAL = ("C99905x2", "Official Study Title")
SPONSOR = ("C70793", "Clinical Study Sponsor")
EFFECTIVE = ("C99903x1", "Protocol Effective Date")
GLOBAL = ("C68846", "Global")
DEFAULTS = {
    "arm_type": ("C174266", "Investigational Arm"),          # (verify); arms named '*placebo*' get the next one
    "placebo_arm_type": ("C174268", "Placebo Control Arm"),
    "data_origin_type": ("C188866", "Data Generated Within Study"),
    "data_origin_description": "Data collected from subjects",
    "model": ("C82639", "Parallel Study"),
    "includes_healthy_subjects": False,
    "is_rare_disease": False,
}


class _Ids:
    def __init__(self):
        self.n = defaultdict(int)

    def __call__(self, kind):
        self.n[kind] += 1
        return f"{kind}_{self.n[kind]}"


def _local(u):
    return str(u).split("#")[-1] if u is not None else None


def export(g, study_id=None, defaults=None):
    """Return the USDM wrapper (a dict) for one study in the graph (the only one, or study_id)."""
    d = {**DEFAULTS, **(defaults or {})}
    ids = _Ids()
    val = lambda s, p: (lambda x: x.toPython() if x is not None else None)(g.value(s, CT[p]))

    def code(c):
        return {"id": ids("Code"), "extensionAttributes": [], "code": c[0], "codeSystem": CDISC, "codeSystemVersion": CT_VERSION,
                "decode": c[1], "instanceType": "Code"}

    def alias(c):
        return {"id": ids("AliasCode"), "extensionAttributes": [], "standardCode": code(c), "standardCodeAliases": [], "instanceType": "AliasCode"}

    def chain(items):
        for i, x in enumerate(items):
            x["previousId"] = items[i - 1]["id"] if i else None
            x["nextId"] = items[i + 1]["id"] if i + 1 < len(items) else None
        return items

    studies = sorted(g.subjects(RDF.type, CT.Study), key=str)
    if study_id:
        studies = [s for s in studies if val(s, "studyId") == study_id]
    if len(studies) != 1:
        raise ValueError(f"expected one study in the graph, found {len(studies)} (pass study_id)")
    s = studies[0]
    sid = val(s, "studyId")
    by_order = lambda xs: sorted(xs, key=lambda x: (val(x, "orderNumber") if val(x, "orderNumber") is not None else 10**6, val(x, "oid") or str(x)))

    sp = g.value(s, CT.sponsoredBy)
    key = (val(sp, "key") or "") if sp is not None else ""
    scheme, ident = key.split("|", 2)[1:] if key.startswith("ORG|") and key.count("|") >= 2 else ("Trial Conduct", key or "unknown")
    org = {"id": ids("Organization"), "extensionAttributes": [], "name": val(sp, "name") if sp is not None else "Unknown sponsor",
           "label": val(sp, "name") if sp is not None else None, "type": code(SPONSOR), "identifierScheme": scheme,
           "identifier": ident, "legalAddress": None, "managedSites": [], "instanceType": "Organization"}

    arms = [{"id": ids("StudyArm"), "extensionAttributes": [], "name": val(a, "oid") or val(a, "name"), "label": val(a, "name"),
             "description": val(a, "text"), "type": code(d["placebo_arm_type"] if "placebo" in (val(a, "name") or "").lower() else d["arm_type"]),
             "dataOriginDescription": d["data_origin_description"], "dataOriginType": code(d["data_origin_type"]),
             "populationIds": [], "notes": [], "instanceType": "StudyArm"} for a in sorted(g.objects(s, CT.hasArm), key=lambda a: val(a, "oid") or "")]
    first_visit = {}
    for v in g.subjects(RDF.type, CT.PlannedVisit):
        e, o = g.value(v, CT.inEpoch), val(v, "orderNumber")
        if e is not None and o is not None:
            first_visit[e] = min(o, first_visit.get(e, o))
    epoch_nodes = sorted(g.objects(s, CT.hasEpoch), key=lambda e: (val(e, "orderNumber") if val(e, "orderNumber") is not None
                                                                   else first_visit.get(e, 10**6), val(e, "oid") or str(e)))
    epoch_id = {}
    epochs = []
    for e in epoch_nodes:
        et = EPOCH.get(_local(g.value(e, CT.epochType)), EPOCH["EpochTreatment"])
        x = {"id": ids("StudyEpoch"), "extensionAttributes": [], "name": val(e, "oid") or val(e, "name"), "label": val(e, "name"),
             "description": None, "type": code(et), "notes": [], "instanceType": "StudyEpoch"}
        epoch_id[e] = x["id"]; epochs.append(x)
    chain(epochs)
    cells = [{"id": ids("StudyCell"), "extensionAttributes": [], "armId": a["id"], "epochId": e["id"], "elementIds": [], "instanceType": "StudyCell"}
             for a in arms for e in epochs]
    objectives = []
    for n, o in enumerate(sorted(g.objects(s, CT.hasObjective), key=lambda o: val(o, "name") or val(o, "key") or ""), 1):
        lvl = OBJECTIVE.get(_local(g.value(o, CT.objectiveType)), OBJECTIVE["ObjectiveSecondary"])
        objectives.append({"id": ids("Objective"), "extensionAttributes": [], "name": val(o, "name") or f"OBJ{n}", "label": None,
                           "description": None, "text": val(o, "text") or "", "level": code(lvl), "endpoints": [],
                           "dictionaryId": None, "notes": [], "instanceType": "Objective"})
    indications = []
    for c in sorted(g.objects(s, CT.condition), key=str):
        indications.append({"id": ids("Indication"), "extensionAttributes": [], "name": val(c, "name") or val(c, "codeValue"),
                            "label": None, "description": val(c, "name"), "codes": [
                                {"id": ids("Code"), "extensionAttributes": [], "code": val(c, "codeValue"), "codeSystem": val(c, "codeSystem"),
                                 "codeSystemVersion": "", "decode": val(c, "name") or val(c, "codeValue"), "instanceType": "Code"}],
                            "isRareDisease": d["is_rare_disease"], "notes": [], "instanceType": "Indication"})
    phase = g.value(s, CT.phase)

    pvs = list(g.objects(s, CT.hasProtocolVersion))
    newer = {g.value(p, CT.supersedes): p for p in pvs if g.value(p, CT.supersedes) is not None}
    first = [p for p in pvs if g.value(p, CT.supersedes) not in pvs]
    ordered, seen = [], set()
    for p in sorted(first, key=lambda p: val(p, "versionId")):
        while p is not None and p not in seen:
            ordered.append(p); seen.add(p); p = newer.get(p)
    ordered += sorted((p for p in pvs if p not in seen), key=lambda p: val(p, "versionId"))

    versions = []
    for pv in ordered:
        ver = val(pv, "versionId")
        bcs, acts, act_id = [], [], {}
        for a in sorted(g.subjects(CT.inProtocolVersion, pv), key=lambda a: val(a, "oid") or ""):
            if (a, RDF.type, CT.PlannedActivity) not in g:
                continue
            x = {"id": ids("Activity"), "extensionAttributes": [], "name": val(a, "oid"), "label": val(a, "name"), "description": None,
                 "childIds": [], "definedProcedures": [], "biomedicalConceptIds": [], "bcCategoryIds": [], "bcSurrogateIds": [],
                 "timelineId": None, "notes": [], "instanceType": "Activity"}
            c = g.value(a, CT.activityCode)
            if c is not None:
                bc = {"id": ids("BiomedicalConcept"), "extensionAttributes": [], "name": val(c, "name") or val(c, "codeValue"), "label": None,
                      "synonyms": [], "reference": "", "properties": [], "code": {"id": ids("AliasCode"), "extensionAttributes": [],
                      "standardCode": {"id": ids("Code"), "extensionAttributes": [], "code": val(c, "codeValue"), "codeSystem": val(c, "codeSystem"),
                                       "codeSystemVersion": "", "decode": val(c, "name") or val(c, "codeValue"), "instanceType": "Code"},
                      "standardCodeAliases": [], "instanceType": "AliasCode"}, "notes": [], "instanceType": "BiomedicalConcept"}
                bcs.append(bc); x["biomedicalConceptIds"] = [bc["id"]]
            act_id[a] = x["id"]; acts.append(x)
        chain(acts)

        visits = by_order(v for v in g.subjects(CT.inProtocolVersion, pv) if (v, RDF.type, CT.PlannedVisit) in g)
        enc, inst_of = [], {}
        groups = {"main": [], "et": [], "unscheduled": []}
        for v in visits:
            vt = _local(g.value(v, CT.visitType))
            e = {"id": ids("Encounter"), "extensionAttributes": [], "name": val(v, "oid"), "label": val(v, "name"), "description": None,
                 "type": code(VISIT), "environmentalSettings": [], "contactModes": [], "transitionStartRule": None, "transitionEndRule": None,
                 "scheduledAtId": None, "notes": [], "instanceType": "Encounter"}
            enc.append(e)
            acts_here = sorted((act_id[g.value(sa, CT.ofActivity)] for sa in g.subjects(CT.atVisit, v) if g.value(sa, CT.ofActivity) in act_id),
                               key=lambda i: int(i.split("_")[1]))
            i = {"id": ids("ScheduledActivityInstance"), "extensionAttributes": [], "name": val(v, "oid"), "label": val(v, "name"),
                 "description": None, "defaultConditionId": None, "epochId": epoch_id.get(g.value(v, CT.inEpoch)), "timelineId": None,
                 "timelineExitId": None, "activityIds": acts_here, "encounterId": e["id"], "instanceType": "ScheduledActivityInstance"}
            inst_of[v] = (i, e)
            groups["et" if vt == "VisitEarlyTermination" else "unscheduled" if vt in ("VisitUnscheduled", "VisitCommon") else "main"].append(i)
        timelines = []
        names = {"main": "Main Timeline", "et": "Early Termination Timeline", "unscheduled": "Unscheduled Visits Timeline"}
        for kind in ("main", "et", "unscheduled"):
            insts = groups[kind]
            if not insts and kind != "main":
                continue
            exit_ = {"id": ids("ScheduleTimelineExit"), "extensionAttributes": [], "instanceType": "ScheduleTimelineExit"}
            for a, b2 in zip(insts, insts[1:]):
                a["defaultConditionId"] = b2["id"]
            if insts:
                insts[-1]["timelineExitId"] = exit_["id"]
            timelines.append({"id": ids("ScheduleTimeline"), "extensionAttributes": [], "name": names[kind], "label": names[kind],
                              "description": None, "mainTimeline": kind == "main", "entryCondition": "", "entryId": insts[0]["id"] if insts else None,
                              "exits": [exit_], "timings": [], "instances": insts, "plannedDuration": None, "instanceType": "ScheduleTimeline"})
        main_tl = timelines[0]

        def timing(kind, value_days, frm, to, lo=0, hi=0, label=None):
            days = abs(value_days)
            t = {"id": ids("Timing"), "extensionAttributes": [], "name": f"TIM_{frm['name']}", "label": label, "description": None,
                 "type": code(TIMING[kind]), "value": f"P{days}D", "valueLabel": f"{days} days",
                 "relativeToFrom": code(START_TO_START), "relativeFromScheduledInstanceId": frm["id"],
                 "relativeToScheduledInstanceId": to["id"], "windowLower": f"P{lo}D" if (lo or hi) else None,
                 "windowUpper": f"P{hi}D" if (lo or hi) else None, "windowLabel": f"-{lo}..+{hi} days" if (lo or hi) else None,
                 "notes": [], "instanceType": "Timing"}
            main_tl["timings"].append(t)
            return t

        for v in visits:
            i, e = inst_of[v]
            if val(v, "isAnchor"):
                t = timing("fixed", 1, i, i, label="Anchor (study day 0)")
                t["value"], t["valueLabel"] = "P1D", "Day 1"
            for tc in g.subjects(CT.constrains, v):
                rel = g.value(tc, CT.relativeTo)
                if rel not in inst_of:
                    continue
                tgt, lo, hi = val(tc, "targetOffsetDays"), val(tc, "earliestOffsetDays"), val(tc, "latestOffsetDays")
                t = timing("before" if tgt < 0 else "after", tgt, i, inst_of[rel][0], lo=tgt - lo, hi=hi - tgt, label=val(v, "name"))
                e["scheduledAtId"] = t["id"]

        items, crits = [], []
        for c in sorted(g.objects(pv, CT.hasCriterion), key=lambda c: val(c, "name") or val(c, "key") or ""):
            name = val(c, "name") or val(c, "key").split("|")[-1]
            it = {"id": ids("EligibilityCriterionItem"), "extensionAttributes": [], "name": name, "label": None, "description": None,
                  "text": val(c, "text") or "", "dictionaryId": None, "notes": [], "instanceType": "EligibilityCriterionItem"}
            items.append(it)
            cat = CRITERION.get(_local(g.value(c, CT.criterionType)), CRITERION["Inclusion"])
            crits.append({"id": ids("EligibilityCriterion"), "extensionAttributes": [], "name": name, "label": None, "description": None,
                          "category": code(cat), "identifier": name, "criterionItemId": it["id"], "notes": [], "instanceType": "EligibilityCriterion"})
        chain(crits)

        dates = []
        if val(pv, "effectiveFrom"):
            dates.append({"id": ids("GovernanceDate"), "extensionAttributes": [], "name": "D_EFFECTIVE", "label": "Protocol effective date",
                          "description": None, "type": code(EFFECTIVE), "dateValue": val(pv, "effectiveFrom").isoformat(),
                          "geographicScopes": [{"id": ids("GeographicScope"), "extensionAttributes": [], "type": code(GLOBAL), "code": None,
                                                "instanceType": "GeographicScope"}], "instanceType": "GovernanceDate"})
        design = {"id": ids("InterventionalStudyDesign"), "extensionAttributes": [], "name": f"{sid} design", "label": None, "description": None,
                  "studyType": None, "studyPhase": alias(PHASE[_local(phase)]) if _local(phase) in PHASE else None,
                  "therapeuticAreas": [], "characteristics": [], "encounters": enc, "activities": acts, "arms": arms, "studyCells": cells,
                  "rationale": "", "epochs": epochs, "elements": [], "estimands": [], "indications": indications, "studyInterventionIds": [],
                  "objectives": objectives, "population": {"id": ids("StudyDesignPopulation"), "extensionAttributes": [], "name": "POP1",
                                                           "label": None, "description": None, "includesHealthySubjects": d["includes_healthy_subjects"],
                                                           "criterionIds": [c["id"] for c in crits], "notes": [], "cohorts": [],
                                                           "instanceType": "StudyDesignPopulation"},
                  "scheduleTimelines": timelines, "biospecimenRetentions": [], "documentVersionIds": [], "eligibilityCriteria": crits,
                  "analysisPopulations": [], "notes": [], "instanceType": "InterventionalStudyDesign", "subTypes": [], "model": code(d["model"]),
                  "intentTypes": [], "blindingSchema": None}
        title = val(s, "title")
        versions.append({"id": ids("StudyVersion"), "extensionAttributes": [], "versionIdentifier": ver, "rationale": "",
                         "documentVersionIds": [], "dateValues": dates, "amendments": [], "businessTherapeuticAreas": [],
                         "studyIdentifiers": [{"id": ids("StudyIdentifier"), "extensionAttributes": [], "text": sid, "scopeId": org["id"],
                                               "instanceType": "StudyIdentifier"}],
                         "referenceIdentifiers": [], "studyDesigns": [design],
                         "titles": [{"id": ids("StudyTitle"), "extensionAttributes": [], "text": title, "type": code(TITLE_OFFICIAL),
                                     "instanceType": "StudyTitle"}] if title else [],
                         "eligibilityCriterionItems": items, "narrativeContentItems": [], "abbreviations": [], "roles": [],
                         "organizations": [org], "studyInterventions": [], "administrableProducts": [], "medicalDevices": [],
                         "productOrganizationRoles": [], "biomedicalConcepts": bcs, "bcCategories": [], "bcSurrogates": [],
                         "dictionaries": [], "conditions": [], "notes": [], "instanceType": "StudyVersion"})
    import ct_files  # noqa: E402  (version stamp only)
    return {"study": {"id": "Study_1", "extensionAttributes": [], "name": sid, "description": None, "label": val(s, "title"),
                      "versions": versions, "documentedBy": [], "instanceType": "Study"},
            "usdmVersion": USDM_VERSION, "systemName": "Trial Conduct", "systemVersion": ct_files.VERSION}


def write(g, out, **kw):
    doc = export(g, **kw)
    with open(out, "w") as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
    return doc


if __name__ == "__main__":
    import argparse
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    ap = argparse.ArgumentParser()
    ap.add_argument("graphs", nargs="+", help="Turtle files with Trial Conduct data")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--study")
    a = ap.parse_args()
    g = Graph()
    for f in a.graphs:
        g.parse(f)
    write(g, a.out, study_id=a.study)
    print(f"wrote {a.out}")
