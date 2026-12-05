"""Shared mapping of dose and drug accountability records into Trial Conduct, used by the SDTM, FHIR and IRT loaders.

Products and kits must already be loaded (from the IRT export); a dose naming an unknown product or kit is kept without
that link and reported, and an accountability record for an unknown kit is skipped and reported.
Keys: IP|study|code, REG|study|version|arm|product, DOSE|study|subject|doseId, KIT|study|number, ACCT|study|recordId.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CT, iri
from rdflib import Literal
from rdflib.namespace import RDF
from safety import coded, date_of, subject_iri, text, yes_no

MOVEMENT = {"RECEIVED": "AcctReceived", "DISPENSED": "AcctDispensed", "RETURNED": "AcctReturned", "LOST": "AcctLost", "DESTROYED": "AcctDestroyed",
            "DISPAMT": "AcctDispensed", "RETAMT": "AcctReturned"}


def number(v, what, notes, kind=float):
    s = text(v)
    if not s:
        return None
    try:
        f = float(s)
        if kind is int and f != int(f):
            raise ValueError
        return kind(f)
    except ValueError:
        notes.append(f"{what}: {s!r} is not a {'whole ' if kind is int else ''}number, left out")
        return None


def product(b, study, name):
    """A loaded product by code, else by name (case-insensitive)."""
    p = iri(f"IP|{study}|{name}")
    if (p, RDF.type, CT.InvestigationalProduct) in b.g:
        return p
    for x in b.g.subjects(RDF.type, CT.InvestigationalProduct):
        if str(b.g.value(x, CT.key)).startswith(f"IP|{study}|") and str(b.g.value(x, CT.name) or "").lower() == name.lower():
            return x
    return None


def kit(b, study, num):
    k = iri(f"KIT|{study}|{num}")
    return k if (k, RDF.type, CT.DrugKit) in b.g else None


def dose(b, study, rec, source, notes, prefix="EX"):
    """One EX or EC record (SDTM variable names) -> ct:DoseAdministration."""
    v = lambda name: rec.get(prefix + name)
    subj, key = subject_iri(b, study, rec.get("USUBJID"), rec.get("SUBJID"))
    did = text(v("SPID")) or text(v("SEQ"))
    if subj is None or not did:
        notes.append(f"{source}: dose skipped, " + (f"no {prefix}SPID or {prefix}SEQ" if subj is not None else f"subject {text(rec.get('USUBJID'))!r} is not loaded"))
        return None
    w = f"{prefix} {key}/{did}"
    d = b.node("DoseAdministration", f"DOSE|{study}|{key}|{did}", source=source, doseId=did, doseUnit=text(v("DOSU")), doseReason=text(v("ADJ")) or text(v("REASOC")),
               doseStartOn=date_of(v("STDTC"), w + " start", notes), doseEndOn=date_of(v("ENDTC"), w + " end", notes),
               doseAmount=number(v("DOSE"), w + " dose", notes))
    b.g.set((d, CT.doseStatus, CT.DoseNotGiven if yes_no(v("OCCUR")) is False else CT.DoseGiven))
    b.link(d, "dosedSubject", subj)
    for val, find, prop in ((text(v("TRT")), product, "productGiven"), (text(v("REFID")), kit, "fromKit")):
        if val:
            o = find(b, study, val)
            if o is None:
                notes.append(f"{w}: {'product' if prop == 'productGiven' else 'kit'} {val!r} is not loaded, link left out")
            else:
                b.g.set((d, CT[prop], o))
    return d


def movement(b, study, rid, kit_number, kind, subject, day, units, source, notes):
    """One kit movement -> ct:AccountabilityRecord."""
    k, typ = kit(b, study, text(kit_number)), coded(MOVEMENT, kind, f"movement {rid}", notes)
    subj = subject_iri(b, study, subject)[0] if text(subject) else None
    if k is None or typ is None or (text(subject) and subj is None):
        notes.append(f"movement {rid}: skipped, " + (f"kit {text(kit_number)!r} is not loaded" if k is None else f"type {kind!r}" if typ is None
                                                     else f"subject {text(subject)!r} is not loaded"))
        return None
    r = b.node("AccountabilityRecord", f"ACCT|{study}|{rid}", source=source, recordedOn=date_of(day, f"movement {rid}", notes),
               units=number(units, f"movement {rid} units", notes, int))
    b.link(r, "recordOfKit", k)
    b.g.set((r, CT.accountabilityType, typ))
    b.link(r, "accountabilitySubject", subj)
    return r


def accountability(b, study, rec, source, notes):
    """One SDTM DA record (DATESTCD DISPAMT or RETAMT, kit in DAREFID) -> ct:AccountabilityRecord."""
    rid = text(rec.get("DASPID")) or f"{text(rec.get('USUBJID'))}-{text(rec.get('DASEQ'))}"
    return movement(b, study, rid, rec.get("DAREFID"), rec.get("DATESTCD"), rec.get("USUBJID"), rec.get("DADTC"),
                    text(rec.get("DASTRESN")) or text(rec.get("DAORRES")), source, notes)
