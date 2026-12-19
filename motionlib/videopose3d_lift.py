"""Optional VideoPose3D lift (Facebook Research, CC-BY-NC-4.0).

Uses the public ``pretrained_h36m_detectron_coco.bin`` checkpoint with COCO-17
2D input → H36M-17 3D, remapped to MotionLib-20. Non-commercial license —
enable only when the deployment permits NC research weights.

Measured Pose2Sim LOO proxy (2026-12-19): MixSTE+MB-81+VP ensemble ≈93.1 mm
vs ≈95.9 mm without VP (thresholds unchanged; still FAIL ≤50).
"""

from __future__ import annotations

import ssl
import urllib.request
from pathlib import Path

import numpy as np

from .motionbert_lift import (
    _normalize_screen,
    h36m17_to_motionlib20,
)

VP_NAME = "videopose3d_detectron_coco.bin"
VP_URL = (
    "https://dl.fbaipublicfiles.com/video-pose-3d/pretrained_h36m_detectron_coco.bin"
)
_FILTER_WIDTHS = [3, 3, 3, 3, 3]
_CHANNELS = 1024

_model = None
_model_path: Path | None = None


def _models_dir() -> Path:
    from .capture import HOME

    d = HOME / "models"
    d.mkdir(parents=True, exist_ok=True)
    return d


def videopose3d_path() -> Path | None:
    p = _models_dir() / VP_NAME
    return p if p.exists() and p.stat().st_size > 1_000_000 else None


def download_videopose3d(progress=None) -> Path:
    """Fetch CC-BY-NC VideoPose3D Detectron-COCO weights into ~/.motionlib/models/."""
    import certifi

    existing = videopose3d_path()
    if existing is not None:
        return existing
    dest = _models_dir() / VP_NAME
    if progress:
        progress("Downloading VideoPose3D (CC-BY-NC)…")
    ctx = ssl.create_default_context(cafile=certifi.where())
    with urllib.request.urlopen(VP_URL, context=ctx, timeout=180) as r:
        data = r.read()
    dest.write_bytes(data)
    return dest


def _build_temporal_model():
    """Minimal TemporalModel matching VideoPose3D arc 3,3,3,3,3 / 1024ch."""
    import torch.nn as nn

    class TemporalModel(nn.Module):
        def __init__(self):
            super().__init__()
            filter_widths = list(_FILTER_WIDTHS)
            channels = _CHANNELS
            self.filter_widths = filter_widths
            self.drop = nn.Dropout(0.25)
            self.relu = nn.ReLU(inplace=True)
            self.pad = [filter_widths[0] // 2]
            self.expand_bn = nn.BatchNorm1d(channels, momentum=0.1)
            self.shrink = nn.Conv1d(channels, 17 * 3, 1)
            self.expand_conv = nn.Conv1d(17 * 2, channels, filter_widths[0], bias=False)
            layers_conv = []
            layers_bn = []
            self.causal_shift = [0]
            next_dilation = filter_widths[0]
            for i in range(1, len(filter_widths)):
                self.pad.append((filter_widths[i] - 1) * next_dilation // 2)
                self.causal_shift.append(0)
                layers_conv.append(
                    nn.Conv1d(
                        channels,
                        channels,
                        filter_widths[i],
                        dilation=next_dilation,
                        bias=False,
                    )
                )
                layers_bn.append(nn.BatchNorm1d(channels, momentum=0.1))
                layers_conv.append(nn.Conv1d(channels, channels, 1, bias=False))
                layers_bn.append(nn.BatchNorm1d(channels, momentum=0.1))
                next_dilation *= filter_widths[i]
            self.layers_conv = nn.ModuleList(layers_conv)
            self.layers_bn = nn.ModuleList(layers_bn)

        def receptive_field(self) -> int:
            return 1 + 2 * sum(self.pad)

        def forward(self, x):
            # x: (N, T, 17, 2)
            sz = x.shape[:3]
            x = x.view(x.shape[0], x.shape[1], -1).permute(0, 2, 1)
            x = self.drop(self.relu(self.expand_bn(self.expand_conv(x))))
            for i in range(len(self.pad) - 1):
                pad = self.pad[i + 1]
                res = x[:, :, pad : x.shape[2] - pad]
                x = self.drop(
                    self.relu(self.layers_bn[2 * i](self.layers_conv[2 * i](x)))
                )
                x = res + self.drop(
                    self.relu(
                        self.layers_bn[2 * i + 1](self.layers_conv[2 * i + 1](x))
                    )
                )
            x = self.shrink(x).permute(0, 2, 1).view(sz[0], -1, 17, 3)
            return x

    return TemporalModel()


def _load_model(path: Path):
    global _model, _model_path
    if _model is not None and _model_path == path:
        return _model
    import torch

    model = _build_temporal_model()
    ckpt = torch.load(path, map_location="cpu", weights_only=False)
    state = ckpt["model_pos"] if isinstance(ckpt, dict) and "model_pos" in ckpt else ckpt
    model.load_state_dict(state)
    model.eval()
    _model = model
    _model_path = path
    return model


def lift_coco17_videopose3d(
    coco_xy: np.ndarray,
    width: float,
    height: float,
    *,
    weights_path: Path | None = None,
) -> np.ndarray | None:
    """Lift (F,17,2) COCO track → (F,20,3) MotionLib hip-relative metres.

    Returns None if torch/weights unavailable.
    """
    try:
        import torch
    except ImportError:
        return None
    path = Path(weights_path) if weights_path else videopose3d_path()
    if path is None:
        return None
    coco = np.asarray(coco_xy, float)
    if coco.ndim != 3 or coco.shape[1] < 17 or coco.shape[2] < 2:
        return None
    try:
        model = _load_model(path)
    except Exception:
        return None
    c = coco[:, :17, :2]
    mid = (c[:, 11] + c[:, 12]) / 2
    mid_n = _normalize_screen(mid, width, height)[:, None, :]
    norm = _normalize_screen(c, width, height) - mid_n
    rf = model.receptive_field()
    pad = rf // 2
    x = np.pad(norm, ((pad, pad), (0, 0), (0, 0)), mode="edge")
    with torch.no_grad():
        out = model(torch.from_numpy(x[None].astype(np.float32)))[0].numpy()
    # Y-up + Z flip matches Pose2Sim scoring convention (same as MixSTE path).
    return h36m17_to_motionlib20(out * np.array([1.0, -1.0, -1.0], float))
