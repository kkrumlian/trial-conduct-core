"""OpenStudyBuilder (Novo Nordisk's open-source study definition repository, also on Neo4j).

OpenStudyBuilder publishes each study as a USDM study definition through its DDF API, so Trial Conduct reads it through
the USDM importer rather than a second mapping. The DDF endpoint currently serves USDM 3.x; the USDM importer
accepts 3.x because every element it reads is the same in 3 and 4.

  --in osb=Study_000017          fetch from the API at $OSB_API_URL (e.g. https://osb.example.org/api)
  --in osb=exported-study.json   a USDM file saved from OpenStudyBuilder

Environment: OSB_API_URL (required for study ids), OSB_TOKEN (sent as a Bearer token when set; OpenStudyBuilder
uses OAuth 2 JWTs from your identity provider), OSB_USDM_PATH (default /ddf/v3/studyDefinitions/{uid}, as shown in
OpenStudyBuilder's 2025 API training; change it if your release differs).
Tested against saved USDM files only; a live OpenStudyBuilder server has not been tried yet.

Export to OpenStudyBuilder: OpenStudyBuilder has no USDM import API, so `--export usdm=...` is the hand-off format;
see validation/osb-alignment.md for how Trial Conduct and OpenStudyBuilder concepts line up.
"""
import json, os, tempfile, urllib.request
from .base import Importer, register, STAGE_DESIGN

DEFAULT_PATH = "/ddf/v3/studyDefinitions/{uid}"


def fetch(uid, base=None, token=None, path=None, timeout=60):
    """Download one study's USDM JSON from OpenStudyBuilder; returns the parsed document."""
    base = (base or os.environ.get("OSB_API_URL", "")).rstrip("/")
    if not base:
        raise RuntimeError("set OSB_API_URL (e.g. https://osb.example.org/api) to fetch a study from OpenStudyBuilder")
    url = base + (path or os.environ.get("OSB_USDM_PATH", DEFAULT_PATH)).format(uid=uid)
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    token = token or os.environ.get("OSB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


@register
class OpenStudyBuilder(Importer):
    name, title, stage = "osb", "OpenStudyBuilder study (by study id from its DDF API, or a saved USDM file)", STAGE_DESIGN

    def load(self, paths, builder, study_id=None, design=None, **_):
        import usdm
        files, notes, tmp = [], [], []
        for p in paths:
            if os.path.exists(p):
                files.append(p); continue
            doc = fetch(p)
            f = tempfile.NamedTemporaryFile("w", suffix=f"-{p}.json", delete=False)
            json.dump(doc, f); f.close(); tmp.append(f.name); files.append(f.name)
            notes.append(f"fetched {p} from OpenStudyBuilder (USDM {doc.get('usdmVersion', '?')})")
        try:
            _, n = usdm.load(files, builder, study_id=study_id, design=design)
        finally:
            for f in tmp:
                os.unlink(f)
        return notes + n
