"""Optional vision tagging via Ollama (local) or OpenRouter (cloud).

Never invoked on import. Six JPEG frames are sent only when `tag()` runs.
"""

import base64
import json
import os
import urllib.request

import cv2
import numpy as np

from .core import read, save

DEFAULT_CLOUD_MODEL = "openai/gpt-4o-mini"
DEFAULT_LOCAL_MODEL = "qwen2.5vl:7b"
DEFAULT_CLOUD_BASE = "https://openrouter.ai/api/v1"
DEFAULT_LOCAL_BASE = "http://127.0.0.1:11434/v1"


def use_cloud(remote=None):
    """Resolve tagging backend: True = OpenRouter, False = Ollama.

    remote True/False forces a backend. None uses MOTIONLIB_TAG_BACKEND
    (cloud|local|auto) or auto-selects cloud when OPENROUTER_API_KEY is set.
    """
    if remote is True:
        return True
    if remote is False:
        return False
    backend = os.getenv("MOTIONLIB_TAG_BACKEND", "auto").strip().lower()
    if backend == "cloud":
        return True
    if backend == "local":
        return False
    return bool(os.environ.get("OPENROUTER_API_KEY"))


def tagging_status():
    """Env summary for `motionlib doctor` (no secrets)."""
    key = bool(os.environ.get("OPENROUTER_API_KEY"))
    backend = os.getenv("MOTIONLIB_TAG_BACKEND", "auto").strip().lower() or "auto"
    cloud = use_cloud(None)
    return dict(
        tag_backend=backend,
        would_use="openrouter" if cloud else "ollama",
        openrouter_key_set=key,
        cloud_model=os.getenv("MOTIONLIB_CLOUD_MODEL", DEFAULT_CLOUD_MODEL),
        local_model=os.getenv("MOTIONLIB_MODEL", DEFAULT_LOCAL_MODEL),
        openrouter_base=os.getenv(
            "MOTIONLIB_OPENROUTER_BASE_URL",
            os.getenv("OPENROUTER_BASE_URL", DEFAULT_CLOUD_BASE),
        ),
        ollama_base=os.getenv("MOTIONLIB_OLLAMA_BASE_URL", DEFAULT_LOCAL_BASE),
    )


def tag(path, remote=None):
    m = read(path / "manifest.json")
    src = next(path.glob("source.*"), path / "preview.mp4")
    cap = cv2.VideoCapture(str(src))
    images = []
    try:
        for i in np.linspace(0, max(0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) - 1), 6):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
            ok, im = cap.read()
            if ok:
                scale = min(1, 512 / max(im.shape))
                im = cv2.resize(im, None, fx=scale, fy=scale)
                images.append(
                    dict(
                        type="image_url",
                        image_url=dict(
                            url="data:image/jpeg;base64,"
                            + base64.b64encode(cv2.imencode(".jpg", im)[1]).decode()
                        ),
                    )
                )
    finally:
        cap.release()
    if not images:
        raise ValueError("Keine Bilder")

    cloud = use_cloud(remote)
    headers = {"Content-Type": "application/json"}
    if cloud:
        key = os.environ.get("OPENROUTER_API_KEY")
        if not key:
            raise ValueError(
                "Cloud-Tagging braucht OPENROUTER_API_KEY "
                "(oder --local / MOTIONLIB_TAG_BACKEND=local für Ollama)."
            )
        url = os.getenv(
            "MOTIONLIB_OPENROUTER_BASE_URL",
            os.getenv("OPENROUTER_BASE_URL", DEFAULT_CLOUD_BASE),
        ).rstrip("/")
        model = os.getenv("MOTIONLIB_CLOUD_MODEL", DEFAULT_CLOUD_MODEL)
        headers["Authorization"] = "Bearer " + key
        headers["HTTP-Referer"] = os.getenv(
            "MOTIONLIB_OPENROUTER_REFERER", "https://github.com/iamthamanic/motionlib"
        )
        headers["X-Title"] = os.getenv("MOTIONLIB_OPENROUTER_TITLE", "MotionLib")
    else:
        url = os.getenv("MOTIONLIB_OLLAMA_BASE_URL", DEFAULT_LOCAL_BASE).rstrip("/")
        model = os.getenv("MOTIONLIB_MODEL", DEFAULT_LOCAL_MODEL)

    prompt = (
        "Describe the movement across these ordered images using up to 10 short "
        "German action tags. Only comma separated tags. No names."
    )
    data = dict(
        model=model,
        messages=[dict(role="user", content=[dict(type="text", text=prompt), *images])],
        max_tokens=160,
    )
    req = urllib.request.Request(
        url + "/chat/completions", data=json.dumps(data).encode(), headers=headers
    )
    with urllib.request.urlopen(req, timeout=180) as r:
        result = json.load(r)["choices"][0]["message"]["content"]
    m["tags"] = list(
        dict.fromkeys(
            m["tags"] + [s.strip()[:50] for s in result.split(",")[:10] if s.strip()]
        )
    )
    m["tag_model"] = model
    m["tag_backend"] = "openrouter" if cloud else "ollama"
    save(path / "manifest.json", m)
    return m
