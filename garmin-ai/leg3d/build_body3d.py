#!/usr/bin/env python3
"""Build docs/body3d-data.js: the upper body (head, neck, trunk, arms, hands)
of the Roll & Stretch figure as real anatomy, plus the joint pivots of the
whole figure.

The legs, pelvis and lumbar spine come from leg3d-data.js; together they make
a full-body anatomy figure. Every part keeps its own mesh so the page can
light up the muscle being worked; the browser skins all parts to the joint
pivots exported here so the figure can bend.

Source data: BodyParts3D, (c) The Database Center for Life Science, CC BY-SA
2.1 JP; this derivative is shared under the same licence.

Usage: python build_body3d.py <dir with FMA*.stl>
"""

from __future__ import annotations

import base64
import json
import struct
import sys
import zlib
from pathlib import Path

import fast_simplification
import numpy as np
import trimesh

from body_segments import MIDLINE
from parts import PARTS
from upper_parts import UPPER_PARTS

FMA_BY_KEY = {key: fid for fid, key, *_ in PARTS}
SEGMENTS = {  # segment: parent
    "pelvis": None, "abdomen": "pelvis", "chest": "abdomen", "neck": "chest", "head": "neck",
    "upperarm": "chest", "forearm": "upperarm", "hand": "forearm", "thigh": "pelvis", "shank": "thigh", "foot": "shank",
}
FACE_BUDGET = 120_000
MIN_FACES, MAX_FACES = 160, 4_500
SKIN_ID, SKIN_FACES = "FMA7163", 64_000

SRC: Path


def load(fid: str) -> np.ndarray:
    return trimesh.load(SRC / f"{fid}.stl", process=False).vertices


def verts(ids) -> np.ndarray:
    return np.vstack([load(i) for i in ids])



def clean_skin(raw: trimesh.Trimesh, mk: dict, pitch: float = 3.0) -> trimesh.Trimesh:
    """The body surface, rebuilt from a solid voxel model of the source skin.

    The source mesh has thousands of thin spike triangles (e.g. between the
    hands and thighs); filling it as a solid, opening away anything thinner
    than ~1 cm and re-meshing gives a clean closed surface. The groin is
    smoothed over (the page draws compression shorts there).
    """
    from scipy import ndimage
    from skimage.measure import marching_cubes

    body = max(raw.split(only_watertight=False), key=lambda p: len(p.faces))
    vox = body.voxelized(pitch).fill()
    grid = ndimage.binary_opening(vox.matrix, iterations=1)
    lab, n = ndimage.label(grid)
    grid = lab == (np.argmax(np.bincount(lab.ravel())[1:]) + 1)
    # Groin: clear the space between the thighs below the pubis, leaving a
    # smooth crotch (it sits under the shorts).
    idx = np.argwhere(grid)
    pts = trimesh.transform_points(idx, vox.transform)
    groin = (np.abs(pts[:, 0]) < 32) & (pts[:, 2] < 785) & (pts[:, 1] < 20)
    grid[tuple(idx[groin].T)] = False
    # Arms: in this pose the hands and forearms touch the hips. Below the
    # armpit, split arm from body with a small gap so they can move apart.
    def dist_lines(p, lines):
        d = np.full(len(p), np.inf)
        for a, b in lines:
            ab = b - a
            t = np.clip(((p - a) @ ab) / (ab @ ab), 0, 1)
            d = np.minimum(d, np.linalg.norm(p - (a + t[:, None] * ab), axis=1))
        return d
    M = np.array([-1, 1, 1])
    arm = [(mk["shoulder"], mk["elbow"]), (mk["elbow"], mk["wrist"]), (mk["wrist"], mk["fingertip"]), (mk["wrist"], mk["palm"])]
    arm = arm + [(a * M, b * M) for a, b in arm]
    trunk = [(mk["hip"], mk["knee"]), (mk["hip"] * M, mk["knee"] * M), (mk["lumbar"], mk["hip"]), (mk["lumbar"], mk["hip"] * M),
             (mk["lumbar"], mk["thorac"]), (mk["thorac"], mk["neck"])]
    idx = np.argwhere(grid)
    pts = trimesh.transform_points(idx, vox.transform)
    low = pts[:, 2] < mk["shoulder"][2] - 100
    is_arm = np.zeros(grid.shape, bool)
    is_body = np.zeros(grid.shape, bool)
    lp = pts[low]
    a_side = dist_lines(lp, arm) < dist_lines(lp, trunk)
    is_arm[tuple(idx[low][a_side].T)] = True
    is_body[tuple(idx[low][~a_side].T)] = True
    near_body = ndimage.binary_dilation(is_body, iterations=2)
    near_arm = ndimage.binary_dilation(is_arm, iterations=2)
    grid[is_arm & near_body] = False
    grid[is_body & near_arm] = False
    vol = ndimage.gaussian_filter(np.pad(grid, 2).astype(np.float32), 1.0)
    verts, faces, _, _ = marching_cubes(vol, 0.5)
    m = trimesh.Trimesh(trimesh.transform_points(verts - 2, vox.transform), faces, process=True)
    m = max(m.split(only_watertight=False), key=lambda p: len(p.faces))
    if m.volume < 0:
        m.invert()
    while len(m.faces) > SKIN_FACES * 1.05:
        v, f = fast_simplification.simplify(m.vertices, m.faces, min(0.7, 1 - SKIN_FACES / len(m.faces)))
        if len(f) >= len(m.faces):
            break
        m = trimesh.Trimesh(v, f, process=True)
    trimesh.smoothing.filter_taubin(m, lamb=0.5, nu=-0.53, iterations=8)
    return m


def main() -> None:
    global SRC
    SRC = Path(sys.argv[1])
    out = Path(__file__).resolve().parents[2] / "docs" / "body3d-data.js"

    femur, tibia, talus = load(FMA_BY_KEY["femur"]), load(FMA_BY_KEY["tibia"]), load(FMA_BY_KEY["talus"])
    calc = load(FMA_BY_KEY["calcaneus"])
    hum, rad, uln = load("FMA23130"), load("FMA23464"), load("FMA23467")
    l1, l5 = load(FMA_BY_KEY["l1"]), load(FMA_BY_KEY["l5"])
    atlas, c7 = load("FMA12519"), load("FMA12525")

    def top_medial(v, depth):
        m = v[:, 2] > v[:, 2].max() - depth
        top = v[m]
        return top[top[:, 0] > np.median(top[:, 0])].mean(axis=0)

    hip = top_medial(femur, 45)
    knee = (femur[femur[:, 2] < femur[:, 2].min() + 15].mean(axis=0) + tibia[tibia[:, 2] > tibia[:, 2].max() - 15].mean(axis=0)) / 2
    ankle = talus[talus[:, 2] > talus[:, 2].max() - 15].mean(axis=0) - [0, 0, 8]
    shoulder = top_medial(hum, 45)
    elbow = hum[hum[:, 2] < hum[:, 2].min() + 20].mean(axis=0)
    wrist = (rad[rad[:, 2] < rad[:, 2].min() + 15].mean(axis=0) + uln[uln[:, 2] < uln[:, 2].min() + 15].mean(axis=0)) / 2
    mc3 = load("FMA24468")
    palm = mc3[mc3[:, 2] < mc3[:, 2].min() + 10].mean(axis=0)
    tip = load("FMA24461")
    fingertip = tip[np.argmin(tip[:, 2])]
    heel = calc[calc[:, 1] > calc[:, 1].max() - 8].mean(axis=0)
    mt = verts([FMA_BY_KEY["mt1"], FMA_BY_KEY["mt5"]])
    ball = mt[mt[:, 1] < mt[:, 1].min() + 25].mean(axis=0)
    toe = load(FMA_BY_KEY["dp1"])
    toetip = toe[np.argmin(toe[:, 1])]
    lumbar = l5[l5[:, 2] < l5[:, 2].min() + 6].mean(axis=0) * [0, 1, 1]
    thorac = l1[l1[:, 2] > l1[:, 2].max() - 6].mean(axis=0) * [0, 1, 1]
    neckp = c7.mean(axis=0) * [0, 1, 1]
    headp = atlas.mean(axis=0) * [0, 1, 1]
    pelvis = hip * [0, 1, 1]

    pivots = {"pelvis": pelvis, "abdomen": lumbar, "chest": thorac, "neck": neckp, "head": headp,
              "upperarm": shoulder, "forearm": elbow, "hand": wrist, "thigh": hip, "shank": knee, "foot": ankle}

    floor_z = float(load(FMA_BY_KEY["calcaneus"])[:, 2].min())
    meshes = []
    for fid, key, seg, kind, en, zh in UPPER_PARTS:
        m = trimesh.load(SRC / f"{fid}.stl", process=True)
        mid = bool(m.bounds[0][0] < -5 and m.bounds[1][0] > 5)  # already spans both sides
        meshes.append((fid, key, seg, kind, en, zh, mid, m))
    weights = np.array([m.area ** 0.75 for *_, m in meshes])
    budgets = np.clip(FACE_BUDGET * weights / weights.sum(), MIN_FACES, MAX_FACES).astype(int)
    lo = np.min([m.bounds[0] for *_, m in meshes], axis=0)
    hi = np.max([m.bounds[1] for *_, m in meshes], axis=0)
    span = float((hi - lo).max())

    blob = bytearray()
    meta = []
    total = 0
    for (fid, key, seg, kind, en, zh, mid, m), budget in zip(meshes, budgets):
        while len(m.faces) > budget * 1.05:  # big cuts in one pass can stall; go in stages
            v, f = fast_simplification.simplify(m.vertices, m.faces, min(0.85, 1 - budget / len(m.faces)))
            if len(f) >= len(m.faces):
                break
            m = trimesh.Trimesh(v, f, process=True)
        m.merge_vertices()
        m.remove_unreferenced_vertices()
        q = np.round((m.vertices - lo) / span * 65535).clip(0, 65535).astype("<u2")
        idx = m.faces.astype("<u2").ravel()
        blob += struct.pack("<II", len(q), len(idx)) + q.tobytes() + idx.tobytes()
        total += len(m.faces)
        meta.append({"key": key, "seg": seg, "kind": kind, "en": en, "zh": zh, "mid": mid})
    segs = [{"name": n, "parent": p, "mid": n in MIDLINE, "pivot": [round(float(x), 2) for x in pivots[n]]}
            for n, p in SEGMENTS.items()]

    marks = {k: [round(float(x), 2) for x in v] for k, v in {
        "hip": hip, "knee": knee, "ankle": ankle, "heel": heel, "ball": ball, "toe": toetip,
        "shoulder": shoulder, "elbow": elbow, "wrist": wrist, "palm": palm, "fingertip": fingertip,
        "lumbar": lumbar, "thorac": thorac, "neck": neckp, "head": headp}.items()}
    sk = clean_skin(trimesh.load(SRC / f"{SKIN_ID}.stl", process=True),
                    {"shoulder": shoulder, "elbow": elbow, "wrist": wrist, "fingertip": fingertip, "palm": palm,
                     "hip": hip, "knee": knee, "lumbar": lumbar, "thorac": thorac, "neck": neckp})
    s_lo, s_span = sk.bounds[0], float((sk.bounds[1] - sk.bounds[0]).max())
    sq = np.round((sk.vertices - s_lo) / s_span * 65535).clip(0, 65535).astype("<u2")
    skin_blob = struct.pack("<II", len(sq), sk.faces.size) + sq.tobytes() + sk.faces.astype("<u2").ravel().tobytes()
    assert len(sq) < 65536
    print(f"skin: {len(sk.faces)} triangles, {len(sq)} vertices")

    data = {"origin": [round(float(x), 2) for x in lo], "span": round(span, 3), "floor": round(floor_z, 2),
            "segments": segs, "marks": marks, "parts": meta, "bin": base64.b64encode(zlib.compress(bytes(blob), 9)).decode(),
            "skin": {"origin": [round(float(x), 2) for x in s_lo], "span": round(s_span, 3),
                     "bin": base64.b64encode(zlib.compress(skin_blob, 9)).decode()}}
    out.write_text(
        "/* Upper body + joints for the Roll & Stretch figure. Built by garmin-ai/leg3d/build_body3d.py from BodyParts3D,\n"
        "   (c) The Database Center for Life Science, CC BY-SA 2.1 JP. */\n"
        "window.__BODY3D = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n")
    print(f"{len(meta)} parts, {total} triangles -> {out} ({out.stat().st_size/1e3:.0f} KB)")
    for k, v in marks.items():
        print(f"  {k:9s} {v}")


if __name__ == "__main__":
    main()
