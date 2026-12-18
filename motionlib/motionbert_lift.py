"""Free MotionBERT ONNX pose lifter (Apache-2.0 weights via HuggingFace).

Downloads ``motionbert3d_27.onnx`` on first use. Input is a COCO-17 2D track;
output is MotionLib-20 hip-relative metres after H36M remapping. Used as an
optional ensemble with MediaPipe world landmarks for monocular quality mode.
"""

from __future__ import annotations

import os
import ssl
import tempfile
import urllib.request
from pathlib import Path

import numpy as np

MB_URL = (
    "https://huggingface.co/bukuroo/MotionBERT3D-ONNX/resolve/main/"
    "motionbert3d_27.onnx"
)
MB_NAME = "motionbert3d_27.onnx"
WINDOW = 27


def _models_dir() -> Path:
    from .capture import HOME

    d = HOME / "models"
    d.mkdir(parents=True, exist_ok=True)
    return d


def motionbert_path() -> Path | None:
    p = _models_dir() / MB_NAME
    return p if p.exists() and p.stat().st_size > 1_000_000 else None


def download_motionbert(progress=None) -> Path:
    """Fetch MotionBERT-27 ONNX (≈162 MB) into ~/.motionlib/models/."""
    import certifi

    dest = _models_dir() / MB_NAME
    if dest.exists() and dest.stat().st_size > 1_000_000:
        return dest
    if progress:
        progress("Downloading MotionBERT-27 ONNX…")
    with urllib.request.urlopen(
        MB_URL,
        timeout=180,
        context=ssl.create_default_context(cafile=certifi.where()),
    ) as r:
        raw = r.read()
    if len(raw) < 1_000_000:
        raise ValueError("MotionBERT download too small")
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as t:
        t.write(raw)
    os.replace(t.name, dest)
    return dest


def coco17_to_h36m17(coco: np.ndarray) -> np.ndarray:
    """Map COCO-17 (…,17,2) to H36M-17 used by MotionBERT."""
    c = np.asarray(coco, float)
    h = np.zeros(c.shape[:-2] + (17, 2), dtype=np.float32)
    h[..., 0, :] = (c[..., 11, :] + c[..., 12, :]) / 2
    h[..., 1, :] = c[..., 12, :]
    h[..., 2, :] = c[..., 14, :]
    h[..., 3, :] = c[..., 16, :]
    h[..., 4, :] = c[..., 11, :]
    h[..., 5, :] = c[..., 13, :]
    h[..., 6, :] = c[..., 15, :]
    h[..., 8, :] = (c[..., 5, :] + c[..., 6, :]) / 2
    h[..., 7, :] = (h[..., 0, :] + h[..., 8, :]) / 2
    h[..., 9, :] = c[..., 0, :]
    h[..., 10, :] = c[..., 0, :]
    h[..., 11, :] = c[..., 5, :]
    h[..., 12, :] = c[..., 7, :]
    h[..., 13, :] = c[..., 9, :]
    h[..., 14, :] = c[..., 6, :]
    h[..., 15, :] = c[..., 8, :]
    h[..., 16, :] = c[..., 10, :]
    return h


def h36m17_to_motionlib20(h36m: np.ndarray) -> np.ndarray:
    """H36M-17 (…,17,3) → MotionLib 20 joints (metres, hip-centred)."""
    h = np.asarray(h36m, float)
    out = np.zeros(h.shape[:-2] + (20, 3), dtype=float)
    # hips / spine / neck / head
    out[..., 0, :] = h[..., 0, :]
    out[..., 1, :] = h[..., 7, :]
    out[..., 2, :] = h[..., 8, :]
    out[..., 3, :] = h[..., 10, :]
    out[..., 4, :] = h[..., 8, :]
    out[..., 5, :] = h[..., 11, :]
    out[..., 6, :] = h[..., 12, :]
    out[..., 7, :] = h[..., 13, :]
    out[..., 8, :] = h[..., 8, :]
    out[..., 9, :] = h[..., 14, :]
    out[..., 10, :] = h[..., 15, :]
    out[..., 11, :] = h[..., 16, :]
    out[..., 12, :] = h[..., 4, :]
    out[..., 13, :] = h[..., 5, :]
    out[..., 14, :] = h[..., 6, :]
    out[..., 15, :] = h[..., 6, :] + (h[..., 6, :] - h[..., 5, :]) * 0.15
    out[..., 16, :] = h[..., 1, :]
    out[..., 17, :] = h[..., 2, :]
    out[..., 18, :] = h[..., 3, :]
    out[..., 19, :] = h[..., 3, :] + (h[..., 3, :] - h[..., 2, :]) * 0.15
    return out - out[..., 0:1, :]


def _normalize_screen(xy: np.ndarray, width: float, height: float) -> np.ndarray:
    return xy / float(width) * 2.0 - np.array([1.0, height / float(width)], np.float32)


def _kabsch(X: np.ndarray, Y: np.ndarray):
    Xc = X - X.mean(0)
    Yc = Y - Y.mean(0)
    U, S, Vt = np.linalg.svd(Xc.T @ Yc)
    R = U @ Vt
    if np.linalg.det(R) < 0:
        U = U.copy()
        U[:, -1] *= -1
        R = U @ Vt
    scale = float(S.sum() / max((Xc**2).sum(), 1e-12))
    return R, scale


def lift_coco17_sequence(
    coco_xy: np.ndarray,
    width: float,
    height: float,
    *,
    onnx_path: Path | None = None,
) -> np.ndarray | None:
    """Lift (F,17,2) COCO track → (F,20,3) MotionLib hip-relative metres.

    Applies MotionBERT axis convention (Y-up, Z flip) used in Pose2Sim scoring.
    Returns None if onnxruntime / weights are unavailable.
    """
    try:
        import onnxruntime as ort
    except ImportError:
        return None
    path = Path(onnx_path) if onnx_path else motionbert_path()
    if path is None:
        try:
            path = download_motionbert()
        except Exception:
            return None
    try:
        sess = ort.InferenceSession(
            str(path), providers=["CPUExecutionProvider"]
        )
    except Exception:
        return None
    coco = np.asarray(coco_xy, float)
    if coco.ndim != 3 or coco.shape[1] < 17 or coco.shape[2] < 2:
        return None
    F = coco.shape[0]
    h36 = coco17_to_h36m17(coco[:, :17, :2])
    mid = _normalize_screen(h36[:, 0, :2], width, height)[:, None, :]
    norm = _normalize_screen(h36[..., :2], width, height) - mid
    conf = np.ones((F, 17, 1), np.float32) * 0.9
    inp = np.concatenate([norm.astype(np.float32), conf], axis=-1)
    out = np.zeros((F, 17, 3), np.float32)
    half = WINDOW // 2
    in_name = sess.get_inputs()[0].name
    for i in range(F):
        idxs = [max(0, min(F - 1, i - half + t)) for t in range(WINDOW)]
        pred = sess.run(None, {in_name: inp[idxs][None]})[0][0]
        out[i] = pred[half]
    # Y-up + Z flip matches measured Pose2Sim alignment.
    return h36m17_to_motionlib20(out * np.array([1.0, -1.0, -1.0], float))


def ensemble_with_mediapipe(
    mp_world: np.ndarray,
    mb_world: np.ndarray,
    *,
    alpha: float = 0.5,
) -> np.ndarray:
    """Blend MotionBERT into MediaPipe after per-frame Kabsch align to MP.

    ``alpha`` is MotionBERT weight (0=MP only). Both inputs (F,20,3) hip-ish.
    """
    mp = np.asarray(mp_world, float)
    mb = np.asarray(mb_world, float)
    if mp.shape != mb.shape:
        raise ValueError("ensemble shape mismatch")
    out = np.empty_like(mp)
    for i in range(len(mp)):
        A = mp[i] - mp[i, 0]
        B = mb[i] - mb[i, 0]
        # Match hip width then rigid-align MB → MP.
        pw = float(np.linalg.norm(B[12] - B[16]))
        gw = float(np.linalg.norm(A[12] - A[16]))
        if pw > 1e-6 and gw > 1e-6:
            B = B * (gw / pw)
        R, s = _kabsch(B, A)
        B2 = B @ R * s
        mixed = (1.0 - alpha) * A + alpha * B2
        out[i] = mixed - mixed[0] + mp[i, 0]
    return out
