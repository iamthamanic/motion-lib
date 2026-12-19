"""Ollama Cloud semantic analysis for motion assets.

Purpose: descriptions, tags, action class, phases, StoryPipe use-cases via
OLLAMA_API_KEY. LLM must NOT invent numeric motion data or override QA.
Location: motionlib/ollama_cloud.py
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any

DEFAULT_MODEL = "glm-5.3-flash"
QA_MODEL = "deepseek-v4.1-flash"
CLOUD_BASE = "https://ollama.com/v1"


def cloud_configured() -> bool:
    return bool(os.environ.get("OLLAMA_API_KEY"))


def status() -> dict[str, Any]:
    return {
        "ollama_api_key_set": cloud_configured(),
        "default_model": os.getenv("MOTIONLIB_OLLAMA_CLOUD_MODEL", DEFAULT_MODEL),
        "qa_model": os.getenv("MOTIONLIB_OLLAMA_QA_MODEL", QA_MODEL),
        "base_url": os.getenv("MOTIONLIB_OLLAMA_CLOUD_BASE", CLOUD_BASE),
    }


def _chat(messages: list[dict], *, model: str | None = None, timeout: int = 180) -> str:
    key = os.environ.get("OLLAMA_API_KEY")
    if not key:
        raise ValueError("OLLAMA_API_KEY not set — cannot call Ollama Cloud")
    base = os.getenv("MOTIONLIB_OLLAMA_CLOUD_BASE", CLOUD_BASE).rstrip("/")
    model = model or os.getenv("MOTIONLIB_OLLAMA_CLOUD_MODEL", DEFAULT_MODEL)
    payload = {"model": model, "messages": messages, "temperature": 0.2, "max_tokens": 800}
    req = urllib.request.Request(
        base + "/chat/completions", data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")[:400]
        raise ValueError(f"Ollama Cloud HTTP {e.code}: {body}") from e
    return data["choices"][0]["message"]["content"]


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{[\s\S]*\}", text)
        if not m:
            raise ValueError("LLM response is not JSON")
        return json.loads(m.group(0))


def validate_semantic(obj: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(obj, dict):
        raise ValueError("semantic payload must be object")
    out: dict[str, Any] = {}
    desc = obj.get("description")
    if not isinstance(desc, str) or not desc.strip():
        raise ValueError("description required")
    out["description"] = desc.strip()[:1000]
    tags = obj.get("tags") or []
    if not isinstance(tags, list):
        raise ValueError("tags must be list")
    out["tags"] = [str(t).strip()[:50] for t in tags if str(t).strip()][:20]
    ac = obj.get("action_class")
    if not isinstance(ac, str) or not ac.strip():
        raise ValueError("action_class required")
    out["action_class"] = ac.strip()[:80]
    for key in ("phases", "similar_motions", "storypipe_use_cases"):
        val = obj.get(key) or []
        if not isinstance(val, list):
            raise ValueError(f"{key} must be list")
        out[key] = [str(x).strip()[:120] for x in val if str(x).strip()][:12]
    vp = obj.get("visual_plausibility")
    if vp is not None:
        out["visual_plausibility"] = str(vp).strip()[:200]
    forbidden = {"root", "rotations", "fps", "frames", "offsets", "joint_positions", "motion"}
    out["_dropped_numeric_fields"] = sorted(forbidden & set(obj))
    return out


def analyze_motion(*, title: str, tags: list[str], fps: float, frames: int,
                   quality: dict | None = None, source: dict | None = None,
                   model: str | None = None, qa: bool = False) -> dict[str, Any]:
    if not cloud_configured():
        return {"skipped": True, "reason": "OLLAMA_API_KEY not set", "status": status()}
    q = quality or {}
    prompt = {
        "task": "semantic_motion_analysis",
        "constraints": [
            "Return JSON only matching the schema.",
            "Do NOT invent joint positions, rotations, fps, or override technical QA.",
            "visual_plausibility may comment on QA flags but not replace them.",
            "tags: short German or English action labels.",
        ],
        "schema": {
            "description": "string", "tags": ["string"], "action_class": "string",
            "phases": ["string"], "visual_plausibility": "string",
            "similar_motions": ["string"], "storypipe_use_cases": ["string"],
        },
        "motion_meta": {
            "title": title, "existing_tags": tags, "fps": fps, "frames": frames,
            "duration_s": round(frames / max(fps, 1e-6), 3),
            "quality_status": q.get("status"), "jump_count": q.get("jump_count"),
            "coverage": q.get("coverage"),
            "source_kind": (source or {}).get("kind"),
            "source_id": (source or {}).get("original_id") or (source or {}).get("id"),
        },
    }
    use_model = model or (
        os.getenv("MOTIONLIB_OLLAMA_QA_MODEL", QA_MODEL) if qa
        else os.getenv("MOTIONLIB_OLLAMA_CLOUD_MODEL", DEFAULT_MODEL)
    )
    raw = _chat(
        [{"role": "system", "content": "You are a motion-library cataloguer. Output JSON only."},
         {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)}],
        model=use_model,
    )
    parsed = validate_semantic(_extract_json(raw))
    parsed["model"] = use_model
    parsed["backend"] = "ollama_cloud"
    return parsed


def apply_to_manifest(manifest: dict, semantic: dict) -> dict:
    if semantic.get("skipped"):
        manifest = dict(manifest)
        manifest["semantic"] = semantic
        return manifest
    m = dict(manifest)
    m["tags"] = list(dict.fromkeys([*(m.get("tags") or []), *semantic.get("tags", [])]))
    m["semantic"] = {k: v for k, v in semantic.items() if k != "_dropped_numeric_fields"}
    if semantic.get("_dropped_numeric_fields"):
        m["semantic"]["note"] = "numeric fields from LLM were dropped"
    return m
