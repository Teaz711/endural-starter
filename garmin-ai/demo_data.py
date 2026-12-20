#!/usr/bin/env python3
"""Generate the public demo's data: a made-up athlete, "Alex" (17, triathlete,
Taipei), in the same shape sync_garmin.py writes, so build_dashboard.py can
render it with ENDURAL_DEMO=1.

Nothing here comes from a real person: every number is simulated from a
simple training model (weekly plan, build/recovery weeks, an exam week),
with sleep, HRV, resting HR, body battery and readiness responding to load
and sleep. It ends on a short-sleep morning after a hard ride, the "why do I
feel like this today?" story. Dates are relative to the day it runs, so the
demo always looks current.

Usage: python demo_data.py   (writes garmin-ai/demo/)
"""

from __future__ import annotations

import calendar
import json
import random
from datetime import date, datetime, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parent / "demo"
DAYS = 120
TZ_HOURS = 8  # Taipei
WEIGHT_KG, HEIGHT_CM = 63, 175
FTP, MAX_HR, BASE_RHR, BASE_HRV = 235, 201, 49, 72

rnd = random.Random(20261104)

# Weekly template (Mon=0): (kind, minutes, intensity 0-1, outdoor)
WEEK = {
    0: [("swim", 45, 0.45, False)],
    1: [("bike_int", 70, 0.85, False)],
    2: [("run_easy", 45, 0.5, True)],
    3: [("run_int", 55, 0.82, True), ("swim", 40, 0.5, False)],
    4: [],
    5: [("bike_long", 200, 0.62, True)],
    6: [("run_long", 75, 0.58, True)],
}
# Each made-up session name comes with its Chinese version, shown when the
# demo is switched to 中文 (build_dashboard reads activityName_zh).
NAMES = {
    "swim": [("Pool Swim", "泳池游泳"), ("Technique + 10×100", "技術練習 + 10×100"), ("Pool Swim — Pull Set", "泳池游泳 — 浮板划手")],
    "bike_int": [("Zwift — Sweet Spot 3×12", "Zwift — 甜蜜點 3×12"), ("Zwift — VO2 5×4", "Zwift — 最大攝氧 5×4"),
                 ("Indoor Threshold 2×20", "室內閾值 2×20"), ("Indoor Sweet Spot", "室內甜蜜點")],
    "run_easy": [("Easy Run", "輕鬆跑"), ("Riverside Easy Run", "河濱慢跑"), ("Recovery Run", "恢復跑")],
    "run_int": [("Track 6×800 m", "田徑場 6×800 m"), ("Tempo Run 3×10", "節奏跑 3×10"), ("Hill Repeats 8×1 min", "爬坡衝刺 8×1 分")],
    "bike_long": [("Long Ride — Riverside", "長騎 — 河濱"), ("Riverside Long Ride", "河濱長騎"),
                  ("Long Ride — Yangmingshan Climb", "長騎 — 陽明山爬坡"), ("Group Ride", "團騎")],
    "run_long": [("Long Run", "長距離跑"), ("Long Run — Riverside", "長距離跑 — 河濱"), ("Brick Run", "轉換跑（騎後跑）")],
}
TYPE = {"swim": ("lap_swimming", 27), "bike_int": ("virtual_ride", 152), "bike_long": ("road_biking", 10),
        "run_easy": ("running", 1), "run_int": ("track_running", 1), "run_long": ("running", 1)}


def week_factor(i: int) -> float:
    # 3 build weeks then a recovery week
    return [0.9, 1.0, 1.1, 0.7][(i // 7) % 4]


def ms(dt: datetime) -> int:
    # Garmin's "Local" timestamps: local wall-clock time encoded as if it were UTC.
    return calendar.timegm(dt.timetuple()) * 1000


def gauss(mu: float, sd: float, lo: float | None = None, hi: float | None = None) -> float:
    v = rnd.gauss(mu, sd)
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    return v


def make_activity(kind: str, day: date, minutes: float, intensity: float, outdoor: bool, aid: int, seq: int) -> dict:
    type_key, parent = TYPE[kind]
    hour = {"swim": 6, "bike_int": 18, "bike_long": 6, "run_easy": 6, "run_int": 17, "run_long": 6}[kind]
    if seq:
        hour = 19
    start = datetime(day.year, day.month, day.day, hour, rnd.randint(0, 40), rnd.randint(0, 59))
    dur = minutes * 60 * gauss(1, 0.06, 0.85, 1.15)
    moving = dur * (0.93 if outdoor else 0.99)
    hr_avg = 118 + intensity * 55 + rnd.uniform(-4, 4)
    a = {
        "activityId": aid,
        "activityName": (nm := rnd.choice(NAMES[kind]))[0],
        "activityName_zh": nm[1],
        "activityType": {"typeKey": type_key, "typeId": 0, "parentTypeId": parent},
        "startTimeLocal": start.strftime("%Y-%m-%d %H:%M:%S"),
        "startTimeGMT": (start - timedelta(hours=TZ_HOURS)).strftime("%Y-%m-%d %H:%M:%S"),
        "duration": round(dur, 1), "elapsedDuration": round(dur * 1.03, 1), "movingDuration": round(moving, 1),
        "averageHR": round(hr_avg), "maxHR": round(min(MAX_HR - 3, hr_avg + 14 + intensity * 18)),
    }
    if kind.startswith("bike"):
        np_ = FTP * (intensity - 0.04 + rnd.uniform(-0.02, 0.02))
        avg_p = np_ * (0.93 if outdoor else 0.96)
        speed = (7.6 if outdoor else 8.4) * (0.85 + intensity * 0.25)
        tss = dur / 3600 * (np_ / FTP) ** 2 * 100
        a.update({
            "distance": round(speed * moving, 1), "averageSpeed": round(speed, 3), "maxSpeed": round(speed * 1.7, 3),
            "avgPower": round(avg_p), "normPower": round(np_), "maxPower": round(np_ * 2.6),
            "averageBikingCadenceInRevPerMinute": round(rnd.uniform(84, 93)),
            "elevationGain": round(rnd.uniform(350, 1300) if "Climb" in a["activityName"] else (rnd.uniform(60, 400) if outdoor else 0)),
            "calories": round(avg_p * moving / 1000 * 1.08),
            "activityTrainingLoad": round(tss * 1.15, 1),
        })
    elif kind.startswith("run"):
        pace = {"run_easy": 340, "run_long": 330, "run_int": 285}[kind] + rnd.uniform(-10, 10)  # s/km
        speed = 1000 / pace
        cad = rnd.uniform(168, 178)
        a.update({
            "distance": round(speed * moving, 1), "averageSpeed": round(speed, 3), "maxSpeed": round(speed * 1.35, 3),
            "averageRunningCadenceInStepsPerMinute": round(cad), "steps": round(cad * moving / 60),
            "elevationGain": round(rnd.uniform(10, 120) if "Hill" not in a["activityName"] else rnd.uniform(150, 260)),
            "calories": round(WEIGHT_KG * speed * moving / 1000 * 1.0),
            "activityTrainingLoad": round(dur / 3600 * (intensity * 1.05) ** 2 * 125, 1),
        })
    else:  # swim
        speed = rnd.uniform(0.78, 0.9)
        a.update({
            "distance": round(speed * moving / 25) * 25, "averageSpeed": round(speed, 3), "maxSpeed": round(speed * 1.3, 3),
            "calories": round(dur / 60 * 9.5), "activityTrainingLoad": round(dur / 3600 * intensity ** 2 * 110, 1),
        })
    a["elevationLoss"] = a.get("elevationGain", 0)
    hard = intensity >= 0.75
    a["aerobicTrainingEffect"] = round(min(5, 1.5 + a["activityTrainingLoad"] / 45), 1)
    a["anaerobicTrainingEffect"] = round(rnd.uniform(1.8, 3.2) if hard else rnd.uniform(0, 0.8), 1)
    # Share of minutes Garmin would count as vigorous: drives the dashboard's
    # Interval / Tempo / Recovery / Long Endurance tags.
    vig = dur / 60 * {"bike_int": 0.6, "run_int": 0.55, "run_long": 0.36, "bike_long": 0.2,
                      "run_easy": 0.12, "swim": 0.15}[kind]
    a["vigorousIntensityMinutes"] = round(vig)
    a["moderateIntensityMinutes"] = round(dur / 60 - vig)
    return a


def main() -> None:
    today = (datetime.utcnow() + timedelta(hours=TZ_HOURS)).date()
    start = today - timedelta(days=DAYS - 1)
    exam = (DAYS - 27, DAYS - 21)  # day indexes of an exam week: late nights, missed sessions
    activities, wellness = {}, {}
    aid = 9_100_000_000
    atl = ctl = 0.0
    for i in range(DAYS):
        day = start + timedelta(days=i)
        in_exam = exam[0] <= i <= exam[1]
        last, yesterday = i == DAYS - 1, i == DAYS - 2
        # ---- training for the day
        loads = 0.0
        acts_today = []
        plan = WEEK[day.weekday()]
        if yesterday:  # the story: a hard interval ride the evening before
            plan = [("bike_int", 80, 0.9, False)]
        if last:
            plan = []  # today's session hasn't happened yet
        for seq, (kind, mins, inten, outdoor) in enumerate(plan):
            if in_exam and rnd.random() < 0.65:
                continue  # skipped for studying
            if rnd.random() < 0.06:
                continue  # life happens
            m = mins * week_factor(i) * (0.7 if in_exam else 1)
            aid += rnd.randint(30_000, 90_000)
            act = make_activity(kind, day, m, inten, outdoor, aid, seq)
            activities[str(aid)] = act
            acts_today.append(act)
            loads += act["activityTrainingLoad"]
        atl += (loads - atl) / 7
        ctl += (loads - ctl) / 42
        tsb = ctl - atl
        # ---- the night before this morning
        short = in_exam or last  # last night: studied late again
        sleep_h = gauss(5.1, 0.25, 4.6, 5.6) if short else gauss(7.6, 0.45, 6.4, 8.8)
        if last:
            sleep_h = 5.08
        bed = datetime(day.year, day.month, day.day, 23, 0) - timedelta(days=1) + timedelta(minutes=rnd.randint(-35, 30))
        if short:
            bed += timedelta(hours=2, minutes=rnd.randint(0, 30))
        total = sleep_h * 3600
        deep, rem = total * gauss(0.19, 0.03, 0.12, 0.25), total * gauss(0.22, 0.03, 0.15, 0.27)
        awake = total * gauss(0.035, 0.01, 0.01, 0.07)
        light = total - deep - rem
        score = round(min(96, max(38, 40 + (sleep_h - 4.5) * 12 + rnd.uniform(-5, 5) - (8 if short else 0))))
        qual = "EXCELLENT" if score >= 90 else "GOOD" if score >= 80 else "FAIR" if score >= 60 else "POOR"
        fatigue = max(0, atl - ctl) / 12
        hrv = round(BASE_HRV + ctl / 12 - fatigue * 6 - (9 if short else 0) + rnd.uniform(-4, 4))
        if last:
            hrv = BASE_HRV - 11  # well below baseline after the short night
        hrv_status = "BALANCED" if hrv >= BASE_HRV - 6 else "UNBALANCED" if hrv >= BASE_HRV - 14 else "LOW"
        rhr = round(BASE_RHR - ctl / 25 + fatigue * 1.5 + (3 if short else 0) + rnd.uniform(-1, 1))
        tr = round(min(98, max(12, 77 + (score - 75) * 0.8 + (hrv - BASE_HRV) * 1.0 + tsb * 0.6 + rnd.uniform(-6, 6))))
        if last:
            tr = 52
        level = "PRIME" if tr >= 95 else "HIGH" if tr >= 75 else "MODERATE" if tr >= 50 else "LOW" if tr >= 25 else "POOR"
        fb = {"PRIME": ("READY_TO_GO", "HIGH_RT_GOOD_SLEEP"), "HIGH": ("WELL_RECOVERED", "HIGH_RT_GOOD_SLEEP"),
              "MODERATE": ("LISTEN_TO_YOUR_BODY", "MOD_RT_LOW_SLEEP" if short else "MOD_RT_MOD_SS_GOOD"),
              "LOW": ("HIGH_RECOVERY_NEEDS", "LOW_RT_LOW_SLEEP" if short else "LOW_RT_HIGH_SS_GOOD_OR_MOD"),
              "POOR": ("REST_AND_RECOVER", "POOR_RT_LOW_SLEEP")}[level]
        bb_high = round(min(100, max(35, 40 + score * 0.55 + rnd.uniform(-6, 6))))
        bb_low = round(max(5, bb_high - 45 - loads / 6 + rnd.uniform(-8, 6)))
        t0 = datetime(day.year, day.month, day.day)
        bb_vals = [[ms(t0 + timedelta(hours=h)), v] for h, v in
                   [(0, bb_low + 8), (6, bb_high), (10, bb_high - 15), (14, (bb_high + bb_low) // 2), (19, bb_low + 4), (23, bb_low)]]
        stress = round(gauss(31 + (12 if in_exam or last else 0), 5, 15, 60))
        steps = round(gauss(8800, 1800, 4500, 14000) + sum(a.get("steps", 0) for a in acts_today))
        active = 320 + sum(a["calories"] for a in acts_today)
        bmr = 1620
        mod = sum(a["moderateIntensityMinutes"] for a in acts_today) + rnd.randint(5, 25)
        vig = sum(a["vigorousIntensityMinutes"] for a in acts_today)
        raw = {
            "sleep": {"dailySleepDTO": {
                "calendarDate": day.isoformat(), "sleepTimeSeconds": round(total), "deepSleepSeconds": round(deep),
                "lightSleepSeconds": round(light), "remSleepSeconds": round(rem), "awakeSleepSeconds": round(awake),
                "sleepStartTimestampLocal": ms(bed), "sleepEndTimestampLocal": ms(bed + timedelta(seconds=total + awake)),
                "sleepScores": {"overall": {"value": score, "qualifierKey": qual}}}},
            "hrv": {"hrvSummary": {"calendarDate": day.isoformat(), "lastNightAvg": hrv, "lastNight5MinHigh": hrv + rnd.randint(10, 20),
                                   "weeklyAvg": round(BASE_HRV + ctl / 12 - 2), "status": hrv_status,
                                   "baseline": {"lowUpper": BASE_HRV - 8, "balancedLow": BASE_HRV - 6, "balancedUpper": BASE_HRV + 10}}},
            "resting_heart_rate": {"allMetrics": {"metricsMap": {"WELLNESS_RESTING_HEART_RATE": [{"calendarDate": day.isoformat(), "value": rhr}]}}},
            "body_battery": [{"date": day.isoformat(), "charged": bb_high - bb_low + rnd.randint(-5, 5),
                              "drained": bb_high - bb_low + rnd.randint(-5, 8), "bodyBatteryValuesArray": bb_vals}],
            "stress": {"calendarDate": day.isoformat(), "avgStressLevel": stress, "maxStressLevel": min(99, stress + rnd.randint(40, 60)),
                       "restStressDurationInSeconds": round(gauss(8 * 3600, 3600, 3 * 3600))},
            "steps": [{"calendarDate": day.isoformat(), "totalSteps": steps, "stepGoal": 8000}],
            "training_readiness": [{"calendarDate": day.isoformat(), "score": tr, "level": level,
                                    "feedbackShort": fb[0], "feedbackLong": fb[1]}],
            "user_summary": {"totalKilocalories": float(bmr + active), "activeKilocalories": float(active),
                             "bmrKilocalories": float(bmr), "restingHeartRate": rhr, "maxHeartRate": MAX_HR,
                             "totalSteps": steps, "moderateIntensityMinutes": mod, "vigorousIntensityMinutes": vig},
        }
        wellness[day.isoformat()] = {"date": day.isoformat(), "errors": {}, "raw": raw, "sources": {}}

    OUT.mkdir(exist_ok=True)
    (OUT / "data.json").write_text(json.dumps({"activities": activities, "wellness": wellness}))
    (OUT / "athlete_profile.json").write_text(json.dumps(
        {"weight_kg": WEIGHT_KG, "height_cm": HEIGHT_CM, "note": "Made-up demo athlete (Alex)."}, indent=2))
    print(f"demo: {len(wellness)} days, {len(activities)} activities, CTL {ctl:.0f} ATL {atl:.0f} -> {OUT}")



# --- Fuel page: Alex's made-up food log ------------------------------------
# The dashboard keeps food logs in the viewer's browser, so a demo visitor
# would otherwise see an empty Fuel page. build_dashboard embeds this seed in
# the demo page, which writes it into the visitor's browser on load.
BREAKFASTS = [["toast", "toast", "toast", "egg", "soy_milk", "banana"], ["oatmeal", "banana", "milk", "toast"],
              ["steamed_bun", "steamed_bun", "egg", "soy_milk"], ["congee", "congee", "egg", "tofu", "sweet_potato"],
              ["toast", "toast", "peanut_butter", "banana", "milk"]]
LUNCHES = [["rice", "rice", "chicken"], ["noodles", "noodles", "egg"], ["dumplings", "dumplings", "dumplings"],
           ["rice", "rice", "fish", "tofu"], ["rice", "rice", "beef"]]
DINNERS = [["rice", "rice", "chicken", "tofu"], ["rice", "rice", "fish", "egg"], ["noodles", "noodles", "beef"],
           ["rice", "rice", "beef", "egg"], ["dumplings", "dumplings", "dumplings", "soy_milk"]]
SNACKS = [["banana"], ["yogurt", "apple"], ["sweet_potato", "milk"], ["almonds", "banana"], ["protein_bar"], ["orange", "cheese", "toast"]]


def food_seed(days: list[str], nights: list[dict], activities: list[dict], food_items: list[tuple]) -> dict:
    """{date: {"entries": [...], "water": ml}} for the given dates (the last
    one is today, logged up to breakfast). Deterministic per date, so a day
    keeps the same meals across daily rebuilds."""
    items = {row[0]: row for row in food_items}
    by_day: dict[str, list] = {}
    for a in activities:
        by_day.setdefault((a.get("startTimeLocal") or "")[:10], []).append(a)
    scored = sorted((n for n in nights if n["night"] in days[:-1]), key=lambda n: n["score"])
    late_nights = {n["night"] for n in scored[:3]}

    def entry(key: str, meal: str) -> dict:
        k, i18n_key, label, carbs, protein, kcal, fiber, calcium, iron, vitd = items[key]
        return {"label": label, "i18nKey": i18n_key, "carbs": carbs, "protein": protein, "cal": kcal,
                "fiber": fiber, "calcium": calcium, "iron": iron, "vitd": vitd, "meal": meal}

    out = {}
    today = days[-1]
    for d in days:
        rnd = random.Random("alex-food-" + d)
        acts = by_day.get(d, [])
        mins = sum((a.get("duration") or 0) for a in acts) / 60
        early = any((a.get("startTimeLocal") or "")[11:13] < "09" for a in acts)
        if d != today and d not in late_nights and rnd.random() < 0.12:
            continue  # a day Alex forgot to log
        entries = []
        if not (early and rnd.random() < 0.3):
            entries += [entry(k, "breakfast") for k in rnd.choice(BREAKFASTS)]
        if d == today:
            out[d] = {"entries": entries, "water": 500}
            continue
        entries += [entry(k, "lunch") for k in rnd.choice(LUNCHES)]
        entries += [entry(k, "snack") for k in rnd.choice(SNACKS)]
        if mins >= 30:  # fuel during, then a recovery snack
            entries += [entry("sports_drink", "snack"), entry("milk", "snack"), entry("banana", "snack")]
        if mins >= 90:
            entries += [entry("gel", "snack"), entry("rice", "dinner")]
        dinner = rnd.choice(DINNERS)
        if rnd.random() < 0.25:  # a small dinner now and then
            dinner = [k for i, k in enumerate(dinner) if not (i == 1 and k in ("rice", "noodles", "dumplings"))]
        entries += [entry(k, "dinner") for k in dinner]
        if d in late_nights:
            entries.append(entry("instant_noodles", "late_night"))
        water = 1500 + (500 if mins >= 30 else 0) + (500 if mins >= 90 else 0) + 250 * rnd.randint(0, 2)
        out[d] = {"entries": entries, "water": water}
    return out


if __name__ == "__main__":
    main()
