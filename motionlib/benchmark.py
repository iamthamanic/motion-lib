"""Generate an original, clothed synthetic test subject with known projections."""

import subprocess

import cv2
import numpy as np

from .golden import fk, sample


def render(dst, index=9):
    pts = fk(*sample(index))
    proc = subprocess.Popen(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            "640x640",
            "-r",
            "24",
            "-i",
            "-",
            "-vcodec",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(dst),
        ],
        stdin=subprocess.PIPE,
    )
    for xyz in pts:
        a = np.rint(xyz[:, :2] * [280, -280] + [300, 565]).astype(np.int32)
        im = np.full((640, 640, 3), (216, 226, 234), np.uint8)
        skin = (122, 166, 209)
        pants = (78, 62, 47)
        shirt = (128, 99, 36)
        ink = (39, 33, 30)

        def line(i, j, col, width, im=im, a=a):
            cv2.line(im, a[i], a[j], col, width, cv2.LINE_AA)

        def oval(p, r, c, im=im):
            cv2.ellipse(im, tuple(p), r, 0, 0, 360, c, -1, cv2.LINE_AA)

        im[578:] = (160, 167, 174)
        oval(a[0], [52, 36], pants)
        for i, s in [(12, 1), (16, -1)]:
            line(i, i + 1, pants, 46)
            line(i + 1, i + 2, pants, 35)
            oval(a[i + 2] + [7 * s, 10], (26, 12), ink)
        line(2, 3, skin, 33)
        cv2.fillConvexPoly(
            im,
            np.array(
                [a[9] + [-9, -4], a[5] + [9, -4], a[0] + [48, 4], a[0] + [-48, 4]],
                np.int32,
            ),
            shirt,
        )
        for i in [5, 9]:
            line(i, i + 1, shirt, 32)
            line(i + 1, i + 2, skin, 22)
            oval(
                a[i + 2] + np.rint((a[i + 2] - a[i + 1]) * 0.16).astype(int),
                (14, 20),
                skin,
            )
        x, y = a[3]
        oval([x, y - 6], (33, 39), ink)
        oval([x, y + 3], (30, 34), skin)
        oval([x - 3, y - 25], (32, 13), ink)
        for s in [-1, 1]:
            oval([x + s * 12, y], (3, 4), ink)
        cv2.line(im, (x - 7, y + 16), (x + 7, y + 16), ink, 2)
        proc.stdin.write(im.tobytes())
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg")


if __name__ == "__main__":
    render("golden/wave-input.mp4")
