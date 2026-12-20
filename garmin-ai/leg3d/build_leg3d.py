#!/usr/bin/env python3
"""Build docs/leg3d-data.js (the 3D lower body for the Roll & Stretch page) from
BodyParts3D meshes.

Source data: BodyParts3D, (c) The Database Center for Life Science,
licensed under CC Attribution-Share Alike 2.1 Japan. The generated model is
a derivative and is shared under the same licence (see the credit on the
page). STL files come from the GitHub mirror
github.com/Kevin-Mattheus-Moerman/BodyParts3D (assets/BodyParts3D_data/stl).

Each part is decimated to a budget proportional to its surface area, welded
(so the browser can compute smooth normals), quantised to uint16 over the
whole leg's bounding box and packed into one deflate-compressed buffer:

  per part: uint32 vertex count, uint32 index count,
            uint16 xyz * vertices, uint16 indices

Usage: python build_leg3d.py <dir with FMA*.stl> [out.js]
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

from parts import PARTS

FACE_BUDGET = 125_000
MIN_FACES = 500
MAX_FACES = 5_000


def main() -> None:
    src = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parents[2] / "docs" / "leg3d-data.js"
    meshes = []
    for fid, key, group, kind, en, zh in PARTS:
        m = trimesh.load(src / f"{fid}.stl", process=True)
        meshes.append((fid, key, group, kind, en, zh, m))

    weights = np.array([m.area ** 0.75 for *_, m in meshes])
    budgets = np.clip(FACE_BUDGET * weights / weights.sum(), MIN_FACES, MAX_FACES).astype(int)

    lo = np.min([m.bounds[0] for *_, m in meshes], axis=0)
    hi = np.max([m.bounds[1] for *_, m in meshes], axis=0)
    span = (hi - lo).max()

    blob = bytearray()
    meta = []
    total = 0
    for (fid, key, group, kind, en, zh, m), budget in zip(meshes, budgets):
        if len(m.faces) > budget:
            v, f = fast_simplification.simplify(m.vertices, m.faces, 1 - budget / len(m.faces))
            m = trimesh.Trimesh(v, f, process=True)
        m.merge_vertices()
        m.remove_unreferenced_vertices()
        q = np.round((m.vertices - lo) / span * 65535).clip(0, 65535).astype("<u2")
        idx = m.faces.astype("<u2").ravel()
        blob += struct.pack("<II", len(q), len(idx))
        blob += q.tobytes()
        blob += idx.tobytes()
        total += len(m.faces)
        meta.append({"key": key, "fma": fid, "group": group, "kind": kind, "en": en, "zh": zh, "mid": group == "spine"})

    packed = zlib.compress(bytes(blob), 9)
    data = {
        "origin": [round(float(x), 2) for x in lo],
        "span": round(float(span), 3),
        "parts": meta,
        "bin": base64.b64encode(packed).decode(),
    }
    out.write_text(
        "/* 3D leg for Roll & Stretch. Built by garmin-ai/leg3d/build_leg3d.py from BodyParts3D,\n"
        "   (c) The Database Center for Life Science, CC BY-SA 2.1 JP. */\n"
        "window.__LEG3D = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n"
    )
    print(f"{len(meta)} parts, {total} triangles, {len(blob)/1e6:.2f} MB raw, {len(packed)/1e6:.2f} MB deflated -> {out}")


if __name__ == "__main__":
    main()
