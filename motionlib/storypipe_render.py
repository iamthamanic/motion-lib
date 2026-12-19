"""Render StoryPipe PNG/MP4 from MotionLib FK transfer sidecars."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from .core import save
from .storypipe_fk import TRANSFER_SCHEMA, build_fk_transfer_sidecar


def render_fk_frame_png(spec: dict, *, library_root: Path, storypipe_src: Path | None = None) -> bytes:
    root = Path(storypipe_src or Path(__file__).resolve().parents[2] / "storypipe")
    sys.path.insert(0, str(root / "src"))
    from storypipe.compose import compose_svg
    from storypipe.library import Library

    import cairosvg

    lib = Library(Path(library_root))
    actor = {
        "instance_id": "k",
        "rig": "katulu_rig2",
        "angle": "front",
        "base": "character/katulu_rig2/front/base",
        "expression": "neutral",
        "pose": "neutral",
        "scale": 0.86,
        "x": 0.5,
        "ground_y": 0.88,
    }
    shot = {"shot_id": "S1", "speaker": "k", "focus": "k", "background": None, "actors": [actor], "props": [], "effects": []}
    body = []
    if spec.get("_body_walk"):
        body = [
            {
                "value": "walk",
                "t": int(spec.get("_walk_t") or 0),
                "dur": max(1, int(spec.get("_walk_dur") or 1)),
                "intensity": 1.0,
            }
        ]

    class Proj:
        fmt = {"width": 1080, "height": 1920}

        @property
        def data(self):
            return {"format": self.fmt, "director": {}}

    state = {
        "frame": int(spec.get("_frame") or 0),
        "actors": [
            {
                "instance_id": "k",
                "pose": {"from": "neutral", "to": {"spec": spec}, "w": 1.0},
                "hands": {},
                "body": body,
                "talk": 0,
                "eyes": "neutral",
                "viseme": "X",
                "mood": "neutral",
            }
        ],
    }
    cam = {"zoom": 1.0, "tx": 0.0, "ty": 0.0}
    return cairosvg.svg2png(bytestring=compose_svg(shot, state, cam, Proj(), lib), output_width=1080, output_height=1920)


def render_fk_sequence(
    sidecar: dict,
    out_dir: Path,
    *,
    library_root: Path,
    storypipe_src: Path | None = None,
    body_walk: bool = False,
) -> dict:
    out_dir = Path(out_dir)
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    specs = sidecar.get("specs") or []
    fps = float(sidecar.get("fps") or 24)
    paths: list[str] = []
    for i, spec in enumerate(specs):
        row = dict(spec)
        row["_frame"] = i
        if body_walk:
            row["_body_walk"] = True
            row["_walk_t"] = i
            row["_walk_dur"] = max(1, len(specs) - 1)
        fp = frames_dir / f"frame_{i:05d}.png"
        fp.write_bytes(render_fk_frame_png(row, library_root=library_root, storypipe_src=storypipe_src))
        paths.append(str(fp))
    mp4 = out_dir / "render_fk_joint_transfer.mp4"
    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-framerate",
            str(fps),
            "-i",
            str(frames_dir / "frame_%05d.png"),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(mp4),
        ],
        capture_output=True,
        text=True,
    )
    return {
        "schema": f"{TRANSFER_SCHEMA}.render",
        "fps": fps,
        "frame_count": len(paths),
        "frames_dir": str(frames_dir),
        "first_frame": paths[0] if paths else None,
        "mp4": str(mp4) if proc.returncode == 0 else None,
        "ffmpeg_exit": proc.returncode,
    }


def build_and_render_motion(
    motion_pkg: Path,
    profile: dict,
    out_dir: Path,
    *,
    library_root: Path,
    max_frames: int = 48,
    stride: int = 2,
    body_walk: bool = False,
    storypipe_src: Path | None = None,
) -> dict:
    sidecar = build_fk_transfer_sidecar(motion_pkg, profile, max_frames=max_frames, stride=stride)
    sidecar_path = Path(out_dir) / "fk_transfer_sidecar.json"
    save(sidecar_path, sidecar)
    return {
        "sidecar": str(sidecar_path),
        "transfer": sidecar.get("verification"),
        "render": render_fk_sequence(
            sidecar,
            Path(out_dir),
            library_root=library_root,
            storypipe_src=storypipe_src,
            body_walk=body_walk,
        ),
    }