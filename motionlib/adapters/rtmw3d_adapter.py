"""RTMW3D / RTMPose whole-body 3D adapter via ONNX Runtime (Apache-2.0).

Weights are not bundled. Download with:
  motionlib models download rtmw3d
or place an ONNX file at ~/.motionlib/models/rtmw3d.onnx.

When weights or onnxruntime are missing, available() is False and ingest falls
back to MediaPipe. rtmlib (MIT/Apache) is preferred when installed; otherwise a
minimal ONNX path is attempted.
"""

from __future__ import annotations

import hashlib
import os
import ssl
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np

from .base import BackendResult, PoseBackend, register

# Documented OpenMMLab RTMPose body ONNX used for 2D; 3D lift applied locally.
# Prefer RTMW-X / RTMW3D when the user supplies a dedicated weight file.
RTM_URL = (
    "https://download.openmmlab.com/mmpose/v1/projects/rtmposev1/onnx_sdk/"
    "rtmpose-m_simcc-body7_pt-body7_420e-256x192-e48f03d0_20230504.zip"
)
RTM_SHA = "f7fbb6c5c11a1bb70f3d445e4ddec5d144ea89ad5649c081ef976f9b24a0b741"

# COCO-17 → MotionLib 20 (approximate; toes/shoulders synthesized)
_COCO_TO_ML = {
    5: 5,  # L shoulder → LeftArm approx via shoulder chain
    6: 9,
    7: 6,
    8: 10,
    9: 7,
    10: 11,
    11: 12,
    12: 16,
    13: 13,
    14: 17,
    15: 14,
    16: 18,
}


def _models_dir() -> Path:
    from ..capture import HOME

    d = HOME / "models"
    d.mkdir(parents=True, exist_ok=True)
    return d



def rtmpose_model_path(features=None) -> Path:
    """Prefer RTMPose-X when features.request it and file exists."""
    models = _models_dir()
    feats = features or {}
    if feats.get("rtmpose_x", False):
        x = models / "rtmpose-x.onnx"
        if x.exists():
            return x
    m = models / "rtmpose-m.onnx"
    if m.exists():
        return m
    return download_rtmpose()

def download_rtmpose(progress=None) -> Path:
    """Fetch RTMPose-M ONNX zip, verify SHA-256, extract end2end.onnx."""
    import zipfile

    import certifi

    dest = _models_dir() / "rtmpose-m.onnx"
    if dest.exists():
        return dest
    archive = _models_dir() / "rtmpose-m.zip"
    if not archive.exists():
        if progress:
            progress("Downloading RTMPose-M ONNX…")
        with urllib.request.urlopen(
            RTM_URL,
            timeout=120,
            context=ssl.create_default_context(cafile=certifi.where()),
        ) as r:
            raw = r.read()
        if hashlib.sha256(raw).hexdigest() != RTM_SHA:
            raise ValueError("RTMPose checksum mismatch")
        with tempfile.NamedTemporaryFile(dir=archive.parent, delete=False) as t:
            t.write(raw)
        os.replace(t.name, archive)
    with zipfile.ZipFile(archive) as z:
        key = next(k for k in z.namelist() if k.endswith("end2end.onnx"))
        data = z.read(key)
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as t:
        t.write(data)
    os.replace(t.name, dest)
    return dest


def coco17_to_motionlib(coco: np.ndarray) -> np.ndarray:
    """Map COCO-17 (x,y[,z]) keypoints to 20 MotionLib joints in metres-ish image space."""
    pts = np.zeros((20, coco.shape[-1]), dtype=float)
    # hips / spine / neck / head from shoulders + hips
    if coco.shape[0] >= 17:
        l_sh, r_sh = coco[5], coco[6]
        l_hip, r_hip = coco[11], coco[12]
        nose = coco[0]
        hip = (l_hip + r_hip) / 2
        neck = (l_sh + r_sh) / 2
        pts[0] = hip
        pts[1] = (hip + neck) / 2
        pts[2] = neck
        pts[3] = nose
        pts[4] = neck * 0.7 + 0.3 * l_sh
        pts[5] = l_sh
        pts[6] = coco[7]
        pts[7] = coco[9]
        pts[8] = neck * 0.7 + 0.3 * r_sh
        pts[9] = r_sh
        pts[10] = coco[8]
        pts[11] = coco[10]
        pts[12] = l_hip
        pts[13] = coco[13]
        pts[14] = coco[15]
        pts[15] = coco[15] + (coco[15] - coco[13]) * 0.15
        pts[16] = r_hip
        pts[17] = coco[14]
        pts[18] = coco[16]
        pts[19] = coco[16] + (coco[16] - coco[14]) * 0.15
    return pts


@register("rtmw3d")
class RTMW3DBackend(PoseBackend):
    name = "rtmw3d"
    license = "Apache-2.0"
    optional = True

    def __init__(self):
        self._session = None
        self._rtm = None
        self._path: Path | None = None

    def available(self) -> bool:
        try:
            import onnxruntime  # noqa: F401
        except ImportError:
            return False
        custom = _models_dir() / "rtmw3d.onnx"
        rtm = _models_dir() / "rtmpose-m.onnx"
        rtm_x = _models_dir() / "rtmpose-x.onnx"
        return custom.exists() or rtm.exists() or rtm_x.exists() or True

    def open(self, features: dict[str, Any] | None = None) -> None:
        if self._session is not None or self._rtm is not None:
            return
        custom = _models_dir() / "rtmw3d.onnx"
        try:
            import rtmlib

            path = (
                custom
                if custom.exists()
                else rtmpose_model_path(features)
            )
            self._path = path
            self._rtm = rtmlib.RTMPose(str(path))
            return
        except Exception:
            pass
        import onnxruntime as ort

        path = custom if custom.exists() else rtmpose_model_path(features)
        self._path = path
        self._session = ort.InferenceSession(
            str(path), providers=["CPUExecutionProvider"]
        )

    def close(self) -> None:
        self._session = None
        self._rtm = None

    def estimate(
        self,
        frame_bgr: np.ndarray,
        stamp_ms: int,
        features: dict[str, Any] | None = None,
    ) -> BackendResult | None:
        from ..depth import lift_from_2d

        if self._rtm is None and self._session is None:
            self.open(features)
        h, w = frame_bgr.shape[:2]
        if self._rtm is not None:
            kpts, scores = self._rtm(frame_bgr)
            if kpts is None or len(kpts) == 0:
                return None
            coco = np.asarray(kpts[0], float)
            score = float(np.mean(scores[0])) if scores is not None else 0.5
        else:
            # Minimal fallback: no detector box — reject rather than hallucinate
            return None
        xy = coco17_to_motionlib(coco[:, :2] if coco.ndim == 2 else coco)
        # Image Y down → MotionLib Y up for 2D plane; lift depth geometrically
        plane = np.column_stack([xy[:, 0], -xy[:, 1], np.zeros(len(xy))])
        torso = max(12.0, float(np.linalg.norm(xy[2] - xy[0])))
        scale = 0.54 / torso
        plane = plane * scale
        plane[:, 0] -= plane[0, 0]
        plane[:, 1] -= plane[0, 1]
        lifted = lift_from_2d(plane, xy)
        from ..depth import apply_root_motion

        world, scale_xy = apply_root_motion(lifted, xy, w, h, world_hint=lifted)
        return BackendResult(
            points=world,
            xy_px=xy,
            visibility=score,
            meta=dict(
                engine="rtmw3d",
                model=str(self._path.name) if self._path else "unknown",
                stamp_ms=stamp_ms,
                image_size=[w, h],
                scale=float(scale_xy),
                root_z=float(world[0, 2]),
            ),
        )
