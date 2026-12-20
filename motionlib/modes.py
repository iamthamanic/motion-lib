"""Pipeline modes: Fast preview, Quality multi-model, Production with contacts/IK."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class ModeConfig:
    """Named analysis profile applied by ingest and CLI."""

    name: str
    backend: str
    compare_backends: tuple[str, ...] = ()
    temporal_stabilize: bool = False
    jump_clamp_mps: float | None = None
    hands: bool = False
    fingers: bool = False
    face: bool = False
    camera: bool = False
    contacts_3d: bool = False
    foot_ground_ik: bool = False
    ik_correct: bool = False
    retarget_axes: bool = False
    multi_person: bool = False
    bytetrack: bool = False
    anime_detect: bool = False
    storypipe_hooks: bool = False
    description: str = ""

    def features(self, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
        """Merge mode defaults into the features dict used by analyze/ingest."""
        out: dict[str, Any] = {
            "mode": self.name,
            "backend": self.backend,
            "compare_backends": list(self.compare_backends),
            "temporal_stabilize": self.temporal_stabilize,
            "jump_clamp_mps": self.jump_clamp_mps,
            "hands": self.hands,
            "fingers": self.fingers,
            "face": self.face,
            "camera": self.camera,
            "contacts_3d": self.contacts_3d,
            "foot_ground_ik": self.foot_ground_ik,
            "ik_correct": self.ik_correct,
            "retarget_axes": self.retarget_axes,
            "multi_person": self.multi_person,
            "bytetrack": self.bytetrack,
            "anime_detect": self.anime_detect,
            "storypipe_hooks": self.storypipe_hooks,
        }
        if self.name == "fast":
            out["fast"] = True
        if overrides:
            for k, v in overrides.items():
                if v is not None and v is not False:
                    out[k] = v
                elif v is False and k in out:
                    out[k] = False
        return out

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


MODES: dict[str, ModeConfig] = {
    "fast": ModeConfig(
        name="fast",
        backend="mediapipe",
        description="MediaPipe Full preview, minimal post-processing",
    ),
    "quality": ModeConfig(
        name="quality",
        backend="spatial",
        compare_backends=("mediapipe", "rtmw3d", "spatial"),
        temporal_stabilize=True,
        jump_clamp_mps=8.0,
        foot_ground_ik=True,
        # hands/face/camera remain CLI opt-in for Quality unless Production
        description="Spatial 3D depth + stabilization + foot/ground IK (Studio default)",
    ),
    "production": ModeConfig(
        name="production",
        backend="spatial",
        compare_backends=("mediapipe", "rtmw3d", "spatial"),
        temporal_stabilize=True,
        jump_clamp_mps=6.0,
        hands=True,
        fingers=True,
        face=True,
        camera=True,
        contacts_3d=True,
        foot_ground_ik=True,
        ik_correct=True,
        retarget_axes=True,
        multi_person=True,
        bytetrack=True,
        anime_detect=True,
        storypipe_hooks=True,
        description="Contacts, IK, fingers, face, camera, StoryPipe hooks",
    ),
}


def resolve_mode(name: str | None, features: dict[str, Any] | None = None) -> ModeConfig:
    """Pick a mode from an explicit name or legacy feature flags.

    Bare import (no flags) uses Quality spatial depth + stabilize — equivalent to
    improved 0.2.0 default, without forcing hand/face model downloads.
    """
    features = features or {}
    if name and name in MODES:
        return MODES[name]
    if features.get("mode") in MODES:
        return MODES[features["mode"]]
    if features.get("fast") or features.get("planar"):
        return MODES["fast"]
    if features.get("contacts_3d") or features.get("ik_correct") or features.get("storypipe_hooks"):
        return MODES["production"]
    return MODES["quality"]


def list_modes() -> list[dict[str, Any]]:
    return [m.as_dict() for m in MODES.values()]
