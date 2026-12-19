"""Free MotionBERT / MixSTE / MotionAGFormer ONNX pose lifters (public HF).

Prefers longer temporal windows when present (81 / 243) and optional MixSTE /
MotionAGFormer-243. Input is a COCO-17 2D track; output is MotionLib-20
hip-relative metres after H36M remapping. Used as an optional ensemble with
MediaPipe world landmarks.
"""

from __future__ import annotations

import os
import ssl
import tempfile
import urllib.request
from pathlib import Path

import numpy as np

# Preference for single-lifter path: MixSTE ≈ MAG ≈ MB-81 > MB-27.
# MB-243 / MAG-243 are optional (slow) via available_lifters(include_slow=True).
_MODEL_CANDIDATES = (
    ("mixste_3d_243.onnx", "https://huggingface.co/jaybanez/MixSTE-3d-ONNX/resolve/main/mixste_3d_243.onnx"),
    (
        "stcformer_3d_27.onnx",
        "https://huggingface.co/jaybanez/STCFormer-3d-ONNX/resolve/main/stcformer_3d_27.onnx",
    ),
    (
        "motionagformer_3d_243.onnx",
        "https://huggingface.co/jaybanez/MotionAGFormer-3d-ONNX/resolve/main/motionagformer_3d_243.onnx",
    ),
    ("motionbert3d_81.onnx", "https://huggingface.co/bukuroo/MotionBERT3D-ONNX/resolve/main/motionbert3d_81.onnx"),
    ("motionbert3d_27.onnx", "https://huggingface.co/bukuroo/MotionBERT3D-ONNX/resolve/main/motionbert3d_27.onnx"),
)
_OPTIONAL_SLOW = (
    ("motionbert3d_243.onnx", "https://huggingface.co/bukuroo/MotionBERT3D-ONNX/resolve/main/motionbert3d_243.onnx"),
    (
        "motionagformer_3d_27.onnx",
        "https://huggingface.co/jaybanez/MotionAGFormer-3d-ONNX/resolve/main/motionagformer_3d_27.onnx",
    ),
)
MB_URL = _MODEL_CANDIDATES[-1][1]
MB_NAME = _MODEL_CANDIDATES[-1][0]
WINDOW = 27


def _models_dir() -> Path:
    from .capture import HOME

    d = HOME / "models"
    d.mkdir(parents=True, exist_ok=True)
    return d


def motionbert_path() -> Path | None:
    """Return best available local ONNX (MixSTE / MAG / MB-81 / MB-27), else None."""
    for name, _url in _MODEL_CANDIDATES:
        p = _models_dir() / name
        if p.exists() and p.stat().st_size > 1_000_000:
            return p
    return None


def available_lifters(
    *,
    include_slow: bool = False,
    include_all: bool = False,
    include_mag: bool = False,
) -> list[Path]:
    """Local ONNX lifters for ensemble.

    Default: MixSTE (if any) + best MotionBERT (81 preferred over 27).
    ``include_mag`` adds MotionAGFormer-243 when present.
    ``include_slow`` prefers MB-243 over MB-81.
    ``include_all`` returns every present distinct free lifter (for sweeps).
    """
    d = _models_dir()

    def _ok(name: str) -> Path | None:
        p = d / name
        return p if p.exists() and p.stat().st_size > 1_000_000 else None

    if include_all:
        names = [
            "mixste_3d_243.onnx",
            "stcformer_3d_27.onnx",
            "motionagformer_3d_243.onnx",
            "motionagformer_3d_27.onnx",
            "motionbert3d_243.onnx",
            "motionbert3d_81.onnx",
            "motionbert3d_27.onnx",
        ]
        return [p for n in names if (p := _ok(n)) is not None]

    out: list[Path] = []
    mix = _ok("mixste_3d_243.onnx")
    if mix is not None:
        out.append(mix)
    if include_mag:
        for name in ("stcformer_3d_27.onnx", "motionagformer_3d_243.onnx"):
            p = _ok(name)
            if p is not None:
                out.append(p)
    mb_order = []
    if include_slow:
        mb_order.append("motionbert3d_243.onnx")
    mb_order.extend(["motionbert3d_81.onnx", "motionbert3d_27.onnx"])
    for name in mb_order:
        p = _ok(name)
        if p is not None:
            out.append(p)
            break
    # Optional H36M-finetuned MotionBERT (local free ONNX) — offline 2026-12-19
    # cut proxy ~1.5 mm when lightly ensembled with MixSTE/MB-81/VP.
    ft = _ok("motionbert_ft_h36m_243.onnx")
    if ft is not None:
        out.append(ft)
    return out
def download_motionbert(progress=None, *, prefer: str = "motionbert3d_81.onnx") -> Path:
    """Fetch a free lifter ONNX into ~/.motionlib/models/.

    Default prefer MB-81 (good accuracy/speed). Falls back to MB-27.
    """
    import certifi

    existing = motionbert_path()
    if existing is not None:
        return existing
    names = {n: u for n, u in _MODEL_CANDIDATES}
    order = []
    if prefer in names:
        order.append(prefer)
    order.extend(["motionbert3d_81.onnx", "motionbert3d_27.onnx"])
    last_err: Exception | None = None
    for name in order:
        url = names.get(name)
        if not url:
            continue
        dest = _models_dir() / name
        if dest.exists() and dest.stat().st_size > 1_000_000:
            return dest
        if progress:
            progress(f"Downloading {name}…")
        try:
            with urllib.request.urlopen(
                url,
                timeout=180,
                context=ssl.create_default_context(cafile=certifi.where()),
            ) as r:
                raw = r.read()
            if len(raw) < 1_000_000:
                raise ValueError(f"{name} download too small")
            with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as t:
                t.write(raw)
            os.replace(t.name, dest)
            return dest
        except Exception as e:
            last_err = e
            continue
    raise RuntimeError(f"MotionBERT download failed: {last_err}")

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


# H36M-17 left/right joint permutation (MotionBERT / MixSTE convention).
_H36M_FLIP = [0, 4, 5, 6, 1, 2, 3, 7, 8, 9, 10, 14, 15, 16, 11, 12, 13]


def _run_lift_windows(sess, inp: np.ndarray, win: int, shape) -> np.ndarray:
    """Sliding-window ONNX inference → (F,17,3) H36M."""
    F = inp.shape[0]
    out = np.zeros((F, 17, 3), np.float32)
    half = win // 2
    in_name = sess.get_inputs()[0].name
    batch_dim = shape[0]
    can_batch = not isinstance(batch_dim, int) or batch_dim != 1
    batch = 8 if can_batch else 1
    for start in range(0, F, batch):
        end = min(F, start + batch)
        windows = []
        for i in range(start, end):
            idxs = [max(0, min(F - 1, i - half + t)) for t in range(win)]
            windows.append(inp[idxs])
        feed = np.stack(windows, axis=0)
        try:
            pred = sess.run(None, {in_name: feed})[0]
        except Exception:
            if feed.shape[0] == 1:
                raise
            pred = np.stack(
                [sess.run(None, {in_name: w[None]})[0][0] for w in windows],
                axis=0,
            )
        for j, i in enumerate(range(start, end)):
            out[i] = pred[j, half]
    return out


def lift_coco17_sequence(
    coco_xy: np.ndarray,
    width: float,
    height: float,
    *,
    onnx_path: Path | None = None,
    flip_test: bool = False,
) -> np.ndarray | None:
    """Lift (F,17,2) COCO track → (F,20,3) MotionLib hip-relative metres.

    Auto-detects temporal window and channel count (MotionBERT=3, MixSTE=2).
    Applies Y-up / Z-flip convention used in Pose2Sim scoring.
    Optional ``flip_test`` averages with a left-right flipped pass (MotionBERT
    infer_wild style). Measured Pose2Sim proxy: flip TTA flat/worse — default off.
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
    shape = sess.get_inputs()[0].shape
    win = int(shape[1]) if isinstance(shape[1], int) else WINDOW
    ch = int(shape[3]) if isinstance(shape[3], int) else 3
    F = coco.shape[0]
    h36 = coco17_to_h36m17(coco[:, :17, :2])
    mid = _normalize_screen(h36[:, 0, :2], width, height)[:, None, :]
    norm = _normalize_screen(h36[..., :2], width, height) - mid
    if ch >= 3:
        conf = np.ones((F, 17, 1), np.float32) * 0.9
        inp = np.concatenate([norm.astype(np.float32), conf], axis=-1)
    else:
        inp = norm.astype(np.float32)
    out = _run_lift_windows(sess, inp, win, shape)
    if flip_test:
        # Flip X of normalized 2D, permute L/R, run again, unflip 3D.
        flip_xy = norm.copy()
        flip_xy[..., 0] *= -1
        flip_xy = flip_xy[:, _H36M_FLIP]
        if ch >= 3:
            flip_inp = np.concatenate(
                [flip_xy.astype(np.float32), conf], axis=-1
            )
        else:
            flip_inp = flip_xy.astype(np.float32)
        out_f = _run_lift_windows(sess, flip_inp, win, shape)
        out_f = out_f[:, _H36M_FLIP]
        out_f[..., 0] *= -1
        out = 0.5 * (out + out_f)
    # Y-up + Z flip matches measured Pose2Sim alignment.
    return h36m17_to_motionlib20(out * np.array([1.0, -1.0, -1.0], float))


def weak_perspective_reproj_err(
    world20: np.ndarray,
    coco_xy: np.ndarray,
    width: float,
    height: float,
    *,
    focal_px: float | None = None,
) -> np.ndarray:
    """Per-frame mean pixel error of hip-relative 3D vs COCO-17 (weak perspective).

    Used for multi-hypothesis selection without GT. ``world20`` is (F,20,3),
    ``coco_xy`` is (F,17,2) in pixels. Returns (F,) errors.
    """
    # MotionLib indices approximating COCO body: nose≈3, shoulders 5/9, elbows 6/10,
    # wrists 7/11, hips 12/16, knees 13/17, ankles 14/18. COCO uses mid-hip as 0 in H36M
    # mapping — compare the 12 BODY-like COCO joints via H36M remap.
    w = np.asarray(world20, float)
    c = np.asarray(coco_xy, float)
    if focal_px is None:
        focal_px = 0.9 * max(float(width), float(height))
    # Build H36M-17 approx from MotionLib-20 for projection comparison.
    h = np.zeros(w.shape[:-2] + (17, 3), dtype=float)
    h[..., 0, :] = w[..., 0, :]
    h[..., 1, :] = w[..., 16, :]
    h[..., 2, :] = w[..., 17, :]
    h[..., 3, :] = w[..., 18, :]
    h[..., 4, :] = w[..., 12, :]
    h[..., 5, :] = w[..., 13, :]
    h[..., 6, :] = w[..., 14, :]
    h[..., 7, :] = w[..., 1, :]
    h[..., 8, :] = w[..., 2, :]
    h[..., 9, :] = w[..., 3, :]
    h[..., 10, :] = w[..., 3, :]
    h[..., 11, :] = w[..., 5, :]
    h[..., 12, :] = w[..., 6, :]
    h[..., 13, :] = w[..., 7, :]
    h[..., 14, :] = w[..., 9, :]
    h[..., 15, :] = w[..., 10, :]
    h[..., 16, :] = w[..., 11, :]
    # Weak-perspective: place hip at image mid-hip, scale by focal/depth.
    use = [5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]
    errs = []
    for i in range(len(w)):
        mid_uv = (c[i, 11] + c[i, 12]) / 2.0
        X = h[i] - h[i, 0]
        # depth proxy: push skeleton to z≈focal so scale≈1 in normalized space
        z = max(0.5, float(np.std(X[:, 2])) * 4.0 + 2.0)
        scale = focal_px / z
        proj = mid_uv + X[:, :2] * scale
        # Remap proj H36M → COCO approx for used joints
        pred_c = np.zeros((17, 2))
        pred_c[5] = proj[11, :2]
        pred_c[6] = proj[14, :2]
        pred_c[7] = proj[12, :2]
        pred_c[8] = proj[15, :2]
        pred_c[9] = proj[13, :2]
        pred_c[10] = proj[16, :2]
        pred_c[11] = proj[4, :2]
        pred_c[12] = proj[1, :2]
        pred_c[13] = proj[5, :2]
        pred_c[14] = proj[2, :2]
        pred_c[15] = proj[6, :2]
        pred_c[16] = proj[3, :2]
        e = np.linalg.norm(pred_c[use] - c[i, use], axis=-1).mean()
        errs.append(float(e))
    return np.asarray(errs, float)


def select_hypothesis(
    hypotheses: list[np.ndarray],
    coco_xy: np.ndarray,
    width: float,
    height: float,
) -> np.ndarray:
    """Pick per-frame the hypothesis with lowest weak-perspective reprojection error."""
    if not hypotheses:
        raise ValueError("no hypotheses")
    if len(hypotheses) == 1:
        return hypotheses[0].copy()
    errs = [
        weak_perspective_reproj_err(h, coco_xy, width, height) for h in hypotheses
    ]
    stack = np.stack(errs, axis=0)  # (H, F)
    pick = np.argmin(stack, axis=0)
    out = np.empty_like(hypotheses[0])
    for i in range(len(out)):
        out[i] = hypotheses[int(pick[i])][i]
    return out


def soft_ensemble_by_2d(
    hypotheses: list[np.ndarray],
    coco_xy: np.ndarray,
    width: float,
    height: float,
    *,
    temperature: float = 10.0,
) -> np.ndarray:
    """Per-frame softmax blend of hypotheses by weak-perspective 2D error (no GT).

    Lower reprojection error → higher weight. ``temperature`` in pixel-error units;
    Pose2Sim proxy preferred ≈10 (2026-12-19).
    """
    if not hypotheses:
        raise ValueError("no hypotheses")
    if len(hypotheses) == 1:
        return hypotheses[0].copy()
    errs = np.stack(
        [
            weak_perspective_reproj_err(h, coco_xy, width, height)
            for h in hypotheses
        ],
        axis=0,
    )  # (H, F)
    temp = max(float(temperature), 1e-3)
    logits = -errs / temp
    logits -= logits.max(axis=0, keepdims=True)
    w = np.exp(logits)
    w /= w.sum(axis=0, keepdims=True)
    out = np.zeros_like(hypotheses[0])
    for i, h in enumerate(hypotheses):
        out += w[i][:, None, None] * np.asarray(h, float)
    return out


def refine_scale_to_2d(
    world20: np.ndarray,
    coco_xy: np.ndarray,
    width: float,
    height: float,
    *,
    scales: tuple[float, ...] = (0.85, 0.92, 1.0, 1.08, 1.15, 1.25),
) -> np.ndarray:
    """Test-time uniform XY-plane scale search minimizing weak-perspective 2D error.

    Does not use GT — only COCO-17 pixels. Preserves hip translation.
    """
    w = np.asarray(world20, float)
    out = np.empty_like(w)
    for i in range(len(w)):
        hip = w[i, 0].copy()
        rel = w[i] - hip
        best = rel
        best_e = float("inf")
        for s in scales:
            cand = rel * float(s)
            frame = (cand + hip)[None]
            e = float(
                weak_perspective_reproj_err(
                    frame, coco_xy[i : i + 1], width, height
                )[0]
            )
            if e < best_e:
                best_e = e
                best = cand
        out[i] = best + hip
    return out


def refine_depth_sign_to_2d(
    world20: np.ndarray,
    coco_xy: np.ndarray,
    width: float,
    height: float,
) -> np.ndarray:
    """Per-frame choose Z or -Z (hip-relative) by weak-perspective 2D error."""
    w = np.asarray(world20, float)
    out = np.empty_like(w)
    for i in range(len(w)):
        hip = w[i, 0].copy()
        rel = w[i] - hip
        flipped = rel.copy()
        flipped[:, 2] *= -1
        e0 = float(
            weak_perspective_reproj_err(
                (rel + hip)[None], coco_xy[i : i + 1], width, height
            )[0]
        )
        e1 = float(
            weak_perspective_reproj_err(
                (flipped + hip)[None], coco_xy[i : i + 1], width, height
            )[0]
        )
        out[i] = (flipped if e1 < e0 else rel) + hip
    return out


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


def ensemble_multi(
    mp_world: np.ndarray,
    lifts: list[np.ndarray],
    *,
    weights: list[float] | None = None,
) -> np.ndarray:
    """Blend several hip-relative lifts into MediaPipe via per-frame Kabsch.

    ``weights`` are relative weights for [MP, *lifts]; default equal on lifts
    with MP getting the residual so sum(weights)=1. If omitted, MP=0.4 and
    lifts share 0.6 equally.
    """
    mp = np.asarray(mp_world, float)
    aligned = []
    for lift in lifts:
        b = np.asarray(lift, float)
        if b.shape != mp.shape:
            raise ValueError("ensemble_multi shape mismatch")
        out = np.empty_like(mp)
        for i in range(len(mp)):
            A = mp[i] - mp[i, 0]
            B = b[i] - b[i, 0]
            pw = float(np.linalg.norm(B[12] - B[16]))
            gw = float(np.linalg.norm(A[12] - A[16]))
            if pw > 1e-6 and gw > 1e-6:
                B = B * (gw / pw)
            R, s = _kabsch(B, A)
            out[i] = (B @ R) * s
        aligned.append(out)
    n = 1 + len(aligned)
    if weights is None:
        if not aligned:
            return mp.copy()
        w_mp = 0.4
        w_rest = (1.0 - w_mp) / len(aligned)
        weights = [w_mp] + [w_rest] * len(aligned)
    if len(weights) != n:
        raise ValueError("weights length must be 1+len(lifts)")
    w = np.asarray(weights, float)
    w = w / max(float(w.sum()), 1e-8)
    out = np.empty_like(mp)
    for i in range(len(mp)):
        A = mp[i] - mp[i, 0]
        mixed = w[0] * A
        for j, al in enumerate(aligned):
            mixed = mixed + w[j + 1] * al[i]
        out[i] = mixed - mixed[0] + mp[i, 0]
    return out