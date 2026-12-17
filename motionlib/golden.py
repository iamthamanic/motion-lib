"""Analytic single-actor FK fixtures for interchange and projection tests."""

import shutil
from pathlib import Path

from .core import LIB, frames_video, read, validate, write_motion
from .rig import R, fk, np

names = [
    "Schrittzyklus",
    "Laufschritt",
    "Kniebeuge",
    "Drehung",
    "Arm strecken",
    "Unterarm heben",
    "Gestikulieren",
    "Sprung",
    "Seitkick",
    "Winken",
]


def sample(index):
    t = np.arange(48) / 24
    s = np.sin(np.pi * t * 2)
    k = (1 - np.cos(t * np.pi)) / 2
    a = np.zeros((len(t), 20, 3))
    root = np.zeros((len(t), 3))
    root[:, 1] = 0.93
    a[:, 5, 2] = -73
    a[:, 9, 2] = 73
    if index in (0, 1):
        amp = 25 + index * 17
        for j, side in [(12, 1), (16, -1)]:
            a[:, j, 0] = side * s * amp
            a[:, j + 1, 0] = np.maximum(0, -side * np.cos(np.pi * t * 2)) * (amp * 1.6)
            a[:, j - 7, 1] = s * amp * 0.7
        root[:, 1] += 0.04 * abs(s)
    elif index == 2:
        a[:, [12, 16], 0] = -65 * k[:, None]
        a[:, [13, 17], 0] = 130 * k[:, None]
        a[:, [14, 18], 0] = -65 * k[:, None]
        root[:, 1] -= 0.86 * (1 - np.cos(np.radians(65 * k)))
    elif index == 3:
        a[:, 0, 1] = 180 * k
    elif index == 4:
        a[:, 9, 2] = 73 * (1 - k)
        a[:, 9, 1] = 82 * k
    elif index == 5:
        a[:, 10, 1] = 105 * k
    elif index == 6:
        a[:, 10, 1] = 80 + 20 * s
        a[:, 6, 1] = -75 + 15 * s
        a[:, 1, 1] = 12 * s
    elif index == 7:
        root[:, 1] += 0.48 * np.maximum(0, 1 - ((t - 1) / 0.4) ** 2)
        a[:, 5, 2] += 158 * k
        a[:, 9, 2] -= 158 * k
    elif index == 8:
        a[:, 12, 2] = 94 * k
        a[:, 1, 2] = 19 * k
    else:
        a[:, 5, 2] = 12
        a[:, 6, 2] = 64 + 23 * s
    return root, R.from_euler("xyz", a.reshape(-1, 3), degrees=True).as_quat().reshape(
        len(t), 20, 4
    )


def build(base):
    for i, name in enumerate(names):
        root, q = sample(i)
        path = base / f"{i + 1:012x}"
        path.mkdir(parents=True, exist_ok=True)
        pts = fk(root, q)
        for angle in [45, 90]:
            frames_video(path / f"view{angle}.mp4", pts, 24, np.radians(angle))
        write_motion(
            path,
            name,
            root,
            q,
            24,
            dict(kind="synthetic", fixture=i + 1),
            tags=["Demo"],
        )


def seed():
    import tempfile

    with tempfile.TemporaryDirectory() as t:
        build(Path(t))
        LIB.mkdir(exist_ok=True, parents=True)
        for p in Path(t).iterdir():
            if not (LIB / p.name).exists():
                shutil.copytree(p, LIB / p.name)


def compare(a, b):
    def load(p):
        validate(p)
        m = read(p / "motion.json")
        return fk(np.array(m["root"]), np.array(m["rotations"])), m["fps"]

    x, fx = load(a)
    y, fy = load(b)
    if abs(len(x) / fx - len(y) / fy) > max(1 / fx, 1 / fy) + 0.001:
        raise ValueError("Dauer weicht ab")
    y = y[np.minimum(len(y) - 1, np.rint(np.arange(len(x)) * fy / fx).astype(int))]
    dist = np.linalg.norm((x - x[:, :1]) - (y - y[:, :1]), axis=2) * 1000
    return dict(
        mpjpe_mm=float(dist.mean()),
        p95_mm=float(np.percentile(dist, 95)),
        root_mm=float(np.linalg.norm(x[:, 0] - y[:, 0], axis=1).mean() * 1000),
    )


if __name__ == "__main__":
    build(Path("golden"))
