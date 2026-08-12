"""Live external evidence sources for the cascade (Path 3).

  * OpenFDA drug label  (L2): https://api.fda.gov/drug/label.json  -- ACTIVE.
    Fetches a drug's label and scans drug_interactions / warnings / contraindications /
    clinical_pharmacology sections for a mention of the other agent.
  * RxNorm normalization: https://rxnav.nlm.nih.gov/REST/rxcui.json -- ACTIVE.
    NOTE: NLM RETIRED the RxNav drug-drug *interaction* API (interaction.json) in Jan 2024,
    so L1 DDI stays on the curated KB (DDInter/DrugBank); we keep RxNorm only for
    normalization. Both calls are best-effort with a short timeout and offline fallback,
    so the cascade degrades gracefully to its curated levels when there is no network.

These return the dict shape the CascadeEngine hooks expect, or None.
"""
from __future__ import annotations
import json
import os
import urllib.parse
import urllib.request
from functools import lru_cache

TIMEOUT = 4
UA = {"User-Agent": "PRISM-pharmacovigilance/1.0"}
_LABEL_SECTIONS = ["drug_interactions", "warnings", "warnings_and_cautions",
                   "contraindications", "clinical_pharmacology", "boxed_warning"]


def offline() -> bool:
    """True when live sources must not be contacted.

    Set PRISM_OFFLINE=1 in CI and in tests. Without it, a network hiccup or an OpenFDA
    rate limit changes which cascade levels fire, which makes runs non-reproducible: the
    published validation ran without network and did not trigger Level 2, while the same
    cases on a connected machine do.
    """
    return os.environ.get("PRISM_OFFLINE", "").strip().lower() in ("1", "true", "yes")


def _get(url: str):
    if offline():
        return None
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return None


@lru_cache(maxsize=512)
def rxnorm_rxcui(name: str) -> str | None:
    """Normalize a drug name to its RxNorm RxCUI (active endpoint)."""
    if not name:
        return None
    url = "https://rxnav.nlm.nih.gov/REST/rxcui.json?" + urllib.parse.urlencode({"name": name})
    d = _get(url)
    try:
        ids = d["idGroup"]["rxnormId"]
        return ids[0] if ids else None
    except (TypeError, KeyError, IndexError):
        return None


@lru_cache(maxsize=256)
def _label(drug: str):
    url = ("https://api.fda.gov/drug/label.json?search="
           + urllib.parse.quote(f'openfda.generic_name:"{drug}" OR openfda.brand_name:"{drug}"')
           + "&limit=1")
    return _get(url)


def openfda_label_interaction(drug_a: str, drug_b: str) -> dict | None:
    """L2: does drug_a's FDA label mention drug_b (or its class) in a risk section?"""
    da = _label(drug_a)
    if da and da.get("results"):
        data, primary, other = da, drug_a, drug_b
    else:
        db = _label(drug_b)
        if not (db and db.get("results")):
            return None
        data, primary, other = db, drug_b, drug_a
    res = data["results"][0]
    hits = []
    target = other.lower()
    for sec in _LABEL_SECTIONS:
        text = res.get(sec)
        if not text:
            continue
        blob = " ".join(text) if isinstance(text, list) else str(text)
        if target in blob.lower():
            hits.append(sec)
    if not hits:
        return None
    sev = "major" if {"boxed_warning", "contraindications"} & set(hits) else "moderate"
    return {"severity": sev, "label_sections": hits,
            "detail": f"{primary} label references {other} in: {', '.join(hits)}"}


def make_live_hooks(enable: bool = True):
    """Return (openfda_lookup,) hooks for CascadeEngine; no-ops if disabled/offline."""
    if not enable or offline():
        return None
    def openfda(a, b):
        return openfda_label_interaction(a, b)
    return openfda


if __name__ == "__main__":
    print("RxCUI(sertraline) =", rxnorm_rxcui("sertraline"))
    print("OpenFDA buprenorphine x benzodiazepine:",
          openfda_label_interaction("buprenorphine", "benzodiazepine"))
    print("OpenFDA warfarin x fluconazole:",
          openfda_label_interaction("warfarin", "fluconazole"))
