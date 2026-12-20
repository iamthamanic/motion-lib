"""Local full-text search for the motion catalog (DE+EN, synonyms, fuzzy tokens)."""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Any

_SYNONYM_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"winken", "wink", "wave", "waving", "winkt", "waved", "handwave", "hand-wave"}),
    frozenset({"fall", "fallen", "falling", "sturz", "stürzen", "stumble", "trip", "collapse"}),
    frozenset({"seite", "seitwärts", "seitlich", "side", "lateral", "sideways"}),
    frozenset({"mann", "man", "person", "mensch", "human", "figure"}),
    frozenset({"frau", "woman", "female"}),
    frozenset({"laufen", "walk", "walking", "gehen", "geht", "spazieren"}),
    frozenset({"rennen", "run", "running", "sprint", "sprinting", "jog"}),
    frozenset({"springen", "jump", "jumping", "hop", "hüpfen"}),
    frozenset({"drehen", "turn", "turning", "rotate", "rotation", "drehung"}),
    frozenset({"beckon", "beckoning", "grüßen", "gruss", "gruß", "greet", "greeting"}),
    frozenset({"sitzen", "sit", "sitting", "sitzt", "crouch", "kauern"}),
    frozenset({"stehen", "stand", "standing", "steht", "idle"}),
    frozenset({"heben", "lift", "lifting", "raise", "raising", "hochheben"}),
    frozenset({"werfen", "throw", "throwing", "wurf", "toss"}),
    frozenset({"tanzen", "dance", "dancing", "tanz"}),
    frozenset({"schlagen", "hit", "punch", "punching", "schlag", "strike"}),
    frozenset({"zur", "to", "toward", "towards", "nach"}),
)

_TOKEN = re.compile(r"[a-z0-9äöüß]+", re.I)
_STEM_SUFFIXES = (
    "ungen",
    "ung",
    "chen",
    "lein",
    "ieren",
    "iert",
    "end",
    "ens",
    "ene",
    "en",
    "em",
    "er",
    "es",
    "e",
    "st",
    "t",
    "s",
)


def _fold(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in t if not unicodedata.combining(c))


def _stem(token: str) -> str:
    t = _fold(token)
    if len(t) <= 4:
        return t
    for suf in _STEM_SUFFIXES:
        if len(t) - len(suf) >= 4 and t.endswith(suf):
            return t[: -len(suf)]
    return t


def _tokenize(text: str) -> list[str]:
    return [_fold(m.group(0)) for m in _TOKEN.finditer(text or "")]


def _expand_token(token: str) -> set[str]:
    base = {_stem(token), token}
    folded = _fold(token)
    base.add(folded)
    for group in _SYNONYM_GROUPS:
        if folded in group or any(_stem(x) == _stem(token) for x in group):
            base |= {_stem(x) for x in group} | {x for x in group}
    return {t for t in base if len(t) >= 2 or t.isdigit()}


def expand_query(query: str) -> list[set[str]]:
    """Per query token (and bigrams), synonym + stem variants for matching."""
    tokens = _tokenize(query)
    if not tokens:
        return []
    out: list[set[str]] = [_expand_token(t) for t in tokens]
    for i in range(len(tokens) - 1):
        bigram = tokens[i] + " " + tokens[i + 1]
        out.append(_expand_token(bigram) | _expand_token(bigram.replace(" ", "")))
    return out


def _field_tokens(row: dict[str, Any], field: str) -> list[str]:
    tags = row.get("tags") or []
    if field == "title":
        blob = f"{row.get('title', '')} {row.get('display_title', '')}"
    elif field == "tags":
        lib_tags = " ".join(
            t.get("label", "") for t in (row.get("library_tags") or []) if isinstance(t, dict)
        )
        blob = lib_tags + " " + " ".join(tags)
    elif field == "body_region":
        blob = " ".join(row.get("body_regions") or [])
    elif field == "quality_status":
        blob = str(row.get("quality_status") or "")
    elif field == "source":
        src = row.get("source") or {}
        blob = " ".join(
            str(x)
            for x in (
                row.get("source_kind"),
                src.get("engine") if isinstance(src, dict) else "",
                src.get("estimator") if isinstance(src, dict) else "",
                src.get("mode") if isinstance(src, dict) else "",
            )
            if x
        )
    elif field == "duration":
        blob = f"{row.get('duration_s', '')} {row.get('frames', '')} fps {row.get('fps', '')}"
    elif field == "typ":
        blob = f"humanoid {row.get('mode', '')} " + " ".join(tags)
    else:
        blob = " ".join(
            str(x)
            for x in (
                row.get("title"),
                row.get("display_title"),
                " ".join(tags),
                " ".join(
                    t.get("label", "")
                    for t in (row.get("library_tags") or [])
                    if isinstance(t, dict)
                ),
                row.get("semantic_description"),
                row.get("action_class"),
                row.get("quality_status"),
                row.get("source_kind"),
                " ".join(row.get("body_regions") or []),
                row.get("duration_s"),
                row.get("mode"),
                row.get("id"),
                row.get("category"),
            )
            if x
        )
    return [_stem(t) for t in _tokenize(blob)] + _tokenize(blob)


def _token_hits(needle_variants: set[str], hay: list[str]) -> float:
    if not needle_variants:
        return 0.0
    hay_set = set(hay)
    best = 0.0
    for n in needle_variants:
        if n in hay_set:
            best = max(best, 1.0)
            continue
        for h in hay:
            if len(n) >= 3 and (n in h or h in n):
                best = max(best, 0.85)
            elif len(n) >= 4 and len(h) >= 4 and _edit_ratio(n, h) >= 0.82:
                best = max(best, 0.72)
    return best


def _edit_ratio(a: str, b: str) -> float:
    if a == b:
        return 1.0
    la, lb = len(a), len(b)
    if la == 0 or lb == 0:
        return 0.0
    # simple Levenshtein
    prev = list(range(lb + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost))
        prev = cur
    dist = prev[lb]
    return 1.0 - dist / max(la, lb)


_FIELD_WEIGHTS: dict[str, float] = {
    "title": 3.0,
    "display_title": 3.0,
    "tags": 2.2,
    "action_class": 2.8,
    "semantic_description": 2.4,
    "category": 1.8,
    "body_regions": 1.5,
    "id": 0.3,
}


def score_row(row: dict[str, Any], query: str, field: str = "all") -> float:
    groups = expand_query(query)
    if not groups:
        return 1.0

    if field != "all":
        hay = _field_tokens(row, field)
        hits = sum(_token_hits(g, hay) for g in groups)
        return hits / len(groups)

    total = 0.0
    weight_sum = 0.0
    blobs: dict[str, list[str]] = {}
    lib_tag_blob = _tokenize(
        " ".join(
            t.get("label", "")
            for t in (row.get("library_tags") or [])
            if isinstance(t, dict)
        )
    )

    for name in (
        "title",
        "display_title",
        "tags",
        "action_class",
        "semantic_description",
        "category",
        "body_region",
    ):
        key = "body_region" if name == "body_regions" else name
        if name == "body_regions":
            blobs[name] = _field_tokens(row, "body_region")
        elif name in ("title", "display_title"):
            blobs[name] = _tokenize(
                str(row.get("title") or "") + " " + str(row.get("display_title") or "")
            )
        else:
            blobs[name] = _tokenize(str(row.get(name) or row.get(key) or ""))
    if lib_tag_blob:
        blobs.setdefault("tags", [])
        blobs["tags"] = list(dict.fromkeys(blobs["tags"] + lib_tag_blob))

    for g in groups:
        best = 0.0
        for fname, weight in _FIELD_WEIGHTS.items():
            hay = blobs.get(fname, [])
            hit = _token_hits(g, hay)
            best = max(best, hit * weight)
        total += best
    return total / (len(groups) * max(_FIELD_WEIGHTS.values()))


def rank_rows(
    rows: list[dict[str, Any]], query: str, field: str = "all", *, min_score: float = 0.22
) -> list[dict[str, Any]]:
    q = (query or "").strip()
    if not q:
        return rows
    scored: list[tuple[float, dict[str, Any]]] = []
    for row in rows:
        s = score_row(row, q, field)
        if s >= min_score:
            scored.append((s, row))
    scored.sort(key=lambda x: (-x[0], x[1].get("display_title") or x[1].get("title") or ""))
    out = []
    for s, row in scored:
        r = dict(row)
        r["_search_score"] = round(s, 4)
        out.append(r)
    return out