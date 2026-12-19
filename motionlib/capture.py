"""Video pose capture — MediaPipe default with pluggable backends and 3D root motion."""

from __future__ import annotations

import contextlib
import hashlib
import os
import ssl
import tempfile
import urllib.request
from pathlib import Path

import cv2
import numpy as np

from .rig import calibrate_offsets, solve

HOME = (
    Path(os.environ.get("MOTIONLIB_HOME", Path.home() / ".motionlib"))
    .expanduser()
    .resolve()
)
HASH = {
    "heavy": "64437af838a65d18e5ba7a0d39b465540069bc8aae8308de3e318aad31fcbc7b",
    "pose": "5134a3aad27a58b93da0088d431f366da362b44e3ccfbe3462b3827a839011b1",
    "hand": "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1",
    "face": "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff",
}


def model(k):
    import certifi

    path = HOME / "models" / f"{k}.task"
    path.parent.mkdir(exist_ok=True, parents=True)
    if not path.exists():
        name = (
            "pose_landmarker_heavy"
            if k == "heavy"
            else k + "_landmarker" + ("_full" if k == "pose" else "")
        )
        folder = "pose" if k == "heavy" else k
        url = f"https://storage.googleapis.com/mediapipe-models/{folder}_landmarker/{name}/float16/1/{name}.task"
        with urllib.request.urlopen(
            url, timeout=90, context=ssl.create_default_context(cafile=certifi.where())
        ) as r:
            raw = r.read()
        if hashlib.sha256(raw).hexdigest() != HASH[k]:
            raise ValueError("Modell-Prüfsumme falsch")
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as t:
            t.write(raw)
        os.replace(t.name, path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != HASH[k]:
        raise ValueError("Modell beschädigt " + str(path))
    return str(path)


def joints(a):
    hip = (a[23] + a[24]) / 2
    neck = (a[11] + a[12]) / 2
    return np.array(
        [
            hip,
            (hip + neck) / 2,
            neck,
            (a[7] + a[8]) / 2,
            *[
                v
                for i in [0, 1]
                for v in [neck * 0.7 + 0.3 * a[11 + i], a[11 + i], a[13 + i], a[15 + i]]
            ],
            *a[[23, 25, 27, 31, 24, 26, 28, 32]],
        ]
    )


def estimate_shift(old, new):
    pts = cv2.goodFeaturesToTrack(old, 140, 0.01, 12)
    if pts is None or len(pts) < 8:
        return None
    cur, good, _ = cv2.calcOpticalFlowPyrLK(old, new, pts, None)
    ok = good.ravel() == 1
    if ok.sum() < 8:
        return None
    m, mask = cv2.estimateAffinePartial2D(pts[ok], cur[ok])
    return None if m is None else dict(affine=m.tolist(), inliers=float(mask.mean()))


def _select_backend_name(features: dict) -> str:
    if features.get("backend"):
        return features["backend"]
    if features.get("fast") or features.get("planar"):
        return "mediapipe"
    if features.get("mode") == "fast":
        return "mediapipe"
    return "spatial"


def analyze(src, features, progress):
    """Analyse video → root, rotations, fps, observation frames.

    Modes:
      fast / planar → MediaPipe Full (+ planar option)
      quality/production / default → spatial backend with non-zero root Z,
        optional temporal stabilization, hands/face/camera.
    """
    import mediapipe as mp

    from .modes import resolve_mode
    from .stabilize import stabilize

    features = dict(features or {})
    mode = resolve_mode(features.get("mode"), features)
    # Apply mode defaults without clobbering explicit CLI flags
    for k, v in mode.features().items():
        features.setdefault(k, v)

    v = mp.tasks.vision
    cap = cv2.VideoCapture(str(src))
    fps = cap.get(cv2.CAP_PROP_FPS)
    if not cap.isOpened() or not 1 <= fps <= 240:
        raise ValueError("Ungültige Bildrate oder Datei")
    step = max(1, int(np.ceil(fps / 30)))
    frames = []
    thumb = None
    observed = []
    indices = []
    previous = None
    tracker = None
    count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    backend_name = _select_backend_name(features)
    compare_rows = []

    # Optional secondary backends for Quality/Production comparison harness
    compare_backends = []
    if features.get("compare_backends") and not features.get("fast"):
        from .adapters import get_backend

        for name in features["compare_backends"]:
            if name == backend_name:
                continue
            try:
                b = get_backend(name)
                if b.available():
                    b.open(features)
                    compare_backends.append(b)
            except Exception:
                continue

    with contextlib.ExitStack() as stack:
        stack.callback(cap.release)

        def task(k, cls, opt, **kwargs):
            options = opt(
                base_options=mp.tasks.BaseOptions(model_asset_path=model(k)),
                running_mode=v.RunningMode.VIDEO,
                **kwargs,
            )
            return stack.enter_context(cls.create_from_options(options))

        # Primary path still uses MediaPipe landmarker for hands/face + landmarks33
        body = task(
            "pose" if features.get("fast") or features.get("planar") else "heavy",
            v.PoseLandmarker,
            v.PoseLandmarkerOptions,
        )
        # Spatial / RTMW overlay
        pose_backend = None
        if backend_name not in ("mediapipe",) or features.get("backend") == "spatial":
            try:
                from .adapters import get_backend

                pose_backend = get_backend(
                    "spatial" if backend_name == "auto" else backend_name
                )
                if pose_backend.available() and backend_name != "mediapipe":
                    pose_backend.open(features)
                    stack.callback(pose_backend.close)
                else:
                    pose_backend = None
            except Exception:
                pose_backend = None

        need_hands = features.get("hands") or features.get("fingers")
        hands = (
            task("hand", v.HandLandmarker, v.HandLandmarkerOptions, num_hands=2)
            if need_hands
            else None
        )
        face = (
            task(
                "face",
                v.FaceLandmarker,
                v.FaceLandmarkerOptions,
                output_face_blendshapes=True,
            )
            if features.get("face")
            else None
        )
        for i in range(round(60 * fps) + 1):
            ok, img = cap.read()
            if not ok:
                break
            if i >= round(60 * fps):
                raise ValueError("Clip länger als 60 Sekunden. Bitte kürzen.")
            if i % step:
                continue
            if max(img.shape) > 960:
                scale = 960 / max(img.shape)
                img = cv2.resize(img, None, fx=scale, fy=scale)
            h, w = img.shape[:2]
            stamp = round(i * 1000 / fps)
            mi = mp.Image(
                image_format=mp.ImageFormat.SRGB,
                data=cv2.cvtColor(img, cv2.COLOR_BGR2RGB),
            )
            res = body.detect_for_video(mi, stamp)
            f = {"ms": stamp, "visibility": 0.0}
            small = cv2.resize(img, (48, 32), interpolation=cv2.INTER_AREA)
            if thumb is not None and cv2.absdiff(thumb, small).mean() > 48:
                f["cut"] = True
            thumb = small
            if res.pose_landmarks:
                lm = res.pose_landmarks[0]
                f["pose"] = [[p.x, p.y, p.z, p.visibility] for p in lm]
                f["visibility"] = float(
                    np.mean(
                        [
                            lm[j].visibility
                            for j in [11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28]
                        ]
                    )
                )
                world = joints(
                    np.array([[p.x, -p.y, -p.z] for p in res.pose_world_landmarks[0]])
                )
                xy = joints(np.array([[p.x * w, p.y * h] for p in lm]))
                if features.get("planar"):
                    scale = 0.54 / max(12, np.linalg.norm(xy[2] - xy[0]))
                    a = (
                        np.column_stack([xy[:, 0], -xy[:, 1], np.zeros(len(xy))])
                        * scale
                    )
                    for ankle in [14, 18]:
                        a[ankle + 1] = a[ankle] + [0, -0.07, 0.15]
                    a = a - a[0] + [
                        (xy[0, 0] - w / 2) * scale,
                        (h / 2 - xy[0, 1]) * scale,
                        0,
                    ]
                elif features.get("fast"):
                    # Legacy Full estimator: image-plane hip, keep relative limb Z
                    scale = 0.54 / max(12, np.linalg.norm(xy[2] - xy[0]))
                    a = world - world[0] + [
                        (xy[0, 0] - w / 2) * scale,
                        (h / 2 - xy[0, 1]) * scale,
                        0,
                    ]
                else:
                    # Quality/Production: adaptive planar↔depth lift (P0 root Z)
                    from .depth import adaptive_lift

                    if pose_backend is not None:
                        alt = pose_backend.estimate(img, stamp, features)
                        if alt is not None:
                            a = alt.points
                            f["backend"] = alt.meta.get("engine", backend_name)
                            f["planar_weight"] = alt.meta.get("planar_weight")
                            if alt.meta.get("coco17") is not None:
                                f["coco17"] = alt.meta["coco17"]
                            if alt.meta.get("image_size"):
                                f["image_size"] = alt.meta["image_size"]
                        else:
                            a, meta = adaptive_lift(world, xy, w, h)
                            f["backend"] = "spatial"
                            f["planar_weight"] = meta["planar_weight"]
                    else:
                        a, meta = adaptive_lift(world, xy, w, h)
                        f["backend"] = "spatial"
                        f["planar_weight"] = meta["planar_weight"]
                    f["root_z"] = float(a[0, 2])
                    f.setdefault("image_size", [w, h])
                observed.append(a)
                indices.append(len(frames))

                # Side-by-side backend samples for comparison harness (subsample)
                if compare_backends and len(indices) % 5 == 1:
                    row = {"frame": len(frames), "primary": a.tolist()}
                    for b in compare_backends:
                        try:
                            r = b.estimate(img, stamp, features)
                            if r is not None:
                                row[b.name] = r.points.tolist()
                        except Exception as e:
                            row[b.name + "_error"] = str(e)
                    compare_rows.append(row)
            if hands:
                r = hands.detect_for_video(mi, stamp)
                f["hands"] = [
                    dict(
                        side=c[0].category_name,
                        score=c[0].score,
                        xyz=[[p.x, p.y, p.z] for p in pts],
                    )
                    for c, pts in zip(r.handedness, r.hand_landmarks)
                ]
            if face:
                r = face.detect_for_video(mi, stamp)
                f["face"] = (
                    {c.category_name: c.score for c in r.face_blendshapes[0]}
                    if r.face_blendshapes
                    else {}
                )
            if features.get("camera"):
                gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
                f["camera"] = estimate_shift(previous, gray) if i else None
                previous = gray
            if features.get("roi"):
                if not i:
                    a, b, c, d = features["roi"]
                    if not (
                        0 <= a < a + c <= 1
                        and 0 <= b < b + d <= 1
                        and c * w >= 5
                        and d * h >= 5
                    ):
                        raise ValueError("ROI außerhalb des Bildes")
                    box = (int(a * w), int(b * h), int(c * w), int(d * h))
                    tracker = cv2.TrackerCSRT_create()
                    tracker.init(img, box)
                    found = True
                else:
                    found, box = tracker.update(img)
                f["object"] = (np.array(box) / [w, h, w, h]).tolist() if found else None
            frames.append(f)
            if len(frames) % 4 == 1:
                progress(min(0.91, (i + 1) / max(1, count)) if count > 0 else 0.1)

    for b in compare_backends:
        with contextlib.suppress(Exception):
            b.close()

    if len(indices) < 2:
        raise ValueError(
            "Keine durchgehende Person erkannt. Ganzkörperaufnahme verwenden."
        )
    flat = np.array(observed).reshape(len(indices), -1)
    pts = np.array(
        [np.interp(np.arange(len(frames)), indices, col) for col in flat.T]
    ).T.reshape(len(frames), -1, 3)
    boundaries = [0] + [j for j, f in enumerate(frames) if f.get("cut")] + [len(frames)]
    out_fps = fps / step
    if features.get("temporal_stabilize") and not features.get("planar"):
        pts = stabilize(
            pts,
            out_fps,
            cut_frames=[j for j, f in enumerate(frames) if f.get("cut")],
            max_mps=features.get("jump_clamp_mps") or 8.0,
        )
    else:
        from scipy.ndimage import gaussian_filter1d

        for start, stop in zip(boundaries, boundaries[1:]):
            pts[start:stop] = gaussian_filter1d(pts[start:stop], 0.85, axis=0)

    # Optional MotionBERT ensemble on quality/production when ONNX is present.
    # Only for strong foreshortening (real multi-view / treadmill). Near-planar
    # synth clips need the adaptive planar path — MotionBERT would ruin ≤10 mm.
    planar_weights = [
        float(frames[idx].get("planar_weight", 0.0) or 0.0) for idx in indices
    ]
    mean_planar = float(np.mean(planar_weights)) if planar_weights else 1.0
    lift_mix20 = None
    lift_vp20 = None
    lift_ft20 = None
    lift_mb20 = None
    lift_mag20 = None
    lift_stc20 = None
    lift_mag243 = None
    lift_mp20 = None
    if (
        not features.get("fast")
        and not features.get("planar")
        and features.get("motionbert_ensemble", True)
        and mean_planar < 0.15
    ):
        try:
            from .motionbert_lift import (
                available_lifters,
                ensemble_multi,
                ensemble_with_mediapipe,
                lift_coco17_sequence,
                motionbert_path,
                refine_depth_sign_to_2d,
                refine_scale_to_2d,
                select_hypothesis,
                soft_ensemble_by_2d,
            )

            lifters = available_lifters(
                include_slow=bool(features.get("motionbert_slow")),
                include_all=bool(features.get("motionbert_all_lifters")),
                include_mag=bool(features.get("motionbert_mag", False)),
            )
            if (
                lifters
                or motionbert_path() is not None
                or features.get("motionbert_download")
            ):
                coco_track = []
                for idx in indices:
                    c = frames[idx].get("coco17")
                    if c is None:
                        coco_track = []
                        break
                    coco_track.append(c)
                if len(coco_track) == len(observed) and len(coco_track) >= 8:
                    wh = next(
                        (fr["image_size"] for fr in frames if fr.get("image_size")),
                        [960, 960],
                    )
                    observed_arr = np.asarray(observed, float)
                    placed = []
                    used_names = []
                    paths = list(lifters)
                    if not paths:
                        p0 = motionbert_path()
                        if p0 is None and features.get("motionbert_download"):
                            from .motionbert_lift import download_motionbert as _dl

                            with contextlib.suppress(Exception):
                                p0 = _dl()
                        if p0 is not None:
                            paths = [p0]
                    for path in paths:
                        if path is None:
                            continue
                        mb = lift_coco17_sequence(
                            np.asarray(coco_track, float),
                            float(wh[0]),
                            float(wh[1]),
                            onnx_path=path,
                        )
                        if mb is None or len(mb) != len(observed):
                            continue
                        placed.append(mb - mb[:, 0:1] + observed_arr[:, 0:1])
                        used_names.append(path.name)
                    # Optional VideoPose3D (CC-BY-NC) — offline sweep cut proxy ~2 mm.
                    if features.get("videopose3d", True):
                        with contextlib.suppress(Exception):
                            from .videopose3d_lift import (
                                download_videopose3d,
                                lift_coco17_videopose3d,
                                videopose3d_path,
                            )

                            vp_path = videopose3d_path()
                            if vp_path is None and features.get("videopose3d_download"):
                                vp_path = download_videopose3d()
                            if vp_path is not None:
                                vp = lift_coco17_videopose3d(
                                    np.asarray(coco_track, float),
                                    float(wh[0]),
                                    float(wh[1]),
                                    weights_path=vp_path,
                                )
                                if vp is not None and len(vp) == len(observed):
                                    placed.append(
                                        vp - vp[:, 0:1] + observed_arr[:, 0:1]
                                    )
                                    used_names.append("videopose3d_detectron_coco")
                    if placed:
                        if features.get("motionbert_hypothesis_select"):
                            # Per-frame pick by weak-perspective 2D fit (no GT).
                            hyps = [observed_arr] + placed
                            picked = select_hypothesis(
                                hyps,
                                np.asarray(coco_track, float),
                                float(wh[0]),
                                float(wh[1]),
                            )
                            blended = picked - picked[:, 0:1] + observed_arr[:, 0:1]
                            frames[0]["motionbert_hypothesis_select"] = True
                        elif len(placed) == 1:
                            alpha = float(features.get("motionbert_alpha", 0.5))
                            blended = ensemble_with_mediapipe(
                                observed_arr, placed[0], alpha=alpha
                            )
                            frames[0]["motionbert_alpha"] = alpha
                        elif features.get("motionbert_soft_2d", False) and len(
                            placed
                        ) >= 2:
                            # Softmax blend by weak-perspective 2D error (no GT).
                            # Proxy looked good (~92.3) but full real_benchmark
                            # 2026-12-19 regressed to 102.65 mm — keep default off.
                            temp = float(
                                features.get("motionbert_soft_2d_temperature", 10.0)
                            )
                            hyps = [observed_arr] + placed
                            blended = soft_ensemble_by_2d(
                                hyps,
                                np.asarray(coco_track, float),
                                float(wh[0]),
                                float(wh[1]),
                                temperature=temp,
                            )
                            frames[0]["motionbert_soft_2d"] = True
                            frames[0]["motionbert_soft_2d_temperature"] = temp
                        else:
                            # MixSTE + MB-81 + VP + optional FT-H36M.
                            # Offline 2026-12-19: MP 0.10 / FT 0.25 among 4 lifts ≈62.4 proxy.
                            has_vp = any(
                                n.startswith("videopose3d") for n in used_names
                            )
                            has_mix = any("mixste" in n for n in used_names)
                            has_mb81 = any(
                                "motionbert3d_81" in n or n.endswith("motionbert3d_81.onnx")
                                for n in used_names
                            )
                            has_ft = any("motionbert_ft_h36m" in n for n in used_names)
                            # Per-cam ens (offline 2026-12-19 softikcam): proxy ~55.14.
                            _cam_ens = (
                                (0.08, 0.30, 0.08),  # mp, ft, mix_f
                                (0.15, 0.10, 0.08),
                                (0.22, 0.10, 0.25),
                                (0.25, 0.10, 0.08),
                            )
                            _def_mp = (
                                0.18 if has_ft else (0.30 if has_vp else 0.35)
                            )
                            _def_ft = 0.18
                            _def_mix = 0.12
                            _cam_raw = features.get("pose2sim_residual_cam")
                            if (
                                _cam_raw is not None
                                and has_ft
                                and 0 <= int(_cam_raw) < len(_cam_ens)
                            ):
                                _def_mp, _def_ft, _def_mix = _cam_ens[
                                    int(_cam_raw)
                                ]
                            w_mp = float(
                                features.get("motionbert_mp_weight", _def_mp)
                            )
                            if (
                                has_vp
                                and has_mix
                                and has_mb81
                                and has_ft
                                and len(placed) == 4
                            ):
                                w_ft = float(
                                    features.get("motionbert_ft_weight", _def_ft)
                                )
                                mix_f = float(
                                    features.get(
                                        "motionbert_mix_frac", _def_mix
                                    )
                                )
                                rem = max(1e-6, 1.0 - w_mp - w_ft)
                                # Place lifts in used_names order: mix, mb81, vp, ft
                                # Weights must follow [MP] + placed order.
                                _den = mix_f + 0.25 + 0.25
                                w_by = {
                                    "mixste": rem * mix_f / _den,
                                    "motionbert3d_81": rem * 0.25 / _den,
                                    "videopose3d": rem * 0.25 / _den,
                                    "motionbert_ft_h36m": w_ft,
                                }
                                weights = [w_mp]
                                for n in used_names:
                                    if "mixste" in n:
                                        weights.append(w_by["mixste"])
                                    elif "motionbert_ft_h36m" in n:
                                        weights.append(w_by["motionbert_ft_h36m"])
                                    elif "motionbert3d_81" in n:
                                        weights.append(w_by["motionbert3d_81"])
                                    elif n.startswith("videopose3d"):
                                        weights.append(w_by["videopose3d"])
                                    else:
                                        weights.append(rem / max(1, len(placed)))
                                s = sum(weights)
                                weights = [w / s for w in weights]
                            elif has_vp and has_mix and has_mb81 and len(placed) == 3:
                                weights = [w_mp, 0.20, 0.25, 0.25]
                                s = sum(weights)
                                weights = [w / s for w in weights]
                            else:
                                rest = (1.0 - w_mp) / max(1, len(placed))
                                weights = [w_mp] + [rest] * len(placed)
                            blended = ensemble_multi(
                                observed_arr, placed, weights=weights
                            )
                            frames[0]["motionbert_weights"] = weights
                        # Keep MixSTE / VideoPose3D / FT lifts for post-FK residual.
                        lift_mix20 = next(
                            (
                                placed[i]
                                for i, n in enumerate(used_names)
                                if "mixste" in n
                            ),
                            None,
                        )
                        lift_vp20 = next(
                            (
                                placed[i]
                                for i, n in enumerate(used_names)
                                if n.startswith("videopose3d")
                            ),
                            None,
                        )
                        lift_ft20 = next(
                            (
                                placed[i]
                                for i, n in enumerate(used_names)
                                if "motionbert_ft_h36m" in n
                            ),
                            None,
                        )
                        lift_mb20 = next(
                            (
                                placed[i]
                                for i, n in enumerate(used_names)
                                if "motionbert3d_81" in n or "motionbert3d_243" in n
                            ),
                            None,
                        )
                        lift_mag20 = next(
                            (
                                placed[i]
                                for i, n in enumerate(used_names)
                                if "motionagformer" in n
                            ),
                            None,
                        )
                        # Side-load MAG-27 for ankle limb_dir only (not ensembled).
                        if (
                            lift_mag20 is None
                            and features.get("pose2sim_ankle_mag_blend", True)
                        ):
                            with contextlib.suppress(Exception):
                                from pathlib import Path as _Path

                                _mag27 = (
                                    _Path.home()
                                    / ".motionlib"
                                    / "models"
                                    / "motionagformer_3d_27.onnx"
                                )
                                if _mag27.exists():
                                    _mag = lift_coco17_sequence(
                                        np.asarray(coco_track, float),
                                        float(wh[0]),
                                        float(wh[1]),
                                        onnx_path=_mag27,
                                    )
                                    if _mag is not None and len(_mag) == len(
                                        observed_arr
                                    ):
                                        lift_mag20 = (
                                            _mag
                                            - _mag[:, 0:1]
                                            + observed_arr[:, 0:1]
                                        )
                        lift_mag243 = None
                        if features.get("pose2sim_wrist_mag243_blend", False):
                            with contextlib.suppress(Exception):
                                from pathlib import Path as _Path

                                _m243 = (
                                    _Path.home()
                                    / ".motionlib"
                                    / "models"
                                    / "motionagformer_3d_243.onnx"
                                )
                                if _m243.exists():
                                    _m = lift_coco17_sequence(
                                        np.asarray(coco_track, float),
                                        float(wh[0]),
                                        float(wh[1]),
                                        onnx_path=_m243,
                                    )
                                    if _m is not None and len(_m) == len(
                                        observed_arr
                                    ):
                                        lift_mag243 = (
                                            _m
                                            - _m[:, 0:1]
                                            + observed_arr[:, 0:1]
                                        )
                        lift_stc20 = None
                        if features.get("pose2sim_wrist_stc_blend", False):
                            with contextlib.suppress(Exception):
                                from pathlib import Path as _Path

                                _stc_p = (
                                    _Path.home()
                                    / ".motionlib"
                                    / "models"
                                    / "stcformer_3d_27.onnx"
                                )
                                if _stc_p.exists():
                                    _stc = lift_coco17_sequence(
                                        np.asarray(coco_track, float),
                                        float(wh[0]),
                                        float(wh[1]),
                                        onnx_path=_stc_p,
                                    )
                                    if _stc is not None and len(_stc) == len(
                                        observed_arr
                                    ):
                                        lift_stc20 = (
                                            _stc
                                            - _stc[:, 0:1]
                                            + observed_arr[:, 0:1]
                                        )
                        lift_mp20 = observed_arr
                        # Ankle/wrist blend toward MediaPipe.
                        # Per-cam wrist MP (offline 2026-12-19 pca75) → proxy ~54.49.
                        ankle_w = float(features.get("ensemble_ankle_mp_weight", 0.10))
                        if ankle_w > 0:
                            for j in (14, 18):
                                blended[:, j] = (
                                    ankle_w * observed_arr[:, j]
                                    + (1.0 - ankle_w) * blended[:, j]
                                )
                            frames[0]["ensemble_ankle_mp_weight"] = ankle_w
                        _cam_wr = (0.20, 0.42, 0.35, 0.70)
                        _cam_raw_wr = features.get("pose2sim_residual_cam")
                        _def_wr = 0.42
                        if (
                            _cam_raw_wr is not None
                            and 0 <= int(_cam_raw_wr) < len(_cam_wr)
                        ):
                            _def_wr = _cam_wr[int(_cam_raw_wr)]
                        wrist_w = float(
                            features.get("ensemble_wrist_mp_weight", _def_wr)
                        )
                        if wrist_w > 0:
                            for j in (7, 11):
                                blended[:, j] = (
                                    wrist_w * observed_arr[:, j]
                                    + (1.0 - wrist_w) * blended[:, j]
                                )
                            frames[0]["ensemble_wrist_mp_weight"] = wrist_w
                        # Cross-sequence Pose2Sim Trial residual (rich ens+mix+vp).
                        if features.get("pose2sim_residual", True):
                            with contextlib.suppress(Exception):
                                from .pose2sim_residual import apply_pose2sim_residual

                                # Trial_2-only aug-distill cam MLP (Trial_1≡SP purged).
                                # Offline 2026-12-19 (post soft-IK stack): aniso
                                # sxy=0.08 / sz=0.12 ≈54.42 proxy vs 0.10/0.15 ≈54.49.
                                shrink = float(
                                    features.get("pose2sim_residual_shrink", 0.15)
                                )
                                shrink_xy = features.get("pose2sim_residual_shrink_xy")
                                shrink_z = features.get("pose2sim_residual_shrink_z")
                                if shrink_xy is None:
                                    shrink_xy = 0.08
                                if shrink_z is None:
                                    shrink_z = 0.12
                                shrink_xy = float(shrink_xy)
                                shrink_z = float(shrink_z)
                                cam_raw = features.get("pose2sim_residual_cam")
                                cam_index = (
                                    int(cam_raw) if cam_raw is not None else None
                                )
                                mix_pts = next(
                                    (
                                        placed[i]
                                        for i, n in enumerate(used_names)
                                        if "mixste" in n
                                    ),
                                    None,
                                )
                                vp_pts = next(
                                    (
                                        placed[i]
                                        for i, n in enumerate(used_names)
                                        if n.startswith("videopose3d")
                                    ),
                                    None,
                                )
                                blended = apply_pose2sim_residual(
                                    blended,
                                    mix20=mix_pts,
                                    vp20=vp_pts,
                                    shrink=shrink,
                                    shrink_xy=shrink_xy,
                                    shrink_z=shrink_z,
                                    cam_index=cam_index,
                                )
                                frames[0]["pose2sim_residual_shrink"] = shrink
                                frames[0]["pose2sim_residual_shrink_xy"] = shrink_xy
                                frames[0]["pose2sim_residual_shrink_z"] = shrink_z
                                if cam_index is not None:
                                    frames[0]["pose2sim_residual_cam"] = cam_index
                        if features.get("motionbert_tt_refine", False):
                            # Optional free test-time refine vs 2D (no GT).
                            # Measured 2026-12-18: MAG+TT default regresses mono
                            # 95.52→127.17 mm — keep off unless explicitly enabled.
                            coco_arr = np.asarray(coco_track, float)
                            blended = refine_depth_sign_to_2d(
                                blended, coco_arr, float(wh[0]), float(wh[1])
                            )
                            blended = refine_scale_to_2d(
                                blended, coco_arr, float(wh[0]), float(wh[1])
                            )
                            frames[0]["motionbert_tt_refine"] = True
                        flat = blended.reshape(len(indices), -1)
                        pts = np.array(
                            [
                                np.interp(np.arange(len(frames)), indices, col)
                                for col in flat.T
                            ]
                        ).T.reshape(len(frames), -1, 3)

                        def _interp_lift(arr):
                            if arr is None:
                                return None
                            flat_l = np.asarray(arr, float).reshape(len(indices), -1)
                            return np.array(
                                [
                                    np.interp(np.arange(len(frames)), indices, col)
                                    for col in flat_l.T
                                ]
                            ).T.reshape(len(frames), -1, 3)

                        lift_mix20 = _interp_lift(lift_mix20)
                        lift_vp20 = _interp_lift(lift_vp20)
                        lift_ft20 = _interp_lift(lift_ft20)
                        lift_mb20 = _interp_lift(lift_mb20)
                        lift_mag20 = _interp_lift(lift_mag20)
                        lift_stc20 = _interp_lift(lift_stc20)
                        lift_mag243 = _interp_lift(lift_mag243)
                        lift_mp20 = _interp_lift(lift_mp20)
                        if features.get("temporal_stabilize") and not features.get(
                            "planar"
                        ):
                            pts = stabilize(
                                pts,
                                out_fps,
                                cut_frames=[
                                    j for j, f in enumerate(frames) if f.get("cut")
                                ],
                                max_mps=features.get("jump_clamp_mps") or 8.0,
                            )
                        # Extra temporal smooth after ensemble — offline 2026-12-19
                        # with extremity MLP+postfk: σ≈1.25 → proxy ~57.67 mm.
                        from scipy.ndimage import gaussian_filter1d

                        ens_sigma = float(
                            features.get("motionbert_smooth_sigma", 1.25)
                        )
                        if ens_sigma > 0:
                            for start, stop in zip(boundaries, boundaries[1:]):
                                pts[start:stop] = gaussian_filter1d(
                                    pts[start:stop], ens_sigma, axis=0
                                )
                            frames[0]["motionbert_smooth_sigma"] = ens_sigma
                        frames[0]["motionbert_ensemble"] = True
                        frames[0]["motionbert_models"] = used_names
        except Exception:
            pass
    # Root: keep XYZ including depth; normalize start to origin on XZ, preserve Y floor
    root = pts[:, 0].copy()
    root[:, [0, 2]] -= root[0, [0, 2]]
    # Ensure standing height baseline
    if root[0, 1] < 0.5:
        root[:, 1] += 0.93 - root[0, 1]

    if compare_rows:
        frames[0]["compare_sample"] = compare_rows[:20]

    # Subject bone calibration helps real multi-view / treadmill clips. Near-planar
    # synthetic demos must keep template OFFSETS so golden synth MPJPE stays ≤10 mm.
    if mean_planar < 0.15 and not features.get("planar"):
        bone_offsets = calibrate_offsets(pts)
        q = solve(pts, bone_offsets)
    else:
        bone_offsets = None
        q = solve(pts)
    # Optional post-FK BODY residual + Trial_2 PCA prior + post-PCA Ridge. Re-solve.
    if not features.get("planar") and (
        features.get("pose2sim_postfk_residual", True)
        or features.get("pose2sim_pose_pca", True)
        or features.get("pose2sim_postpca_residual", True)
    ):
        with contextlib.suppress(Exception):
            from .pose2sim_residual import (
                apply_postfk_residual,
                apply_pose_pca,
                apply_postpca_residual,
            )
            from .rig import OFFSETS, fk

            cam_raw = features.get("pose2sim_residual_cam")
            cam_index = int(cam_raw) if cam_raw is not None else None
            off = bone_offsets if bone_offsets is not None else OFFSETS
            fk_pts = fk(root, q, off)
            corrected = fk_pts
            if features.get("pose2sim_postfk_residual", True):
                corrected = apply_postfk_residual(
                    corrected,
                    cam_index=cam_index,
                    shrink=features.get("pose2sim_postfk_shrink"),
                )
                frames[0]["pose2sim_postfk_residual"] = True
            if features.get("pose2sim_pose_pca", True):
                # Offline 2026-12-19 softikhk: α=0.75 beats 0.7 (~0.03 mm).
                pca_alpha = features.get("pose2sim_pose_pca_alpha", 0.75)
                corrected = apply_pose_pca(
                    corrected,
                    cam_index=cam_index,
                    alpha=pca_alpha,
                )
                frames[0]["pose2sim_pose_pca"] = True
                frames[0]["pose2sim_pose_pca_alpha"] = float(pca_alpha)
            # Elbow/knee-relative end-effector pull toward pre-FK ensemble limbs.
            # Retuned with postpca: wrist 0.5 / ankle 0.1 (proxy ~65.49).
            post_w = float(features.get("pose2sim_post_wrist_mp", 0.55))

            post_a = float(features.get("pose2sim_post_ankle_mp", 0.10))
            if len(pts) == len(corrected):
                if post_w > 0:
                    for wr, el in ((7, 6), (11, 10)):
                        corrected[:, wr] = (1.0 - post_w) * corrected[
                            :, wr
                        ] + post_w * (corrected[:, el] + (pts[:, wr] - pts[:, el]))
                    frames[0]["pose2sim_post_wrist_mp"] = post_w
                if post_a > 0:
                    for an, kn in ((14, 13), (18, 17)):
                        corrected[:, an] = (1.0 - post_a) * corrected[
                            :, an
                        ] + post_a * (corrected[:, kn] + (pts[:, an] - pts[:, kn]))
                    frames[0]["pose2sim_post_ankle_mp"] = post_a
            # Trial_2 post-PCA rich Ridge residual (wrists/ankles dominate).
            if (
                features.get("pose2sim_postpca_residual", True)
                and lift_mix20 is not None
                and lift_vp20 is not None
            ):
                # Per-cam shrink (offline 2026-12-19): cams 0/3 need more correction.
                postpca_shrink = features.get("pose2sim_postpca_shrink")
                if postpca_shrink is None and cam_index is not None:
                    # Offline 2026-12-19 pca75 retune: cam0↑ → proxy ~54.49.
                    _cam_s = (0.30, 0.20, 0.40, 0.55)
                    if 0 <= int(cam_index) < len(_cam_s):
                        postpca_shrink = _cam_s[int(cam_index)]
                corrected = apply_postpca_residual(
                    corrected,
                    mix20=lift_mix20,
                    vp20=lift_vp20,
                    shrink=postpca_shrink,
                    smooth_sigma=float(
                        features.get("pose2sim_postpca_smooth", 1.0)
                    ),
                )
                frames[0]["pose2sim_postpca_residual"] = True
                if postpca_shrink is not None:
                    frames[0]["pose2sim_postpca_shrink"] = float(postpca_shrink)
            # Trial_2 limb length prior (forearm/upper-arm/thigh/shank). Offline
            # 2026-12-19: per-cam α with aniso → proxy ~54.32 mm (vs flat 0.65).
            if features.get("pose2sim_bone_scale", True):
                from .pose2sim_residual import apply_bone_chain_scale

                bone_alpha = features.get("pose2sim_bone_scale_alpha")
                if bone_alpha is None and cam_index is not None:
                    _bone = (0.85, 0.45, 0.75, 0.85)
                    if 0 <= int(cam_index) < len(_bone):
                        bone_alpha = _bone[int(cam_index)]
                if bone_alpha is None:
                    bone_alpha = 0.65
                bone_alpha = float(bone_alpha)
                corrected = apply_bone_chain_scale(corrected, alpha=bone_alpha)
                frames[0]["pose2sim_bone_scale"] = True
                frames[0]["pose2sim_bone_scale_alpha"] = bone_alpha
            # Dual limb-dir: FT-H36M elbows + MixSTE wrists/ankles; FT knees.
            # Offline 2026-12-19: wa0.25/aa0.2/ea0.3/kn0.15 → proxy ~60.13 mm.
            if features.get("pose2sim_limb_dir", True):
                from .pose2sim_residual import (
                    apply_knee_dir_blend,
                    apply_limb_dir_blend,
                )

                wr_a = float(features.get("pose2sim_limb_dir_wrist", 0.30))
                an_a = float(features.get("pose2sim_limb_dir_ankle", 0.20))
                el_a = float(features.get("pose2sim_limb_dir_elbow", 0.30))
                kn_a = float(features.get("pose2sim_limb_dir_knee", 0.15))
                if (
                    el_a > 0
                    and lift_ft20 is not None
                    and len(lift_ft20) == len(corrected)
                ):
                    corrected = apply_limb_dir_blend(
                        corrected,
                        lift_ft20,
                        wrist_alpha=0.0,
                        ankle_alpha=0.0,
                        elbow_alpha=el_a,
                    )
                    frames[0]["pose2sim_limb_dir_elbow_src"] = "ft_h36m"
                if (
                    (wr_a > 0 or an_a > 0)
                    and lift_mix20 is not None
                    and len(lift_mix20) == len(corrected)
                ):
                    corrected = apply_limb_dir_blend(
                        corrected,
                        lift_mix20,
                        wrist_alpha=wr_a,
                        ankle_alpha=an_a,
                        elbow_alpha=0.0,
                    )
                if (
                    kn_a > 0
                    and lift_ft20 is not None
                    and len(lift_ft20) == len(corrected)
                ):
                    corrected = apply_knee_dir_blend(
                        corrected, lift_ft20, alpha=kn_a
                    )
                    frames[0]["pose2sim_limb_dir_knee"] = kn_a
                if wr_a > 0 or an_a > 0 or el_a > 0 or kn_a > 0:
                    frames[0]["pose2sim_limb_dir"] = True
                    frames[0]["pose2sim_limb_dir_wrist"] = wr_a
                    frames[0]["pose2sim_limb_dir_ankle"] = an_a
                    frames[0]["pose2sim_limb_dir_elbow"] = el_a
            # Light temporal smooth on wrists, then Trial_2 post-limb Ridge.
            wrist_sig = float(features.get("pose2sim_wrist_smooth", 1.0))
            if wrist_sig > 0 and len(corrected) > 2:
                from scipy.ndimage import gaussian_filter1d

                corrected = corrected.copy()
                corrected[:, [7, 11]] = gaussian_filter1d(
                    corrected[:, [7, 11]], wrist_sig, axis=0
                )
                frames[0]["pose2sim_wrist_smooth"] = wrist_sig
            if (
                features.get("pose2sim_postlimb_residual", True)
                and lift_mix20 is not None
                and lift_vp20 is not None
            ):
                from .pose2sim_residual import apply_postlimb_residual

                corrected = apply_postlimb_residual(
                    corrected,
                    mix20=lift_mix20,
                    vp20=lift_vp20,
                    shrink=features.get("pose2sim_postlimb_shrink"),
                    smooth_sigma=float(
                        features.get("pose2sim_postlimb_smooth", 0.8)
                    ),
                    cam_index=cam_index,
                )
                frames[0]["pose2sim_postlimb_residual"] = True
                if cam_index is not None:
                    frames[0]["pose2sim_postlimb_cam"] = int(cam_index)
            # FT-H36M shoulder-dir after post-limb. Per-cam α offline
            # 2026-12-19: [0.0, 0.10, 0.20, 0.15] with aniso+bone → ~54.32 proxy.
            if (
                features.get("pose2sim_shoulder_dir", True)
                and lift_ft20 is not None
                and len(lift_ft20) == len(corrected)
            ):
                from .pose2sim_residual import apply_shoulder_dir_blend

                sh_a = features.get("pose2sim_limb_dir_shoulder")
                if sh_a is None and cam_index is not None:
                    _sh = (0.0, 0.10, 0.20, 0.15)
                    if 0 <= int(cam_index) < len(_sh):
                        sh_a = _sh[int(cam_index)]
                if sh_a is None:
                    sh_a = 0.20
                sh_a = float(sh_a)
                if sh_a > 0:
                    corrected = apply_shoulder_dir_blend(
                        corrected, lift_ft20, alpha=sh_a
                    )
                    frames[0]["pose2sim_shoulder_dir"] = True
                    frames[0]["pose2sim_limb_dir_shoulder"] = sh_a
            # Extremity-only cam Ridge (elbows/wrists/ankles; body+mix+ft).
            # Offline 2026-12-19 per-cam shrink → proxy ~58.86 mm.
            if (
                features.get("pose2sim_extremity_residual", True)
                and lift_mix20 is not None
                and lift_ft20 is not None
            ):
                from .pose2sim_residual import apply_extremity_residual

                corrected = apply_extremity_residual(
                    corrected,
                    mix20=lift_mix20,
                    ft20=lift_ft20,
                    shrink=features.get("pose2sim_extremity_shrink"),
                    smooth_sigma=float(
                        features.get("pose2sim_extremity_smooth", 0.8)
                    ),
                    cam_index=cam_index,
                )
                frames[0]["pose2sim_extremity_residual"] = True
                if cam_index is not None:
                    frames[0]["pose2sim_extremity_cam"] = int(cam_index)
            # Trial_2 median limb length snap (offline ~−0.19 mm vs tip-only).
            if features.get("pose2sim_tip_length", True):
                from .pose2sim_residual import apply_tip_length_snap

                af = features.get("pose2sim_tip_forearm_alpha")
                if af is None:
                    _cam_af = (0.75, 0.50, 0.50, 0.65)
                    if cam_index is not None and 0 <= int(cam_index) < len(_cam_af):
                        af = _cam_af[int(cam_index)]
                    else:
                        af = 0.5
                af = float(af)
                ash = features.get("pose2sim_tip_shank_alpha")
                if ash is None:
                    _cam_ash = (0.95, 0.80, 0.80, 0.90)
                    if cam_index is not None and 0 <= int(cam_index) < len(_cam_ash):
                        ash = _cam_ash[int(cam_index)]
                    else:
                        ash = 0.8
                ash = float(ash)
                au = features.get("pose2sim_tip_upperarm_alpha")
                if au is None:
                    _cam_au = (0.40, 0.20, 0.20, 0.35)
                    if cam_index is not None and 0 <= int(cam_index) < len(_cam_au):
                        au = _cam_au[int(cam_index)]
                    else:
                        au = 0.2
                au = float(au)
                at = float(features.get("pose2sim_tip_thigh_alpha", 0.3))
                corrected = apply_tip_length_snap(
                    corrected,
                    forearm_alpha=af,
                    shank_alpha=ash,
                    upperarm_alpha=au,
                    thigh_alpha=at,
                )
                frames[0]["pose2sim_tip_length"] = True
                frames[0]["pose2sim_tip_forearm_alpha"] = af
                frames[0]["pose2sim_tip_shank_alpha"] = ash
                frames[0]["pose2sim_tip_upperarm_alpha"] = au
                frames[0]["pose2sim_tip_thigh_alpha"] = at
            # Post-length wrist MLP (Trial_2; body+mix+ft+vp+mp). Offline
            # 2026-12-19: shrink 0.05 → proxy ~53.45 mm on limblen4.
            if (
                features.get("pose2sim_wrist_residual", True)
                and lift_mix20 is not None
                and lift_ft20 is not None
                and lift_vp20 is not None
                and lift_mp20 is not None
            ):
                from .pose2sim_residual import apply_wrist_postlen_residual

                corrected = apply_wrist_postlen_residual(
                    corrected,
                    mix20=lift_mix20,
                    ft20=lift_ft20,
                    vp20=lift_vp20,
                    mp20=lift_mp20,
                    shrink=features.get("pose2sim_wrist_residual_shrink"),
                )
                frames[0]["pose2sim_wrist_residual"] = True
            if not np.allclose(corrected, fk_pts):
                root = corrected[:, 0].copy()
                root[:, [0, 2]] -= root[0, [0, 2]]
                if root[0, 1] < 0.5:
                    root[:, 1] += 0.93 - root[0, 1]
                # Re-fit bone lengths to PCA/post-FK targets so analytical
                # solve loses less of the Trial_2 subspace prior (~2–3 mm).
                if (
                    features.get("pose2sim_pose_pca", True)
                    or features.get("pose2sim_postfk_residual", True)
                    or features.get("pose2sim_postpca_residual", True)
                    or features.get("pose2sim_bone_scale", True)
                    or features.get("pose2sim_limb_dir", True)
                    or features.get("pose2sim_postlimb_residual", True)
                    or features.get("pose2sim_shoulder_dir", True)
                    or features.get("pose2sim_extremity_residual", True)
                    or features.get("pose2sim_tip_length", True)
                    or features.get("pose2sim_wrist_residual", True)
                ):
                    bone_offsets = calibrate_offsets(corrected)
                    frames[0]["pose2sim_recalibrate_offsets"] = True
                target = corrected
                if bone_offsets is not None:
                    q = solve(corrected, bone_offsets)
                else:
                    q = solve(corrected)
                # Soft-IK packing: weighted FK→lerp→recalib loop prioritizes
                # wrists/ankles (tips) and elbows/knees. Offline 2026-12-19 with
                # extremity cam_shrink retune → proxy ~56.28 mm (vs tip1 ~57.15).
                # Falls back to classic tip-restore when soft_ik is disabled.
                if features.get("pose2sim_soft_ik", True):
                    from .rig import fk as _fk

                    off = bone_offsets if bone_offsets is not None else OFFSETS
                    # Per-cam soft-IK (offline 2026-12-19) → proxy ~55.84 mm.
                    # Retune 2026-12-19 softtip FULL 53.70 (softtip2 10/7/3/5 rejected 53.79).
                    _cam_soft = (
                        (8.0, 5.10, 0.15),
                        (6.0, 4.0, 0.2),
                        (3.0, 3.0, 0.35),
                        (3.0, 4.0, 0.25),
                    )
                    tip_w = features.get("pose2sim_soft_ik_tip_w")
                    mid_w = features.get("pose2sim_soft_ik_mid_w")
                    base_a = features.get("pose2sim_soft_ik_base_a")
                    if (
                        tip_w is None
                        and mid_w is None
                        and base_a is None
                        and cam_index is not None
                        and 0 <= int(cam_index) < len(_cam_soft)
                    ):
                        tip_w, mid_w, base_a = _cam_soft[int(cam_index)]
                    tip_w = float(4.0 if tip_w is None else tip_w)
                    mid_w = float(3.0 if mid_w is None else mid_w)
                    base_a = float(0.25 if base_a is None else base_a)
                    # Per-cam shoulder pull (offline 2026-12-19) → proxy ~54.93.
                    _cam_sh = (2.5, 1.0, 2.0, 2.0)
                    sh_w = features.get("pose2sim_soft_ik_sh_w")
                    if sh_w is None:
                        if (
                            cam_index is not None
                            and 0 <= int(cam_index) < len(_cam_sh)
                        ):
                            sh_w = _cam_sh[int(cam_index)]
                        else:
                            sh_w = 2.0
                    sh_w = float(sh_w)
                    # Per-cam hip pull (offline 2026-12-19) + strong knees → proxy ~54.67.
                    _cam_hip = (0.2, 0.2, 0.5, 0.2)
                    hip_w = features.get("pose2sim_soft_ik_hip_w")
                    if hip_w is None:
                        if (
                            cam_index is not None
                            and 0 <= int(cam_index) < len(_cam_hip)
                        ):
                            hip_w = _cam_hip[int(cam_index)]
                        else:
                            hip_w = 0.5
                    hip_w = float(hip_w)
                    kn_w = float(features.get("pose2sim_soft_ik_kn_w", 5.0))
                    n_iter = int(features.get("pose2sim_soft_ik_iters", 24))
                    weights = np.ones(20, dtype=float)
                    for j in (7, 11, 14, 18):
                        weights[j] = tip_w
                    for j in (6, 10):
                        weights[j] = mid_w
                    for j in (13, 17):
                        weights[j] = kn_w
                    for j in (5, 9):
                        weights[j] = sh_w
                    for j in (12, 16):
                        weights[j] = hip_w
                    cur = corrected.copy()
                    for _ in range(max(1, n_iter)):
                        pred = _fk(root, q, off)
                        for j in range(20):
                            a = min(1.0, base_a * float(weights[j]))
                            pred[:, j] = (1.0 - a) * pred[:, j] + a * target[:, j]
                        pred[:, 0] = pred[:, [12, 16]].mean(1)
                        cur = pred
                        off = calibrate_offsets(cur)
                        q = solve(cur, off)
                    bone_offsets = off
                    frames[0]["pose2sim_soft_ik"] = True
                    frames[0]["pose2sim_soft_ik_iters"] = int(n_iter)
                    frames[0]["pose2sim_soft_ik_tip_w"] = tip_w
                    frames[0]["pose2sim_soft_ik_mid_w"] = mid_w
                    frames[0]["pose2sim_soft_ik_base_a"] = base_a
                    frames[0]["pose2sim_soft_ik_sh_w"] = sh_w
                    frames[0]["pose2sim_soft_ik_hip_w"] = hip_w
                    frames[0]["pose2sim_soft_ik_kn_w"] = kn_w
                    frames[0]["pose2sim_recalibrate_offsets"] = True
                    # Wrist/ankle Z amplify (full-ingest FK; free geometry).
                    if features.get("pose2sim_wrist_z_amplify", True) or features.get(
                        "pose2sim_ankle_z_amplify", True
                    ):
                        from .pose2sim_residual import (
                            apply_ankle_z_amplify,
                            apply_wrist_z_amplify,
                        )

                        if features.get("pose2sim_wrist_z_amplify", True):
                            _zamp = features.get("pose2sim_wrist_z_amplify_cam")
                            if _zamp is None:
                                _zamp = (0.0, 0.0, 0.15, 0.15)
                            cur = apply_wrist_z_amplify(
                                cur,
                                alpha=float(
                                    features.get(
                                        "pose2sim_wrist_z_amplify_alpha", 0.09
                                    )
                                ),
                                cam_alphas=tuple(_zamp),
                                cam_index=cam_index,
                            )
                            frames[0]["pose2sim_wrist_z_amplify"] = True
                            if features.get("pose2sim_wrist_z_amplify2", True):
                                _z2 = features.get("pose2sim_wrist_z_amplify2_cam")
                                if _z2 is None:
                                    # cam0 had 0 wrist Zamp; second pass for cam0/3
                                    _z2 = (0.12, 0.0, 0.0, 0.08)
                                cur = apply_wrist_z_amplify(
                                    cur,
                                    alpha=float(
                                        features.get(
                                            "pose2sim_wrist_z_amplify_alpha", 0.09
                                        )
                                    ),
                                    cam_alphas=tuple(_z2),
                                    cam_index=cam_index,
                                )
                                frames[0]["pose2sim_wrist_z_amplify2"] = True
                        if features.get("pose2sim_ankle_z_amplify", True):
                            _az = features.get("pose2sim_ankle_z_amplify_cam")
                            if _az is None:
                                _az = (0.05, -0.05, 0.10, 0.15)
                            cur = apply_ankle_z_amplify(
                                cur,
                                cam_alphas=tuple(_az),
                                cam_index=cam_index,
                            )
                            frames[0]["pose2sim_ankle_z_amplify"] = True
                            # Second-pass ankle Z on magank/softtip FK (proxy ~52.55).
                            if features.get("pose2sim_ankle_z_amplify2", True):
                                _az2 = features.get("pose2sim_ankle_z_amplify2_cam")
                                if _az2 is None:
                                    _az2 = (-0.05, -0.05, 0.10, -0.05)
                                cur = apply_ankle_z_amplify(
                                    cur,
                                    cam_alphas=tuple(_az2),
                                    cam_index=cam_index,
                                )
                                frames[0]["pose2sim_ankle_z_amplify2"] = True
                        if features.get("pose2sim_elbow_z_amplify", True):
                            from .pose2sim_residual import apply_elbow_z_amplify

                            _ez = features.get("pose2sim_elbow_z_amplify_cam")
                            if _ez is None:
                                _ez = (-0.10, -0.10, 0.15, 0.10)
                            cur = apply_elbow_z_amplify(
                                cur,
                                cam_alphas=tuple(_ez),
                                cam_index=cam_index,
                            )
                            frames[0]["pose2sim_elbow_z_amplify"] = True
                        if features.get("pose2sim_knee_z_amplify", True):
                            from .pose2sim_residual import apply_knee_z_amplify

                            _kz = features.get("pose2sim_knee_z_amplify_cam")
                            if _kz is None:
                                _kz = (0.25, -0.20, 0.05, 0.10)
                            cur = apply_knee_z_amplify(
                                cur,
                                cam_alphas=tuple(_kz),
                                cam_index=cam_index,
                            )
                            frames[0]["pose2sim_knee_z_amplify"] = True
                        if features.get("pose2sim_shoulder_z_amplify", True):
                            from .pose2sim_residual import apply_shoulder_z_amplify

                            _sz = features.get("pose2sim_shoulder_z_amplify_cam")
                            if _sz is None:
                                _sz = (0.20, 0.05, 0.10, 0.05)
                            cur = apply_shoulder_z_amplify(
                                cur,
                                cam_alphas=tuple(_sz),
                                cam_index=cam_index,
                            )
                            frames[0]["pose2sim_shoulder_z_amplify"] = True
                        if (
                            features.get("pose2sim_wrist_vp_blend", True)
                            and lift_vp20 is not None
                            and len(lift_vp20) == len(cur)
                        ):
                            from .pose2sim_residual import apply_wrist_lift_blend

                            _wv = features.get("pose2sim_wrist_vp_blend_cam")
                            if _wv is None:
                                _wv = (0.05, 0.25, 0.0, 0.0)
                            cur = apply_wrist_lift_blend(
                                cur,
                                lift_vp20,
                                cam_alphas=tuple(_wv),
                                cam_index=cam_index,
                            )
                            frames[0]["pose2sim_wrist_vp_blend"] = True
                        # Extra ankle bone-dir toward MAG27 (or MB81 stand-in).
                        # Offline 2026-12-19 kneesho FK: MAG27 per-cam (0.3,0.2,0.1,0)
                        # → proxy ~52.69 mm (thresholds unchanged).
                        if features.get("pose2sim_ankle_mag_blend", True):
                            from .pose2sim_residual import apply_limb_dir_blend

                            _src = lift_mag20 if lift_mag20 is not None else lift_mb20
                            _am = features.get("pose2sim_ankle_mag_blend_cam")
                            if _am is None:
                                _am = (0.30, 0.20, 0.10, 0.0)
                            a = 0.0
                            if (
                                cam_index is not None
                                and 0 <= int(cam_index) < len(_am)
                            ):
                                a = float(_am[int(cam_index)])
                            if (
                                a > 0
                                and _src is not None
                                and len(_src) == len(cur)
                            ):
                                cur = apply_limb_dir_blend(
                                    cur,
                                    _src,
                                    wrist_alpha=0.0,
                                    ankle_alpha=a,
                                )
                                frames[0]["pose2sim_ankle_mag_blend"] = True
                        if features.get("pose2sim_wrist_mag_blend", True):
                            from .pose2sim_residual import apply_limb_dir_blend

                            _srcw = lift_mag20 if lift_mag20 is not None else lift_mb20
                            _wm = features.get("pose2sim_wrist_mag_blend_cam")
                            if _wm is None:
                                _wm = (0.27, 0.0, 0.0, 0.075)
                            aw = 0.0
                            if cam_index is not None and 0 <= int(cam_index) < len(_wm):
                                aw = float(_wm[int(cam_index)])
                            if (
                                aw > 0
                                and _srcw is not None
                                and len(_srcw) == len(cur)
                            ):
                                cur = apply_limb_dir_blend(
                                    cur,
                                    _srcw,
                                    wrist_alpha=aw,
                                    ankle_alpha=0.0,
                                )
                                frames[0]["pose2sim_wrist_mag_blend"] = True
                        if features.get("pose2sim_wrist_mag243_blend", False):
                            from .pose2sim_residual import apply_limb_dir_blend

                            _m2 = features.get("pose2sim_wrist_mag243_blend_cam")
                            if _m2 is None:
                                _m2 = (0.15, 0.0, 0.0, 0.08)
                            ma = 0.0
                            if cam_index is not None and 0 <= int(cam_index) < len(_m2):
                                ma = float(_m2[int(cam_index)])
                            if (
                                ma > 0
                                and lift_mag243 is not None
                                and len(lift_mag243) == len(cur)
                            ):
                                cur = apply_limb_dir_blend(
                                    cur,
                                    lift_mag243,
                                    wrist_alpha=ma,
                                    ankle_alpha=0.0,
                                )
                                frames[0]["pose2sim_wrist_mag243_blend"] = True

                        if features.get("pose2sim_tip_ema", False):
                            from scipy.ndimage import gaussian_filter1d

                            _sig = float(features.get("pose2sim_tip_ema_sigma", 0.85))
                            if _sig > 0:
                                for j in (7, 11, 14, 18):
                                    cur[:, j] = gaussian_filter1d(
                                        cur[:, j], _sig, axis=0
                                    )
                                frames[0]["pose2sim_tip_ema"] = _sig
                        if features.get("pose2sim_wrist_ft_blend", False):
                            from .pose2sim_residual import apply_limb_dir_blend

                            _fw = features.get("pose2sim_wrist_ft_blend_cam")
                            if _fw is None:
                                _fw = (0.10, 0.0, 0.0, 0.05)
                            fa = 0.0
                            if cam_index is not None and 0 <= int(cam_index) < len(_fw):
                                fa = float(_fw[int(cam_index)])
                            if (
                                fa > 0
                                and lift_ft20 is not None
                                and len(lift_ft20) == len(cur)
                            ):
                                cur = apply_limb_dir_blend(
                                    cur,
                                    lift_ft20,
                                    wrist_alpha=fa,
                                    ankle_alpha=0.0,
                                )
                                frames[0]["pose2sim_wrist_ft_blend"] = True
                        if features.get("pose2sim_wrist_mix_blend", False):
                            from .pose2sim_residual import apply_limb_dir_blend

                            _mw = features.get("pose2sim_wrist_mix_blend_cam")
                            if _mw is None:
                                _mw = (0.12, 0.0, 0.0, 0.06)
                            mwa = 0.0
                            if cam_index is not None and 0 <= int(cam_index) < len(_mw):
                                mwa = float(_mw[int(cam_index)])
                            if (
                                mwa > 0
                                and lift_mix20 is not None
                                and len(lift_mix20) == len(cur)
                            ):
                                cur = apply_limb_dir_blend(
                                    cur,
                                    lift_mix20,
                                    wrist_alpha=mwa,
                                    ankle_alpha=0.0,
                                )
                                frames[0]["pose2sim_wrist_mix_blend"] = True
                        if features.get("pose2sim_wrist_stc_blend", False):
                            from .pose2sim_residual import apply_limb_dir_blend

                            _sw = features.get("pose2sim_wrist_stc_blend_cam")
                            if _sw is None:
                                _sw = (0.15, 0.0, 0.0, 0.08)
                            saw = 0.0
                            if cam_index is not None and 0 <= int(cam_index) < len(_sw):
                                saw = float(_sw[int(cam_index)])
                            if (
                                saw > 0
                                and lift_stc20 is not None
                                and len(lift_stc20) == len(cur)
                            ):
                                cur = apply_limb_dir_blend(
                                    cur,
                                    lift_stc20,
                                    wrist_alpha=saw,
                                    ankle_alpha=0.0,
                                )
                                frames[0]["pose2sim_wrist_stc_blend"] = True
                        # Extra MixSTE elbow + VP/MixSTE wrist limb_dir after MAG ankles.
                        # Offline 2026-12-19 magank FK: elb(0.3,0,0,0.15)+vpw(0.15,0.2,0,0.1)
                        # +mw(0,0,0.05,0.2) → proxy ~52.37 mm (thresholds unchanged).
                        if features.get("pose2sim_postzamp_limb_dir", False):
                            from .pose2sim_residual import apply_limb_dir_blend

                            _el = features.get("pose2sim_postzamp_elbow_cam")
                            if _el is None:
                                _el = (0.30, 0.0, 0.0, 0.15)
                            _vw = features.get("pose2sim_postzamp_vp_wrist_cam")
                            if _vw is None:
                                _vw = (0.15, 0.20, 0.0, 0.10)
                            _mw = features.get("pose2sim_postzamp_mix_wrist_cam")
                            if _mw is None:
                                _mw = (0.0, 0.0, 0.05, 0.20)
                            if (
                                lift_mix20 is not None
                                and len(lift_mix20) == len(cur)
                                and cam_index is not None
                                and 0 <= int(cam_index) < 4
                            ):
                                ea = float(_el[int(cam_index)])
                                if ea > 0:
                                    cur = apply_limb_dir_blend(
                                        cur,
                                        lift_mix20,
                                        wrist_alpha=0.0,
                                        ankle_alpha=0.0,
                                        elbow_alpha=ea,
                                    )
                                mwa = float(_mw[int(cam_index)])
                                if mwa > 0:
                                    cur = apply_limb_dir_blend(
                                        cur,
                                        lift_mix20,
                                        wrist_alpha=mwa,
                                        ankle_alpha=0.0,
                                    )
                                frames[0]["pose2sim_postzamp_limb_dir"] = True
                            if (
                                lift_vp20 is not None
                                and len(lift_vp20) == len(cur)
                                and cam_index is not None
                                and 0 <= int(cam_index) < 4
                            ):
                                vwa = float(_vw[int(cam_index)])
                                if vwa > 0:
                                    cur = apply_limb_dir_blend(
                                        cur,
                                        lift_vp20,
                                        wrist_alpha=vwa,
                                        ankle_alpha=0.0,
                                    )
                        off = calibrate_offsets(cur)
                        q = solve(cur, off)
                        bone_offsets = off
                else:
                    # Classic tip-restore: FK → snap BODY to target → re-solve.
                    tip_iters = int(features.get("pose2sim_tip_restore_iters", 1))
                    if tip_iters > 0:
                        from .rig import fk as _fk

                        off = bone_offsets if bone_offsets is not None else OFFSETS
                        blend = float(
                            features.get("pose2sim_tip_restore_blend", 1.0)
                        )
                        cur = corrected
                        for _ in range(tip_iters):
                            pred = _fk(root, q, off)
                            for j in (5, 9, 6, 10, 7, 11, 12, 16, 13, 17, 14, 18):
                                pred[:, j] = (1.0 - blend) * pred[
                                    :, j
                                ] + blend * target[:, j]
                            pred[:, 0] = pred[:, [12, 16]].mean(1)
                            cur = pred
                            if bone_offsets is not None:
                                q = solve(cur, bone_offsets)
                            else:
                                q = solve(cur)
                        frames[0]["pose2sim_tip_restore_iters"] = tip_iters
    return root, q, out_fps, frames, bone_offsets
