"""One fixed-length FK hierarchy for preview, BVH and glTF."""

import json
import struct

import numpy as np
from scipy.spatial.transform import Rotation as R

N = "Hips Spine Neck Head LeftShoulder LeftArm LeftForeArm LeftHand RightShoulder RightArm RightForeArm RightHand LeftUpLeg LeftLeg LeftFoot LeftToeBase RightUpLeg RightLeg RightFoot RightToeBase".split()
P = [-1, 0, 1, 2, 2, 4, 5, 6, 2, 8, 9, 10, 0, 12, 13, 14, 0, 16, 17, 18]
OFFSETS = np.array(
    [[0, 0, 0], [0, 0.26, 0], [0, 0.28, 0], [0, 0.2, 0]]
    + sum(
        (
            [[0.06 * s, 0, 0], [0.14 * s, 0, 0], [0.30 * s, 0, 0], [0.26 * s, 0, 0]]
            for s in (1, -1)
        ),
        [],
    )
    + sum(
        (
            [[0.105 * s, 0, 0], [0, -0.43, 0], [0, -0.43, 0], [0, -0.07, 0.15]]
            for s in (1, -1)
        ),
        [],
    )
)
children = [[i for i, p in enumerate(P) if p == j] for j in range(len(P))]


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-8)


def calibrate_offsets(points, *, min_frames: int = 8):
    """Scale template bone offsets to the subject's measured bone lengths.

    Rest directions stay on the MotionLib T-pose template (required by solve());
    only lengths are taken from the median |child−parent| over frames. That lets
    FK after solve match triangulated proportions without breaking the local
    rest basis. FORMAT.md allows alternate offsets for a compatible skeleton.
    """
    a = np.asarray(points, float)
    if a.ndim != 3 or a.shape[1] != len(N) or a.shape[0] < min_frames:
        return OFFSETS.copy()
    out = OFFSETS.copy()
    for j, p in enumerate(P):
        if j == 0 or p < 0:
            continue
        lengths = np.linalg.norm(a[:, j] - a[:, p], axis=1)
        ok = np.isfinite(lengths) & (lengths > 1e-4)
        if ok.sum() < max(3, min_frames // 2):
            continue
        template = OFFSETS[j]
        tlen = float(np.linalg.norm(template)) or 1.0
        length = float(np.median(lengths[ok]))
        length = float(np.clip(length, 0.55 * tlen, 1.45 * tlen))
        out[j] = unit(template) * length
    out[0] = 0.0
    return out


def solve(points, offsets=None):
    """Fit directions. Branch joints set their basis using two observed axes."""
    a = np.asarray(points)
    off = OFFSETS if offsets is None else np.asarray(offsets, float)
    local = []
    world = []
    for j, p in enumerate(P):
        parent = world[p] if p >= 0 else R.identity(len(a))
        if j in (0, 2):
            # Bone offsets for Spine/Head sit on local Y. Build the basis so Y is
            # exactly the observed child direction — Gram-Schmidt from the hip /
            # shoulder axis alone leaves a ~10° residual (~35–40 mm on the torso).
            left, right = (12, 16) if j == 0 else (5, 9)
            y = unit(a[:, j + 1] - a[:, j])
            x = unit(a[:, left] - a[:, right])
            x = unit(x - y * np.sum(x * y, axis=-1, keepdims=True))
            z = unit(np.cross(x, y))
            bad = (np.linalg.norm(x, axis=1) < 0.5) | (np.linalg.norm(z, axis=1) < 0.5)
            mat = np.stack([x, y, z], axis=-1)
            mat[bad] = np.eye(3)
            rot = parent.inv() * R.from_matrix(mat)
        elif children[j]:
            k = children[j][0]
            u = unit(off[k])
            v = unit(parent.inv().apply(a[:, k] - a[:, j]))
            q = np.column_stack([np.cross(u, v), 1 + v @ u])
            bad = np.linalg.norm(q, axis=1) < 1e-6
            q[bad] = [*unit(np.cross(u, np.eye(3)[np.argmin(abs(u))])), 0]
            rot = R.from_quat(q)
        else:
            rot = R.identity(len(a))
        world.append(parent * rot)
        local.append(rot.as_quat())
    return np.stack(local, axis=1)


def fk(root, q, offsets=OFFSETS):
    world = []
    pts = []
    off = np.asarray(offsets, float)
    for j, p in enumerate(P):
        rot = R.from_quat(q[:, j])
        world.append(rot if j == 0 else world[p] * rot)
        pts.append(root if j == 0 else pts[p] + world[p].apply(off[j]))
    return np.stack(pts, axis=1)


def bvh(path, root, q, fps):
    order = []
    lines = ["HIERARCHY"]

    def visit(j, d):
        s = "  " * d
        order.append(j)
        lines.extend(
            [
                s + ("ROOT " if not j else "JOINT ") + N[j],
                s + "{",
                s + "  OFFSET " + " ".join(str(x * 100) for x in OFFSETS[j]),
                s
                + "  CHANNELS "
                + ("3 " if j else "6 Xposition Yposition Zposition ")
                + "Zrotation Xrotation Yrotation",
            ]
        )
        for k in children[j]:
            visit(k, d + 1)
        if not children[j]:
            lines.extend(
                [s + "  End Site", s + "  {", s + "    OFFSET 0 2 0", s + "  }"]
            )
        lines.append(s + "}")

    visit(0, 0)
    lines.extend(["MOTION", f"Frames: {len(q)}", f"Frame Time: {1 / fps:.10f}"])
    angles = (
        R.from_quat(q[:, order].reshape(-1, 4))
        .as_euler("ZXY", degrees=True)
        .reshape(len(q), -1)
    )
    with path.open("w") as f:
        f.write("\n".join(lines) + "\n")
        np.savetxt(f, np.column_stack([root * 100, angles]), fmt="%.6f")


def glb(path, root, q, fps):
    data = bytearray()
    views = []
    access = []
    channels = []
    samplers = []

    def add(arr, kind, ctype=5126):
        arr = np.asarray(arr, dtype={5126: "<f4", 5123: "<u2"}[ctype])
        views.append(dict(buffer=0, byteOffset=len(data), byteLength=arr.nbytes))
        data.extend(arr.tobytes())
        data.extend(bytes(-len(data) % 4))
        acc = dict(
            bufferView=len(views) - 1, componentType=ctype, count=len(arr), type=kind
        )
        if kind in ("VEC3", "SCALAR"):
            acc.update(
                min=np.atleast_1d(arr.min(0)).tolist(),
                max=np.atleast_1d(arr.max(0)).tolist(),
            )
        access.append(acc)
        return len(access) - 1

    nodes = []
    rest = []
    verts = []
    joints = []
    for j, p in enumerate(P):
        node = dict(name=N[j], translation=OFFSETS[j].tolist())
        if children[j]:
            node["children"] = children[j]
        nodes.append(node)
        rest.append(OFFSETS[j] + (rest[p] if j else 0))
        if not j:
            continue
        axis = unit(OFFSETS[j])
        width = 0.105 if j == 3 else 0.075 if j < 3 else 0.034
        u = unit(np.cross(axis, np.eye(3)[np.argmin(abs(axis))])) * width
        v = np.cross(axis, u)
        mid = (rest[j] + rest[p]) / 2
        ring = [mid + u, mid + v, mid - u, mid - v]
        for a, b in zip(ring, ring[1:] + ring[:1]):
            verts.extend([rest[p], b, a, rest[j], a, b])
            joints.extend([[p, 0, 0, 0]] * 6)
    ibm = np.tile(np.eye(4), (len(N), 1, 1))
    ibm[:, 3, :3] = -np.array(rest)
    skin = dict(
        joints=list(range(len(N))), inverseBindMatrices=add(ibm, "MAT4"), skeleton=0
    )
    attrs = dict(
        POSITION=add(verts, "VEC3"),
        JOINTS_0=add(joints, "VEC4", 5123),
        WEIGHTS_0=add([[1, 0, 0, 0]] * len(verts), "VEC4"),
    )
    nodes.append(dict(name="MotionLib", skin=0, mesh=0))
    t = add(np.arange(len(q)) / fps, "SCALAR")
    for j in range(-1, len(N)):
        channels.append(
            dict(
                sampler=len(samplers),
                target=dict(
                    node=max(j, 0), path="translation" if j < 0 else "rotation"
                ),
            )
        )
        samplers.append(
            dict(
                input=t,
                output=add(root if j < 0 else q[:, j], "VEC3" if j < 0 else "VEC4"),
            )
        )
    doc = dict(
        asset=dict(version="2.0", generator="MotionLib"),
        scene=0,
        scenes=[dict(nodes=[0, len(N)])],
        nodes=nodes,
        meshes=[dict(primitives=[dict(attributes=attrs)])],
        skins=[skin],
        animations=[dict(name="Motion", channels=channels, samplers=samplers)],
        buffers=[dict(byteLength=len(data))],
        bufferViews=views,
        accessors=access,
    )
    raw = json.dumps(doc).encode()
    raw += b" " * (-len(raw) % 4)
    path.write_bytes(
        struct.pack(
            "<4sIIII", b"glTF", 2, 28 + len(raw) + len(data), len(raw), 0x4E4F534A
        )
        + raw
        + struct.pack("<II", len(data), 0x004E4942)
        + data
    )
