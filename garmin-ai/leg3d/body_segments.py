"""Body segments of the posable figure: which leg-model parts (parts.py)
belong to each segment, and which segments sit on the midline. A part's
segment decides which joints it may bend with (see the page's skin weights);
upper-body parts carry their segment in upper_parts.py.
"""

# Leg-model part keys (parts.py) per segment: they ride on these segments
# when the figure moves.
LEG_SEGMENT = {
    "pelvis": ["hip_bone", "sacrum", "glut_max", "glut_med", "glut_min", "piriformis", "tfl", "iliacus", "psoas", "quad_fem", "obt_int", "gem_sup", "gem_inf"],
    "abdomen": ["l1", "l2", "l3", "l4", "l5", "d1", "d2", "d3", "d4", "d5", "ql"],
    "thigh": ["femur", "rect_fem", "vast_lat", "vast_med", "vast_int", "sartorius", "bf_long", "bf_short", "semiten", "semimem",
              "add_long", "add_brev", "add_mag", "gracilis", "pectineus", "it_band"],
    "shank": ["patella", "tibia", "fibula", "gastroc_med", "gastroc_lat", "soleus", "achilles", "plantaris", "popliteus", "tib_post", "fdl", "fhl",
              "tib_ant", "edl", "ehl", "fib_long", "fib_brev", "fib_tert"],
    "foot": ["talus", "calcaneus", "navicular", "cuboid", "cun_med", "cun_int", "cun_lat", "mt1", "mt2", "mt3", "mt4", "mt5",
             "pp1", "dp1", "pp2", "mp2", "dp2", "pp3", "mp3", "dp3", "pp4", "mp4", "dp4", "pp5", "mp5", "dp5", "abd_hal", "fdb", "abd_dm", "edb"],
}
MIDLINE = {"head", "neck", "chest", "abdomen", "pelvis"}
