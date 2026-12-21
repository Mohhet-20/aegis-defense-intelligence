"""Words of estimative probability: a wording check for analytic text.

Maps the probability phrases of the US Intelligence Community standard (ICD 203) to their ranges,
and flags wording that leaves a reader guessing:

- ``vague``: a hedge that conveys no probability at all ("may", "could", "possibly");
- ``stacked``: two or more hedges in one sentence ("might possibly");
- ``mixed``: one sentence using probability terms from bands that do not touch ("likely ... remote");
- ``confidence``: a near-certain or near-impossible probability stated with low confidence.

Pure text analysis: nothing is stored, nothing is sent anywhere, and the result is advice for the
analyst, not a rule.
"""
from __future__ import annotations

import re
from typing import Optional

# (label, min %, max %, phrases). Longer phrases are matched first, so "very unlikely" is not read as "unlikely".
BANDS = (
    ("almost no chance", 1, 5, ("almost no chance", "remote", "remotely")),
    ("very unlikely", 5, 20, ("very unlikely", "highly improbable", "highly unlikely")),
    ("unlikely", 20, 45, ("unlikely", "improbable", "improbably", "probably not")),
    ("roughly even chance", 45, 55, ("roughly even chance", "roughly even odds", "even chance", "about even")),
    ("likely", 55, 80, ("likely", "probable", "probably")),
    ("very likely", 80, 95, ("very likely", "highly probable", "highly likely")),
    ("almost certain", 95, 99, ("almost certain", "almost certainly", "nearly certain", "nearly certainly")),
)
HEDGES = ("may", "might", "could", "possibly", "perhaps", "potentially", "conceivably", "it is possible",
          "cannot rule out", "can't rule out", "cannot be ruled out", "suggests", "appears to", "seems to")

_PHRASES = sorted(((p, b) for b in BANDS for p in b[3]), key=lambda x: -len(x[0]))
_TERM_RE = re.compile(r"\b(" + "|".join(re.escape(p) for p, _ in _PHRASES) + r")\b", re.I)
_BAND_OF = {p: b for p, b in _PHRASES}
_HEDGE_RE = re.compile(r"\b(" + "|".join(re.escape(h) for h in sorted(HEDGES, key=len, reverse=True)) + r")\b", re.I)
_SENTENCE_RE = re.compile(r"[^.!?\n]+[.!?]?")
MAX_TEXT = 20000


def _sentences(text: str):
    for m in _SENTENCE_RE.finditer(text):
        if m.group().strip():
            yield m.start(), m.end(), m.group()


def check(text: str, stated_confidence: Optional[str] = None) -> dict:
    text = text[:MAX_TEXT]
    terms, hedges, findings = [], [], []
    for m in _TERM_RE.finditer(text):
        label, lo, hi, _ = _BAND_OF[m.group(1).lower()]
        terms.append({"text": m.group(1), "start": m.start(), "end": m.end(), "band": {"label": label, "min": lo, "max": hi}})
    for m in _HEDGE_RE.finditer(text):
        # "may" inside a probability phrase never happens, but skip hedges that overlap a scale term anyway
        if not any(t["start"] <= m.start() < t["end"] for t in terms):
            hedges.append({"text": m.group(1), "start": m.start(), "end": m.end()})

    for s_start, s_end, sentence in _sentences(text):
        s_terms = [t for t in terms if s_start <= t["start"] < s_end]
        s_hedges = [h for h in hedges if s_start <= h["start"] < s_end]
        quote = sentence.strip()[:300]
        if s_hedges and not s_terms:
            findings.append({"kind": "vague", "sentence": quote,
                             "message": f"“{s_hedges[0]['text']}” gives no probability. Say how likely, e.g. “likely (55–80%)” or “unlikely (20–45%)”."})
        if len(s_hedges) + len(s_terms) >= 2 and len(s_hedges) >= 1 and (len(s_hedges) >= 2 or s_terms):
            words = ", ".join(f"“{x['text']}”" for x in sorted(s_hedges + s_terms, key=lambda x: x["start"]))
            findings.append({"kind": "stacked", "sentence": quote,
                             "message": f"Several hedges in one sentence ({words}) blur the estimate. Keep one calibrated term."})
        if len(s_terms) >= 2:
            lo = min(s_terms, key=lambda t: t["band"]["max"])
            hi = max(s_terms, key=lambda t: t["band"]["min"])
            if hi["band"]["min"] - lo["band"]["max"] > 10:
                findings.append({"kind": "mixed", "sentence": quote,
                                 "message": f"“{lo['text']}” ({lo['band']['min']}–{lo['band']['max']}%) and “{hi['text']}” "
                                            f"({hi['band']['min']}–{hi['band']['max']}%) in one sentence: make clear which "
                                            "outcome each refers to, or split the sentence."})
    if stated_confidence == "low":
        extreme = [t for t in terms if t["band"]["min"] >= 95 or t["band"]["max"] <= 5]
        if extreme:
            findings.append({"kind": "confidence", "sentence": "",
                             "message": f"“{extreme[0]['text']}” ({extreme[0]['band']['min']}–{extreme[0]['band']['max']}%) is an extreme "
                                        "estimate, but confidence is stated as low. Either explain what supports so strong an "
                                        "estimate or widen it."})
    bands = sorted({(t["band"]["min"], t["band"]["max"]) for t in terms})
    implied = [bands[0][0], bands[-1][1]] if bands else None
    return {"terms": terms, "hedges": hedges, "findings": findings,
            "summary": {"probability_terms": len(terms), "vague_hedges": len(hedges), "implied_range": implied,
                        "scale": [{"label": b[0], "min": b[1], "max": b[2]} for b in BANDS]}}
