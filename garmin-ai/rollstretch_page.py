"""Roll & Stretch page: calf guide, foam-roller positions (with the spots to
work), stretches, guided timer routines, suggestions and a session log.

Self-contained (markup, styles, script) like project_page.py, so the rest
of the dashboard stays as it was. Text is bilingual (English / 中文) with a
toggle on the page; sessions are kept in localStorage plus the artifact db
("rollstretch/sessions").
"""

from __future__ import annotations

import json

from leg3d.body_segments import LEG_SEGMENT


def L(en: str, zh: str) -> dict:
    return {"en": en, "zh": zh}


CALF_MUSCLES = [
    {"id": "gastroc", "name": L("Gastrocnemius", "腓腸肌"),
     "text": L("The big, bulging “calf belly” you can see on the back of your lower leg. It crosses both the knee and the ankle. Stand on your toes with your knee straight and it pops out.",
               "小腿後面最明顯、最凸出的「小腿肚」。它同時跨過膝蓋和腳踝。膝蓋伸直、墊腳，就能清楚看到它的位置。")},
    {"id": "soleus", "name": L("Soleus", "比目魚肌"),
     "text": L("Lies underneath the gastrocnemius, so it's harder to feel. It only crosses the ankle, which is why you work it with the knee bent. Long runs, climbs and standing load it a lot.",
               "位在腓腸肌的深層，被腓腸肌蓋住，所以比較難摸到。它只跨過腳踝，所以要把膝蓋彎曲來處理。長跑、爬坡和久站都會讓它負擔很大。")},
    {"id": "achilles", "name": L("Achilles tendon", "跟腱（阿基里斯腱）"),
     "text": L("Not a muscle but the tendon where both calf muscles join and attach to the heel. Go gently here: never press hard or roll directly on it.",
               "不是肌肉，而是連接小腿肌肉與腳跟的肌腱。腓腸肌和比目魚肌往下匯合形成跟腱，再連到腳跟。這裡要輕一點，不要用力壓或直接滾。")},
]

CALF_CARE = [
    L("Don't stay in one position for long. When sitting or standing for a long time, get up and walk or change position so the calves get to move and contract differently.",
      "不要長時間維持同一個姿勢。久坐或久站時，記得起來走動或變換姿勢，讓小腿有不同的活動和收縮。"),
    L("Watch sudden jumps in activity: more running, hiking, long walks or long standing all add load to the calves. Besides massage, give them rest.",
      "注意最近的活動量：突然增加跑步、登山、長時間走路或久站，小腿的負擔都會增加。除了按摩，也要讓小腿休息。"),
    L("Massage and stretch a little every day. Regular care works better than fixing it once it already hurts.",
      "平常就做按摩和伸展，每天簡單做，效果會比很不舒服了才補救還要好。"),
]

ROLL_RULES = [
    L("Slow: about 2–3 cm a second.", "慢慢滾，每秒約 2–3 公分。"),
    L("Sore spot: stop and breathe 20–30 s.", "痠點：停住，呼吸 20–30 秒。"),
    L("Pressure 5–7 out of 10. Never sharp pain.", "力道 10 分中的 5–7 分，不能刺痛。"),
    L("30–90 s per area. Muscles only, not bones or joints.", "每個部位 30–90 秒。只滾肌肉，不滾骨頭或關節。"),
    L("Skip injuries, swelling, numbness and the lower back.", "受傷、腫脹、發麻的地方和下背不要滾。"),
]

# kind: roll | stick | massage | stretch.  area: calves | thighs | hips | back | feet.
# secs: per side.  sides: 1 or 2.
POSITIONS = [
    {"id": "c_kneel", "kind": "massage", "area": "calves", "sports": ["run", "bike"], "secs": 30, "sides": 2,
     "name": L("Kneeling calf release", "跪姿小腿放鬆"),
     "targets": L("Gastrocnemius (calf belly)", "腓腸肌（小腿肚）"),
     "points": [L("Just below the back of the knee", "膝窩下方"), L("Middle of the calf belly", "小腿肚中間"),
                L("Lower calf, where it narrows", "小腿下段變細的地方"), L("Just above the Achilles (gently)", "跟腱上方（輕一點）")],
     "how": [L("Get on all fours. Put the other leg's ankle across the calf you want to work, with the outer ankle bone on the muscle.", "四足跪姿，把另一隻腳的腳踝放到要按摩的小腿上，用外踝對準小腿肌肉。"),
             L("Slowly sit your hips back to add body weight. Build pressure gradually until it's strong but OK.", "屁股慢慢往後坐，利用體重加壓。不要一開始就用最大力，慢慢加到自己可以接受的程度。"),
             L("Don't rub: hold steady pressure for 30 s, then move to the next spot.", "不用揉或動，維持穩定壓力停留 30 秒，再換下一個位置。"),
             L("Work from just below the knee all the way down toward the Achilles.", "從膝窩下方一路往下按到跟腱。")],
     "time": L("30 s per spot, 4 spots per leg", "每個點 30 秒，每腳 4 個點"),
     "avoid": L("Don't press hard on the back of the knee or straight on the Achilles.", "膝窩和跟腱本身不要用力壓。")},
    {"id": "c_soleus", "kind": "massage", "area": "calves", "sports": ["run"], "secs": 30, "sides": 2,
     "name": L("Soleus finger press", "比目魚肌徒手按摩"),
     "targets": L("Soleus (deep calf)", "比目魚肌"),
     "points": [L("Inner edge of the calf belly", "小腿肚內側邊緣"), L("Outer edge of the calf belly", "小腿肚外側邊緣"),
                L("Lower calf, above the Achilles", "小腿下段、跟腱上方")],
     "how": [L("Sit with the knee bent. This shortens the gastrocnemius so you can feel the soleus underneath.", "坐著讓膝蓋自然彎曲，腓腸肌會比較放鬆，比較容易摸到比目魚肌。"),
             L("Find the calf belly, then move your fingers to its inner and outer edges.", "先找到小腿肚（腓腸肌），再往它的內、外側邊緣找。"),
             L("Pinch lightly and pull your toes up and down. Tissue that firms up as the ankle moves is the soleus.", "用手指輕掐，邊來回勾腳，原本柔軟的組織在腳踝動作時變緊實，就是比目魚肌。"),
             L("Press in steadily with your fingertips while slowly pulling toes up, then pointing down, 10 times. Then move to the next spot.", "用指腹穩穩向內施壓，同時腳背慢慢往上勾、再往下踩，每個位置做 10 次後換點。")],
     "time": L("10 ankle pumps per spot (about 30 s), 3 spots per leg", "每個點勾腳 10 次（約 30 秒），每腳 3 個點"),
     "avoid": L("Press with fingertip pads, not nails. Ease off if it tingles.", "用指腹，不要用指甲。有麻的感覺就放輕。")},
    {"id": "c_gstretch", "kind": "stretch", "area": "calves", "sports": ["run", "bike"], "secs": 30, "sides": 2,
     "name": L("Calf stretch, straight knee", "腓腸肌伸展（膝蓋伸直）"),
     "targets": L("Gastrocnemius", "腓腸肌"),
     "points": [L("Felt in the calf belly", "感覺在小腿肚")],
     "how": [L("Hands on the floor, step the leg to stretch back with the knee straight.", "手撐地板，要伸展的那隻腳往後踩，膝蓋伸直。"),
             L("Use the other foot to gently help the heel down toward the floor.", "另一隻腳輕輕輔助，幫助腳跟貼近地板。"),
             L("Hold steady, breathe, no bouncing.", "維持穩定、慢慢呼吸，不要彈震。")],
     "time": L("30 s per leg", "每腳 30 秒"),
     "avoid": L("A stretch, not pain. Back off if the Achilles feels sharp.", "要有拉開感，不是痛。跟腱刺痛就放鬆一點。")},
    {"id": "c_sstretch", "kind": "stretch", "area": "calves", "sports": ["run"], "secs": 30, "sides": 2,
     "name": L("Calf stretch, bent knee", "比目魚肌伸展（膝蓋彎曲）"),
     "targets": L("Soleus", "比目魚肌"),
     "points": [L("Deep in the lower calf, near the Achilles", "小腿深層、靠近跟腱")],
     "how": [L("Same position, but bend the back knee.", "同樣姿勢，但後腳膝蓋彎曲。"),
             L("Let the other foot help the heel toward the floor.", "另一隻腳輕輕輔助腳跟貼近地板。"),
             L("It feels milder than the straight-knee stretch: a deep tightness low in the calf.", "感覺不像腓腸肌伸展那麼明顯，是小腿深層靠近跟腱的地方緊緊的。")],
     "time": L("30 s per leg", "每腳 30 秒"),
     "avoid": L("Keep the heel down; don't force the ankle.", "腳跟往下貼，不要硬壓腳踝。")},

    {"id": "r_calves", "kind": "roll", "area": "calves", "sports": ["run", "bike"], "secs": 60, "sides": 2,
     "name": L("Calves", "小腿"),
     "targets": L("Gastrocnemius and soleus", "腓腸肌、比目魚肌"),
     "points": [L("Middle of the calf belly", "小腿肚中間"), L("Inner side (turn foot out)", "內側（腳尖朝外）"),
                L("Outer side (turn foot in)", "外側（腳尖朝內）"), L("Lower calf above the Achilles", "跟腱上方")],
     "how": [L("Sit with the roller under your calves, hands behind you, and lift your hips.", "坐姿，滾筒放在小腿下，雙手撐在身後，把臀部抬起。"),
             L("Roll slowly from just above the ankle to just below the knee.", "從腳踝上方慢慢滾到膝蓋下方。"),
             L("Turn the foot in and out to reach the sides. Stack the other leg on top for more pressure.", "腳尖往內、往外轉，處理兩側。想加壓就把另一隻腳疊上去。")],
     "time": L("60 s per leg", "每腳 60 秒"),
     "avoid": L("Don't roll the Achilles tendon or behind the knee.", "不要滾跟腱和膝窩。")},
    {"id": "r_quads", "kind": "roll", "area": "thighs", "sports": ["bike", "run"], "secs": 60, "sides": 1,
     "name": L("Quads", "大腿前側"),
     "targets": L("Quadriceps (your main pedalling muscle)", "股四頭肌（踩踏主力）"),
     "points": [L("Middle of the front thigh", "大腿前側中間"), L("Outer-front thigh", "大腿前外側"),
                L("Inner-front, above the knee (teardrop)", "膝蓋上方內側（水滴肌）"), L("Just below the hip crease", "鼠蹊（大腿根部）下方")],
     "how": [L("Lie face down on your forearms with the roller under your thighs.", "趴姿用前臂撐地，滾筒放在大腿前側下。"),
             L("Roll from just below the hip to just above the kneecap.", "從髖部下方滾到膝蓋上方。"),
             L("Turn slightly in and out to reach the inner and outer parts. One leg at a time for more pressure.", "身體稍微往內、往外轉處理兩側。單腳做可以加壓。")],
     "time": L("60 s (both legs) or 45 s per leg", "雙腳 60 秒，或每腳 45 秒"),
     "avoid": L("Stop before the kneecap.", "不要滾到膝蓋骨。")},
    {"id": "r_outer", "kind": "roll", "area": "thighs", "sports": ["bike", "run"], "secs": 45, "sides": 2,
     "name": L("Outer thigh", "大腿外側"),
     "targets": L("Outer quad and TFL, beside the IT band", "股外側肌、闊筋膜張肌（髂脛束旁）"),
     "points": [L("Front-outer hip, just below the hip bone (TFL)", "髖骨前外側下方（闊筋膜張肌）"), L("Outer thigh, slightly toward the front", "大腿外側偏前"),
                L("Middle of the outer thigh", "大腿外側中段")],
     "how": [L("Lie on your side on a forearm, roller under the outer thigh.", "側躺用前臂撐地，滾筒放在大腿外側下。"),
             L("Cross the top leg over and put that foot on the floor to control how much weight goes on the roller.", "上面那隻腳跨到前面踩地，用來控制壓在滾筒上的重量。"),
             L("Roll slowly between hip and knee, tilting slightly forward onto the front-outer muscle.", "在髖部和膝蓋之間慢慢滾，身體稍微往前轉，壓到前外側的肌肉。")],
     "time": L("45 s per leg", "每腳 45 秒"),
     "avoid": L("The IT band itself is a tough band that doesn't “release”; working the muscles beside it helps more and hurts less. Skip the hip bone and the side of the knee.", "髂脛束本身是很硬的筋膜，滾不鬆；處理旁邊的肌肉比較有效也比較不痛。不要滾髖骨和膝蓋外側。")},
    {"id": "r_hams", "kind": "roll", "area": "thighs", "sports": ["run", "bike"], "secs": 60, "sides": 1,
     "name": L("Hamstrings", "大腿後側"),
     "targets": L("Hamstrings", "膕旁肌（腿後肌群）"),
     "points": [L("Just below the sit bone", "坐骨下方"), L("Middle of the back of the thigh", "大腿後側中間"),
                L("Inner and outer sides (turn leg)", "內、外側（轉動腿）")],
     "how": [L("Sit with the roller under the back of your thighs, hands behind you, hips lifted.", "坐姿，滾筒放在大腿後側下，雙手撐地、臀部抬起。"),
             L("Roll from just below the sit bones to just above the knee.", "從坐骨下方滾到膝蓋上方。"),
             L("Cross one leg over the other for more pressure, and rotate to reach the sides.", "把一隻腳疊上去加壓，轉動腿處理兩側。")],
     "time": L("60 s (both) or 45 s per leg", "雙腳 60 秒，或每腳 45 秒"),
     "avoid": L("Don't roll behind the knee.", "不要滾膝窩。")},
    {"id": "r_glutes", "kind": "roll", "area": "hips", "sports": ["bike", "run"], "secs": 60, "sides": 2,
     "name": L("Glutes (figure-4)", "臀部（翹腳式）"),
     "targets": L("Glutes and piriformis (deep hip)", "臀大肌、梨狀肌（臀部深層）"),
     "points": [L("Centre of the buttock", "臀部中間"), L("Outer upper buttock, behind the hip bone", "臀部外上方、髖骨後面"),
                L("Deep spot between sit bone and outer hip (piriformis)", "坐骨和臀部外側之間的深層點（梨狀肌）")],
     "how": [L("Sit on the roller with hands behind you. Cross one ankle over the other knee (a figure 4).", "坐在滾筒上，雙手撐地，一隻腳的腳踝放到另一隻腳的膝蓋上（翹腳 4 字）。"),
             L("Lean toward the side of the crossed leg.", "身體往翹起那隻腳的那一側傾。"),
             L("Make small rolls, then hold on any tender spot.", "小範圍滾動，找到痠點就停留。")],
     "time": L("60 s per side", "每邊 60 秒"),
     "avoid": L("If you feel numbness or a zing down the leg, you're on a nerve: move a little.", "如果有麻或電到往下腿竄的感覺，是壓到神經，換個位置。")},
    {"id": "r_hipflex", "kind": "roll", "area": "hips", "sports": ["bike"], "secs": 45, "sides": 2,
     "name": L("Hip flexors", "髖屈肌"),
     "targets": L("Hip flexors (tight from hours bent on the bike)", "髖屈肌（騎車久坐彎曲容易緊）"),
     "points": [L("Just below and inside the front hip bone", "髖骨前方的下內側"), L("Top of the front thigh, near the crease", "大腿最上方、靠近鼠蹊")],
     "how": [L("Lie face down on your forearms with the roller just below the front of one hip.", "趴姿前臂撐地，滾筒放在一側髖骨前方下方。"),
             L("Bend the other leg out to the side to take some weight off.", "另一隻腳往旁邊彎曲，分擔一些重量。"),
             L("Hold still and breathe, then make tiny movements up and down.", "先停住慢慢呼吸，再做很小的上下移動。")],
     "time": L("30–45 s per side", "每邊 30–45 秒"),
     "avoid": L("Stay off the hip bone and the belly. Stop if you feel a pulse or tingling.", "不要壓在髖骨和肚子上。感覺到脈搏跳動或麻就停止。")},
    {"id": "r_adductor", "kind": "roll", "area": "thighs", "sports": ["bike", "run"], "secs": 45, "sides": 2,
     "name": L("Inner thigh", "大腿內側"),
     "targets": L("Adductors (groin muscles)", "內收肌群"),
     "points": [L("Middle of the inner thigh", "大腿內側中段"), L("Upper inner thigh (gently)", "大腿內側上段（輕一點）")],
     "how": [L("Lie face down on your forearms. Bend one leg out to the side and rest the inner thigh on the roller.", "趴姿前臂撐地，一隻腳往旁邊彎曲，大腿內側放在滾筒上。"),
             L("Roll from near the knee toward the groin, shifting your weight sideways.", "身體左右移動，從膝蓋附近滾到靠近鼠蹊。")],
     "time": L("45 s per leg", "每腳 45 秒"),
     "avoid": L("Go gently near the groin.", "靠近鼠蹊的地方要輕。")},
    {"id": "r_upperback", "kind": "roll", "area": "back", "sports": ["bike", "run"], "secs": 60, "sides": 1,
     "name": L("Upper back", "上背"),
     "targets": L("Upper back muscles (stiff from a hunched riding position)", "上背肌群（騎車駝背容易僵硬）"),
     "points": [L("Between the shoulder blades", "兩側肩胛骨之間"), L("Top of the shoulder blades", "肩胛骨上緣"),
                L("Mid back, just below the shoulder blades", "肩胛骨下方的中背")],
     "how": [L("Lie on your back with the roller under your shoulder blades, hands behind your head, knees bent.", "仰躺，滾筒放在肩胛骨下方，雙手放在頭後、膝蓋彎曲。"),
             L("Lift your hips and roll slowly from mid back up to the top of the shoulder blades.", "抬起臀部，從中背慢慢滾到肩胛骨上緣。"),
             L("Pause on a stiff spot and gently arch back over the roller.", "停在僵硬的地方，身體輕輕往後仰、靠在滾筒上伸展。")],
     "time": L("60 s", "60 秒"),
     "avoid": L("Stop above the lower ribs: don't roll the lower back or the neck.", "滾到下肋骨就停，不要滾下背和脖子。")},
    {"id": "r_feet", "kind": "roll", "area": "feet", "sports": ["run"], "secs": 45, "sides": 2,
     "name": L("Feet (ball)", "腳底（按摩球）"),
     "targets": L("Arch and sole of the foot", "足弓、腳底"),
     "points": [L("Middle of the arch", "足弓中間"), L("Just in front of the heel", "腳跟前方"), L("Ball of the foot", "前腳掌")],
     "how": [L("Stand and put one foot on a massage or tennis ball.", "站著，一隻腳踩在按摩球或網球上。"),
             L("Roll slowly from the heel to the toes, pausing on tender spots.", "從腳跟慢慢滾到腳趾，痠的地方停留。")],
     "time": L("45 s per foot", "每腳 45 秒"),
     "avoid": L("Don't press hard on the heel bone itself.", "不要用力壓腳跟骨頭。")},
    {"id": "s_stick_quads", "kind": "stick", "area": "thighs", "sports": ["bike", "run"], "secs": 45, "sides": 2,
     "name": L("Stick: quads", "按摩棒：大腿前側"),
     "targets": L("Quadriceps", "股四頭肌"),
     "points": [L("Middle of the front thigh", "大腿前側中間"), L("Outer-front thigh", "大腿前外側"), L("Just above the knee", "膝蓋上方")],
     "how": [L("Sit on a chair or bench, foot flat, and hold the stick by both handles.", "坐在椅子或板凳上，腳踩地，雙手握住按摩棒兩端。"),
             L("Roll it slowly from just above the knee up to the hip and back, pressing in with your arms.", "從膝蓋上方慢慢滾到髖部再回來，用手臂往下壓。"),
             L("Stop on a tender spot for a few slow breaths.", "痠的地方停下來，慢慢呼吸幾次。")],
     "time": L("45 s per leg", "每腳 45 秒"),
     "avoid": L("Stop before the kneecap.", "不要滾到膝蓋骨。")},
    {"id": "s_stick_calves", "kind": "stick", "area": "calves", "sports": ["run", "bike"], "secs": 45, "sides": 2,
     "name": L("Stick: calves", "按摩棒：小腿"),
     "targets": L("Gastrocnemius and soleus", "腓腸肌、比目魚肌"),
     "points": [L("Middle of the calf belly", "小腿肚中間"), L("Inner and outer sides", "內、外側"), L("Lower calf above the Achilles", "跟腱上方")],
     "how": [L("Sit with the foot forward and the knee a little bent so the calf is relaxed.", "坐著，腳往前放、膝蓋微彎，讓小腿放鬆。"),
             L("Hold both handles and roll from above the ankle to below the knee.", "雙手握住兩端，從腳踝上方滾到膝蓋下方。"),
             L("Angle the stick to reach the inner and outer edges.", "斜著滾，處理內側和外側。")],
     "time": L("45 s per leg", "每腳 45 秒"),
     "avoid": L("Don't roll the Achilles tendon or behind the knee.", "不要滾跟腱和膝窩。")},
]

ROUTINES = [
    {"id": "after_ride", "name": L("After a ride", "騎車後"), "sport": "bike",
     "steps": [["r_quads", "", 60], ["r_outer", "L", 45], ["r_outer", "R", 45], ["r_glutes", "L", 60], ["r_glutes", "R", 60],
               ["r_hipflex", "L", 45], ["r_hipflex", "R", 45], ["r_upperback", "", 60]]},
    {"id": "after_run", "name": L("After a run", "跑步後"), "sport": "run",
     "steps": [["r_calves", "L", 60], ["r_calves", "R", 60], ["r_hams", "", 60], ["r_feet", "L", 45], ["r_feet", "R", 45],
               ["c_gstretch", "L", 30], ["c_gstretch", "R", 30], ["c_sstretch", "L", 30], ["c_sstretch", "R", 30]]},
    {"id": "calf_care", "name": L("Full calf care", "小腿完整放鬆"), "sport": "",
     "steps": [["c_kneel", "L", 30, 0], ["c_kneel", "L", 30, 1], ["c_kneel", "L", 30, 2], ["c_kneel", "L", 30, 3],
               ["c_kneel", "R", 30, 0], ["c_kneel", "R", 30, 1], ["c_kneel", "R", 30, 2], ["c_kneel", "R", 30, 3],
               ["c_soleus", "L", 30, 0], ["c_soleus", "L", 30, 1], ["c_soleus", "L", 30, 2],
               ["c_soleus", "R", 30, 0], ["c_soleus", "R", 30, 1], ["c_soleus", "R", 30, 2],
               ["c_gstretch", "L", 30], ["c_gstretch", "R", 30], ["c_sstretch", "L", 30], ["c_sstretch", "R", 30]]},
    {"id": "quick", "name": L("Quick 5 minutes", "快速 5 分鐘"), "sport": "",
     "steps": [["r_calves", "L", 45], ["r_calves", "R", 45], ["r_quads", "", 60], ["r_glutes", "L", 45], ["r_glutes", "R", 45], ["r_upperback", "", 60]]},
]

# What each part of the 3D model does (shown when it's tapped). Parts not
# listed fall back to their group's text.
PART_INFO = {
    "gastroc": L("Your main calf muscle. Points the foot and pushes you off the ground, and also helps bend the knee. Works hard in running, hills and out-of-the-saddle climbing.",
                 "小腿最主要的肌肉。負責踮腳、推蹬，也協助彎曲膝蓋。跑步、爬坡、站起來騎車時用很多。"),
    "soleus": L("Deep calf muscle under the gastrocnemius. Only crosses the ankle, so it keeps working through long walks, runs and rides. Often the \u201ctight deep calf\u201d.",
                "腓腸肌下面的深層小腿肌。只跨過腳踝，長時間走路、跑步、騎車都一直在用，常是「深層緊緊的」那種小腿痠。"),
    "achilles": L("The tendon joining both calf muscles to the heel. Strong but slow to heal: treat it gently, never roll it hard.",
                  "連接小腿兩塊肌肉和腳跟的肌腱。很強壯但受傷好得慢，要溫和對待，不要用力滾。"),
    "plantaris": L("A small thin muscle with a very long tendon running beside the Achilles. Helps the gastrocnemius a little.", "細小的肌肉，肌腱很長，沿著跟腱旁邊。稍微協助腓腸肌。"),
    "popliteus": L("Small deep muscle behind the knee that \u201cunlocks\u201d a straight knee so it can bend.", "膝窩深層的小肌肉，負責把伸直鎖住的膝蓋「解鎖」開始彎曲。"),
    "tib_post": L("Deep calf muscle that holds up the arch of the foot. Gets tired on long runs.", "小腿深層的肌肉，撐住足弓。長跑容易疲勞。"),
    "fdl": L("Curls the four small toes and helps push off.", "彎曲四根小腳趾，協助推蹬。"),
    "fhl": L("Curls the big toe; important in the final push-off when running.", "彎曲大拇趾，跑步最後推蹬很重要。"),
    "tib_ant": L("The shin muscle. Lifts the foot and toes up; sore here is where shin splints often show up.", "脛前肌，負責勾腳。前脛痛（脛前疼痛）常出現在這裡。"),
    "edl": L("Lifts the four small toes; runs down the front of the shin.", "抬起四根小腳趾，沿著小腿前側。"),
    "ehl": L("Lifts the big toe.", "抬起大拇趾。"),
    "fib": L("Outer shin muscles. Turn the sole outward and keep the ankle stable on uneven ground.", "小腿外側的肌肉，讓腳底往外翻、在不平的路面穩定腳踝。"),
    "rect_fem": L("The only quad that crosses both hip and knee: lifts the thigh and straightens the knee. Often tight from hours on the bike.", "唯一同時跨過髖和膝的股四頭肌：抬大腿、伸直膝蓋。長時間騎車常會很緊。"),
    "vast_lat": L("The biggest quad, on the outer thigh. A major source of pedalling power.", "最大的股四頭肌，在大腿外側。踩踏力量的主要來源。"),
    "vast_med": L("The \u201cteardrop\u201d above the inner knee. Helps the kneecap track straight.", "膝蓋上方內側的「水滴肌」，幫助髕骨正確滑動。"),
    "vast_int": L("Deep quad lying under the rectus femoris; straightens the knee.", "在股直肌下方的深層股四頭肌，伸直膝蓋。"),
    "sartorius": L("The longest muscle in the body, running diagonally across the thigh from hip to inner knee.", "人體最長的肌肉，從髖部斜斜穿過大腿到膝蓋內側。"),
    "hams": L("Hamstrings: bend the knee and drive the hip back. They pull through the bottom of the pedal stroke and every running stride.", "腿後肌群：彎曲膝蓋、把髖往後推。踩踏下死點往後拉、跑步每一步都會用到。"),
    "inner": L("Inner-thigh muscles: pull the leg inward and keep the pelvis and knee stable.", "大腿內側肌群：把腿往內收，穩定骨盆和膝蓋。"),
    "glut_max": L("Your biggest muscle. Drives the hip back for power on climbs, sprints and running uphill.", "人體最大的肌肉。爬坡、衝刺、上坡跑時把髖往後推出力。"),
    "glut_med": L("Side of the hip. Keeps the pelvis level when you stand on one leg, so it works with every running step.", "髖部外側。單腳站立時讓骨盆保持水平，跑步每一步都在用。"),
    "glut_min": L("Deepest glute, under the gluteus medius; helps keep the pelvis level.", "最深層的臀肌，在臀中肌下面，協助維持骨盆水平。"),
    "piriformis": L("Deep hip rotator. When tight it can press on the sciatic nerve and cause buttock or leg tingling.", "臀部深層的旋轉肌。太緊可能壓到坐骨神經，造成臀部或腿麻。"),
    "tfl": L("Small muscle at the front-outer hip that pulls on the IT band. Often tight in cyclists.", "髖部前外側的小肌肉，會拉緊髂脛束。自行車手常很緊。"),
    "it_band": L("A thick band of connective tissue from hip to knee, not a muscle. It doesn't \u201crelease\u201d by rolling; work the muscles next to it instead.", "從髖部到膝蓋的一條厚筋膜，不是肌肉。滾不鬆，應該處理它旁邊的肌肉。"),
    "hipflex": L("Hip flexors: lift the thigh. They stay shortened when you sit or ride, so they often feel tight.", "髖屈肌：抬起大腿。坐著或騎車時一直處在縮短的狀態，所以常常很緊。"),
    "deeprot": L("Small deep hip rotators under the glutes that stabilise the hip joint.", "臀肌下方的深層小旋轉肌，穩定髖關節。"),
    "foot": L("Small muscles of the sole that support the arch and help push off.", "腳底的小肌肉，撐住足弓、協助推蹬。"),
    "edb": L("Small muscle on top of the foot that helps lift the toes.", "腳背上的小肌肉，協助抬起腳趾。"),
    "bone": L("Bone (shown for reference: don't roll or press on bones).", "骨頭（作為參考，不要滾或按壓骨頭）。"),
}
PART_INFO_KEY = {
    "gastroc_med": "gastroc", "gastroc_lat": "gastroc", "fib_long": "fib", "fib_brev": "fib", "fib_tert": "fib",
    "bf_long": "hams", "bf_short": "hams", "semiten": "hams", "semimem": "hams",
    "add_long": "inner", "add_brev": "inner", "add_mag": "inner", "gracilis": "inner", "pectineus": "inner",
    "iliacus": "hipflex", "psoas": "hipflex", "quad_fem": "deeprot", "obt_int": "deeprot", "gem_sup": "deeprot", "gem_inf": "deeprot",
    "abd_hal": "foot", "fdb": "foot", "abd_dm": "foot",
}

# 3D view for each position: the parts it works and where its numbered
# points sit ([part keys, 0-1 along the parts' length, side]). Leg parts run
# top (0) to bottom (1); foot parts heel (0) to toes (1).
POS_3D = {
    "c_kneel": {"parts": ["gastroc_med", "gastroc_lat"], "focus": "calf",
                "points": [[["gastroc_med", "gastroc_lat"], .14, "back"], [["gastroc_med", "gastroc_lat"], .45, "back"],
                           [["soleus"], .72, "back"], [["achilles"], .3, "back"]]},
    "c_soleus": {"parts": ["soleus"], "focus": "calf",
                 "points": [[["soleus"], .5, "in"], [["soleus"], .5, "out"], [["soleus"], .82, "back"]]},
    "c_gstretch": {"parts": ["gastroc_med", "gastroc_lat"], "focus": "calf", "points": [[["gastroc_med", "gastroc_lat"], .42, "back"]]},
    "c_sstretch": {"parts": ["soleus", "achilles"], "focus": "calf", "points": [[["soleus"], .85, "back"]]},
    "r_calves": {"parts": ["gastroc_med", "gastroc_lat", "soleus"], "focus": "calf",
                 "points": [[["gastroc_med", "gastroc_lat"], .45, "back"], [["gastroc_med"], .45, "in"],
                            [["gastroc_lat"], .45, "out"], [["soleus"], .8, "back"]]},
    "r_quads": {"parts": ["rect_fem", "vast_lat", "vast_med", "vast_int"], "focus": "thigh",
                "points": [[["rect_fem"], .5, "front"], [["vast_lat"], .5, "out"], [["vast_med"], .82, "front"], [["rect_fem"], .08, "front"]]},
    "r_outer": {"parts": ["tfl", "vast_lat", "it_band"], "focus": "thigh",
                "points": [[["tfl"], .5, "out"], [["vast_lat"], .38, "out"], [["it_band"], .62, "out"]]},
    "r_hams": {"parts": ["bf_long", "bf_short", "semiten", "semimem"], "focus": "thigh",
               "points": [[["bf_long", "semiten"], .1, "back"], [["bf_long", "semimem", "semiten"], .5, "back"], [["bf_long"], .55, "out"]]},
    "r_glutes": {"parts": ["glut_max", "glut_med", "piriformis"], "focus": "hip",
                 "points": [[["glut_max"], .5, "back"], [["glut_med"], .35, "out"], [["piriformis"], .5, "back"]]},
    "r_hipflex": {"parts": ["iliacus", "psoas", "rect_fem"], "focus": "hip",
                  "points": [[["iliacus"], .85, "front"], [["rect_fem"], .06, "front"]]},
    "r_adductor": {"parts": ["add_long", "add_brev", "add_mag", "gracilis"], "focus": "thigh",
                   "points": [[["add_mag", "gracilis"], .5, "in"], [["add_long", "gracilis"], .25, "in"]]},
    "r_feet": {"parts": ["abd_hal", "fdb", "abd_dm"], "focus": "foot",
               "points": [[["fdb", "abd_hal"], .5, "down"], [["fdb"], .12, "down"], [["fdb", "abd_hal", "abd_dm"], .9, "down"]]},
}
CALF_3D = {"gastroc": ["gastroc_med", "gastroc_lat"], "soleus": ["soleus"], "achilles": ["achilles"]}

PAGE_HTML = """
  <section class="page" id="page-rollstretch" hidden>
  <div class="rs-head"><h2 id="rs-title">Roll &amp; Stretch</h2>
    <div class="rs-lang" role="group" aria-label="Language"><button type="button" data-rs-lang="en">EN</button><button type="button" data-rs-lang="zh">中文</button></div>
  </div>
  <p class="muted rs-lede" id="rs-lede"></p>
  <div id="rs-player"></div>
  <div class="rs-card rs-3d" id="rs-3d">
    <div class="rs-3d-head"><h3 id="rs3d-title">3D demo</h3><span class="rs-3d-hint" id="rs3d-hint"></span></div>
    <div class="rs-3d-stage" id="rs3d-stage"><div class="rs-3d-loading" id="rs3d-loading">Loading 3D model…</div></div>
    <div class="rs-3d-demos" id="rs3d-demos"></div>
    <div class="rs-3d-bar" id="rs3d-bar"></div>
    <div class="rs-3d-info" id="rs3d-info"></div>
    <p class="rs-3d-credit" id="rs3d-credit">3D model: BodyParts3D, © The Database Center for Life Science, CC BY-SA 2.1 JP.</p>
  </div>
  <div id="rs-body"></div>
  <p class="muted" style="margin:16px 4px 0" id="rs-foot"></p>
  </section>
"""

PAGE_CSS = """
  /* ---- Roll & Stretch ---- */
  .rs-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  .rs-lang { display: inline-flex; background: var(--fill); border-radius: 999px; padding: 3px; }
  .rs-lang button { font: inherit; font-size: 13px; font-weight: 650; border: 0; border-radius: 999px; padding: 5px 12px; background: transparent; color: var(--text-secondary); cursor: pointer; }
  .rs-lang button.active { background: var(--accent); color: var(--on-accent); }
  .rs-lede { margin: -4px 2px 14px; font-size: 13.5px; }
  .rs-card { position: relative; background: var(--glass-sheen), var(--glass-fill); border-radius: var(--radius-card); padding: 18px 20px; margin-bottom: 14px; box-shadow: var(--glass-rim), var(--glass-shadow); }
  .rs-card h3 { margin: 0 0 6px; font-size: 18px; }
  .rs-sub { margin: 0 0 12px; font-size: 13px; color: var(--text-secondary); line-height: 1.5; }
  .rs-btn { font: inherit; font-size: 14px; font-weight: 650; border: 0; border-radius: 999px; padding: 9px 16px; cursor: pointer; background: var(--accent); color: var(--on-accent); }
  .rs-btn.ghost { background: var(--fill); color: var(--text-primary); }
  .rs-btn.small { font-size: 12.5px; padding: 6px 12px; }
  .rs-row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .rs-routines { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 10px; }
  .rs-routine { background: var(--inset-fill); border-radius: var(--r-tile); padding: 12px 14px; display: flex; flex-direction: column; gap: 6px; }
  .rs-routine b { font-size: 15px; }
  .rs-routine span { font-size: 12.5px; color: var(--text-secondary); }
  .rs-routine.suggested { box-shadow: inset 0 0 0 2px var(--accent); }
  .rs-why { font-size: 12px; color: var(--accent); font-weight: 650; }
  .rs-chips { display: flex; gap: 6px; overflow-x: auto; padding: 2px 2px 10px; margin: 0 -2px 4px; scrollbar-width: none; }
  .rs-chips::-webkit-scrollbar { display: none; }
  .rs-chips button { flex: none; font: inherit; font-size: 13px; font-weight: 600; padding: 6px 13px; border-radius: 999px; border: 0; background: var(--fill); color: var(--text-secondary); cursor: pointer; }
  .rs-chips button.active { background: var(--accent); color: var(--on-accent); }
  .rs-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 14px; }
  .rs-pos { background: var(--glass-sheen), var(--glass-fill); border-radius: var(--radius-card); box-shadow: var(--glass-rim), var(--glass-shadow); overflow: hidden; display: flex; flex-direction: column; }
  .rs-pos-body { padding: 14px 16px 16px; display: flex; flex-direction: column; gap: 8px; flex: 1; }
  .rs-pos-body h4 { margin: 0; font-size: 16.5px; }
  .rs-kind { display: inline-block; font-size: 10.5px; font-weight: 750; letter-spacing: .04em; text-transform: uppercase; padding: 2px 8px; border-radius: 999px; margin-right: 6px; vertical-align: 2px; }
  .rs-kind.roll { background: color-mix(in srgb, var(--accent) 16%, transparent); color: var(--accent); }
  .rs-kind.massage { background: color-mix(in srgb, #bf5af2 18%, transparent); color: #bf5af2; }
  .rs-kind.stick { background: color-mix(in srgb, #0a84ff 16%, transparent); color: #0a84ff; }
  .rs-kind.stretch { background: color-mix(in srgb, #30d158 18%, transparent); color: #1f9d45; }
  .rs-target { font-size: 13px; color: var(--text-secondary); }
  .rs-label { font-size: 11.5px; font-weight: 700; letter-spacing: .03em; text-transform: uppercase; color: var(--text-secondary); margin-top: 4px; }
  .rs-points { display: flex; flex-wrap: wrap; gap: 6px; }
  .rs-points span { font-size: 12.5px; padding: 4px 10px; border-radius: 999px; background: var(--fill); }
  .rs-points span i { font-style: normal; font-weight: 700; color: var(--accent); margin-right: 4px; }
  .rs-steps { margin: 0; padding-left: 20px; font-size: 13.5px; line-height: 1.5; }
  .rs-steps li + li { margin-top: 4px; }
  .rs-time { font-size: 13px; font-weight: 650; }
  .rs-avoid { font-size: 12.5px; line-height: 1.45; color: #ff6a3d; }
  .rs-pos-actions { display: flex; gap: 8px; margin-top: auto; padding-top: 6px; }
  .rs-3d { padding-bottom: 12px; }
  .rs-3d-head { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
  .rs-3d-hint { font-size: 12px; color: var(--text-secondary); }
  .rs-3d-stage { position: relative; height: clamp(340px, 58vh, 600px); margin: 8px -8px 0; border-radius: var(--r-card); overflow: hidden;
    background: radial-gradient(120% 90% at 50% 35%, color-mix(in srgb, var(--accent) 7%, var(--inset-fill)) 0%, var(--inset-fill) 60%); }
  .rs-3d-stage canvas { display: block; width: 100% !important; height: 100% !important; touch-action: pan-y; cursor: grab; }
  .rs-3d-stage canvas:active { cursor: grabbing; }
  .rs-3d-cap { position: absolute; left: 10px; right: 10px; top: 10px; padding: 8px 10px 8px 14px; border-radius: var(--r-tile); pointer-events: none; display: flex; align-items: center; gap: 4px 12px; flex-wrap: wrap;
    background: color-mix(in srgb, var(--inset-fill) 82%, transparent); backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px); box-shadow: 0 4px 18px rgba(0,0,0,.18); }
  .rs-3d-cap[hidden] { display: none; }
  .rs-3d-cap b { flex: 1 1 180px; font-size: 14.5px; line-height: 1.3; color: var(--text-primary); }
  .rs-3d-cap span { order: 3; flex-basis: 100%; font-size: 10.5px; color: var(--text-secondary); }
  .rs-3d-tag { position: absolute; z-index: 2; transform: translate(34px, -125%); pointer-events: none; padding: 5px 10px 6px; border-radius: var(--r-inner);
    background: rgba(20,16,12,.78); color: #fff; box-shadow: 0 3px 12px rgba(0,0,0,.25); white-space: nowrap; max-width: 62%; overflow: hidden; text-overflow: ellipsis; }
  .rs-3d-tag::before { content: ''; position: absolute; left: -34px; bottom: -10px; width: 36px; height: 2px; background: #ffb020; transform: rotate(-16deg); transform-origin: left center; }
  .rs-3d-tag[hidden] { display: none; }
  .rs-3d-tag small { display: block; font-size: 10px; font-weight: 700; letter-spacing: .04em; text-transform: uppercase; color: #ffb020; }
  .rs-3d-tag b { display: block; font-size: 13px; font-weight: 650; overflow: hidden; text-overflow: ellipsis; }
  .rs-3d-cap-row { display: flex; gap: 6px; pointer-events: auto; }
  .rs-3d-cap-row button.rs3-b { font: inherit; font-size: 12.5px; font-weight: 650; border: 0; border-radius: 999px; padding: 6px 12px; background: var(--fill); color: var(--text-primary); cursor: pointer; box-shadow: none; }
  .rs-3d-demos { display: flex; gap: 6px; overflow-x: auto; padding: 10px 2px 2px; margin: 0 -2px; scrollbar-width: none; -webkit-overflow-scrolling: touch; }
  .rs-3d-demos::-webkit-scrollbar { display: none; }
  .rs-3d-demos button.rs3-chip { flex: none; font: inherit; font-size: 13px; font-weight: 650; padding: 8px 14px; border-radius: 999px; border: 0; background: var(--fill); color: var(--text-primary); cursor: pointer; box-shadow: none; }
  .rs-3d-demos button.rs3-chip.active { background: var(--accent); color: var(--on-accent); }
  .rs-3d-loading { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; font-size: 13px; color: var(--text-secondary); text-align: center; padding: 20px; }
  .rs-3d-bar { display: flex; flex-wrap: wrap; gap: 6px 10px; margin-top: 10px; align-items: center; }
  .rs-3d-bar .grp { display: inline-flex; background: var(--fill); border-radius: 999px; padding: 3px; flex-wrap: wrap; }
  .rs-3d-bar button.rs3-b, .rs-3d-info .tags button.rs3-b { box-shadow: none; }
  .rs-3d-bar button { font: inherit; font-size: 12.5px; font-weight: 650; border: 0; border-radius: 999px; padding: 5px 11px; background: transparent; color: var(--text-secondary); cursor: pointer; }
  .rs-3d-bar button.active { background: var(--accent); color: var(--on-accent); }
  .rs-3d-info { margin-top: 10px; min-height: 22px; }
  .rs-3d-info h4 { margin: 0 0 4px; font-size: 16px; }
  .rs-3d-info p { margin: 0 0 6px; font-size: 13px; line-height: 1.5; color: var(--text-secondary); }
  .rs-3d-info .tags { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
  .rs-3d-info .tags button { font: inherit; font-size: 12.5px; font-weight: 600; border: 0; border-radius: 999px; padding: 5px 11px; background: var(--fill); color: var(--text-primary); cursor: pointer; }
  .rs-3d-info .pts { margin: 6px 0 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 5px; }
  .rs-3d-info .pts li { font-size: 13px; display: flex; gap: 8px; align-items: center; }
  .rs-3d-info .pts i { flex: none; width: 22px; height: 22px; border-radius: 50%; background: var(--accent); color: var(--on-accent); font-style: normal; font-weight: 750; font-size: 12px; display: inline-flex; align-items: center; justify-content: center; }
  .rs-3d-credit { margin: 8px 0 0; font-size: 10.5px; color: var(--text-secondary); opacity: .8; }
  .rs-anat { display: grid; grid-template-columns: minmax(150px, 220px) 1fr; gap: 16px; align-items: start; }
  .rs-anat svg { width: 100%; height: auto; }
  .rs-anat .m { cursor: pointer; transition: opacity .2s; }
  .rs-anat .m.dim { opacity: .25; }
  .rs-muscles { display: flex; flex-direction: column; gap: 8px; margin-bottom: 12px; }
  .rs-muscle { text-align: left; font: inherit; border: 0; border-radius: var(--r-tile); padding: 10px 12px; background: var(--fill); color: var(--text-primary); cursor: pointer; }
  .rs-muscle b { display: block; font-size: 14px; margin-bottom: 2px; }
  .rs-muscle span { font-size: 12.5px; color: var(--text-secondary); line-height: 1.45; }
  .rs-muscle.active { box-shadow: inset 0 0 0 2px var(--accent); }
  /* Fold cards use the dashboard's own disclosure chevron. */
  details.rs-fold > summary { padding-right: 40px; }
  details.rs-fold > summary::after { right: -6px; }
  details.rs-fold > summary h3 { margin: 0; }
  details.rs-fold[open] > summary { margin-bottom: 10px; }
  details.rs-how > summary { padding-right: 40px; font-size: 13px; font-weight: 650; color: var(--accent); }
  details.rs-how[open] > summary { margin-bottom: 6px; }
  .rs-list { margin: 0; padding-left: 20px; font-size: 13.5px; line-height: 1.55; }
  .rs-list li + li { margin-top: 6px; }
  .rs-player { position: sticky; top: 8px; z-index: 5; background: var(--glass-sheen), var(--glass-fill); backdrop-filter: blur(18px); -webkit-backdrop-filter: blur(18px);
    border-radius: var(--radius-card); padding: 14px 16px; margin-bottom: 14px; box-shadow: var(--glass-rim), var(--glass-shadow); display: grid; grid-template-columns: 96px 1fr; gap: 14px; align-items: center; }
  .rs-ring { position: relative; width: 96px; height: 96px; }
  .rs-ring svg { width: 100%; height: 100%; transform: rotate(-90deg); }
  .rs-ring b { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; font-family: var(--font-num); font-size: 28px; font-weight: 700; font-variant-numeric: tabular-nums; }
  .rs-now { min-width: 0; }
  .rs-now .rs-prog { font-size: 12px; color: var(--text-secondary); font-weight: 650; }
  .rs-now h4 { margin: 2px 0 2px; font-size: 17px; }
  .rs-now p { margin: 0 0 8px; font-size: 13px; color: var(--text-secondary); line-height: 1.45; }
  .rs-log { display: flex; flex-direction: column; }
  .rs-log div { display: flex; justify-content: space-between; gap: 10px; font-size: 13.5px; padding: 7px 0; border-bottom: 1px solid var(--grid); }
  .rs-log div:last-child { border-bottom: 0; }
  .rs-log span { color: var(--text-secondary); white-space: nowrap; }
  .rs-done-flash { color: #1f9d45 !important; }
  @media (max-width: 600px) {
    .rs-grid { grid-template-columns: 1fr; }
    .rs-anat { grid-template-columns: 1fr; }
    .rs-anat svg { max-width: 170px; margin: 0 auto; display: block; }
    .rs-card { padding: 16px 14px; }
  }
"""

PAGE_JS = r"""
(function () {
  // ===== Roll & Stretch page =====
  const page = document.getElementById('page-rollstretch');
  if (!page) return;
  const MUSCLES = __MUSCLES__;
  const CARE = __CARE__;
  const RULES = __RULES__;
  const POS = __POSITIONS__;
  const ROUTINES = __ROUTINES__;
  const RECENT = __RECENT__;
  const PART_INFO = __PART_INFO__;
  const PART_INFO_KEY = __PART_INFO_KEY__;
  const POS_3D = __POS_3D__;
  const CALF_3D = __CALF_3D__;
  const LEG_SEG = __LEG_SEG__;
  const byId = {};
  POS.forEach(function (p) { byId[p.id] = p; });
  const LKEY = 'endural-rs-lang', SKEY = 'endural-rs-sessions';
  let lang = 'en';
  try {
    const site = localStorage.getItem('dawnpatrol-lang');  // the site-wide choice wins
    lang = site ? (site.indexOf('zh') === 0 ? 'zh' : 'en') : (localStorage.getItem(LKEY) || 'en');
  } catch (e) {}
  let area = 'all';
  let db = null;

  function tr(o) { return o ? (o[lang] || o.en) : ''; }
  function T(en, zh) { return lang === 'zh' ? zh : en; }
  function el(tag, cls, text) { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined && text !== null) n.textContent = text; return n; }
  function mins(secs) { return Math.max(1, Math.round(secs / 60)); }
  function sideName(s) { return s === 'L' ? T('Left', '左') : s === 'R' ? T('Right', '右') : ''; }
  function isoOf(d) { return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }

  // ---------- 3D body (three.js + BodyParts3D) ----------
  // A posable whole-body figure: each body segment's skin is built from its
  // real bones and muscles, and the leg/pelvis anatomy rides inside. Arms
  // and legs are placed with two-bone IK, so hands and feet stay planted
  // while the body moves through each demo.
  const V = (function () {
    const stage = document.getElementById('rs3d-stage');
    const loadingEl = document.getElementById('rs3d-loading');
    const infoEl = document.getElementById('rs3d-info');
    const barEl = document.getElementById('rs3d-bar');
    const chipsEl = document.getElementById('rs3d-demos');
    let ready = null, S = null, pending = null;
    const D2R = Math.PI / 180;
    function L(en, zh) { return { en: en, zh: zh }; }

    function loadScript(src) {
      return new Promise(function (res, rej) {
        const s = document.createElement('script');
        s.src = src; s.async = true;
        s.onload = res; s.onerror = function () { rej(new Error('Could not load ' + src)); };
        document.head.appendChild(s);
      });
    }
    async function inflate(b64) {
      const bin = atob(b64);
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      if (typeof DecompressionStream === 'undefined') throw new Error('old browser');
      const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate'));
      return await new Response(stream).arrayBuffer();
    }
    function ensure() {
      if (ready) return ready;
      ready = (async function () {
        if (!window.THREE) await loadScript('https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js');
        if (!window.__LEG3D) await loadScript('leg3d-data.js');
        if (!window.__BODY3D) await loadScript('body3d-data.js');
        const legBuf = await inflate(window.__LEG3D.bin);
        const bodyBuf = await inflate(window.__BODY3D.bin);
        const skinBuf = await inflate(window.__BODY3D.skin.bin);
        build(window.__BODY3D, bodyBuf, window.__LEG3D, legBuf, skinBuf);
        loadingEl.hidden = true;
        if (pending) { const p = pending; pending = null; if (p.demo) startDemo(p.demo); else show(p.keys, p.opts); }
      })().catch(function (e) {
        loadingEl.textContent = T('The 3D model couldn’t load here (' + e.message + '). Try updating your browser or the Claude app.',
          '這裡無法載入 3D 模型（' + e.message + '）。請更新瀏覽器或 Claude App。');
        ready = null;
      });
      return ready;
    }

    // ---- small vector helpers on plain arrays
    function va(a, b) { return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]; }
    function vs(a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; }
    function vm(a, k) { return [a[0] * k, a[1] * k, a[2] * k]; }
    function vl(a, b, t) { return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t]; }
    function vn(a) { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; }
    function smooth(u) { u = Math.max(0, Math.min(1, u)); return u * u * (3 - 2 * u); }
    // Keyframes: [[time, value], ...]; values are numbers or arrays.
    function kf(frames, t) {
      if (t <= frames[0][0]) return frames[0][1];
      for (let i = 1; i < frames.length; i++) {
        if (t <= frames[i][0]) {
          const a = frames[i - 1], b = frames[i];
          const u = smooth((t - a[0]) / (b[0] - a[0] || 1));
          if (typeof a[1] === 'number') return a[1] + (b[1] - a[1]) * u;
          return vl(a[1], b[1], u);
        }
      }
      return frames[frames.length - 1][1];
    }
    function phase(list, t) { // [[time, key], ...] -> key active at t
      let k = list[0][1];
      list.forEach(function (p) { if (t >= p[0]) k = p[1]; });
      return k;
    }

    function build(B, bodyBuf, Lg, legBuf, skinBuf) {
      const THREE = window.THREE;
      const floor = B.floor;
      const W = function (p) { return new THREE.Vector3(p[0] / 1000, (p[2] - floor) / 1000, -p[1] / 1000); };
      function decode(data, buf, n) {
        const dv = new DataView(buf); let off = 0; const out = [];
        for (let k = 0; k < n; k++) {
          const nv = dv.getUint32(off, true), ni = dv.getUint32(off + 4, true); off += 8;
          const q = new Uint16Array(buf, off, nv * 3); off += nv * 6;
          const idx = new Uint16Array(buf, off, ni); off += ni * 2;
          const pos = new Float32Array(nv * 3), o = data.origin, sp = data.span;
          for (let i = 0; i < nv; i++) {
            const x = o[0] + q[i * 3] / 65535 * sp, y = o[1] + q[i * 3 + 1] / 65535 * sp, z = o[2] + q[i * 3 + 2] / 65535 * sp;
            pos[i * 3] = x / 1000; pos[i * 3 + 1] = (z - floor) / 1000; pos[i * 3 + 2] = -y / 1000;
          }
          out.push({ pos: pos, idx: new Uint16Array(idx) });
        }
        return out;
      }
      const upper = decode(B, bodyBuf, B.parts.length);
      const anat = decode(Lg, legBuf, Lg.parts.length);
      const mk = {}; Object.keys(B.marks).forEach(function (k) { mk[k] = W(B.marks[k]); });

      const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
      renderer.outputEncoding = THREE.sRGBEncoding;
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.05;
      renderer.shadowMap.enabled = true;
      renderer.shadowMap.type = THREE.PCFSoftShadowMap;
      stage.appendChild(renderer.domElement);
      const scene = new THREE.Scene();
      const camera = new THREE.PerspectiveCamera(32, 1, 0.05, 30);
      const lin = function (c) { return new THREE.Color(c).convertSRGBToLinear(); };

      scene.add(new THREE.HemisphereLight(0xfff6ee, 0x3a3640, 0.85));
      const key = new THREE.DirectionalLight(0xffffff, 1.6);
      key.position.set(1.6, 3.2, 2.2); key.castShadow = true;
      key.shadow.mapSize.set(1024, 1024);
      key.shadow.camera.left = -1.6; key.shadow.camera.right = 1.6; key.shadow.camera.top = 1.6; key.shadow.camera.bottom = -1.6;
      key.shadow.camera.near = 0.5; key.shadow.camera.far = 8; key.shadow.bias = -0.0008; key.shadow.radius = 4;
      scene.add(key); scene.add(key.target);
      const fill = new THREE.DirectionalLight(0xdfe8ff, 0.6); fill.position.set(-2, 1.2, 1.5); scene.add(fill);
      const rim = new THREE.DirectionalLight(0xffffff, 0.9); rim.position.set(0, 2, -3); scene.add(rim);

      // Floor: soft disc that takes the figure's shadow.
      const fc = document.createElement('canvas'); fc.width = fc.height = 256;
      const fg = fc.getContext('2d');
      const fgr = fg.createRadialGradient(128, 128, 10, 128, 128, 126);
      fgr.addColorStop(0, 'rgba(160,150,140,.40)'); fgr.addColorStop(0.65, 'rgba(160,150,140,.18)'); fgr.addColorStop(1, 'rgba(160,150,140,0)');
      fg.fillStyle = fgr; fg.fillRect(0, 0, 256, 256);
      const floorTex = new THREE.CanvasTexture(fc); floorTex.encoding = THREE.sRGBEncoding;
      const floorDisc = new THREE.Mesh(new THREE.CircleGeometry(2.2, 64), new THREE.MeshBasicMaterial({ map: floorTex, transparent: true, depthWrite: false, toneMapped: false }));
      floorDisc.rotation.x = -Math.PI / 2; floorDisc.position.y = 0.001; scene.add(floorDisc);
      const shadowFloor = new THREE.Mesh(new THREE.PlaneGeometry(6, 6), new THREE.ShadowMaterial({ opacity: 0.28 }));
      shadowFloor.rotation.x = -Math.PI / 2; shadowFloor.position.y = 0.002; shadowFloor.receiveShadow = true; scene.add(shadowFloor);

      // ---- skeleton: one bone per body segment, at its joint
      const figure = new THREE.Group(); scene.add(figure);
      const segDef = {}; B.segments.forEach(function (s, i) { segDef[s.name] = Object.assign({ i: i }, s); });
      const piv = function (name, side) { const p = W(segDef[name].pivot); if (side === 'L') p.x = -p.x; return p; };
      const SEG = {}, bones = [], boneIdx = {};
      B.segments.forEach(function (s) {
        SEG[s.name] = {};
        (s.mid ? ['M'] : ['R', 'L']).forEach(function (side) {
          const o = new THREE.Bone();
          let parentObj = figure, parentPiv = new THREE.Vector3();
          if (s.parent) {
            const ps = SEG[s.parent];
            parentObj = ps.M || ps[side];
            parentPiv = piv(s.parent, ps.M ? 'M' : side);
          }
          o.position.copy(piv(s.name, side)).sub(parentPiv);
          parentObj.add(o);
          SEG[s.name][side] = o;
          boneIdx[s.name + (side === 'M' ? '' : side)] = bones.length;
          bones.push(o);
        });
      });
      figure.updateMatrixWorld(true);
      const skeleton = new THREE.Skeleton(bones);
      const swapLR = bones.map(function (b, i) {
        const name = Object.keys(boneIdx).find(function (k) { return boneIdx[k] === i; });
        const other = /R$/.test(name) ? name.slice(0, -1) + 'L' : /L$/.test(name) ? name.slice(0, -1) + 'R' : name;
        return boneIdx[other];
      });

      // ---- skin weights: each vertex follows the bones it is nearest to,
      // limited to its own segment and the ones next to it, blended over a
      // couple of centimetres so muscles bend smoothly across joints.
      const mir = function (v) { return new THREE.Vector3(-v.x, v.y, v.z); };
      const LINES = {};
      ['R', 'L'].forEach(function (side) {
        const f = side === 'R' ? function (v) { return v.clone(); } : mir;
        LINES['thigh' + side] = [[f(mk.hip), f(mk.knee)]];
        LINES['shank' + side] = [[f(mk.knee), f(mk.ankle)]];
        LINES['foot' + side] = [[f(mk.ankle), f(mk.ball)], [f(mk.heel), f(mk.ball)], [f(mk.ball), f(mk.toe)]];
        LINES['upperarm' + side] = [[f(mk.shoulder), f(mk.elbow)]];
        LINES['forearm' + side] = [[f(mk.elbow), f(mk.wrist)]];
        LINES['hand' + side] = [[f(mk.wrist), f(mk.fingertip)], [f(mk.wrist), f(mk.palm)]];
      });
      LINES.pelvis = [[mk.lumbar, mk.hip], [mk.lumbar, mir(mk.hip)], [mk.hip, mir(mk.hip)], [mk.lumbar, new THREE.Vector3(0, mk.hip.y - 0.09, mk.lumbar.z)]];
      LINES.abdomen = [[mk.lumbar, mk.thorac]];
      LINES.chest = [[mk.thorac, mk.neck], [mk.neck, mk.shoulder], [mk.neck, mir(mk.shoulder)]];
      LINES.neck = [[mk.neck, mk.head]];
      LINES.head = [[mk.head, mk.head.clone().add(new THREE.Vector3(0, 0.17, 0.02))]];
      const CHILDREN = {};
      B.segments.forEach(function (s) { if (s.parent) (CHILDREN[s.parent] = CHILDREN[s.parent] || []).push(s.name); });
      function candidates(home, mid) { // bone names a part of this home segment may follow
        const out = [], d = segDef[home];
        const nm = function (seg, side) { return segDef[seg].mid ? seg : seg + side; };
        out.push(nm(home, 'R'));
        if (d.parent) out.push(nm(d.parent, 'R'));
        (CHILDREN[home] || []).forEach(function (c) { out.push(nm(c, 'R')); if (mid && !segDef[c].mid) out.push(c + 'L'); });
        return out.filter(function (x, i, a) { return a.indexOf(x) === i; });
      }
      const tmp = new THREE.Vector3(), tmp2 = new THREE.Vector3();
      function distTo(lines, x, y, z) {
        let best = Infinity;
        for (let i = 0; i < lines.length; i++) {
          const a = lines[i][0], b = lines[i][1];
          tmp.set(b.x - a.x, b.y - a.y, b.z - a.z);
          tmp2.set(x - a.x, y - a.y, z - a.z);
          const t = Math.max(0, Math.min(1, tmp2.dot(tmp) / (tmp.lengthSq() || 1)));
          const dx = tmp2.x - tmp.x * t, dy = tmp2.y - tmp.y * t, dz = tmp2.z - tmp.z * t;
          best = Math.min(best, dx * dx + dy * dy + dz * dz);
        }
        return Math.sqrt(best);
      }
      function weigh(pos, home, mid, si, sw, off) {
        const cands = candidates(home, mid), homeName = cands[0];
        const ls = cands.map(function (c) { return LINES[c]; }), ids = cands.map(function (c) { return boneIdx[c]; });
        const d = new Float32Array(cands.length), w = new Float32Array(cands.length);
        for (let v = 0, n = pos.length / 3; v < n; v++) {
          const x = pos[v * 3], y = pos[v * 3 + 1], z = pos[v * 3 + 2];
          let dmin = Infinity;
          for (let c = 0; c < cands.length; c++) { d[c] = distTo(ls[c], x, y, z) - (cands[c] === homeName ? 0.02 : 0); dmin = Math.min(dmin, d[c]); }
          let sum = 0;
          for (let c = 0; c < cands.length; c++) { w[c] = Math.exp(-(d[c] - dmin) / 0.016); sum += w[c]; }
          // keep the four strongest
          const order = Array.from(w.keys()).sort(function (a, b) { return w[b] - w[a]; }).slice(0, 4);
          let kept = 0; order.forEach(function (c) { kept += w[c]; });
          order.forEach(function (c, j) { si[(off + v) * 4 + j] = ids[c]; sw[(off + v) * 4 + j] = w[c] / kept; });
        }
      }

      // ---- one skinned mesh for the whole body (legs + upper body)
      const LEG_SEG_OF = {};
      Object.keys(LEG_SEG).forEach(function (seg) { LEG_SEG[seg].forEach(function (k) { LEG_SEG_OF[k] = seg; }); });
      const all = [];
      Lg.parts.forEach(function (meta, i) { if (LEG_SEG_OF[meta.key]) all.push({ meta: meta, seg: LEG_SEG_OF[meta.key], g: anat[i] }); });
      B.parts.forEach(function (meta, i) { all.push({ meta: meta, seg: meta.seg, g: upper[i] }); });
      let nv = 0, ni = 0;
      all.forEach(function (p) { const k = p.meta.mid ? 1 : 2; nv += p.g.pos.length / 3 * k; ni += p.g.idx.length * k; });
      const P = new Float32Array(nv * 3), N = new Float32Array(nv * 3), C = new Float32Array(nv * 3), PID = new Float32Array(nv);
      const SI = new Uint16Array(nv * 4), SW = new Float32Array(nv * 4), IDX = new Uint32Array(ni);
      const COL = { bone: 0xe9dcc0, disc: 0xc9d6dc, tendon: 0xeee4d2, eye: 0xf3f0ea, hair: 0x3b2a22, cartilage: 0xd9a596 };
      const parts = {}, pidKey = [];
      let vo = 0, io = 0;
      all.forEach(function (p, pi) {
        const g = p.g, n = g.pos.length / 3, kind = p.meta.kind;
        const tg = new THREE.BufferGeometry();
        tg.setAttribute('position', new THREE.BufferAttribute(g.pos, 3)); tg.setIndex(new THREE.BufferAttribute(g.idx, 1));
        tg.computeVertexNormals();
        const nrm = tg.attributes.normal.array;
        // Muscles in slightly varied reds so neighbours read as separate muscles.
        const col = COL[kind] !== undefined ? lin(COL[kind])
          : new THREE.Color().setHSL(0.993 + ((pi * 37) % 11) / 700, 0.46 + ((pi * 13) % 7) / 50, 0.33 + ((pi * 29) % 9) / 100).convertSRGBToLinear();
        const rec = { meta: p.meta, seg: p.seg, kind: kind, pid: pi * 2, pidL: p.meta.mid ? -1 : pi * 2 + 1, start: vo, count: n, tris: [] };
        const sides = p.meta.mid ? [1] : [1, -1];
        sides.forEach(function (sx, k) {
          const base = vo;
          for (let v = 0; v < n; v++) {
            P[(vo + v) * 3] = g.pos[v * 3] * sx; P[(vo + v) * 3 + 1] = g.pos[v * 3 + 1]; P[(vo + v) * 3 + 2] = g.pos[v * 3 + 2];
            N[(vo + v) * 3] = nrm[v * 3] * sx; N[(vo + v) * 3 + 1] = nrm[v * 3 + 1]; N[(vo + v) * 3 + 2] = nrm[v * 3 + 2];
            C[(vo + v) * 3] = col.r; C[(vo + v) * 3 + 1] = col.g; C[(vo + v) * 3 + 2] = col.b;
            PID[vo + v] = pi * 2 + k;
          }
          if (k === 0) weigh(g.pos, p.seg, p.meta.mid, SI, SW, vo);
          else for (let v = 0; v < n * 4; v++) { SI[vo * 4 + v] = swapLR[SI[rec.start * 4 + v]]; SW[vo * 4 + v] = SW[rec.start * 4 + v]; }
          for (let t = 0; t < g.idx.length; t += 3) { // the mirror flips the winding
            IDX[io + t] = base + g.idx[t]; IDX[io + t + 1] = base + g.idx[sx > 0 ? t + 1 : t + 2]; IDX[io + t + 2] = base + g.idx[sx > 0 ? t + 2 : t + 1];
          }
          rec.tris.push({ io: io, n: g.idx.length, sx: sx });
          io += g.idx.length; vo += n;
        });
        let bx = [Infinity, Infinity, Infinity], by = [-Infinity, -Infinity, -Infinity];
        for (let v = 0; v < n; v++) for (let a = 0; a < 3; a++) { bx[a] = Math.min(bx[a], g.pos[v * 3 + a]); by[a] = Math.max(by[a], g.pos[v * 3 + a]); }
        rec.box = { min: bx, max: by };
        rec.tris.forEach(function (t) {
          t.box = t.sx > 0 ? new THREE.Box3(new THREE.Vector3(bx[0], bx[1], bx[2]), new THREE.Vector3(by[0], by[1], by[2]))
            : new THREE.Box3(new THREE.Vector3(-by[0], bx[1], bx[2]), new THREE.Vector3(-bx[0], by[1], by[2]));
        });
        parts[p.meta.key] = rec;
        pidKey[pi * 2] = pidKey[pi * 2 + 1] = p.meta.key;
      });
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.BufferAttribute(P, 3));
      geo.setAttribute('normal', new THREE.BufferAttribute(N, 3));
      geo.setAttribute('color', new THREE.BufferAttribute(C, 3));
      geo.setAttribute('pid', new THREE.BufferAttribute(PID, 1));
      geo.setAttribute('skinIndex', new THREE.BufferAttribute(SI, 4));
      geo.setAttribute('skinWeight', new THREE.BufferAttribute(SW, 4));
      geo.setIndex(new THREE.BufferAttribute(IDX, 1));
      geo.computeBoundingSphere();

      // Highlight shader: the parts in uHi glow and pulse; with uDim the rest fade a little.
      // uSkin: the skin is on, so muscles show only inside the see-through
      // window, a capsule from uWinA to uWinB of radius uWinR (world space).
      const U = { uHi: { value: new Float32Array(16) }, uHiN: { value: 0 }, uDim: { value: 0 }, uPulse: { value: 0 },
        uGlow: { value: lin(0xffb020) }, uSkin: { value: 1 }, uWin: { value: 0 }, uWinR: { value: 0.1 },
        uWinA: { value: new THREE.Vector3() }, uWinB: { value: new THREE.Vector3() } };
      const WIN_GLSL = 'uniform float uSkin;\nuniform float uWin;\nuniform float uWinR;\nuniform vec3 uWinA;\nuniform vec3 uWinB;\nvarying vec3 vWorld;\n' +
        'float winDist(vec3 p) { vec3 ab = uWinB - uWinA; float t = clamp(dot(p - uWinA, ab) / max(dot(ab, ab), 1e-6), 0.0, 1.0); return length(p - (uWinA + ab * t)); }\n';
      const PICK_GLSL = 'float hiOf(float p) { for (int i = 0; i < 16; i++) { if (i >= uHiN) break; if (abs(p - uHi[i]) < 0.5) return 1.0; } return 0.0; }\n';
      const HEAD = 'uniform float uHi[16];\nuniform int uHiN;\nuniform float uDim;\nuniform float uPulse;\nuniform vec3 uGlow;\nvarying float vPid;\n';
      function worldVarying(shader) {
        shader.vertexShader = shader.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vWorld;')
          .replace('#include <skinning_vertex>', '#include <skinning_vertex>\nvWorld = (modelMatrix * vec4(transformed, 1.0)).xyz;');
      }
      function patch(shader, frag) {
        Object.assign(shader.uniforms, U);
        worldVarying(shader);
        shader.vertexShader = shader.vertexShader.replace('#include <common>', '#include <common>\nattribute float pid;\nvarying float vPid;')
          .replace('#include <begin_vertex>', '#include <begin_vertex>\nvPid = pid;');
        shader.fragmentShader = shader.fragmentShader.replace('#include <common>', '#include <common>\n' + HEAD + WIN_GLSL + PICK_GLSL)
          .replace('void main() {', 'void main() {\nif (uSkin > 0.5 && (uWin < 0.5 || winDist(vWorld) > uWinR + 0.012)) discard;');
        frag(shader);
      }
      const bodyMat = new THREE.MeshStandardMaterial({ vertexColors: true, skinning: true, roughness: 0.46, metalness: 0 });
      bodyMat.onBeforeCompile = function (sh) {
        patch(sh, function (s) {
          s.fragmentShader = s.fragmentShader.replace('#include <color_fragment>', '#include <color_fragment>\n' +
            'float hi = hiOf(vPid);\n' +
            'float gray = dot(diffuseColor.rgb, vec3(0.3, 0.59, 0.11));\n' +
            'diffuseColor.rgb = mix(mix(diffuseColor.rgb, vec3(gray) * 1.15, uDim), mix(diffuseColor.rgb, uGlow, 0.72), hi);')
            .replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\ntotalEmissiveRadiance += uGlow * hi * (0.34 + 0.36 * uPulse);');
        });
      };
      const body = new THREE.SkinnedMesh(geo, bodyMat);
      body.castShadow = true; body.frustumCulled = false;
      scene.add(body);
      body.bind(skeleton);
      // The worked muscle also shows through whatever covers it (soleus under the gastrocnemius, etc.).
      const ghostMat = new THREE.MeshBasicMaterial({ color: 0xffb020, skinning: true, transparent: true, opacity: 0.5, depthWrite: false,
        depthFunc: THREE.GreaterDepth, toneMapped: false });
      ghostMat.onBeforeCompile = function (sh) {
        patch(sh, function (s) {
          s.fragmentShader = s.fragmentShader.replace('void main() {', 'void main() {\nif (hiOf(vPid) < 0.5) discard;');
        });
      };
      const ghost = new THREE.SkinnedMesh(geo, ghostMat);
      ghost.frustumCulled = false; ghost.renderOrder = 5; ghost.visible = false;
      scene.add(ghost);
      ghost.bind(skeleton);

      // ---- skin: the real body surface, on the same skeleton. Each vertex
      // follows its nearest bone and that bone's neighbours.
      const sk = decode({ origin: B.skin.origin, span: B.skin.span }, skinBuf, 1)[0];
      const boneNames = Object.keys(boneIdx).sort(function (a, b) { return boneIdx[a] - boneIdx[b]; });
      const NEAR = boneNames.map(function (nm) {
        const side = /[RL]$/.test(nm) ? nm.slice(-1) : '', seg = side ? nm.slice(0, -1) : nm, d = segDef[seg];
        const out = [nm];
        if (d.parent) out.push(segDef[d.parent].mid ? d.parent : d.parent + side);
        (CHILDREN[seg] || []).forEach(function (c) {
          if (segDef[c].mid) out.push(c); else if (side) out.push(c + side); else { out.push(c + 'R'); out.push(c + 'L'); }
        });
        return out.map(function (x) { return boneIdx[x]; });
      });
      const nsv = sk.pos.length / 3, sSI = new Uint16Array(nsv * 4), sSW = new Float32Array(nsv * 4), dAll = new Float32Array(boneNames.length);
      for (let v = 0; v < nsv; v++) {
        const x = sk.pos[v * 3], y = sk.pos[v * 3 + 1], z = sk.pos[v * 3 + 2];
        let bi = 0;
        for (let b = 0; b < boneNames.length; b++) { dAll[b] = distTo(LINES[boneNames[b]], x, y, z); if (dAll[b] < dAll[bi]) bi = b; }
        const cand = NEAR[bi], w = cand.map(function (b) { return Math.exp(-(dAll[b] - dAll[bi]) / 0.022); });
        const order = w.map(function (_, i) { return i; }).sort(function (a, b) { return w[b] - w[a]; }).slice(0, 4);
        let sum = 0; order.forEach(function (i) { sum += w[i]; });
        order.forEach(function (i, j) { sSI[v * 4 + j] = cand[i]; sSW[v * 4 + j] = w[i] / sum; });
      }
      // Compression shorts from the waist to mid-thigh: trunk/leg vertices are
      // marked, and the shader cuts clean hems at fixed rest-pose heights.
      const SHORTS_BONES = ['pelvis', 'abdomen', 'thighR', 'thighL'].map(function (x) { return boneIdx[x]; });
      const sMask = new Float32Array(nsv);
      for (let v = 0; v < nsv; v++) sMask[v] = SHORTS_BONES.indexOf(sSI[v * 4]) !== -1 ? 1 : 0;
      const sgeo = new THREE.BufferGeometry();
      sgeo.setAttribute('shorts', new THREE.BufferAttribute(sMask, 1));
      sgeo.setAttribute('position', new THREE.BufferAttribute(sk.pos, 3));
      sgeo.setAttribute('skinIndex', new THREE.BufferAttribute(sSI, 4));
      sgeo.setAttribute('skinWeight', new THREE.BufferAttribute(sSW, 4));
      sgeo.setIndex(new THREE.BufferAttribute(sk.idx, 1));
      sgeo.computeVertexNormals();
      const skinMat = new THREE.MeshStandardMaterial({ color: lin(0xe2b49b), skinning: true, roughness: 0.55, metalness: 0, transparent: true });
      skinMat.onBeforeCompile = function (sh) {
        Object.assign(sh.uniforms, U);
        sh.uniforms.uShorts = { value: lin(0x2c3038) };
        sh.uniforms.uHem = { value: new THREE.Vector2((650 - floor) / 1000, (958 - floor) / 1000) };
        worldVarying(sh);
        sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nattribute float shorts;\nvarying float vShorts;\nvarying float vRestY;')
          .replace('#include <begin_vertex>', '#include <begin_vertex>\nvShorts = shorts;\nvRestY = position.y;');
        sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\n' + WIN_GLSL +
            'uniform vec3 uShorts;\nuniform vec2 uHem;\nvarying float vShorts;\nvarying float vRestY;\n')
          .replace('#include <color_fragment>', '#include <color_fragment>\n' +
            'float sh = step(0.5, vShorts) * smoothstep(uHem.x - 0.002, uHem.x + 0.002, vRestY) * (1.0 - smoothstep(uHem.y - 0.002, uHem.y + 0.002, vRestY));\n' +
            'diffuseColor.rgb = mix(diffuseColor.rgb, uShorts, sh);')
          .replace('#include <normal_fragment_maps>', '#include <normal_fragment_maps>\n' +
            'if (uWin > 0.5) {\n' +
            '  float k = smoothstep(uWinR - 0.01, uWinR + 0.035, winDist(vWorld));\n' +
            '  float rim = pow(1.0 - abs(dot(normal, normalize(vViewPosition))), 2.0);\n' +
            '  diffuseColor.a = mix(0.08 + 0.5 * rim, 1.0, k);\n' +
            '}');
      };
      const skinMesh = new THREE.SkinnedMesh(sgeo, skinMat);
      skinMesh.castShadow = true; skinMesh.frustumCulled = false; skinMesh.renderOrder = 10;
      scene.add(skinMesh);
      skinMesh.bind(skeleton);

      // ---- rest measurements (world, metres)
      const restLimb = function (a, b, c, p) {
        return { l1: mk[a].distanceTo(mk[b]), l2: mk[b].distanceTo(mk[c]), d1: mk[b].clone().sub(mk[a]), d2: mk[c].clone().sub(mk[b]), p: p };
      };
      const M = {
        leg: restLimb('hip', 'knee', 'ankle', new THREE.Vector3(0, 0, 1)),
        arm: restLimb('shoulder', 'elbow', 'wrist', new THREE.Vector3(0, 0, -1)),
        hand: { d: mk.palm.clone().sub(mk.wrist), p: new THREE.Vector3(0, 0, 1) },
        foot: { d: new THREE.Vector3(0, 0, 1), p: new THREE.Vector3(0, -1, 0) },
        hipW: Math.abs(mk.hip.x), shW: Math.abs(mk.shoulder.x), hipH: mk.hip.y, ankleH: mk.ankle.y,
        trunk: mk.shoulder.y - mk.hip.y,
      };
      M.L = M.leg.l1 + M.leg.l2;

      // ---- props
      function rollerTex() {
        const cv = document.createElement('canvas'); cv.width = 256; cv.height = 128;
        const g = cv.getContext('2d');
        g.fillStyle = '#1d6b70'; g.fillRect(0, 0, 256, 128);
        for (let y = 0; y < 128; y += 16) for (let x = 0; x < 256; x += 16) {
          const ox = (y / 16) % 2 ? 8 : 0;
          const gr = g.createRadialGradient(x + ox + 6, y + 6, 1, x + ox + 8, y + 8, 7);
          gr.addColorStop(0, '#62c3c2'); gr.addColorStop(1, '#1d6b70');
          g.fillStyle = gr; g.beginPath(); g.arc(x + ox + 8, y + 8, 6, 0, Math.PI * 2); g.fill();
        }
        const t = new THREE.CanvasTexture(cv); t.encoding = THREE.sRGBEncoding; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(3, 2);
        return t;
      }
      const rtex = rollerTex();
      const roller = new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.075, 0.48, 40, 1), [
        new THREE.MeshStandardMaterial({ map: rtex, roughness: 0.85 }),
        new THREE.MeshStandardMaterial({ color: lin(0x154e52), roughness: 0.9 }),
        new THREE.MeshStandardMaterial({ color: lin(0x154e52), roughness: 0.9 }),
      ]);
      roller.castShadow = true; roller.visible = false; scene.add(roller);
      const ball = new THREE.Mesh(new THREE.SphereGeometry(0.032, 28, 20), new THREE.MeshStandardMaterial({ color: lin(0xff6a1a), roughness: 0.45 }));
      ball.castShadow = true; ball.visible = false; scene.add(ball);
      const stick = new THREE.Group();
      const stickCore = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.018, 0.30, 20), new THREE.MeshStandardMaterial({ color: lin(0x2a7fbd), roughness: 0.5 }));
      stick.add(stickCore);
      [-1, 1].forEach(function (s) {
        const h = new THREE.Mesh(new THREE.CylinderGeometry(0.016, 0.016, 0.11, 16), new THREE.MeshStandardMaterial({ color: lin(0x222222), roughness: 0.8 }));
        h.position.y = s * 0.205; stick.add(h);
      });
      stick.traverse(function (m) { if (m.isMesh) m.castShadow = true; });
      stick.visible = false; scene.add(stick);
      const bench = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.44, 0.62), new THREE.MeshStandardMaterial({ color: lin(0xe8e2d8), roughness: 0.8 }));
      bench.castShadow = true; bench.receiveShadow = true; bench.visible = false; scene.add(bench);
      // Pulse ring for the spot being worked.
      const rc = document.createElement('canvas'); rc.width = rc.height = 128;
      const rg = rc.getContext('2d'); rg.lineWidth = 10; rg.strokeStyle = '#ff9f0a'; rg.beginPath(); rg.arc(64, 64, 50, 0, Math.PI * 2); rg.stroke();
      rg.fillStyle = 'rgba(255,159,10,.35)'; rg.beginPath(); rg.arc(64, 64, 22, 0, Math.PI * 2); rg.fill();
      const ringTex = new THREE.CanvasTexture(rc); ringTex.encoding = THREE.sRGBEncoding;
      const ring = new THREE.Sprite(new THREE.SpriteMaterial({ map: ringTex, depthTest: false, transparent: true, toneMapped: false, sizeAttenuation: false }));
      ring.renderOrder = 20; ring.visible = false; scene.add(ring);
      const markers = new THREE.Group(); scene.add(markers);

      S = { THREE: THREE, renderer: renderer, scene: scene, camera: camera, key: key, figure: figure, SEG: SEG, M: M, mk: mk,
        parts: parts, pidKey: pidKey, body: body, ghost: ghost, skin: skinMesh, skeleton: skeleton, U: U, win: null, markers: markers, roller: roller, ball: ball, stick: stick, bench: bench, ring: ring,
        az: 0.5, pol: 1.4, dist: 4.2, target: new THREE.Vector3(0, 0.9, 0),
        goal: { az: 0.5, pol: 1.4, dist: 4.2, target: new THREE.Vector3(0, 0.9, 0) },
        auto: true, dirty: true, visible: true, selected: [] };
      applyPose(standPose());
      resize();
      wire();
      applyLook();
      clearSel();
      drawChips();
      loop();
    }

    // ---- posing
    function basisQ(d0, p0, d1, p1) {
      const THREE = S.THREE;
      const f = function (d, p) {
        const a = new THREE.Vector3().copy(d).normalize();
        const b = new THREE.Vector3().copy(p).sub(a.clone().multiplyScalar(p.dot(a)));
        if (b.lengthSq() < 1e-8) b.set(a.y, a.z, a.x);
        b.normalize();
        const c = new THREE.Vector3().crossVectors(a, b);
        return new THREE.Matrix4().makeBasis(a, b, c);
      };
      const m0 = f(d0, p0), m1 = f(d1, p1);
      return new THREE.Quaternion().setFromRotationMatrix(m1.multiply(m0.transpose()));
    }
    const V3 = function (a) { return new S.THREE.Vector3(a[0], a[1], a[2]); };
    function setWorldQ(obj, qw) {
      const pq = new S.THREE.Quaternion();
      obj.parent.getWorldQuaternion(pq);
      obj.quaternion.copy(pq.invert().multiply(qw));
      obj.updateMatrixWorld(true);
    }
    function mirrorV(v, side) { return side === 'L' ? new S.THREE.Vector3(-v.x, v.y, v.z) : v.clone(); }
    function solveLimb(rootObj, midObj, endObj, rest, side, target, pole, endRest, endDir, endN) {
      const THREE = S.THREE;
      rootObj.parent.updateMatrixWorld(true);
      const Sw = rootObj.getWorldPosition(new THREE.Vector3());
      const T = V3(target);
      const a = rest.l1, b = rest.l2;
      const dv = T.clone().sub(Sw);
      let d = dv.length();
      const dir = dv.clone().normalize();
      d = Math.max(Math.abs(a - b) + 1e-3, Math.min((a + b) * 0.9995, d));
      const P = V3(pole);
      const perp = P.clone().sub(dir.clone().multiplyScalar(P.dot(dir)));
      if (perp.lengthSq() < 1e-6) perp.set(0, 1, 0).sub(dir.clone().multiplyScalar(dir.y));
      perp.normalize();
      const along = (a * a - b * b + d * d) / (2 * d);
      const h = Math.sqrt(Math.max(0, a * a - along * along));
      const mid = Sw.clone().add(dir.clone().multiplyScalar(along)).add(perp.clone().multiplyScalar(h));
      const end = Sw.clone().add(dir.clone().multiplyScalar(d));
      setWorldQ(rootObj, basisQ(mirrorV(rest.d1, side), rest.p, mid.clone().sub(Sw), perp));
      setWorldQ(midObj, basisQ(mirrorV(rest.d2, side), rest.p, end.clone().sub(mid), perp));
      if (endDir) setWorldQ(endObj, basisQ(mirrorV(endRest.d, side), endRest.p, V3(endDir), V3(endN)));
      return { knee: mid, end: end };
    }
    const res = function (x) { return typeof x === 'function' ? x() : x; };
    function applyPose(P) {
      const THREE = S.THREE, G = S.SEG;
      const pel = G.pelvis.M;
      pel.position.copy(V3(P.root));
      pel.quaternion.copy(basisQ(new THREE.Vector3(0, 1, 0), new THREE.Vector3(0, 0, 1), V3(P.up), V3(P.fwd)));
      [['abdomen', P.abd], ['chest', P.chest], ['neck', P.neck], ['head', P.head]].forEach(function (x) {
        const e = x[1] || [0, 0, 0];
        G[x[0]].M.quaternion.setFromEuler(new THREE.Euler(e[0] * D2R, e[2] * D2R, e[1] * D2R, 'XYZ'));
      });
      S.figure.updateMatrixWorld(true);
      S.limbs = {};
      ['L', 'R'].forEach(function (side) {
        const L = P['leg' + side];
        if (!L) return;
        S.limbs['leg' + side] = solveLimb(G.thigh[side], G.shank[side], G.foot[side], S.M.leg, side, res(L.t), res(L.pole), S.M.foot, res(L.dir), res(L.n));
      });
      ['L', 'R'].forEach(function (side) {
        const A = P['arm' + side];
        if (!A) return;
        S.limbs['arm' + side] = solveLimb(G.upperarm[side], G.forearm[side], G.hand[side], S.M.arm, side, res(A.t), res(A.pole), S.M.hand, res(A.dir), res(A.n));
      });
      S.figure.updateMatrixWorld(true);
      S.dirty = true;
    }
    // World point on a segment, given in its rest frame relative to its joint.
    function onSeg(seg, side, local) {
      const o = S.SEG[seg][side] || S.SEG[seg].M;
      o.updateMatrixWorld(true);
      const p = o.localToWorld(V3(local));
      return [p.x, p.y, p.z];
    }
    function dirOnSeg(seg, side, local) {
      const o = S.SEG[seg][side] || S.SEG[seg].M;
      const q = new S.THREE.Quaternion(); o.getWorldQuaternion(q);
      const v = V3(local).applyQuaternion(q);
      return [v.x, v.y, v.z];
    }
    // Hand resting on a surface point: wrist a little back toward the shoulder.
    function handOn(contact, normal, side, along) {
      const sh = onSeg('upperarm', side, [0, 0, 0]);
      const back = vn(vs(sh, contact));
      const wrist = va(va(contact, vm(normal, 0.03)), vm(back, 0.075));
      return { t: wrist, dir: along || vn(vs(contact, wrist)), n: vm(normal, -1) };
    }
    function standPose() {
      const mk = S.mk;
      const sideZ = function (s) { return s === 'R' ? -1 : 1; };
      const P = { root: [0, mk.hip.y, mk.hip.z], up: [0, 1, 0], fwd: [0, 0, 1], abd: [0, 0, 0], chest: [0, 0, 0], neck: [0, 0, 0], head: [0, 0, 0] };
      ['R', 'L'].forEach(function (s) {
        const sx = s === 'R' ? 1 : -1;
        P['leg' + s] = { t: [mk.ankle.x * sx, mk.ankle.y, mk.ankle.z], pole: [0, 0, 1], dir: [0, 0, 1], n: [0, -1, 0] };
        P['arm' + s] = { t: [(mk.wrist.x - 0.035) * sx, mk.wrist.y + 0.01, mk.wrist.z + 0.03], pole: [0, 0, -1], dir: [0, -1, 0.05], n: [sideZ(s) * -1, 0, 0] };
      });
      return P;
    }

    // ---- camera + interaction
    function resize() {
      if (!S) return;
      const w = stage.clientWidth, h = stage.clientHeight;
      if (!w || !h) return;
      S.renderer.setSize(w, h, false);
      S.camera.aspect = w / h;
      S.camera.updateProjectionMatrix();
      S.dirty = true;
    }
    function wire() {
      const el = S.renderer.domElement;
      const ptrs = new Map();
      let lastDist = 0, lastMidY = 0, moved = 0;
      el.addEventListener('pointerdown', function (e) {
        ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (e.pointerType === 'mouse') el.setPointerCapture(e.pointerId);
        S.auto = false; moved = 0;
        if (ptrs.size === 2) { const a = Array.from(ptrs.values()); lastDist = Math.hypot(a[0].x - a[1].x, a[0].y - a[1].y); lastMidY = (a[0].y + a[1].y) / 2; }
      });
      el.addEventListener('pointermove', function (e) {
        if (!ptrs.has(e.pointerId)) return;
        const p = ptrs.get(e.pointerId);
        const dx = e.clientX - p.x, dy = e.clientY - p.y;
        p.x = e.clientX; p.y = e.clientY;
        moved += Math.abs(dx) + Math.abs(dy);
        if (ptrs.size === 1) {
          S.goal.az -= dx * 0.009; S.az = S.goal.az;
          if (e.pointerType === 'mouse') { S.goal.pol = clampPol(S.goal.pol - dy * 0.007); S.pol = S.goal.pol; }
        } else if (ptrs.size === 2) {
          const a = Array.from(ptrs.values());
          const d = Math.hypot(a[0].x - a[1].x, a[0].y - a[1].y), midY = (a[0].y + a[1].y) / 2;
          if (lastDist) { S.goal.dist = clampDist(S.goal.dist * lastDist / d); S.dist = S.goal.dist; }
          S.goal.pol = clampPol(S.goal.pol - (midY - lastMidY) * 0.006); S.pol = S.goal.pol;
          lastDist = d; lastMidY = midY;
        }
        S.dirty = true;
      });
      function up(e) {
        const tap = ptrs.size === 1 && moved < 8;
        ptrs.delete(e.pointerId);
        if (e.type === 'pointerup' && tap) pick(e.clientX, e.clientY);
        if (ptrs.size < 2) lastDist = 0;
      }
      el.addEventListener('pointerup', up);
      el.addEventListener('pointercancel', up);
      el.addEventListener('wheel', function (e) { e.preventDefault(); S.auto = false; S.goal.dist = clampDist(S.goal.dist * Math.exp(e.deltaY * 0.0012)); S.dirty = true; }, { passive: false });
      if ('ResizeObserver' in window) new ResizeObserver(resize).observe(stage);
      if ('IntersectionObserver' in window) new IntersectionObserver(function (es) {
        S.visible = es[0].isIntersecting && !page.hidden;
        if (S.visible) { S.dirty = true; loop(); }
      }).observe(stage);
    }
    function clampPol(v) { return Math.max(0.25, Math.min(2.2, v)); }
    function clampDist(v) { return Math.max(0.7, Math.min(7, v)); }
    let looping = false, lastNow = 0;
    function loop() {
      if (looping || !S) return;
      looping = true;
      (function frame(now) {
        if (!S.visible || page.hidden) { looping = false; return; }
        if (S.auto) { S.goal.az += 0.003; S.dirty = true; }
        if (S.ghost.visible) { S.U.uPulse.value = 0.5 + 0.5 * Math.sin((now || 0) / 260); S.dirty = true; }
        if (demo && !demo.paused) {
          try { demoTick(now || performance.now()); } catch (err) { console.error(err && err.stack || err); stopDemo(false); }
        }
        const e = 0.12;
        const dAz = S.goal.az - S.az, dPol = S.goal.pol - S.pol, dDist = S.goal.dist - S.dist, dT = S.goal.target.distanceTo(S.target);
        if (Math.abs(dAz) > 1e-4 || Math.abs(dPol) > 1e-4 || Math.abs(dDist) > 1e-4 || dT > 1e-4) {
          S.az += dAz * e; S.pol += dPol * e; S.dist += dDist * e; S.target.lerp(S.goal.target, e); S.dirty = true;
        }
        if (S.dirty) {
          updateWindow();
          const sp = Math.sin(S.pol), dist = S.dist * Math.max(1, 0.85 / S.camera.aspect); // narrow phone stage: step back
          S.camera.position.set(S.target.x + dist * sp * Math.sin(S.az), S.target.y + dist * Math.cos(S.pol), S.target.z + dist * sp * Math.cos(S.az));
          S.camera.lookAt(S.target);
          S.key.position.set(S.target.x + 1.6, 3.2, S.target.z + 2.2); S.key.target.position.copy(S.target);
          S.renderer.render(S.scene, S.camera);
          S.dirty = false;
        }
        requestAnimationFrame(frame);
      })();
    }
    const VIEWS = { front: 0.0, side: -Math.PI / 2, back: Math.PI };
    let curView = 'front';
    function nearestAz(target) { const cur = S.goal.az, tp = Math.PI * 2; return target + Math.round((cur - target) / tp) * tp; }
    function view(name) {
      if (!S) return;
      curView = name; S.auto = false;
      S.goal.az = nearestAz(VIEWS[name]); S.goal.pol = 1.4;
      S.dirty = true; drawBar();
    }
    function frameStanding(region) {
      const R = { whole: [0.9, 4.2], hip: [0.95, 1.7], thigh: [0.62, 1.8], calf: [0.28, 1.6], foot: [0.06, 1.2] }[region || 'whole'];
      S.goal.target.set(0, R[0], 0); S.goal.dist = R[1];
    }

    // ---- looks: the worked / tapped muscles glow, the rest fade a little
    let view3d = 'skin'; // 'skin': body with a see-through window on the worked muscle; 'muscles': all anatomy
    function applyLook() {
      const hi = [];
      const add = function (k, both) { const p = S.parts[k]; if (!p) return; hi.push(p.pid); if (both && p.pidL >= 0) hi.push(p.pidL); };
      if (demo && demo.d.xray) demo.d.xray.parts.forEach(function (k) { add(k, demo.d.xray.both); });
      else S.selected.forEach(function (k) { add(k, true); });
      const U = S.U;
      U.uHiN.value = Math.min(16, hi.length);
      hi.slice(0, 16).forEach(function (v, i) { U.uHi.value[i] = v; });
      U.uDim.value = hi.length ? (demo ? 0.3 : 0.55) : 0;
      S.ghost.visible = hi.length > 0;
      const skinOn = view3d === 'skin';
      U.uSkin.value = skinOn ? 1 : 0;
      S.skin.visible = skinOn;
      S.body.castShadow = !skinOn;
      if (demo && demo.d.xray) S.win = windowFor(demo.d.xray.parts, 'R', demo.d.xray.both);
      else if (S.selected.length) S.win = windowFor(S.selected, S.selSide || 'R', false);
      else S.win = null;
      S.dirty = true;
    }
    // See-through window: a capsule along the worked muscle, from the middle
    // of its top end to the middle of its bottom end, wide enough to show it.
    function windowFor(keys, side, both) {
      const P = S.body.geometry.attributes.position.array, vs = [];
      keys.forEach(function (k) {
        const p = S.parts[k];
        if (!p) return;
        const useL = side === 'L' && p.pidL >= 0;
        const s0 = useL ? p.start + p.count : p.start;
        for (let v = s0; v < s0 + p.count; v++) vs.push(v);
        if (both && p.pidL >= 0 && !useL) for (let v = p.start + p.count; v < p.start + 2 * p.count; v++) vs.push(v);
      });
      if (!vs.length) return null;
      const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
      vs.forEach(function (v) { for (let a = 0; a < 3; a++) { lo[a] = Math.min(lo[a], P[v * 3 + a]); hi[a] = Math.max(hi[a], P[v * 3 + a]); } });
      const ext = [hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]];
      const ax = ext.indexOf(Math.max.apply(null, ext)), len = ext[ax];
      const end = function (atLow) {
        const c = [0, 0, 0]; let n = 0;
        vs.forEach(function (v) { const t = (P[v * 3 + ax] - lo[ax]) / (len || 1); if (atLow ? t < 0.18 : t > 0.82) { c[0] += P[v * 3]; c[1] += P[v * 3 + 1]; c[2] += P[v * 3 + 2]; n++; } });
        const ctr = new S.THREE.Vector3(c[0] / n, c[1] / n, c[2] / n);
        let bi = vs[0], bd = Infinity;
        vs.forEach(function (v) { const d = (P[v * 3] - ctr.x) ** 2 + (P[v * 3 + 1] - ctr.y) ** 2 + (P[v * 3 + 2] - ctr.z) ** 2; if (d < bd) { bd = d; bi = v; } });
        return { rest: ctr, v: bi };
      };
      const A = end(true), B = end(false);
      // radius: how far the muscle reaches from that axis, plus a margin
      const ab = B.rest.clone().sub(A.rest), abl = ab.lengthSq() || 1, q = new S.THREE.Vector3();
      let r = 0;
      vs.forEach(function (v) {
        q.set(P[v * 3], P[v * 3 + 1], P[v * 3 + 2]);
        const t = Math.max(0, Math.min(1, q.clone().sub(A.rest).dot(ab) / abl));
        r = Math.max(r, q.distanceTo(A.rest.clone().addScaledVector(ab, t)));
      });
      return { A: A, B: B, r: Math.max(0.06, Math.min(0.17, r + 0.03)) };
    }
    // A rest-pose point carried along by the bones that move vertex vi.
    const _m = { a: null, b: null };
    function skinPoint(vi, rest, out) {
      const THREE = S.THREE, g = S.body.geometry, si = g.attributes.skinIndex.array, sw = g.attributes.skinWeight.array;
      if (!_m.a) { _m.a = new THREE.Matrix4(); _m.b = new THREE.Vector3(); }
      out.set(0, 0, 0);
      for (let j = 0; j < 4; j++) {
        const w = sw[vi * 4 + j];
        if (!w) continue;
        const bi = si[vi * 4 + j];
        _m.a.multiplyMatrices(S.skeleton.bones[bi].matrixWorld, S.skeleton.boneInverses[bi]);
        out.addScaledVector(_m.b.copy(rest).applyMatrix4(_m.a), w);
      }
      return out;
    }
    function updateWindow() {
      const U = S.U, w = S.win;
      const on = !!w && view3d === 'skin';
      U.uWin.value = on ? 1 : 0;
      S.body.visible = view3d !== 'skin' || on;
      if (!on) return;
      skinPoint(w.A.v, w.A.rest, U.uWinA.value);
      skinPoint(w.B.v, w.B.rest, U.uWinB.value);
      U.uWinR.value = w.r;
    }
    function clearSel() {
      if (!S) return;
      S.selected = [];
      clearMarkers();
      applyLook();
      infoEl.innerHTML = '';
      infoEl.appendChild(el('p', '', view3d === 'skin'
        ? T('Tap the body to see the muscle under the skin, or play a demo.', '點身體任何地方，就能透視皮膚下的肌肉；或播放示範。')
        : T('Tap any muscle to see what it is, or play a demo.', '點任何一塊肌肉看說明，或播放示範。')));
    }
    function clearMarkers() { while (S.markers.children.length) { const c = S.markers.children.pop(); c.material.map.dispose(); c.material.dispose(); } }
    function markerSprite(n) {
      const THREE = S.THREE;
      const cv = document.createElement('canvas'); cv.width = cv.height = 96;
      const g = cv.getContext('2d');
      g.beginPath(); g.arc(48, 48, 40, 0, Math.PI * 2);
      g.fillStyle = getComputedStyle(document.documentElement).getPropertyValue('--accent').trim() || '#f28a00'; g.fill();
      g.lineWidth = 7; g.strokeStyle = '#ffffff'; g.stroke();
      g.fillStyle = '#ffffff'; g.font = 'bold 46px -apple-system, system-ui, sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle';
      g.fillText(String(n), 48, 51);
      const tex = new THREE.CanvasTexture(cv); tex.encoding = THREE.sRGBEncoding;
      const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, depthTest: false, sizeAttenuation: false, toneMapped: false }));
      sp.scale.set(0.04, 0.04, 1); sp.renderOrder = 10;
      return sp;
    }
    const DIRS = { back: [0, 0, -1], front: [0, 0, 1], out: [-1, 0, 0], in: [1, 0, 0], down: [0, -1, 0] };
    // Where a part is right now: rest-pose vertex index -> skinned world position.
    function worldOfVertex(vi) {
      const v = new S.THREE.Vector3();
      S.body.boneTransform(vi, v);
      return v;
    }
    function pointOn(keys, t, dir) {
      const ps = keys.map(function (k) { return S.parts[k]; }).filter(Boolean);
      if (!ps.length) return null;
      const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
      ps.forEach(function (p) { for (let a = 0; a < 3; a++) { lo[a] = Math.min(lo[a], p.box.min[a]); hi[a] = Math.max(hi[a], p.box.max[a]); } });
      const sy = hi[1] - lo[1], sz = hi[2] - lo[2];
      const axis = sy >= sz ? 1 : 2;
      const a0 = axis === 1 ? hi[1] : lo[2], len = axis === 1 ? sy : sz;
      const at = axis === 1 ? a0 - t * len : a0 + t * len, slab = len * 0.045, d = DIRS[dir];
      const P = S.body.geometry.attributes.position.array;
      let best = -1, bestScore = -Infinity;
      ps.forEach(function (p) {
        for (let v = p.start; v < p.start + p.count; v++) {
          if (Math.abs(P[v * 3 + axis] - at) > slab) continue;
          const sc = P[v * 3] * d[0] + P[v * 3 + 1] * d[1] + P[v * 3 + 2] * d[2];
          if (sc > bestScore) { bestScore = sc; best = v; }
        }
      });
      if (best < 0) return null;
      const w = worldOfVertex(best);
      const n = S.body.geometry.attributes.normal.array;
      return w.add(new S.THREE.Vector3(n[best * 3], n[best * 3 + 1], n[best * 3 + 2]).multiplyScalar(0.015));
    }
    function show(keys, opts) {
      opts = opts || {};
      if (!S) { pending = { keys: keys, opts: opts }; ensure(); return; }
      if (demo) stopDemo(true);
      S.auto = false;
      applyPose(standPose());
      S.selected = keys.slice(); S.selSide = 'R';
      clearMarkers();
      (opts.points || []).forEach(function (pt, i) {
        const v = pointOn(pt[0], pt[1], pt[2]);
        if (v) { const sp = markerSprite(i + 1); sp.position.copy(v); S.markers.add(sp); }
      });
      applyLook();
      frameStanding(opts.focus);
      const first = opts.points && opts.points[0] ? opts.points[0][2] : 'front';
      S.goal.az = nearestAz({ back: Math.PI, front: 0, out: -Math.PI / 2, in: Math.PI / 2, down: Math.PI / 2 }[first] || 0);
      S.goal.pol = first === 'down' ? 1.95 : 1.4;
      if (opts.info) opts.info(); else infoFor(keys[0]);
      drawBar();
      stage.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
    function partInfoText(key) {
      const meta = S.parts[key].meta;
      const k2 = PART_INFO[key] ? key : (PART_INFO_KEY[key] || (meta.kind === 'bone' ? 'bone' : null));
      return k2 && PART_INFO[k2] ? tr(PART_INFO[k2]) : '';
    }
    function infoFor(key) {
      infoEl.innerHTML = '';
      if (!S.parts[key]) return;
      const meta = S.parts[key].meta;
      infoEl.appendChild(el('h4', '', lang === 'zh' ? meta.zh + '  ' + meta.en : meta.en + '  ' + meta.zh));
      const txt = partInfoText(key);
      if (txt) infoEl.appendChild(el('p', '', txt));
      const ps = POS.filter(function (p) { return POS_3D[p.id] && POS_3D[p.id].parts.indexOf(key) !== -1; });
      if (ps.length) {
        const tags = el('div', 'tags');
        ps.forEach(function (p) {
          const b = el('button', 'rs3-b', (DEMOS[p.id] ? '▶ ' : '') + tr(p.name)); b.type = 'button';
          b.addEventListener('click', function () { if (DEMOS[p.id]) startDemo(p); else showPosition(p); });
          tags.appendChild(b);
        });
        infoEl.appendChild(tags);
      }
    }
    // Tapping works on the standing figure, which is close enough to the rest
    // pose to test against it; parts whose box the ray misses are skipped.
    function pick(x, y) {
      if (demo) return;
      const THREE = S.THREE;
      const r = S.renderer.domElement.getBoundingClientRect();
      const ndc = new THREE.Vector2(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1);
      const rc = new THREE.Raycaster(); rc.setFromCamera(ndc, S.camera);
      const ray = rc.ray, P = S.body.geometry.attributes.position.array, I = S.body.geometry.index.array;
      const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), hit = new THREE.Vector3();
      let best = Infinity, bestKey = null, bestSide = 'R';
      Object.keys(S.parts).forEach(function (k) {
        S.parts[k].tris.forEach(function (t) {
          if (!ray.intersectsBox(t.box)) return;
          for (let i = t.io; i < t.io + t.n; i += 3) {
            a.fromArray(P, I[i] * 3); b.fromArray(P, I[i + 1] * 3); c.fromArray(P, I[i + 2] * 3);
            if (ray.intersectTriangle(a, b, c, true, hit)) {
              const d = hit.distanceToSquared(ray.origin);
              if (d < best) { best = d; bestKey = k; bestSide = t.sx > 0 ? 'R' : 'L'; }
            }
          }
        });
      });
      if (!bestKey) { clearSel(); return; }
      S.selected = [bestKey]; S.selSide = bestSide; clearMarkers(); applyLook(); infoFor(bestKey);
    }
    function showPosition(p) {
      const cfg = POS_3D[p.id];
      if (!cfg) return;
      show(cfg.parts, { points: cfg.points, focus: cfg.focus, info: function () {
        infoEl.innerHTML = '';
        infoEl.appendChild(el('h4', '', tr(p.name)));
        const ol = el('ul', 'pts');
        p.points.forEach(function (pt, i) { const li = el('li', ''); li.appendChild(el('i', '', String(i + 1))); li.appendChild(document.createTextNode(tr(pt))); ol.appendChild(li); });
        infoEl.appendChild(ol);
      } });
    }

    // ---------- demos ----------
    // Each demo is a function of time returning the whole-body pose, where
    // the props are and which spot is being worked. Units are metres; the
    // floor is y = 0. Facing +X puts the right side at +Z, facing -X at -Z.
    let demo = null;
    const capEl = (function () {
      const c = el('div', 'rs-3d-cap'); c.hidden = true;
      const t = el('b', ''), s = el('span', ''), row = el('div', 'rs-3d-cap-row');
      const pb = el('button', 'rs3-b', ''), sb = el('button', 'rs3-b', '');
      pb.type = sb.type = 'button';
      pb.addEventListener('click', function () { if (!demo) return; demo.paused = !demo.paused; if (!demo.paused) demo.start = performance.now() - demo.at * 1000; capButtons(); });
      sb.addEventListener('click', function () { stopDemo(false); });
      row.appendChild(pb); row.appendChild(sb);
      c.appendChild(t); c.appendChild(s); c.appendChild(row);
      c._t = t; c._s = s; c._pb = pb; c._sb = sb;
      stage.appendChild(c);
      return c;
    })();
    // Floating name tag on the muscle being worked.
    const tagEl = el('div', 'rs-3d-tag'); tagEl.hidden = true; stage.appendChild(tagEl);
    function placeTag() {
      if (!demo || demo.anchor < 0) { tagEl.hidden = true; return; }
      const v = worldOfVertex(demo.anchor).project(S.camera);
      if (v.z > 1) { tagEl.hidden = true; return; }
      tagEl.hidden = false;
      tagEl.style.left = ((v.x + 1) / 2 * stage.clientWidth) + 'px';
      tagEl.style.top = ((1 - v.y) / 2 * stage.clientHeight) + 'px';
    }
    function capButtons() {
      capEl._pb.textContent = demo && demo.paused ? '▶ ' + T('Play', '播放') : '❚❚ ' + T('Pause', '暫停');
      capEl._sb.textContent = '✕ ' + T('Stop', '停止');
    }
    const CAPS = {
      place: L('Put your other ankle on the calf', '把另一腳的外踝放到小腿上'),
      sit: L('Sit back slowly to add weight', '屁股慢慢往後坐，加壓'),
      hold: L('Hold still 30 s, don’t rub', '停住 30 秒，不要揉'),
      next: L('Move to the next spot', '換下一個位置'),
      find: L('Find the edge of the calf, knee bent', '膝蓋彎曲，找小腿肚邊緣'),
      pump: L('Press in and pump the ankle 10×', '按住，勾腳、踩腳 10 次'),
      press: L('Press the heel down', '腳跟往下踩'),
      stretch: L('Hold the stretch 30 s', '維持伸展 30 秒'),
      release: L('Ease off', '放鬆'),
      roll: L('Roll slowly, 2–3 cm a second', '慢慢滾，每秒 2–3 公分'),
      spot: L('Sore spot: stop and breathe 20–30 s', '痠點：停住呼吸 20–30 秒'),
      turnout: L('Turn the leg out to reach the inner side', '腿往外轉，處理內側'),
      turnin: L('Turn the leg in to reach the outer side', '腿往內轉，處理外側'),
      arch: L('Arch gently over the roller', '在滾筒上輕輕往後仰'),
      stick: L('Roll the stick up and down with both hands', '雙手握住按摩棒，上下滾動'),
    };
    const DEMO_SPEED = L('Sped up for the demo', '示範速度已加快');

    // Lying/seated helpers.
    function legOverRoller(H, rx, h0, side, turnDeg, kneeUp, footUp) {
      const dir = vn([rx - H[0], h0 - H[1], 0]);
      const a = turnDeg * D2R * (side === 'R' ? 1 : -1);
      const base = kneeUp ? [0, 1, 0] : [0, -1, 0];
      const pole = [0, base[1] * Math.cos(a), Math.sin(a) * (kneeUp ? 1 : -1)];
      return { t: va(H, vm(dir, S.M.L * 0.996)), pole: pole, dir: footUp ? vn([dir[0] * 0.2, 1, Math.sin(a) * 0.5]) : vn([dir[0], -0.6, Math.sin(a) * 0.4]),
        n: footUp ? vn([1, -0.2, 0]) : vn([0.6, 1, 0]) };
    }
    function hipOf(root, up, fwd, side) { // world hip joint from the pelvis root
      const r = vn([fwd[1] * up[2] - fwd[2] * up[1], fwd[2] * up[0] - fwd[0] * up[2], fwd[0] * up[1] - fwd[1] * up[0]]);
      return va(root, vm(r, (side === 'R' ? 1 : -1) * S.M.hipW));
    }
    const flatHand = function (t, fingers) { return { t: t, dir: fingers, n: [0, -1, 0] }; };

    const DEMOS = {
      c_kneel: { chip: L('Calf: kneeling release', '小腿：跪姿放鬆'), dur: 19.2, xray: { segs: ['shankR'], parts: ['gastroc_med', 'gastroc_lat', 'soleus'] },
        cam: { az: 0.55, pol: 1.25, dist: 2.8 }, props: [],
        frame: function (t) {
          const M = S.M, zR = -M.hipW;
          const spots = [0.2, 0.42, 0.62, 0.8], per = 4.8;
          const i = Math.floor(t / per) % 4, u = t % per;
          const sPrev = spots[(i + 3) % 4], s = spots[i];
          const th = kf([[0, 6], [0.7, 6], [1.7, 34], [3.6, 34], [4.3, 6], [4.8, 6]], u);
          const hover = kf([[0, 0.07], [0.7, 0], [4.3, 0], [4.8, 0.07]], u);
          const sNow = u < 0.6 ? sPrev + (s - sPrev) * smooth(u / 0.6) : s;
          const kneeR = [0, 0.055, zR], ankleR = [M.leg.l2 * 0.97, 0.06, zR];
          const calf = function (ss) { return va(vl(kneeR, ankleR, ss), [0, 0.085, 0]); };
          const root = [Math.sin(th * D2R) * M.leg.l1, 0.055 + Math.cos(th * D2R) * M.leg.l1, 0];
          const up = vn([-1, 0.1 + th * 0.008, 0]);
          return {
            pose: { root: root, up: up, fwd: [-up[1], up[0], 0], abd: [0, 0, 0], chest: [-4, 0, 0], neck: [12, 0, 0], head: [12, 0, 0],
              legR: { t: ankleR, pole: [0, -1, 0], dir: [1, 0, 0], n: [0, 1, 0] },
              legL: { t: va(calf(sNow), [0, 0.05 + hover, 0]), pole: [-0.3, -1, 0.3], dir: vn([0.3, -0.3, -1]), n: vn([-1, 0.15, 0.1]) },
              armR: Object.assign(flatHand([-0.47, 0.05, -(M.shW + 0.03)], [-1, 0, 0]), { pole: [1, 0, -0.2] }),
              armL: Object.assign(flatHand([-0.47, 0.05, M.shW + 0.03], [-1, 0, 0]), { pole: [1, 0, 0.2] }) },
            cap: phase([[0, 'place'], [0.7, 'sit'], [1.7, 'hold'], [3.6, 'next']], u),
            pulse: u > 0.7 && u < 4.3 ? va(calf(s), [0, 0.02, 0]) : null, focus: [0, 0.32, 0],
          };
        } },
      c_soleus: { chip: L('Soleus: finger press', '比目魚肌：指壓'), dur: 13.8, xray: { segs: ['shankR'], parts: ['soleus'] },
        cam: { az: 0.35, pol: 1.15, dist: 1.9 }, props: ['bench'],
        frame: function (t) {
          const M = S.M, zR = M.hipW, zL = -M.hipW;
          const spots = [[[0.03, -0.13, -0.035], [0.7, 0, -0.7]], [[-0.035, -0.13, -0.035], [-0.7, 0, -0.7]], [[0, -0.24, -0.04], [0, 0, -1]]];
          const per = 4.6, i = Math.floor(t / per) % 3, u = t % per;
          const prev = spots[(i + 2) % 3], cur = spots[i], k = u < 0.8 ? smooth(u / 0.8) : 1;
          const lp = vl(prev[0], cur[0], k), ln = vn(vl(prev[1], cur[1], k));
          const phi = u < 0.8 ? 0 : Math.sin((u - 0.8) / 1.25 * Math.PI * 2) * 28 * D2R;
          const contact = function () { return onSeg('shank', 'R', lp); };
          const normal = function () { return vn(dirOnSeg('shank', 'R', ln)); };
          return {
            pose: { root: [0, 0.515, 0], up: vn([0.12, 1, 0]), fwd: [1, -0.12, 0], abd: [15, 0, 0], chest: [22, 0, 0], neck: [10, 0, 0], head: [22, 0, 0],
              legL: { t: [0.43, 0.06, zL - 0.03], pole: [1, 0.4, 0], dir: [1, 0, 0], n: [0, -1, 0] },
              legR: { t: function () { const lk = S.limbs.legL.knee; return [lk.x - 0.02, lk.y + 0.085, lk.z + 0.03]; }, pole: [0.3, 0.4, 1],
                dir: [0.1, Math.sin(phi), -Math.cos(phi)], n: [0, -Math.cos(phi), -Math.sin(phi)] },
              armR: Object.assign({ pole: [0.2, -0.6, 1] }, { t: function () { return handOn(contact(), normal(), 'R').t; }, dir: function () { const h = handOn(contact(), normal(), 'R'); return h.dir; }, n: function () { return vm(normal(), -1); } }),
              armL: Object.assign({ pole: [0.2, -0.6, -1] }, { t: function () { const c = va(contact(), [0, 0.05, 0]); return handOn(c, vm(normal(), -1), 'L').t; }, dir: function () { const c = va(contact(), [0, 0.05, 0]); return handOn(c, vm(normal(), -1), 'L').dir; }, n: function () { return normal(); } }) },
            cap: u < 0.8 ? 'find' : 'pump', pulse: u >= 0.8 ? contact : null, focus: [0.25, 0.45, 0.05],
          };
        } },
      c_gstretch: { chip: L('Calf stretch', '腓腸肌伸展'), dur: 7, xray: { segs: ['shankR'], parts: ['gastroc_med', 'gastroc_lat'] },
        cam: { az: 0.2, pol: 1.3, dist: 3.0 }, props: [], frame: function (t) { return stretchFrame(t, false); } },
      c_sstretch: { chip: L('Soleus stretch', '比目魚肌伸展'), dur: 7, xray: { segs: ['shankR'], parts: ['soleus', 'achilles'] },
        cam: { az: 0.2, pol: 1.3, dist: 3.0 }, props: [], frame: function (t) { return stretchFrame(t, true); } },
      r_calves: { chip: L('Roll: calves', '滾筒：小腿'), dur: 15, xray: { segs: ['shankR'], parts: ['gastroc_med', 'gastroc_lat', 'soleus'] },
        cam: { az: 0.55, pol: 1.2, dist: 2.6 }, props: ['roller'],
        frame: function (t) {
          const d = kf([[0, -0.26], [2.4, 0], [9.8, 0], [11.4, -0.24], [13.4, -0.24], [15, -0.26]], t);
          const turn = kf([[0, 0], [4.2, 0], [5.0, 30], [6.6, 30], [7.6, -30], [9.2, -30], [9.8, 0]], t);
          return seatedRoll(d, turn, 0.56, 0.045, 0.17, phase([[0, 'roll'], [2.4, 'spot'], [4.2, 'turnout'], [5.0, 'spot'], [6.6, 'turnin'], [7.6, 'spot'], [9.8, 'roll'], [11.4, 'spot']], t),
            [2.4, 4.2, 5.0, 6.6, 7.6, 9.2, 11.4, 13.4], t);
        } },
      r_hams: { chip: L('Roll: hamstrings', '滾筒：腿後側'), dur: 12, xray: { segs: ['thighR'], parts: ['bf_long', 'semiten', 'semimem'] },
        cam: { az: 0.55, pol: 1.2, dist: 2.6 }, props: ['roller'],
        frame: function (t) {
          const d = kf([[0, 0.2], [1.8, 0.2], [4.2, 0], [9, 0], [10.5, 0.2], [12, 0.2]], t);
          const turn = kf([[0, 0], [5.8, 0], [6.6, -28], [8.4, -28], [9, 0]], t);
          return seatedRoll(d, turn, 0.22, 0.06, 0.19, phase([[0, 'spot'], [1.8, 'roll'], [4.2, 'spot'], [5.8, 'turnin'], [6.6, 'spot'], [9, 'roll']], t),
            [0, 1.8, 4.2, 5.8, 6.6, 8.4], t);
        } },
      r_quads: { chip: L('Roll: quads', '滾筒：大腿前側'), dur: 14, xray: { segs: ['thighR'], parts: ['rect_fem', 'vast_lat', 'vast_med', 'vast_int'] },
        cam: { az: 0.55, pol: 1.2, dist: 2.7 }, props: ['roller'],
        frame: function (t) {
          const d = kf([[0, 0.36], [1.6, 0.36], [3.6, 0.08], [5.2, 0.08], [6.2, 0.08], [7.8, 0.08], [9.6, -0.2], [11.6, -0.2], [14, 0.36]], t);
          const turn = kf([[0, 0], [5.2, 0], [6.2, -25], [7.8, -25], [9.6, 25], [11.6, 25], [12.4, 0]], t);
          return proneRoll(d, turn, 0.25, phase([[0, 'spot'], [1.6, 'roll'], [3.6, 'spot'], [5.2, 'turnin'], [6.2, 'spot'], [7.8, 'turnout'], [9.6, 'spot'], [11.6, 'roll']], t),
            [0, 1.6, 3.6, 5.2, 6.2, 7.8, 9.6, 11.6], t);
        } },
      r_outer: { chip: L('Roll: outer thigh', '滾筒：大腿外側'), dur: 12, xray: { segs: ['thighR'], parts: ['vast_lat', 'it_band'] },
        cam: { az: 0.5, pol: 1.15, dist: 2.6 }, props: ['roller'],
        frame: function (t) {
          const M = S.M;
          const d = kf([[0, 0.28], [1.8, 0.28], [3.6, 0.08], [5.6, 0.08], [7.6, -0.14], [9.6, -0.14], [12, 0.28]], t);
          const root = [d, 0.29, 0], up = vn([-1, 0.1, 0]), fwd = [0, 0, 1];
          const rx = 0.18 + d / 2;
          const H = hipOf(root, up, fwd, 'R');
          const dir = vn([rx - H[0], 0.22 - H[1], 0]);
          return {
            pose: { root: root, up: up, fwd: fwd, abd: [0, 0, 0], chest: [0, -6, 0], neck: [0, -8, 0], head: [0, 0, 0],
              legR: { t: va(H, vm(dir, M.L * 0.996)), pole: [0, 0, 1], dir: [0.15, 0, 1], n: [1, 0, 0] },
              legL: { t: [0.3, 0.065, 0.3], pole: [0.2, 1, 0.6], dir: vn([0.7, 0, 0.7]), n: [0, -1, 0] },
              armR: Object.assign(flatHand([-0.5, 0.045, 0.24], [0, 0, 1]), { pole: [0, -1, -0.3] }),
              armL: Object.assign(flatHand([-0.32, 0.05, 0.34], vn([-0.3, 0, 1])), { pole: [0.3, 1, 0.3] }) },
            roller: { p: [rx, 0.075, -0.02], axis: 'z' },
            cap: phase([[0, 'spot'], [1.8, 'roll'], [3.6, 'spot'], [5.6, 'roll'], [7.6, 'spot'], [9.6, 'roll']], t),
            pulse: (t < 1.8 || (t > 3.6 && t < 5.6) || (t > 7.6 && t < 9.6)) ? [rx, 0.16, 0] : null, focus: [d + 0.05, 0.25, 0.05],
          };
        } },
      r_glutes: { chip: L('Roll: glutes', '滾筒：臀部'), dur: 10, xray: { segs: ['pelvis'], parts: ['glut_max', 'piriformis'] },
        cam: { az: 0.9, pol: 1.2, dist: 2.3 }, props: ['roller'],
        frame: function (t) {
          const d = kf([[0, 0], [1.5, 0], [3, 0.05], [4.5, 0.05], [6.5, -0.05], [8.5, -0.05], [10, 0]], t);
          const lean = kf([[0, 0.25], [3, 0.38], [4.5, 0.38], [6.5, 0.3], [10, 0.25]], t);
          return {
            pose: { root: [d, 0.26, 0.04], up: vn([-0.45, 1, lean]), fwd: [1, 0.45, 0], abd: [8, 0, 0], chest: [8, 0, 0], neck: [8, 0, 0], head: [12, 0, 0],
              legL: { t: [0.42, 0.06, -0.12], pole: [0.4, 1, 0], dir: [1, 0, 0], n: [0, -1, 0] },
              legR: { t: function () { const lk = S.limbs.legL.knee; return [lk.x - 0.03, lk.y + 0.08, lk.z + 0.02]; }, pole: [0.2, 0.4, 1], dir: vn([0.1, -0.2, -1]), n: vn([0, -1, -0.2]) },
              armR: Object.assign(flatHand([-0.3, 0.05, 0.25], [1, 0, 0]), { pole: [-1, 0, 0.2] }),
              armL: Object.assign(flatHand([-0.3, 0.05, -0.2], [1, 0, 0]), { pole: [-1, 0, -0.2] }) },
            roller: { p: [d / 2, 0.075, 0.05], axis: 'z' },
            cap: phase([[0, 'spot'], [1.5, 'roll'], [3, 'spot'], [4.5, 'roll'], [6.5, 'spot'], [8.5, 'roll']], t),
            pulse: function () { return pointOn(['glut_max'], 0.55, 'back'); }, focus: [d, 0.3, 0],
          };
        } },
      r_hipflex: { chip: L('Roll: hip flexors', '滾筒：髖屈肌'), dur: 9, xray: { segs: ['pelvis', 'thighR'], parts: ['iliacus', 'psoas', 'rect_fem'] },
        cam: { az: 0.75, pol: 1.15, dist: 2.5 }, props: ['roller'],
        frame: function (t) {
          const M = S.M;
          const d = kf([[0, 0], [2.5, 0], [3.5, 0.04], [5.5, 0.04], [6.5, -0.03], [8, -0.03], [9, 0]], t);
          const root = [d, 0.23, 0], up = vn([-1, 0.2, 0]), fwd = [-0.2, -1, 0];
          const H = hipOf(root, up, fwd, 'R'), rx = 0.04 + d / 2;
          const dir = vn([rx + 0.05 - H[0], 0.21 - H[1], 0]);
          return {
            pose: { root: root, up: up, fwd: fwd, abd: [0, 0, 0], chest: [-4, 0, 0], neck: [-12, 0, 0], head: [0, 0, 0],
              legR: { t: va(H, vm(dir, M.L * 0.996)), pole: [0, -1, 0], dir: vn([1, -0.5, 0]), n: vn([0.5, 1, 0]) },
              legL: { t: [0.35, 0.08, 0.45], pole: [0, 0.3, 1], dir: vn([1, 0, 0.3]), n: [0, -1, 0] },
              armR: Object.assign(flatHand([-0.78, 0.045, -0.12], [-1, 0, 0]), { pole: [0.3, -1, 0] }),
              armL: Object.assign(flatHand([-0.78, 0.045, 0.12], [-1, 0, 0]), { pole: [0.3, -1, 0] }) },
            roller: { p: [rx, 0.075, -0.09], axis: 'z' },
            cap: phase([[0, 'spot'], [2.5, 'roll'], [3.5, 'spot'], [5.5, 'roll'], [6.5, 'spot'], [8, 'roll']], t),
            pulse: (t < 2.5 || (t > 3.5 && t < 5.5)) ? function () { return pointOn(['iliacus'], 0.85, 'front'); } : null, focus: [d, 0.25, 0],
          };
        } },
      r_adductor: { chip: L('Roll: inner thigh', '滾筒：大腿內側'), dur: 10, xray: { segs: ['thighR'], parts: ['add_long', 'add_mag', 'gracilis'] },
        cam: { az: 1.05, pol: 1.0, dist: 2.6 }, props: ['roller'],
        frame: function (t) {
          const M = S.M;
          const dz = kf([[0, 0], [2, 0], [4, 0.14], [6, 0.14], [8, 0], [10, 0]], t);
          const root = [0, 0.17, dz], up = vn([-1, 0.15, 0]), fwd = [-0.15, -1, 0];
          return {
            pose: { root: root, up: up, fwd: fwd, abd: [0, 0, 0], chest: [-4, 0, 0], neck: [-12, 0, 0], head: [0, 0, 0],
              legR: { t: [0.32, 0.12, dz - M.hipW - 0.42], pole: [-0.3, -0.4, -1], dir: vn([1, -0.4, 0]), n: vn([0.4, 1, 0]) },
              legL: { t: [0.76, 0.07, dz + 0.12], pole: [0, -1, 0], dir: vn([1, -0.6, 0]), n: vn([0.6, 1, 0]) },
              armR: Object.assign(flatHand([-0.78, 0.045, -0.12 + dz], [-1, 0, 0]), { pole: [0.3, -1, 0] }),
              armL: Object.assign(flatHand([-0.78, 0.045, 0.12 + dz], [-1, 0, 0]), { pole: [0.3, -1, 0] }) },
            roller: { p: [0.06, 0.075, -0.4 + dz / 2], axis: 'x' },
            cap: phase([[0, 'spot'], [2, 'roll'], [4, 'spot'], [6, 'roll']], t),
            pulse: (t < 2 || (t > 4 && t < 6)) ? function () { return pointOn(['add_mag', 'gracilis'], t < 3 ? 0.55 : 0.3, 'in'); } : null, focus: [0.1, 0.2, dz - 0.25],
          };
        } },
      r_upperback: { chip: L('Roll: upper back', '滾筒：上背'), dur: 12, xray: { parts: ['rhomb_maj', 'rhomb_min', 'trap_mid'], both: true },
        cam: { az: 0.55, pol: 1.2, dist: 2.6 }, props: ['roller'],
        frame: function (t) {
          const d = kf([[0, -0.12], [2.2, 0.02], [4.6, 0.02], [6.4, 0.14], [8.6, 0.14], [10.2, -0.12], [12, -0.12]], t);
          const arch = kf([[0, 0], [2.2, 0], [3, -14], [4, -14], [4.6, 0], [6.4, 0], [7.2, -14], [8.2, -14], [8.6, 0]], t);
          const rx = -0.37 + d / 2;
          const headPt = function (side) { return onSeg('head', 'M', [side === 'R' ? -0.055 : 0.055, 0.07, -0.085]); };
          return {
            pose: { root: [d, 0.24, 0], up: vn([-1, 0.06, 0]), fwd: vn([0.06, 1, 0]), abd: [0, 0, 0], chest: [-6 + arch, 0, 0], neck: [22, 0, 0], head: [6, 0, 0],
              legR: { t: [0.42, 0.06, 0.15], pole: [0, 1, 0.1], dir: [1, 0, 0], n: [0, -1, 0] },
              legL: { t: [0.42, 0.06, -0.15], pole: [0, 1, -0.1], dir: [1, 0, 0], n: [0, -1, 0] },
              armR: { t: function () { return headPt('R'); }, pole: [0, 0.6, 1], dir: [0, 0.3, -1], n: [1, 0, 0] },
              armL: { t: function () { return headPt('L'); }, pole: [0, 0.6, -1], dir: [0, 0.3, 1], n: [1, 0, 0] } },
            roller: { p: [rx, 0.075, 0], axis: 'z' },
            cap: phase([[0, 'roll'], [2.2, 'arch'], [4.6, 'roll'], [6.4, 'arch'], [8.6, 'roll']], t),
            pulse: (t > 2.2 && t < 4.6) || (t > 6.4 && t < 8.6) ? [rx, 0.17, 0] : null, focus: [d - 0.2, 0.3, 0],
          };
        } },
      r_feet: { chip: L('Ball: feet', '按摩球：腳底'), dur: 11, xray: { segs: ['footR'], parts: ['fdb', 'abd_hal', 'abd_dm'] },
        cam: { az: 0.8, pol: 1.3, dist: 1.8 }, props: ['ball'],
        frame: function (t) {
          const M = S.M;
          const s = kf([[0, 0.12], [1.6, 0.12], [3.4, 0.5], [5.2, 0.5], [7, 0.9], [8.8, 0.9], [11, 0.12]], t);
          const c = -0.045 + s * 0.16, ax0 = 0.18;
          const ankleX = ax0 - c, bx = 0.18 + (ankleX - (ax0 - (-0.045 + 0.12 * 0.16))) / 2;
          const armDown = function (side) { const sh = onSeg('upperarm', side, [0, 0, 0]); return [sh[0] + 0.03, sh[1] - 0.52, sh[2] + (side === 'R' ? 0.04 : -0.04)]; };
          return {
            pose: { root: [0, M.hipH + 0.02, -0.03], up: [0, 1, 0], fwd: [1, 0, 0], abd: [3, 0, 0], chest: [3, 0, 0], neck: [8, 0, 0], head: [10, 0, 0],
              legL: { t: [0, M.ankleH, -0.1], pole: [1, 0, 0], dir: [1, 0, 0], n: [0, -1, 0] },
              legR: { t: [ankleX, 0.064 + 0.062, 0.1], pole: [1, 0, 0], dir: [1, 0, 0], n: [0, -1, 0] },
              armR: { t: function () { return armDown('R'); }, pole: [-1, 0, 0], dir: [0, -1, 0], n: [0, 0, -1] },
              armL: { t: function () { return armDown('L'); }, pole: [-1, 0, 0], dir: [0, -1, 0], n: [0, 0, 1] } },
            ball: [bx, 0.032, 0.1],
            cap: phase([[0, 'spot'], [1.6, 'roll'], [3.4, 'spot'], [5.2, 'roll'], [7, 'spot'], [8.8, 'roll']], t),
            pulse: (t < 1.6 || (t > 3.4 && t < 5.2) || (t > 7 && t < 8.8)) ? [bx, 0.07, 0.1] : null, focus: [0.05, 0.35, 0.05],
          };
        } },
      s_stick_quads: { chip: L('Stick: quads', '按摩棒：大腿'), dur: 9.6, xray: { segs: ['thighR'], parts: ['rect_fem', 'vast_lat', 'vast_med'] },
        cam: { az: 0.75, pol: 1.15, dist: 2.0 }, props: ['bench', 'stick'],
        frame: function (t) { return stickFrame(t, 'thigh'); } },
      s_stick_calves: { chip: L('Stick: calves', '按摩棒：小腿'), dur: 9.6, xray: { segs: ['shankR'], parts: ['gastroc_med', 'gastroc_lat', 'soleus'] },
        cam: { az: -0.35, pol: 1.15, dist: 2.0 }, props: ['bench', 'stick'],
        frame: function (t) { return stickFrame(t, 'shank'); } },
    };

    function stretchFrame(t, bent) {
      const M = S.M, zR = -M.hipW;
      const hl = kf([[0, 0.06], [1.5, 0], [5.5, 0], [6.5, 0.06], [7, 0.06]], t);
      const phi = hl * 6;
      const ankleR = [0.4, 0.06 + hl, zR * 0.6];
      const root = bent ? [0.16, 0.6 + hl * 0.5, 0] : [0.06, 0.74 + hl, 0];
      const up = vn(bent ? [-1, -0.38, 0] : [-1, -0.55, 0]);
      return {
        pose: { root: root, up: up, fwd: [-up[1], up[0], 0], abd: [4, 0, 0], chest: [4, 0, 0], neck: [5, 0, 0], head: [18, 0, 0],
          legR: { t: ankleR, pole: bent ? [-1, 0.2, 0] : [-1, 0, 0], dir: [-Math.cos(phi), -Math.sin(phi), 0], n: [Math.sin(phi), -Math.cos(phi), 0] },
          legL: { t: [0.5, 0.17 + hl, zR * 0.15], pole: [-1, 0.3, 0], dir: vn([-0.6, -1, 0.2]), n: vn([-1, 0.6, 0]) },
          armR: Object.assign(flatHand([-0.6, 0.05, -(M.shW + 0.03)], [-1, 0, 0]), { pole: [1, 0, 0] }),
          armL: Object.assign(flatHand([-0.6, 0.05, M.shW + 0.03], [-1, 0, 0]), { pole: [1, 0, 0] }) },
        cap: phase([[0, 'press'], [1.5, 'stretch'], [5.5, 'release']], t),
        pulse: t > 1.5 && t < 5.5 ? function () { return onSeg('shank', 'R', bent ? [0, -0.25, -0.045] : [0, -0.12, -0.06]); } : null, focus: [0.1, 0.4, 0],
      };
    }
    function seatedRoll(d, turn, x0, halfThick, hipY, cap, holds, t) {
      const root = [d, hipY, 0], up = vn([-0.8, 0.75, 0]), fwd = vn([0.75, 0.8, 0]);
      const rx = x0 + d / 2, h0 = 0.15 + halfThick;
      const HR = hipOf(root, up, fwd, 'R'), HL = hipOf(root, up, fwd, 'L');
      let hold = false;
      for (let i = 0; i < holds.length; i += 2) if (t >= holds[i] && t < holds[i + 1]) hold = true;
      return {
        pose: { root: root, up: up, fwd: fwd, abd: [8, 0, 0], chest: [12, 0, 0], neck: [14, 0, 0], head: [16, 0, 0],
          legR: legOverRoller(HR, rx, h0, 'R', turn, true, true), legL: legOverRoller(HL, rx, h0, 'L', turn, true, true),
          armR: Object.assign(flatHand([-0.3, 0.05, 0.2], [1, 0, 0]), { pole: [-1, 0, 0.2] }),
          armL: Object.assign(flatHand([-0.3, 0.05, -0.2], [1, 0, 0]), { pole: [-1, 0, -0.2] }) },
        roller: { p: [rx, 0.075, 0], axis: 'z' },
        cap: cap, pulse: hold ? [rx, h0 - halfThick + 0.005, S.M.hipW] : null, focus: [d + 0.3, 0.22, 0],
      };
    }
    function proneRoll(d, turn, x0, cap, holds, t) {
      const root = [d, 0.24, 0], up = vn([-1, 0.12, 0]), fwd = [-0.12, -1, 0];
      const rx = x0 + d / 2, h0 = 0.215;
      const HR = hipOf(root, up, fwd, 'R'), HL = hipOf(root, up, fwd, 'L');
      let hold = false;
      for (let i = 0; i < holds.length; i += 2) if (t >= holds[i] && t < holds[i + 1]) hold = true;
      return {
        pose: { root: root, up: up, fwd: fwd, abd: [0, 0, 0], chest: [-5, 0, 0], neck: [-14, 0, 0], head: [0, 0, 0],
          legR: legOverRoller(HR, rx, h0, 'R', turn, false, false), legL: legOverRoller(HL, rx, h0, 'L', turn, false, false),
          armR: Object.assign(flatHand([-0.8, 0.045, -0.12], [-1, 0, 0]), { pole: [0.3, -1, 0] }),
          armL: Object.assign(flatHand([-0.8, 0.045, 0.12], [-1, 0, 0]), { pole: [0.3, -1, 0] }) },
        roller: { p: [rx, 0.075, 0], axis: 'z' },
        cap: cap, pulse: hold ? [rx, 0.155, -S.M.hipW] : null, focus: [d + 0.1, 0.25, 0],
      };
    }
    function stickFrame(t, seg) {
      const M = S.M, zR = M.hipW, zL = -M.hipW;
      const s = 0.5 + 0.35 * Math.sin(t / 2.4 * Math.PI * 2 - Math.PI / 2);
      const thigh = seg === 'thigh';
      const len = thigh ? M.leg.l1 : M.leg.l2;
      const center = function () { return onSeg(seg, 'R', [0, -s * len, thigh ? 0.08 : -0.075]); };
      const axis = function () { return vn(dirOnSeg(seg, 'R', [1, 0, 0])); };
      const nrm = function () { return vn(dirOnSeg(seg, 'R', thigh ? [0, 0, 1] : [0, 0, -1])); };
      const handle = function (side) {
        const c = center(), a = axis();
        const e1 = va(c, vm(a, 0.205)), e2 = va(c, vm(a, -0.205));
        return (side === 'R') === (e1[2] > e2[2]) ? e1 : e2;
      };
      const hand = function (side) { return handOn(handle(side), nrm(), side); };
      return {
        pose: { root: [0, 0.515, 0], up: vn([0.15, 1, 0]), fwd: [1, -0.15, 0], abd: [thigh ? 12 : 22, 0, 0], chest: [thigh ? 14 : 26, 0, 0], neck: [10, 0, 0], head: [20, 0, 0],
          legR: thigh ? { t: [0.66, 0.07, zR + 0.02], pole: [0, 1, 0], dir: vn([0.3, 1, 0]), n: vn([1, -0.3, 0]) }
            : { t: [0.36, 0.06, zR + 0.03], pole: [1, 0.3, 0], dir: [1, 0, 0], n: [0, -1, 0] },
          legL: { t: [0.42, 0.06, zL - 0.04], pole: [1, 0.4, 0], dir: [1, 0, 0], n: [0, -1, 0] },
          armR: { t: function () { return hand('R').t; }, pole: [-0.2, -0.5, 1], dir: function () { return hand('R').dir; }, n: function () { return hand('R').n; } },
          armL: { t: function () { return hand('L').t; }, pole: [-0.2, -0.5, -1], dir: function () { return hand('L').dir; }, n: function () { return hand('L').n; } } },
        stick: { c: center, axis: axis, rot: s * len / 0.018 },
        cap: 'stick', pulse: function () { const c = center(); return va(c, vm(nrm(), -0.005)); }, focus: [0.3, 0.45, 0.05],
      };
    }

    function startDemo(p) {
      const d = DEMOS[p.id];
      if (!d) return;
      if (!S) { pending = { demo: p }; ensure(); return; }
      stopDemo(true);
      S.selected = []; clearMarkers();
      demo = { p: p, d: d, start: performance.now(), at: 0, paused: false, cap: null, anchor: -1 };
      // Anchor the name tag at the middle of the first worked muscle (right side).
      const tp = d.xray && S.parts[d.xray.parts[0]];
      if (tp) {
        const Pa = S.body.geometry.attributes.position.array, c = [0, 0, 0];
        for (let v = tp.start; v < tp.start + tp.count; v++) for (let a = 0; a < 3; a++) c[a] += Pa[v * 3 + a] / tp.count;
        let bd = Infinity;
        for (let v = tp.start; v < tp.start + tp.count; v++) {
          const dd = (Pa[v * 3] - c[0]) ** 2 + (Pa[v * 3 + 1] - c[1]) ** 2 + (Pa[v * 3 + 2] - c[2]) ** 2;
          if (dd < bd) { bd = dd; demo.anchor = v; }
        }
        const verb = { stretch: T('Stretching', '伸展'), roll: T('Rolling', '滾壓'), stick: T('Rolling', '滾壓'), massage: T('Pressing', '按壓') }[p.kind] || '';
        tagEl.innerHTML = '';
        tagEl.appendChild(el('small', '', verb));
        tagEl.appendChild(el('b', '', tr(p.targets).split(/[（(,，]/)[0].trim()));
      }
      S.roller.visible = d.props.indexOf('roller') !== -1;
      S.ball.visible = d.props.indexOf('ball') !== -1;
      S.stick.visible = d.props.indexOf('stick') !== -1;
      S.bench.visible = d.props.indexOf('bench') !== -1;
      if (S.bench.visible) S.bench.position.set(-0.12, 0.22, 0);
      S.auto = false;
      S.goal.az = nearestAz(d.cam.az); S.goal.pol = d.cam.pol; S.goal.dist = d.cam.dist;
      applyLook();
      capEl.hidden = false; capButtons();
      demoTick(performance.now());
      infoEl.innerHTML = '';
      infoEl.appendChild(el('h4', '', tr(p.name)));
      if (p.points && p.points.length) {
        const ol = el('ul', 'pts');
        p.points.forEach(function (pt, i) { const li = el('li', ''); li.appendChild(el('i', '', String(i + 1))); li.appendChild(document.createTextNode(tr(pt))); ol.appendChild(li); });
        infoEl.appendChild(ol);
      }
      drawChips(); drawBar();
      stage.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      loop();
    }
    function stopDemo(quiet) {
      if (!demo) return;
      demo = null;
      capEl.hidden = true; tagEl.hidden = true;
      ['roller', 'ball', 'stick', 'bench', 'ring'].forEach(function (k) { S[k].visible = false; });
      applyPose(standPose());
      applyLook();
      if (!quiet) { frameStanding('whole'); S.goal.az = nearestAz(0.5); S.goal.pol = 1.4; clearSel(); }
      drawChips();
    }
    function demoTick(now) {
      const d = demo.d;
      demo.at = Math.max(0, (now - demo.start) / 1000) % d.dur; // a frame can be stamped just before the start
      demoFrame(demo.at, now);
    }
    function demoFrame(at, now) {
      const F = demo.d.frame(at);
      applyPose(F.pose);
      if (F.roller) {
        const r = S.roller;
        r.position.set(F.roller.p[0], F.roller.p[1], F.roller.p[2]);
        if (F.roller.axis === 'z') r.rotation.set(Math.PI / 2, 0, 0); else r.rotation.set(0, 0, Math.PI / 2);
        const roll = (F.roller.axis === 'z' ? -F.roller.p[0] : F.roller.p[2]) / 0.075;
        r.rotateY(roll);
      }
      if (F.ball) { S.ball.position.set(F.ball[0], F.ball[1], F.ball[2]); S.ball.rotation.z = -F.ball[0] / 0.032; }
      if (F.stick) {
        const c = F.stick.c(), a = F.stick.axis();
        S.stick.position.set(c[0], c[1], c[2]);
        S.stick.quaternion.setFromUnitVectors(new S.THREE.Vector3(0, 1, 0), V3(a));
        S.stick.rotateY(F.stick.rot);
      }
      const pulse = F.pulse && demo.p.kind !== 'stretch' ? res(F.pulse) : null; // stretches: the see-through window says enough
      if (pulse) {
        S.ring.visible = true;
        S.ring.position.set(pulse.x !== undefined ? pulse.x : pulse[0], pulse.y !== undefined ? pulse.y : pulse[1], pulse.z !== undefined ? pulse.z : pulse[2]);
        const k = 0.05 + 0.015 * Math.sin(now / 150);
        S.ring.scale.set(k, k, 1);
      } else S.ring.visible = false;
      if (F.cap !== demo.cap) {
        demo.cap = F.cap;
        capEl._t.textContent = tr(CAPS[F.cap]);
        capEl._s.textContent = tr(DEMO_SPEED);
      }
      placeTag();
      const f = F.focus || [0, 0.5, 0];
      S.goal.target.lerp(new S.THREE.Vector3(f[0], f[1], f[2]), 0.05);
      S.dirty = true;
    }

    function drawBar() {
      barEl.innerHTML = '';
      function group(items, cur, fn) {
        const g = el('div', 'grp');
        items.forEach(function (it) {
          const b = el('button', 'rs3-b' + (it[0] === cur ? ' active' : ''), it[1]); b.type = 'button';
          b.addEventListener('click', function () { ensure(); fn(it[0]); });
          g.appendChild(b);
        });
        barEl.appendChild(g);
      }
      group([['skin', T('Skin', '皮膚')], ['muscles', T('Muscles', '肌肉')]], view3d, function (m) {
        if (!S) return;
        view3d = m; applyLook(); drawBar();
        if (!demo && !S.selected.length) clearSel();
      });
      group([['front', T('Front', '正面')], ['side', T('Side', '側面')], ['back', T('Back', '背面')]], curView, view);
      const reset = el('button', 'rs3-b', T('Reset', '重置')); reset.type = 'button';
      reset.addEventListener('click', function () { if (S) { stopDemo(true); S.selected = []; clearMarkers(); applyPose(standPose()); frameStanding('whole'); applyLook(); clearSel(); S.auto = true; drawBar(); } });
      const g = el('div', 'grp'); g.appendChild(reset); barEl.appendChild(g);
    }
    function drawChips() {
      chipsEl.innerHTML = '';
      Object.keys(DEMOS).forEach(function (id) {
        const p = byId[id];
        if (!p) return;
        const b = el('button', 'rs3-chip' + (demo && demo.p.id === id ? ' active' : ''), '▶ ' + tr(DEMOS[id].chip || p.name)); b.type = 'button';
        b.addEventListener('click', function () { V.demo(p); });
        chipsEl.appendChild(b);
      });
    }
    function relabel() {
      document.getElementById('rs3d-title').textContent = T('3D demo', '3D 示範');
      document.getElementById('rs3d-hint').textContent = T('Drag to turn · pinch to zoom', '拖曳旋轉 · 雙指縮放');
      document.getElementById('rs3d-credit').textContent = T('3D model: BodyParts3D, © The Database Center for Life Science, CC BY-SA 2.1 JP.',
        '3D 模型：BodyParts3D，© The Database Center for Life Science（日本生命科學資料庫中心），CC BY-SA 2.1 JP。');
      if (!S) loadingEl.textContent = T('Loading 3D model…', '載入 3D 模型中…');
      drawBar(); drawChips();
      if (S && !demo) { if (S.selected.length === 1) infoFor(S.selected[0]); else if (!S.selected.length) clearSel(); }
    }
    if (window.__RS3D_TEST) window.__RS3D_TEST.api = {
      S: function () { return S; }, pose: applyPose, stand: standPose,
      seek: function (t) { demo.paused = true; demo.at = t; for (let i = 0; i < 90; i++) demoFrame(t, 0); const g = S.goal; S.az = g.az; S.pol = g.pol; S.dist = g.dist; S.target.copy(g.target); S.dirty = true; },
      snapCam: function () { const g = S.goal; S.az = g.az; S.pol = g.pol; S.dist = g.dist; S.target.copy(g.target); S.dirty = true; },
    };
    return { ensure: ensure, show: show, showPosition: showPosition, demo: startDemo, hasDemo: function (id) { return !!DEMOS[id]; }, relabel: relabel,
      wake: function () { if (S) { S.visible = true; S.dirty = true; resize(); loop(); } } };
  })();

  // ---------- sessions log ----------
  function sessions() { try { return JSON.parse(localStorage.getItem(SKEY) || '[]'); } catch (e) { return []; } }
  function logSession(s) {
    const list = sessions().concat([s]).slice(-300);
    try { localStorage.setItem(SKEY, JSON.stringify(list)); } catch (e) {}
    if (db) db.doc('rollstretch/sessions').set({ v: list }).catch(function () {});
  }

  // ---------- suggestions: recent Garmin workouts + open injury-log entries ----------
  function suggestions() {
    const out = {};
    function add(id, why) { if (!out[id]) out[id] = why; }
    let injuries = [];
    try { injuries = (JSON.parse(localStorage.getItem('dawnpatrol-injury-log') || '[]') || []).filter(function (e) { return e && !e.resolved; }); } catch (e) {}
    const EN = { achilles: 'Achilles', ankle: 'ankle', shin: 'shin', knee: 'knee', hip: 'hip', back: 'back', shoulder: 'shoulder' };
    injuries.forEach(function (e) {
      const part = String(e.part || '');
      if (['achilles', 'ankle', 'shin'].indexOf(part) !== -1) add('calf_care', T('Your injury log: ', '傷痛紀錄：') + T(EN[part] || part, { achilles: '跟腱', ankle: '腳踝', shin: '小腿前側' }[part]));
      if (part === 'knee' || part === 'hip') add('after_ride', T('Your injury log: ', '傷痛紀錄：') + T(EN[part] || part, part === 'knee' ? '膝蓋' : '髖部'));
      if (part === 'back' || part === 'shoulder') add('quick', T('Your injury log: ', '傷痛紀錄：') + T(EN[part] || part, part === 'back' ? '背' : '肩膀'));
    });
    const today = isoOf(new Date());
    const y = new Date(); y.setDate(y.getDate() - 1);
    const yest = isoOf(y);
    // A host page can supply recent sessions live (the beta keeps them on-device).
    const recent = typeof window.__enduralRecent === 'function' ? window.__enduralRecent() : RECENT;
    recent.forEach(function (a) {
      if (a.date !== today && a.date !== yest) return;
      const when = a.date === today ? T('today', '今天') : T('yesterday', '昨天');
      if (a.sport === 'bike') add('after_ride', T('You rode ', '你') + when + T(' (' + a.mins + ' min)', '騎車 ' + a.mins + ' 分鐘'));
      if (a.sport === 'run') add('after_run', T('You ran ', '你') + when + T(' (' + a.mins + ' min)', '跑步 ' + a.mins + ' 分鐘'));
    });
    return out;
  }

  // ---------- guided timer ----------
  let player = null; // {routine, steps, i, left, paused, endAt, between}
  let tick = null;
  let audio = null;
  function beep(freq) {
    try {
      if (!audio) audio = new (window.AudioContext || window.webkitAudioContext)();
      const o = audio.createOscillator(), g = audio.createGain();
      o.frequency.value = freq || 880; o.connect(g); g.connect(audio.destination);
      g.gain.setValueAtTime(0.0001, audio.currentTime);
      g.gain.exponentialRampToValueAtTime(0.25, audio.currentTime + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, audio.currentTime + 0.35);
      o.start(); o.stop(audio.currentTime + 0.4);
    } catch (e) { /* sound is optional */ }
    try { if (navigator.vibrate) navigator.vibrate(200); } catch (e) {}
  }
  function startSteps(name, steps, routineId) {
    beep(660);
    player = { name: name, routineId: routineId, steps: steps, i: 0, left: steps[0].secs, paused: false, between: 0, started: Date.now() };
    player.endAt = Date.now() + player.left * 1000;
    clearInterval(tick);
    tick = setInterval(step, 200);
    renderPlayer();
    page.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
  function startRoutine(r) {
    startSteps(tr(r.name), r.steps.map(function (s) { return { p: s[0], side: s[1], secs: s[2], spot: s.length > 3 ? s[3] : null }; }), r.id);
  }
  function startPosition(p) {
    const steps = [];
    if (p.sides === 2) { steps.push({ p: p.id, side: 'L', secs: p.secs, spot: null }); steps.push({ p: p.id, side: 'R', secs: p.secs, spot: null }); }
    else steps.push({ p: p.id, side: '', secs: p.secs, spot: null });
    startSteps(tr(p.name), steps, p.id);
  }
  function stopPlayer(finished) {
    clearInterval(tick);
    if (finished && player) {
      logSession({ at: Date.now(), id: player.routineId, name: player.name, secs: Math.round((Date.now() - player.started) / 1000),
        areas: Array.from(new Set(player.steps.map(function (s) { return byId[s.p] ? byId[s.p].area : ''; }))) });
      beep(1046);
    }
    player = finished ? { done: true, name: player && player.name } : null;
    renderPlayer();
    renderLog();
  }
  function step() {
    if (!player || player.done || player.paused) return;
    const now = Date.now();
    if (player.between) {
      if (now >= player.between) { player.between = 0; player.endAt = now + player.left * 1000; beep(660); }
      updatePlayer();
      return;
    }
    player.left = Math.max(0, Math.ceil((player.endAt - now) / 1000));
    if (player.left <= 0) {
      if (player.i + 1 >= player.steps.length) { stopPlayer(true); return; }
      beep(880);
      player.i += 1;
      player.left = player.steps[player.i].secs;
      player.between = now + 4000; // 4 s to switch position
      renderPlayer();
      return;
    }
    updatePlayer();
  }
  function updatePlayer() {
    const ring = document.getElementById('rs-ring-fill');
    const num = document.getElementById('rs-ring-num');
    if (!ring || !player || player.done) return;
    const st = player.steps[player.i];
    const C = 2 * Math.PI * 42;
    if (player.between) {
      const s = Math.max(0, Math.ceil((player.between - Date.now()) / 1000));
      num.textContent = s;
      ring.style.strokeDasharray = '0 ' + C;
      return;
    }
    num.textContent = player.left;
    ring.style.strokeDasharray = (C * (player.left / st.secs)).toFixed(1) + ' ' + C.toFixed(1);
  }
  function renderPlayer() {
    const host = document.getElementById('rs-player');
    host.innerHTML = '';
    if (!player) return;
    const box = el('div', 'rs-player');
    if (player.done) {
      box.style.gridTemplateColumns = '1fr';
      const d = el('div', 'rs-now');
      d.appendChild(el('h4', 'rs-done-flash', '✓ ' + T('Done: ', '完成：') + player.name));
      d.appendChild(el('p', '', T('Saved to your log below. Drink some water.', '已記錄在下方。記得喝水。')));
      const b = el('button', 'rs-btn ghost small', T('Close', '關閉')); b.type = 'button';
      b.addEventListener('click', function () { player = null; renderPlayer(); });
      d.appendChild(b);
      box.appendChild(d);
      host.appendChild(box);
      return;
    }
    const st = player.steps[player.i];
    const p = byId[st.p];
    const ring = el('div', 'rs-ring');
    const NS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(NS, 'svg'); svg.setAttribute('viewBox', '0 0 96 96');
    const c1 = document.createElementNS(NS, 'circle'); c1.setAttribute('cx', 48); c1.setAttribute('cy', 48); c1.setAttribute('r', 42); c1.setAttribute('style', 'fill:none;stroke:var(--fill);stroke-width:8');
    const c2 = document.createElementNS(NS, 'circle'); c2.setAttribute('cx', 48); c2.setAttribute('cy', 48); c2.setAttribute('r', 42); c2.id = 'rs-ring-fill';
    c2.setAttribute('style', 'fill:none;stroke:' + (player.between ? 'var(--text-secondary)' : 'var(--accent)') + ';stroke-width:8;stroke-linecap:round');
    svg.appendChild(c1); svg.appendChild(c2); ring.appendChild(svg);
    ring.appendChild(el('b', '', '')).id = 'rs-ring-num';
    box.appendChild(ring);
    const now = el('div', 'rs-now');
    now.appendChild(el('div', 'rs-prog', player.name + ' · ' + (player.i + 1) + ' / ' + player.steps.length + (player.between ? ' · ' + T('get into position', '準備下一個姿勢') : '')));
    now.appendChild(el('h4', '', tr(p.name) + (st.side ? ' · ' + sideName(st.side) : '')));
    const spot = st.spot !== null && p.points[st.spot] ? tr(p.points[st.spot]) : p.points.map(tr).join(' · ');
    now.appendChild(el('p', '', (st.spot !== null ? T('Spot: ', '位置：') : T('Spots: ', '位置：')) + spot));
    const row = el('div', 'rs-row');
    const pb = el('button', 'rs-btn small', player.paused ? T('Resume', '繼續') : T('Pause', '暫停')); pb.type = 'button';
    pb.addEventListener('click', function () {
      if (player.paused) { player.paused = false; player.endAt = Date.now() + player.left * 1000; }
      else player.paused = true;
      renderPlayer();
    });
    const sk = el('button', 'rs-btn ghost small', T('Skip', '跳過')); sk.type = 'button';
    sk.addEventListener('click', function () { player.endAt = Date.now(); player.between = 0; player.paused = false; step(); });
    const sp = el('button', 'rs-btn ghost small', T('Stop', '停止')); sp.type = 'button';
    sp.addEventListener('click', function () { stopPlayer(false); });
    row.appendChild(pb); row.appendChild(sk); row.appendChild(sp);
    now.appendChild(row);
    box.appendChild(now);
    host.appendChild(box);
    updatePlayer();
  }

  // ---------- page ----------
  function card(title, sub) {
    const c = el('div', 'rs-card');
    c.appendChild(el('h3', '', title));
    if (sub) c.appendChild(el('p', 'rs-sub', sub));
    return c;
  }
  // A card that folds away; whether it's open is remembered per viewer.
  const FKEY = 'endural-rs-folds';
  let folds = {};
  try { folds = JSON.parse(localStorage.getItem(FKEY) || '{}') || {}; } catch (e) {}
  function foldCard(id, title, openByDefault) {
    const c = el('details', 'rs-card rs-fold');
    c.open = id in folds ? !!folds[id] : openByDefault;
    const sm = el('summary', '');
    sm.appendChild(el('h3', '', title));
    c.appendChild(sm);
    c.addEventListener('toggle', function () {
      folds[id] = c.open;
      try { localStorage.setItem(FKEY, JSON.stringify(folds)); } catch (e) {}
    });
    return c;
  }
  function routineSecs(r) { return r.steps.reduce(function (s, x) { return s + x[2]; }, 0) + (r.steps.length - 1) * 4; }
  function posCard(p) {
    const box = el('div', 'rs-pos');
    const b = el('div', 'rs-pos-body');
    const h = el('h4', '');
    h.appendChild(el('span', 'rs-kind ' + p.kind, { roll: T('Roller', '滾筒'), stick: T('Stick', '按摩棒'), massage: T('Massage', '按摩'), stretch: T('Stretch', '伸展') }[p.kind]));
    h.appendChild(document.createTextNode(tr(p.name)));
    b.appendChild(h);
    b.appendChild(el('div', 'rs-target', tr(p.targets) + ' · ⏱ ' + tr(p.time)));
    const pts = el('div', 'rs-points');
    p.points.forEach(function (pt, i) { const s = el('span', ''); s.appendChild(el('i', '', String(i + 1))); s.appendChild(document.createTextNode(tr(pt))); pts.appendChild(s); });
    b.appendChild(pts);
    const how = el('details', 'rs-how');
    how.appendChild(el('summary', '', T('How to do it', '怎麼做')));
    const ol = el('ol', 'rs-steps');
    p.how.forEach(function (x) { ol.appendChild(el('li', '', tr(x))); });
    how.appendChild(ol);
    b.appendChild(how);
    b.appendChild(el('div', 'rs-avoid', '⚠ ' + tr(p.avoid)));
    const act = el('div', 'rs-pos-actions');
    const st = el('button', 'rs-btn small', T('Start timer', '開始計時')); st.type = 'button';
    st.addEventListener('click', function () { startPosition(p); });
    const dn = el('button', 'rs-btn ghost small', T('Mark done', '標記完成')); dn.type = 'button';
    dn.addEventListener('click', function () {
      logSession({ at: Date.now(), id: p.id, name: tr(p.name), secs: p.secs * p.sides, areas: [p.area] });
      dn.textContent = '✓ ' + T('Saved', '已記錄'); dn.disabled = true;
      renderLog();
    });
    act.appendChild(st); act.appendChild(dn);
    if (V.hasDemo(p.id)) {
      const dm = el('button', 'rs-btn small', '▶ ' + T('Demo', '示範')); dm.type = 'button';
      dm.addEventListener('click', function () { V.demo(p); });
      act.insertBefore(dm, act.firstChild);
      st.className = 'rs-btn ghost small';
    }
    else if (POS_3D[p.id]) {
      const v3 = el('button', 'rs-btn ghost small', T('Show in 3D', '用 3D 看')); v3.type = 'button';
      v3.addEventListener('click', function () { V.showPosition(p); });
      act.appendChild(v3);
    }
    b.appendChild(act);
    box.appendChild(b);
    return box;
  }
  function renderLog() {
    const host = document.getElementById('rs-log-host');
    if (!host) return;
    host.innerHTML = '';
    const list = sessions();
    const weekAgo = Date.now() - 7 * 86400000;
    const week = list.filter(function (s) { return s.at >= weekAgo; });
    const areas = {};
    week.forEach(function (s) { (s.areas || []).forEach(function (a) { areas[a] = (areas[a] || 0) + 1; }); });
    const areaNames = { calves: T('calves', '小腿'), thighs: T('thighs', '大腿'), hips: T('hips', '臀髖'), back: T('back', '背'), feet: T('feet', '腳底') };
    host.appendChild(el('p', 'rs-sub', week.length
      ? T('This week: ', '這週：') + week.length + T(' session(s) · ', ' 次 · ') + Object.keys(areas).map(function (a) { return (areaNames[a] || a) + ' ×' + areas[a]; }).join(', ')
      : T('Nothing logged this week yet.', '這週還沒有紀錄。')));
    const box = el('div', 'rs-log');
    list.slice(-8).reverse().forEach(function (s) {
      const r = el('div', '');
      r.appendChild(el('b', '', s.name));
      r.appendChild(el('span', '', new Date(s.at).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) + ' · ' + mins(s.secs || 60) + ' min'));
      box.appendChild(r);
    });
    host.appendChild(box);
  }
  function render() {
    document.getElementById('rs-title').textContent = T('Roll & Stretch', '放鬆伸展');
    document.getElementById('rs-lede').textContent = T('Tap a demo under the 3D body to watch it, then start the timer.', '點 3D 人體下方的示範觀看，再開始計時。');
    document.getElementById('rs-foot').textContent = T('General guidance, not medical advice. Sharp pain, numbness or pain that lasts more than a few days: see a physio.',
      '一般保養建議，不是醫療建議。刺痛、麻，或痛超過幾天沒好，請找物理治療師。');
    page.querySelectorAll('[data-rs-lang]').forEach(function (b) { b.classList.toggle('active', b.getAttribute('data-rs-lang') === lang); });
    renderPlayer();
    V.relabel();
    const body = document.getElementById('rs-body');
    body.innerHTML = '';

    // routines (+ suggestions)
    const sug = suggestions();
    const c0 = foldCard('routines', T('Routines', '放鬆流程'), true);
    c0.appendChild(el('p', 'rs-sub', T('Beeps when it’s time to switch.', '時間到會嗶一聲換下一個。')));
    const rg = el('div', 'rs-routines');
    ROUTINES.slice().sort(function (a, b) { return (sug[b.id] ? 1 : 0) - (sug[a.id] ? 1 : 0); }).forEach(function (r) {
      const box = el('div', 'rs-routine' + (sug[r.id] ? ' suggested' : ''));
      if (sug[r.id]) box.appendChild(el('span', 'rs-why', '★ ' + T('Suggested · ', '推薦 · ') + sug[r.id]));
      box.appendChild(el('b', '', tr(r.name)));
      box.appendChild(el('span', '', '≈ ' + mins(routineSecs(r)) + ' min · ' + r.steps.length + T(' steps', ' 步')));
      const names = Array.from(new Set(r.steps.map(function (s) { return tr(byId[s[0]].name); })));
      box.appendChild(el('span', '', names.join(' · ')));
      const b = el('button', 'rs-btn small', T('Start', '開始')); b.type = 'button'; b.style.alignSelf = 'flex-start'; b.style.marginTop = '4px';
      b.addEventListener('click', function () { startRoutine(r); });
      box.appendChild(b);
      rg.appendChild(box);
    });
    c0.appendChild(rg);
    body.appendChild(c0);

    // calf guide
    const c1 = foldCard('calf', T('Calf guide', '小腿指南'), false);
    const ml = el('div', 'rs-muscles');
    MUSCLES.forEach(function (m) {
      const b = el('button', 'rs-muscle'); b.type = 'button';
      b.appendChild(el('b', '', tr(m.name) + '  ›'));
      b.appendChild(el('span', '', tr(m.text)));
      b.addEventListener('click', function () { V.show(CALF_3D[m.id], { focus: 'calf', points: [[CALF_3D[m.id], 0.4, 'back']] }); });
      ml.appendChild(b);
    });
    c1.appendChild(ml);
    c1.appendChild(el('div', 'rs-label', T('Everyday care', '日常保養')));
    const cl = el('ul', 'rs-list');
    CARE.forEach(function (x) { cl.appendChild(el('li', '', tr(x))); });
    c1.appendChild(cl);
    body.appendChild(c1);

    // roller rules
    const c2 = foldCard('rules', T('Roller basics', '滾筒基本原則'), true);
    const rl = el('ul', 'rs-list');
    RULES.forEach(function (x) { rl.appendChild(el('li', '', tr(x))); });
    c2.appendChild(rl);
    body.appendChild(c2);

    // positions
    const chips = el('div', 'rs-chips');
    [['all', T('All', '全部')], ['calves', T('Calves', '小腿')], ['thighs', T('Thighs', '大腿')], ['hips', T('Hips & glutes', '臀髖')],
     ['back', T('Back', '背')], ['feet', T('Feet', '腳底')]].forEach(function (a) {
      const b = el('button', 'rs-chip' + (a[0] === area ? ' active' : ''), a[1]); b.type = 'button';
      b.addEventListener('click', function () { area = a[0]; render(); });
      chips.appendChild(b);
    });
    body.appendChild(el('h3', 'rs-section', T('Positions', '動作')));
    body.lastChild.style.margin = '22px 2px 10px';
    body.appendChild(chips);
    const grid = el('div', 'rs-grid');
    POS.filter(function (p) { return area === 'all' || p.area === area; }).forEach(function (p) { grid.appendChild(posCard(p)); });
    body.appendChild(grid);

    // log
    const c3 = foldCard('log', T('Your log', '我的紀錄'), true);
    c3.style.marginTop = '14px';
    const lh = el('div', ''); lh.id = 'rs-log-host';
    c3.appendChild(lh);
    body.appendChild(c3);
    renderLog();
  }
  function setRsLang(next) {
    if (next === lang) return;
    lang = next;
    try { localStorage.setItem(LKEY, lang); } catch (e) {}
    render();
  }
  page.querySelectorAll('[data-rs-lang]').forEach(function (b) {
    b.addEventListener('click', function () {
      const next = b.getAttribute('data-rs-lang');
      // Keep the whole page in one language: the site-wide switch updates
      // everything else and tells this page back through 'endural:lang'.
      if (typeof window.__enduralSetLang === 'function') window.__enduralSetLang(next === 'zh' ? 'zh-Hant' : 'en');
      setRsLang(next);
    });
  });
  window.addEventListener('endural:lang', function (e) { setRsLang(e.detail && e.detail.lang === 'zh-Hant' ? 'zh' : 'en'); });
  // Rebuild when the page is opened (suggestions depend on today's date and the injury log).
  new MutationObserver(function () {
    if (page.hidden) return;
    if (!player) render();
    V.ensure();
    V.wake();
  }).observe(page, { attributes: true, attributeFilter: ['hidden'] });
  if (!page.hidden) V.ensure();

  (async function () {
    try { db = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('db') : null; } catch (e) { db = null; }
    if (!db) return;
    try {
      const snap = await db.doc('rollstretch/sessions').get();
      const remote = snap.exists && snap.data() ? (snap.data().v || []) : [];
      const local = sessions();
      const seen = {};
      const merged = remote.concat(local).filter(function (s) { const k = s.at + '|' + s.id; if (seen[k]) return false; seen[k] = 1; return true; })
        .sort(function (a, b) { return a.at - b.at; }).slice(-300);
      try { localStorage.setItem(SKEY, JSON.stringify(merged)); } catch (e) {}
      if (merged.length !== remote.length) db.doc('rollstretch/sessions').set({ v: merged }).catch(function () {});
      renderLog();
    } catch (e) { /* keep the local log */ }
  })();

  render();
})();
"""


def render(recent_acts: list[dict]) -> tuple[str, str, str]:
    js = (
        PAGE_JS
        .replace("__MUSCLES__", json.dumps(CALF_MUSCLES, ensure_ascii=False))
        .replace("__CARE__", json.dumps(CALF_CARE, ensure_ascii=False))
        .replace("__RULES__", json.dumps(ROLL_RULES, ensure_ascii=False))
        .replace("__POSITIONS__", json.dumps(POSITIONS, ensure_ascii=False))
        .replace("__ROUTINES__", json.dumps(ROUTINES, ensure_ascii=False))
        .replace("__RECENT__", json.dumps(recent_acts, ensure_ascii=False))
        .replace("__PART_INFO__", json.dumps(PART_INFO, ensure_ascii=False))
        .replace("__PART_INFO_KEY__", json.dumps(PART_INFO_KEY))
        .replace("__POS_3D__", json.dumps(POS_3D))
        .replace("__CALF_3D__", json.dumps(CALF_3D))
        .replace("__LEG_SEG__", json.dumps(LEG_SEGMENT))
    )
    return PAGE_HTML, PAGE_CSS, js
