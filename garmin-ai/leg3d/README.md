# 3D leg model

`docs/leg3d-data.js` is the 3D lower body shown on the Roll & Stretch page. It is
built by `build_leg3d.py` from **BodyParts3D**, © The Database Center for Life
Science, licensed under CC Attribution-Share Alike 2.1 Japan
(https://creativecommons.org/licenses/by-sa/2.1/jp/deed.en). The generated
model is a derivative work and is shared under the same licence.

88 parts (right-leg muscles, tendons and bones, mirrored for the left at runtime, plus the lumbar spine; list in `parts.py`), decimated
from 2.4M to ~131k triangles, quantised to uint16 and deflate-compressed.

Rebuild:

    git clone --depth 1 --filter=blob:none --no-checkout https://github.com/Kevin-Mattheus-Moerman/BodyParts3D
    # check out assets/BodyParts3D_data/stl/<FMA id>.stl for every id in parts.py
    pip install trimesh fast-simplification
    python build_leg3d.py BodyParts3D/assets/BodyParts3D_data/stl

## Whole-body figure

`docs/body3d-data.js` holds the upper body (skull, face, neck, trunk, arms and
hands: 161 bones and muscles listed in `upper_parts.py`), the skin and the
joint pivots of the whole figure. The skin (BodyParts3D FMA7163) is rebuilt
as a solid voxel model and re-meshed, which drops the source mesh's spike
triangles, separates the hands from the hips and smooths the groin (the page
draws shorts there). Together with the legs and pelvis from `leg3d-data.js`
the page builds one skinned anatomy figure: each vertex follows the joints of
its own segment and the neighbouring ones, so muscles bend smoothly when the
figure moves, and the worked muscle glows (also through whatever covers it). With the skin
on, muscles are drawn only inside a see-through window around the worked or
tapped muscle.

    # also check out every FMA id listed in upper_parts.py
    pip install trimesh fast-simplification scipy
    python build_body3d.py BodyParts3D/assets/BodyParts3D_data/stl
