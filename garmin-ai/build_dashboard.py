#!/usr/bin/env python3
"""
Build a static training/recovery dashboard (docs/index.html) from the data
sync_garmin.py has already pulled into garmin-ai/garmin/data.json.

Pure read + render: makes no network calls, changes nothing in Garmin or
anywhere else. Safe to re-run any time data.json changes.

Usage:
  python build_dashboard.py
"""
from __future__ import annotations

import bisect
import html
import json
import math
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import maps
try:
    import project_page  # the owner's school Personal Project page (left out of shared copies)
except ImportError:
    project_page = None
try:
    import school_page  # the owner's homework/tests page (left out of shared copies)
except ImportError:
    school_page = None
import power_page
import rollstretch_page
from sync_garmin import DATA_JSON, DETAILS_DIR, MAPS_DIR, dig, fmt_seconds, summarize_wellness

BASE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parent
DOCS_DIR = REPO_ROOT / "docs"
OUT_HTML = DOCS_DIR / "index.html"
ATHLETE_PROFILE_PATH = BASE_DIR / "athlete_profile.json"
STRAVA_BEST_EFFORTS_PATH = BASE_DIR / "strava_best_efforts.json"
STRAVA_ELEVATION_PATH = BASE_DIR / "strava_elevation.json"

# Public demo (ENDURAL_DEMO=1): render the made-up athlete from demo_data.py
# into docs/demo/ instead of the real data. Every personal input (Garmin
# data, GPS details, maps, Strava files, profile) is redirected, and the
# personal pages (Project, Connections, Compare) are left out.
DEMO = os.environ.get("ENDURAL_DEMO") == "1"
# The demo's "Try the beta" button (override with ENDURAL_DEMO_CTA; set it empty to show "coming soon").
DEMO_CTA_URL = os.environ.get("ENDURAL_DEMO_CTA", "")
if DEMO:
    DEMO_DIR = BASE_DIR / "demo"
    DATA_JSON = DEMO_DIR / "data.json"
    DETAILS_DIR = DEMO_DIR / "details"
    MAPS_DIR = DEMO_DIR / "maps"
    ATHLETE_PROFILE_PATH = DEMO_DIR / "athlete_profile.json"
    STRAVA_BEST_EFFORTS_PATH = DEMO_DIR / "none.json"
    STRAVA_ELEVATION_PATH = DEMO_DIR / "none.json"
    OUT_HTML = DOCS_DIR / "demo" / "index.html"
DEMO_HIDDEN_PAGES = ("project", "school", "connections", "compare")
# Pages to leave out of the menu (comma-separated page ids, e.g. "compare,connections").
HIDDEN_PAGES = set(DEMO_HIDDEN_PAGES if DEMO else ()) | {
    p.strip() for p in os.environ.get("ENDURAL_HIDE_PAGES", "").split(",") if p.strip()}
if project_page is None:
    HIDDEN_PAGES.add("project")
if school_page is None:
    HIDDEN_PAGES.add("school")
# The Fuel page's link to a nutrition slide deck (empty = no link).
FUEL_SLIDES_URL = os.environ.get("ENDURAL_FUEL_SLIDES", "")

# Nutrition guidance below is summarized from a cited literature review on
# adolescent (12-18) triathlete nutrition the athlete provided. It is
# general reference material scaled to body weight, not individualized
# medical/dietetic advice — see the safety notes rendered with it.
# (note text, source citation)
NUTRITION_SAFETY_NOTES = [
    (
        "No caffeine (energy drinks/gels with caffeine) — not recommended for youth athletes per AAP guidance.",
        "American Academy of Pediatrics (2011), Sports Drinks and Energy Drinks for Children and Adolescents, Pediatrics 127(6).",
    ),
    (
        "Watch energy availability: training hard without eating enough is linked to RED-S risk — delayed growth, bone density issues, irregular periods. Training volume up is a signal to eat more, not less.",
        "Mountjoy et al. (2018), IOC consensus statement on RED-S, Int J Sport Nutr Exerc Metab 28(4); peak bone mass accrues ~90% by age 18, 40-60% during puberty.",
    ),
    (
        "Only use supplements with third-party purity certification (e.g. Informed Sport); unverified products can contain undisclosed banned substances.",
        "Supplement/doping-safety guidance from the athlete's nutrition literature review — consult a sports dietitian/physician before using any supplement.",
    ),
    (
        "Nothing New on Race Day — test every gel, drink, and food in training first, never for the first time on race day.",
        "Gut-training research: repeated exposure to race-day intake rates during training upregulates intestinal glucose transport (SGLT1) and reduces GI symptoms (Jeukendrup, Sports Science Exchange).",
    ),
    (
        "Endurance sports carry a higher disordered-eating risk than average — track training performance, a normal growth curve, and (for female athletes) a regular cycle, not a number on a scale.",
        "Adolescent endurance athletes — especially in sports where weight/body-fat is perceived to affect performance — show elevated rates of restrictive eating and compensatory exercise; from the athlete's nutrition literature review.",
    ),
]

# The same notes in Chinese, in the same order (citations keep their
# original titles, with a Chinese lead-in).
NUTRITION_SAFETY_NOTES_ZH = [
    ("不要攝取咖啡因（含咖啡因的能量飲料或能量膠）— 依美國兒科學會（AAP）建議，不適合青少年運動員。",
     "American Academy of Pediatrics (2011), Sports Drinks and Energy Drinks for Children and Adolescents, Pediatrics 127(6)."),
    ("留意能量可用性：訓練很重卻吃得不夠，與 RED-S（運動相對能量不足）風險有關 — 生長延遲、骨質密度問題、月經不規律。"
     "訓練量增加代表要吃更多，而不是更少。",
     "Mountjoy et al. (2018)，IOC 對 RED-S 的共識聲明，Int J Sport Nutr Exerc Metab 28(4)；約 90% 的骨量高峰在 18 歲前累積，40–60% 在青春期。"),
    ("只使用有第三方純度認證的補充品（例如 Informed Sport）；未經驗證的產品可能含有未標示的禁藥成分。",
     "補充品與禁藥安全建議，出自運動員的營養文獻回顧 — 使用任何補充品前，請先諮詢運動營養師或醫師。"),
    ("比賽當天不嘗試新東西 — 每一種能量膠、飲料和食物都要先在訓練中測試，絕不要在比賽當天第一次使用。",
     "腸胃訓練研究：在訓練中反覆以比賽當天的攝取量練習，可以提升腸道的葡萄糖轉運（SGLT1）並減少腸胃不適（Jeukendrup，Sports Science Exchange）。"),
    ("耐力運動的飲食失調風險比一般人高 — 要追蹤的是訓練表現、正常的生長曲線，以及（女性運動員的）規律月經，而不是體重計上的數字。",
     "青少年耐力運動員 — 特別是體重或體脂被認為會影響表現的項目 — 限制飲食和代償性運動的比例較高；出自運動員的營養文獻回顧。"),
]
assert len(NUTRITION_SAFETY_NOTES_ZH) == len(NUTRITION_SAFETY_NOTES)

# Comparison content for the "Compare" page: what a handful of well-known
# training/recovery apps actually do, researched (not guessed) as of
# September 2026 — see each entry's "sources". This app isn't a company or
# a product, so this page tries to be genuinely fair: it says plainly where
# each of these is stronger, not just where this dashboard wins.
# (key, name, tagline, pricing, cheapest-paid-tier $/yr for the chart below,
#  "they have", "this app has instead", sources)
COMPARE_APPS = [
    (
        "strava",
        "Strava",
        "The social network for endurance sport.",
        "Free tier: activity feed, kudos, basic segments. Premium: $79.99/yr or $11.99/mo.",
        79.99,
        [
            "Segment leaderboards, Live Segments, and route planning",
            "“Athlete Intelligence” AI workout summaries and race finish predictions (Premium)",
            "A real social network — millions of athletes, clubs, live-tracking for spectators",
        ],
        [
            "A race-day pacing and fueling playbook built from this athlete's own recent paces and HR",
            "Body-weight-scaled nutrition targets and food logging (typed or by photo)",
            "Injury-aware training plan and strength-program generation",
            "Free, with no subscription tier gating any of it",
        ],
        [
            ("Strava Subscription Features", "https://support.strava.com/hc/en-us/articles/216917657-Strava-Subscription-Features"),
            ("Is Strava Premium Worth It in 2026?", "https://repreturn.com/is-strava-premium-worth-it/"),
        ],
    ),
    (
        "trainingpeaks",
        "TrainingPeaks",
        "The industry-standard coaching platform.",
        "Free Basic: workout tracking, device sync. Premium: ~$19.95/mo or $124.99/yr.",
        124.99,
        [
            "The Performance Management Chart (CTL/ATL/TSB) — the same fitness/fatigue/form model this app's own chart uses",
            "Structured workouts that push directly to a compatible bike computer or watch",
            "A marketplace of coach-designed training plans, and direct coach-athlete collaboration",
            "As of Sept 2026, AI-written narrative summaries of the numbers (“Performance Insights”), though still no adaptive AI-generated plans",
        ],
        [
            "A free, day-by-day AI training plan generated from this athlete's real recent training — not a purchased template",
            "Nutrition targets and logging built into the same place as training",
            "Injury log entries that actively change what the plan and strength program prescribe next",
        ],
        [
            ("TrainingPeaks Pricing 2026", "https://www.trainingpeaks.com/blog/trainingpeaks-pricing/"),
            ("Coach Leo vs TrainingPeaks 2026", "https://coachleo.ai/compare/trainingpeaks"),
        ],
    ),
    (
        "intervals_icu",
        "intervals.icu",
        "Free, deep training analytics for endurance athletes.",
        "Free forever for the core toolset. Optional Supporter tier: $4/mo.",
        0,
        [
            "A far deeper, more configurable analytics toolkit — custom charts, a real workout builder",
            "Interval detection, multisport support (bike/run/swim/row) with sport-specific metrics",
            "Years of a dedicated cycling-analytics community and integrations behind it",
        ],
        [
            "An AI-generated training plan, race playbook, and strength program — not just a dashboard of numbers",
            "A conversational coach grounded in this athlete's own data",
            "Nutrition targets and injury tracking woven into the same place as training",
        ],
        [
            ("Intervals.icu Pricing", "https://www.intervals.icu/pricing/"),
            ("Fitness, Fatigue & Form Chart", "https://www.intervals.icu/features/fitness-chart/"),
        ],
    ),
    (
        "whoop",
        "Whoop",
        "A recovery-focused wearable and subscription.",
        "One: $199/yr. Peak: $239/yr. Life: $359/yr (adds ECG/AFib hardware).",
        199,
        [
            "Purpose-built wearable sensors — skin temperature, blood oxygen, and on Life, ECG/blood pressure",
            "A recovery score tuned for years specifically to that hardware",
            "Dedicated sleep and strain coaching",
        ],
        [
            "Works with the Garmin this athlete already owns — no new hardware to buy",
            "A real multi-sport training plan and race-day plan, not just a recovery number",
            "Nutrition targets and injury tracking alongside recovery",
        ],
        [
            ("WHOOP Pricing 2026", "https://trackervs.com/pricing/whoop-pricing/"),
            ("WHOOP Subscription Cost 2026", "https://hiyd.ai/blogs/news/whoop-subscription-cost-2026"),
        ],
    ),
]

# Feature-at-a-glance matrix for the Compare page: columns match COMPARE_APPS
# order exactly (this app, then Strava/TrainingPeaks/intervals.icu/Whoop).
# "partial" = present but limited, paid-tier-only, or notably shallower than
# what the row claims — kept honest rather than forced to yes/no. Every row
# here matches, and is grounded in, the prose already written in COMPARE_APPS
# above and its cited sources — this is a compact restatement, not new claims.
# (feature label, [this app, strava, trainingpeaks, intervals.icu, whoop])
COMPARE_FEATURE_MATRIX = [
    ("AI-generated training plan", ["yes", "no", "no", "no", "no"]),
    ("Race-day pacing & fueling plan", ["yes", "no", "no", "no", "no"]),
    ("Nutrition targets & logging", ["yes", "no", "no", "no", "no"]),
    ("Injury-aware adjustments", ["yes", "no", "no", "no", "no"]),
    ("Training-load analytics (PMC / power curve)", ["yes", "partial", "yes", "yes", "no"]),
    ("Recovery / readiness tracking", ["yes", "no", "no", "no", "yes"]),
    ("Social feed, segments, kudos", ["no", "yes", "no", "no", "no"]),
]
COMPARE_MATRIX_COLUMNS = ["This app", "Strava", "TP", "IC", "Whoop"]

# Quick-add food log: rough, commonly-cited carb/protein grams per typical
# serving (not from the athlete's literature review — general food-composition
# figures) so tapping a food is faster than typing one. Deliberately coarse:
# the point is something the athlete will actually tap, not a precise log.
# (key, i18n key, English label, carbs g, protein g)
FOOD_ITEMS = [
    # key, i18n_key, label, carbs_g, protein_g, kcal, fiber_g, calcium_mg,
    # iron_mg, vitd_mcg — kcal is a realistic whole-food estimate (accounts
    # for fat too), not just carbs*4+protein*4, since that undercounts
    # anything with real fat content (nuts, dairy, fried food) by a lot.
    # The last four are rough USDA-ballpark values for the stated portion —
    # same "quick tracking, not a lab label" accuracy as everything else
    # here, picked because they're the ones this app already has sourced
    # daily targets for (see the carb-load and bone-health cards).
    ("rice", "food_rice", "Rice (1 bowl)", 45, 4, 205, 0.6, 20, 0.5, 0),
    ("toast", "food_toast", "Toast (1 slice)", 15, 3, 80, 1, 30, 0.9, 0),
    ("oatmeal", "food_oatmeal", "Oatmeal (1 cup)", 27, 5, 150, 4, 20, 2, 0),
    ("banana", "food_banana", "Banana", 27, 1, 105, 3, 6, 0.3, 0),
    ("egg", "food_egg", "Egg", 1, 6, 70, 0, 25, 0.9, 1),
    ("chicken", "food_chicken", "Chicken (100g)", 0, 31, 165, 0, 15, 0.7, 0),
    ("milk", "food_milk", "Milk (1 cup)", 12, 8, 150, 0, 300, 0.1, 2.5),
    ("yogurt", "food_yogurt", "Greek yogurt", 6, 17, 120, 0, 230, 0.2, 0),
    ("gel", "food_gel", "Energy gel", 25, 0, 100, 0, 0, 0, 0),
    ("sports_drink", "food_sports_drink", "Sports drink (500ml)", 30, 0, 125, 0, 0, 0, 0),
    ("noodles", "food_noodles", "Noodles (1 bowl)", 40, 7, 250, 2, 20, 1, 0),
    ("congee", "food_congee", "Congee (1 bowl)", 28, 3, 140, 0.5, 10, 0.3, 0),
    ("steamed_bun", "food_steamed_bun", "Steamed bun (mantou)", 30, 5, 150, 1, 15, 1, 0),
    ("sweet_potato", "food_sweet_potato", "Sweet potato", 24, 2, 105, 4, 40, 0.7, 0),
    ("dumplings", "food_dumplings", "Dumplings (5 pcs)", 30, 8, 220, 2, 20, 1.2, 0),
    ("instant_noodles", "food_instant_noodles", "Instant noodles", 55, 9, 380, 2, 40, 2, 0),
    ("fish", "food_fish", "Fish (100g)", 0, 22, 130, 0, 15, 0.5, 2),
    ("beef", "food_beef", "Beef (100g)", 0, 26, 250, 0, 10, 2.6, 0),
    ("tofu", "food_tofu", "Tofu (100g)", 2, 8, 80, 1, 200, 1.6, 0),
    ("apple", "food_apple", "Apple", 25, 0, 95, 4, 6, 0.2, 0),
    ("orange", "food_orange", "Orange", 15, 1, 62, 3, 50, 0.1, 0),
    ("peanut_butter", "food_peanut_butter", "Peanut butter (1 tbsp)", 3, 4, 95, 1, 5, 0.3, 0),
    ("cheese", "food_cheese", "Cheese (1 slice)", 1, 7, 105, 0, 150, 0.1, 0),
    ("almonds", "food_almonds", "Almonds (handful)", 6, 6, 160, 3.5, 75, 1, 0),
    ("soy_milk", "food_soy_milk", "Soy milk (1 cup)", 9, 7, 110, 1, 300, 1, 2.5),
    ("protein_bar", "food_protein_bar", "Protein bar", 20, 20, 220, 3, 100, 2, 0),
]

# General adolescent (14-18) RDA targets for the food-log's micronutrient
# rows — flat daily values, not scaled to this athlete's weight like the
# carb/protein targets above, since these are set by age/growth stage, not
# body mass. Iron's RDA differs by sex (11mg male / 15mg female); we show
# the midpoint here and call out the range in the UI note rather than ask
# for sex. Source: NIH Office of Dietary Supplements fact sheets.
MICRONUTRIENT_TARGETS = {
    "fiber_g": 28,
    "calcium_mg": 1300,
    "iron_mg": 13,
    "vitd_mcg": 15,
}

# key, group, i18n_key, fallback — race-day prep, grouped by when it needs
# doing. Static reference text (same for every race), not computed per
# athlete, so it's a plain checklist rather than anything race-specific.
RACE_CHECKLIST_ITEMS = [
    ("carb_bump", "taper", "race_item_carb_bump",
     "Slightly bump up carbs, keep meals familiar — no new foods this close to race day"),
    ("taper_sleep", "taper", "race_item_taper_sleep", "Prioritize sleep, keep training light"),
    ("kit_packed", "night_before", "race_item_kit_packed", "Race kit, nutrition, and bottles packed"),
    ("gear_checked", "night_before", "race_item_gear_checked", "Bike/gear checked over"),
    ("course_confirmed", "night_before", "race_item_course_confirmed", "Start time, course, and directions confirmed"),
    ("alarm_set", "night_before", "race_item_alarm_set", "Alarm set with time to spare"),
    ("premeal", "race_morning", "race_item_premeal", "Pre-race meal eaten 3–4h before — easy carbs, low fat/fiber"),
    ("hydrate", "race_morning", "race_item_hydrate", "Steady hydration, add electrolytes if it's hot"),
    ("fuel_plan", "race_morning", "race_item_fuel_plan", "In-race carb/fluid plan ready (~1.0–1.2 g/kg/hr)"),
    ("arrive_early", "race_morning", "race_item_arrive_early", "Arrived early with time to warm up"),
]
RACE_CHECKLIST_GROUPS = [
    ("taper", "race_group_taper", "2–3 days before"),
    ("night_before", "race_group_night_before", "Night before"),
    ("race_morning", "race_group_race_morning", "Race morning"),
]

STRENGTH_TYPES = [
    ("full_body", "strength_type_full_body", "Full body"),
    ("upper", "strength_type_upper", "Upper body"),
    ("lower", "strength_type_lower", "Lower body"),
    ("core", "strength_type_core", "Core"),
    ("other", "strength_type_other", "Other"),
]

BODY_PARTS = [
    ("knee", "body_part_knee", "Knee"),
    ("ankle", "body_part_ankle", "Ankle"),
    ("shin", "body_part_shin", "Shin"),
    ("hip", "body_part_hip", "Hip"),
    ("back", "body_part_back", "Back"),
    ("shoulder", "body_part_shoulder", "Shoulder"),
    ("achilles", "body_part_achilles", "Achilles"),
    ("other", "body_part_other", "Other"),
]

# key, i18n key, English label, synced sport this gear logs km against,
# (yellow-at-km, red-at-km) maintenance thresholds.
GEAR_TYPES = [
    ("shoes", "gear_type_shoes", "Running shoes", "run", (400, 650)),
    ("bike", "gear_type_bike", "Bike (chain/drivetrain)", "bike", (2000, 3000)),
]

# --- palette (validated default, see the dataviz skill) --------------------
STATUS = {
    "good": "#34c759",
    "warning": "#ffb800",
    "serious": "#ff7a45",
    "critical": "#ff3b30",
    "unknown": "#8e8e93",
}
TR_LEVEL_STATUS = {
    "HIGH": "good",
    "MODERATE": "warning",
    "LOW": "serious",
    "POOR": "critical",
}
SLEEP_QUALITY_STATUS = {
    "EXCELLENT": "good",
    "GOOD": "good",
    "FAIR": "warning",
    "POOR": "critical",
}
SERIES_BLUE = "#ff9500"  # "Endural" accent (iOS system orange) — reads on light and dark
SERIES_AQUA = "#30b0c7"
# Pixel-trace colours on the vitals tiles (Apple Health's heart pink and sleep indigo).
TRACE_HEART = "#ff2d55"
TRACE_SLEEP = "#5e5ce6"
SPORT_COLORS = {"bike": SERIES_BLUE, "run": SERIES_AQUA, "swim": "#5e5ce6"}
INTENSITY_COLORS = {"moderate": "#ff9500", "vigorous": "#ff3b30"}

# Training-plan session types: the three real sports reuse SPORT_COLORS,
# plus three plan-only categories a synced activity never carries.
PLAN_SESSION_TYPES = ["bike", "run", "swim", "brick", "strength", "rest"]
PLAN_SESSION_COLORS = {
    "bike": SPORT_COLORS["bike"],
    "run": SPORT_COLORS["run"],
    "swim": SPORT_COLORS["swim"],
    "brick": "#0a84ff",
    "strength": "#ff2d55",
    "rest": "#8e8e93",
}

# Favicon: an abstract swim/bike/run stack (wave, wheel, double-chevron) in
# the app's own per-sport colors, inlined as a data URI so the single-file
# dashboard needs no separate asset committed alongside it.
_FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    '<rect width="32" height="32" rx="7" fill="#1c1e2b"/>'
    f'<path d="M5 7c2 -3 4 -3 6 0s4 3 6 0s4 -3 6 0" stroke="{SPORT_COLORS["swim"]}" '
    'stroke-width="1.8" fill="none" stroke-linecap="round"/>'
    f'<circle cx="16" cy="16" r="4.5" stroke="{SPORT_COLORS["bike"]}" stroke-width="1.8" fill="none"/>'
    f'<line x1="16" y1="11.8" x2="16" y2="20.2" stroke="{SPORT_COLORS["bike"]}" stroke-width="1.2"/>'
    f'<line x1="11.8" y1="16" x2="20.2" y2="16" stroke="{SPORT_COLORS["bike"]}" stroke-width="1.2"/>'
    f'<path d="M9 22 L13 26 L9 30" stroke="{SPORT_COLORS["run"]}" stroke-width="2" fill="none" '
    'stroke-linecap="round" stroke-linejoin="round"/>'
    f'<path d="M17 22 L21 26 L17 30" stroke="{SPORT_COLORS["run"]}" stroke-width="2" fill="none" '
    'stroke-linecap="round" stroke-linejoin="round"/>'
    '</svg>'
)
FAVICON_HREF = "data:image/svg+xml," + quote(_FAVICON_SVG)

# UI chrome translations for the settings-panel language switcher: fixed
# labels, headers, and small enum values (readiness levels, ride types,
# sleep quality, etc). The synced notes and the coach's own generated
# prose stay English — see settings_note below for why, and t()/t_title()
# in the render code for how a piece of text opts into this.
LANGUAGES = ["en", "zh-Hant", "ja", "es"]
I18N: dict[str, dict[str, str]] = {
    "nav_menu": {"en": "Menu", "zh-Hant": "選單", "ja": "メニュー", "es": "Menú"},
    "nav_home": {"en": "Home", "zh-Hant": "首頁", "ja": "ホーム", "es": "Inicio"},
    "nav_more": {"en": "More", "zh-Hant": "更多", "ja": "その他", "es": "Más"},
    "nav_fitness": {"en": "Fitness", "zh-Hant": "體能", "ja": "フィットネス", "es": "Forma física"},
    "nav_weekly": {"en": "Weekly", "zh-Hant": "週報", "ja": "週間", "es": "Semanal"},
    "nav_records": {"en": "Records", "zh-Hant": "紀錄", "ja": "記録", "es": "Récords"},
    "nav_season": {"en": "Season", "zh-Hant": "賽季", "ja": "シーズン", "es": "Temporada"},
    "nav_snapshot": {"en": "Snapshot", "zh-Hant": "總覽", "ja": "スナップショット", "es": "Resumen"},
    "nav_calendar": {"en": "Calendar", "zh-Hant": "行事曆", "ja": "カレンダー", "es": "Calendario"},
    "nav_numbers": {"en": "Metrics", "zh-Hant": "數據", "ja": "数値", "es": "Métricas"},
    "nav_activities": {"en": "Activities", "zh-Hant": "活動", "ja": "アクティビティ", "es": "Actividades"},
    "nav_insights": {"en": "Insights", "zh-Hant": "洞察", "ja": "インサイト", "es": "Información"},
    "nav_fuel": {"en": "Fuel", "zh-Hant": "補給", "ja": "補給", "es": "Nutrición"},
    "conn_official_api": {"en": "Official Garmin API key", "zh-Hant": "Garmin 官方 API 金鑰", "ja": "Garmin公式APIキー", "es": "Clave de la API oficial de Garmin"},
    "conn_password_login": {"en": "Password login (backup)", "zh-Hant": "密碼登入（備援）", "ja": "パスワードログイン（予備）", "es": "Inicio con contraseña (respaldo)"},
    "nav_rollstretch": {"en": "Roll & Stretch", "zh-Hant": "放鬆伸展", "ja": "ほぐし・ストレッチ", "es": "Rodillo y estiramientos"},
    "ask_title": {"en": "Ask: what do I need to do?", "zh-Hant": "問問看：我該做什麼？", "ja": "質問：何をすればいい？", "es": "Pregunta: ¿qué tengo que hacer?"},
    "ask_sub": {"en": "Answers from your School list, calendar, Garmin data and food log.", "zh-Hant": "根據你的學校清單、行事曆、Garmin 數據和飲食紀錄回答。", "ja": "学校リスト・カレンダー・Garmin データ・食事記録をもとに答えます。", "es": "Responde con tu lista escolar, calendario, datos de Garmin y registro de comidas."},
    "ask_placeholder": {"en": "e.g. What should I study tonight?", "zh-Hant": "例如：今晚該讀什麼？", "ja": "例：今夜は何を勉強すべき？", "es": "p. ej.: ¿Qué debo estudiar esta noche?"},
    "ask_btn": {"en": "Ask", "zh-Hant": "問", "ja": "質問", "es": "Preguntar"},
    "ask_stop": {"en": "Stop", "zh-Hant": "停止", "ja": "停止", "es": "Detener"},
    "ask_clear": {"en": "Clear", "zh-Hant": "清除", "ja": "クリア", "es": "Borrar"},
    "ask_thinking": {"en": "Thinking…", "zh-Hant": "思考中…", "ja": "考え中…", "es": "Pensando…"},
    "ask_stopped": {"en": "Stopped.", "zh-Hant": "已停止。", "ja": "停止しました。", "es": "Detenido."},
    "ask_error": {"en": "Couldn't get an answer. Try again.", "zh-Hant": "無法取得回答，請再試一次。", "ja": "回答を取得できませんでした。もう一度お試しください。", "es": "No se pudo obtener respuesta. Inténtalo de nuevo."},
    "ask_busy": {"en": "Too many questions right now. Try again in a minute.", "zh-Hant": "目前問題太多，請稍後再試。", "ja": "今は質問が多すぎます。少ししてからもう一度。", "es": "Demasiadas preguntas ahora. Prueba en un minuto."},
    "ask_no_access": {"en": "Allow this page to use Claude to ask questions.", "zh-Hant": "請允許此頁面使用 Claude 才能提問。", "ja": "質問するには、このページに Claude の使用を許可してください。", "es": "Permite que esta página use Claude para hacer preguntas."},
    "ask_chip_today": {"en": "Today", "zh-Hant": "今天", "ja": "今日", "es": "Hoy"},
    "ask_chip_tonight": {"en": "Tonight", "zh-Hant": "今晚", "ja": "今夜", "es": "Esta noche"},
    "ask_chip_tomorrow": {"en": "Tomorrow", "zh-Hant": "明天", "ja": "明日", "es": "Mañana"},
    "ask_chip_week": {"en": "This week", "zh-Hant": "本週", "ja": "今週", "es": "Esta semana"},
    "ask_chip_train": {"en": "Train today?", "zh-Hant": "今天練嗎？", "ja": "今日は練習する？", "es": "¿Entreno hoy?"},
    "ask_q_today": {"en": "What do I need to do today?", "zh-Hant": "我今天要做什麼？", "ja": "今日は何をすればいい？", "es": "¿Qué tengo que hacer hoy?"},
    "ask_q_tonight": {"en": "What should I do tonight, and in what order?", "zh-Hant": "今晚該做什麼？先做哪個？", "ja": "今夜は何をどの順番でやればいい？", "es": "¿Qué debo hacer esta noche y en qué orden?"},
    "ask_q_tomorrow": {"en": "What's on tomorrow and what should I prepare?", "zh-Hant": "明天有什麼？我該準備什麼？", "ja": "明日の予定と準備することは？", "es": "¿Qué hay mañana y qué debo preparar?"},
    "ask_q_week": {"en": "What's due this week?", "zh-Hant": "這週有什麼要交或要考？", "ja": "今週の締め切りとテストは？", "es": "¿Qué tengo que entregar esta semana?"},
    "ask_q_train": {"en": "Should I train today, and for how long?", "zh-Hant": "我今天該練嗎？練多久？", "ja": "今日は練習すべき？どれくらい？", "es": "¿Debo entrenar hoy y cuánto tiempo?"},
    "hero_pending": {"en": "Waiting for Garmin", "zh-Hant": "等待 Garmin 更新", "ja": "Garmin の更新待ち", "es": "Esperando a Garmin"},
    "hero_pending_hint": {"en": "Garmin works out today's readiness after your watch syncs last night's sleep, usually by mid-morning. Open Garmin Connect, then ask Claude to Sync.", "zh-Hant": "手錶同步昨晚的睡眠後，Garmin 才會算出今天的訓練準備度，通常在上午。打開 Garmin Connect，再請 Claude 同步（Sync）。", "ja": "ウォッチが昨夜の睡眠を同期した後に、Garmin が今日のレディネスを計算します（通常は午前中）。Garmin Connect を開いてから、Claude に Sync を頼んでください。", "es": "Garmin calcula la preparación de hoy cuando el reloj sincroniza el sueño de anoche, normalmente a media mañana. Abre Garmin Connect y luego pide a Claude que haga Sync."},
    "hero_pending_prev": {"en": "Last score", "zh-Hant": "上次分數", "ja": "前回のスコア", "es": "Última puntuación"},
    "man_add": {"en": "+ Add an activity", "zh-Hant": "+ 新增活動", "ja": "+ アクティビティを追加", "es": "+ Añadir una actividad"},
    "man_add_sub": {"en": "For a session your watch didn't record.", "zh-Hant": "手錶沒有記錄到的訓練可以在這裡補上。", "ja": "ウォッチで記録しなかったセッション用です。", "es": "Para una sesión que tu reloj no grabó."},
    "man_by_hand": {"en": "Added by hand", "zh-Hant": "手動新增", "ja": "手動で追加", "es": "Añadida a mano"},
    "man_f_name": {"en": "Name", "zh-Hant": "名稱", "ja": "名前", "es": "Nombre"},
    "man_f_name_ph": {"en": "e.g. Club intervals", "zh-Hant": "例如：校隊間歇", "ja": "例：クラブのインターバル", "es": "p. ej.: intervalos del club"},
    "man_f_sport": {"en": "Sport", "zh-Hant": "運動", "ja": "種目", "es": "Deporte"},
    "man_sport_bike": {"en": "Bike", "zh-Hant": "自行車", "ja": "バイク", "es": "Bici"},
    "man_sport_run": {"en": "Run", "zh-Hant": "跑步", "ja": "ラン", "es": "Carrera"},
    "man_sport_swim": {"en": "Swim", "zh-Hant": "游泳", "ja": "スイム", "es": "Natación"},
    "man_sport_other": {"en": "Other", "zh-Hant": "其他", "ja": "その他", "es": "Otro"},
    "man_f_date": {"en": "Date", "zh-Hant": "日期", "ja": "日付", "es": "Fecha"},
    "man_f_time": {"en": "Start time (optional)", "zh-Hant": "開始時間（選填）", "ja": "開始時刻（任意）", "es": "Hora de inicio (opcional)"},
    "man_f_min": {"en": "Duration (min)", "zh-Hant": "時間（分鐘）", "ja": "時間（分）", "es": "Duración (min)"},
    "man_f_km": {"en": "Distance (km, optional)", "zh-Hant": "距離（公里，選填）", "ja": "距離（km、任意）", "es": "Distancia (km, opcional)"},
    "man_f_power": {"en": "Avg power (W, optional)", "zh-Hant": "平均功率（W，選填）", "ja": "平均パワー（W、任意）", "es": "Potencia media (W, opcional)"},
    "man_f_hr": {"en": "Avg heart rate (optional)", "zh-Hant": "平均心率（選填）", "ja": "平均心拍（任意）", "es": "FC media (opcional)"},
    "man_f_note": {"en": "Note (optional)", "zh-Hant": "備註（選填）", "ja": "メモ（任意）", "es": "Nota (opcional)"},
    "man_save": {"en": "Save activity", "zh-Hant": "儲存活動", "ja": "保存", "es": "Guardar actividad"},
    "man_cancel": {"en": "Cancel", "zh-Hant": "取消", "ja": "キャンセル", "es": "Cancelar"},
    "man_delete": {"en": "Delete this activity", "zh-Hant": "刪除這個活動", "ja": "このアクティビティを削除", "es": "Eliminar esta actividad"},
    "man_delete_confirm": {"en": "Delete this activity?", "zh-Hant": "要刪除這個活動嗎？", "ja": "このアクティビティを削除しますか？", "es": "¿Eliminar esta actividad?"},
    "man_load_note": {"en": "Added by hand, so it isn't counted in the fitness / fatigue chart (that uses your Garmin heart-rate data).", "zh-Hant": "這是手動新增的，所以不計入體能／疲勞圖（那張圖使用 Garmin 心率資料）。", "ja": "手動で追加したため、フィットネス／疲労グラフ（Garmin の心拍データを使用）には含まれません。", "es": "Añadida a mano, así que no cuenta en el gráfico de forma/fatiga (usa la frecuencia cardiaca de Garmin)."},
    "ftp_also_act": {"en": "Also add it to Activities", "zh-Hant": "同時加到活動列表", "ja": "アクティビティにも追加", "es": "Añadirlo también a Actividades"},
    "h2_ftp": {"en": "FTP & power", "zh-Hant": "FTP 與功率", "ja": "FTP とパワー", "es": "FTP y potencia"},
    "ftp_kind_20": {"en": "20-min test", "zh-Hant": "20 分鐘測試", "ja": "20分テスト", "es": "Test de 20 min"},
    "ftp_kind_ramp": {"en": "Ramp test (best 1 min)", "zh-Hant": "漸進測試（最佳 1 分鐘）", "ja": "ランプテスト（最高1分）", "es": "Test en rampa (mejor 1 min)"},
    "ftp_kind_ftp": {"en": "FTP (already worked out)", "zh-Hant": "FTP（已算好）", "ja": "FTP（計算済み）", "es": "FTP (ya calculado)"},
    "ftp_z1": {"en": "Recovery", "zh-Hant": "恢復", "ja": "回復", "es": "Recuperación"},
    "ftp_z2": {"en": "Endurance", "zh-Hant": "耐力", "ja": "持久", "es": "Resistencia"},
    "ftp_z3": {"en": "Tempo", "zh-Hant": "節奏", "ja": "テンポ", "es": "Tempo"},
    "ftp_z4": {"en": "Threshold", "zh-Hant": "閾值", "ja": "閾値", "es": "Umbral"},
    "ftp_z5": {"en": "VO2max", "zh-Hant": "最大攝氧", "ja": "VO2max", "es": "VO2máx"},
    "ftp_z6": {"en": "Anaerobic", "zh-Hant": "無氧", "ja": "無酸素", "es": "Anaeróbico"},
    "ftp_trend": {"en": "FTP over time", "zh-Hant": "FTP 變化", "ja": "FTP の推移", "es": "FTP a lo largo del tiempo"},
    "ftp_f_date": {"en": "Date", "zh-Hant": "日期", "ja": "日付", "es": "Fecha"},
    "ftp_f_type": {"en": "Test", "zh-Hant": "測試", "ja": "テスト", "es": "Test"},
    "ftp_f_power": {"en": "Average power (W)", "zh-Hant": "平均功率（W）", "ja": "平均パワー（W）", "es": "Potencia media (W)"},
    "ftp_f_weight": {"en": "Weight (kg)", "zh-Hant": "體重（kg）", "ja": "体重（kg）", "es": "Peso (kg)"},
    "ftp_f_note": {"en": "Note (optional)", "zh-Hant": "備註（選填）", "ja": "メモ（任意）", "es": "Nota (opcional)"},
    "ftp_f_note_ph": {"en": "e.g. club session, indoor trainer", "zh-Hant": "例如：校隊訓練、室內訓練台", "ja": "例：クラブ練習、室内トレーナー", "es": "p. ej.: sesión del club, rodillo"},
    "ftp_preview": {"en": "FTP ≈ {ftp} W", "zh-Hant": "FTP ≈ {ftp} W", "ja": "FTP ≈ {ftp} W", "es": "FTP ≈ {ftp} W"},
    "ftp_f_save": {"en": "Save test", "zh-Hant": "儲存測試", "ja": "テストを保存", "es": "Guardar test"},
    "ftp_f_cancel": {"en": "Cancel", "zh-Hant": "取消", "ja": "キャンセル", "es": "Cancelar"},
    "ftp_empty": {"en": "No power test yet. Did a 20-minute all-out effort or a ramp test? Add it here to get your FTP, W/kg and training zones.", "zh-Hant": "還沒有功率測試。做過 20 分鐘全力或漸進測試嗎？在這裡新增，就能得到你的 FTP、W/kg 和訓練區間。", "ja": "まだパワーテストがありません。20分全力やランプテストをしたら、ここに追加して FTP・W/kg・ゾーンを確認しましょう。", "es": "Aún no hay test de potencia. ¿Hiciste 20 min a tope o un test en rampa? Añádelo aquí para ver tu FTP, W/kg y zonas."},
    "ftp_src": {"en": "From your {kind} of {power} W on {date}.", "zh-Hant": "來自你在 {date} 的{kind}：{power} W。", "ja": "{date} の{kind}（{power} W）より。", "es": "De tu {kind} de {power} W el {date}."},
    "ftp_src_20": {"en": "FTP = 95% of 20-minute power.", "zh-Hant": "FTP = 20 分鐘功率的 95%。", "ja": "FTP = 20分パワーの95%。", "es": "FTP = 95 % de la potencia de 20 min."},
    "ftp_zones": {"en": "Your power zones", "zh-Hant": "你的功率區間", "ja": "パワーゾーン", "es": "Tus zonas de potencia"},
    "ftp_history": {"en": "Tests", "zh-Hant": "測試紀錄", "ja": "テスト履歴", "es": "Tests"},
    "ftp_delete": {"en": "Delete this test", "zh-Hant": "刪除這筆測試", "ja": "このテストを削除", "es": "Eliminar este test"},
    "ftp_delete_confirm": {"en": "Delete this test?", "zh-Hant": "要刪除這筆測試嗎？", "ja": "このテストを削除しますか？", "es": "¿Eliminar este test?"},
    "ftp_add": {"en": "+ Add a test", "zh-Hant": "+ 新增測試", "ja": "+ テストを追加", "es": "+ Añadir un test"},
    "nav_school": {"en": "School", "zh-Hant": "學校", "ja": "学校", "es": "Escuela"},
    "school_next_up": {"en": "School: next up", "zh-Hant": "學校：接下來", "ja": "学校：次の予定", "es": "Escuela: lo próximo"},
    "school_see_all": {"en": "See all", "zh-Hant": "查看全部", "ja": "すべて見る", "es": "Ver todo"},
    "school_tests": {"en": "Tests coming up", "zh-Hant": "即將到來的考試", "ja": "近づいているテスト", "es": "Próximos exámenes"},
    "school_homework": {"en": "Homework & due dates", "zh-Hant": "作業與截止日", "ja": "宿題と締め切り", "es": "Tareas y fechas de entrega"},
    "school_today": {"en": "Today", "zh-Hant": "今天", "ja": "今日", "es": "Hoy"},
    "school_tomorrow": {"en": "Tomorrow", "zh-Hant": "明天", "ja": "明日", "es": "Mañana"},
    "school_this_week": {"en": "Next 7 days", "zh-Hant": "未來 7 天", "ja": "今後7日間", "es": "Próximos 7 días"},
    "school_later": {"en": "Later", "zh-Hant": "之後", "ja": "それ以降", "es": "Más adelante"},
    "school_in_days": {"en": "in {n} days", "zh-Hant": "{n} 天後", "ja": "{n}日後", "es": "en {n} días"},
    "school_mark_done": {"en": "Mark done", "zh-Hant": "標記完成", "ja": "完了にする", "es": "Marcar como hecho"},
    "school_mark_undone": {"en": "Mark not done", "zh-Hant": "標記未完成", "ja": "未完了にする", "es": "Marcar como pendiente"},
    "school_updated": {"en": "From ManageBac and school email · updated {t} · refreshed with every morning and night briefing", "zh-Hant": "來自 ManageBac 與學校信件 · 更新於 {t} · 每次早晚簡報時自動更新", "ja": "ManageBac と学校メールより · {t} 更新 · 朝と夜のブリーフィングごとに更新", "es": "De ManageBac y el correo escolar · actualizado {t} · se renueva con cada resumen de mañana y noche"},
    "school_none": {"en": "Nothing due right now. Nice.", "zh-Hant": "目前沒有要交的東西，很棒！", "ja": "今は締め切りなし。いいね！", "es": "No hay nada pendiente ahora. ¡Bien!"},
    "school_empty": {"en": "Your homework, due dates and tests appear here after your next morning or night briefing.", "zh-Hant": "下一次早晚簡報後，你的作業、截止日和考試會出現在這裡。", "ja": "次の朝・夜のブリーフィングの後、宿題・締め切り・テストがここに表示されます。", "es": "Tus tareas, fechas de entrega y exámenes aparecerán aquí después del próximo resumen de mañana o noche."},
    "nav_project": {"en": "Project", "zh-Hant": "個人專案", "ja": "プロジェクト", "es": "Proyecto"},
    "nav_recovery": {"en": "Recovery", "zh-Hant": "恢復", "ja": "回復", "es": "Recuperación"},
    "nav_coach": {"en": "Coach", "zh-Hant": "教練", "ja": "コーチ", "es": "Entrenador"},
    "nav_connections": {"en": "Connections", "zh-Hant": "連結", "ja": "連携", "es": "Conexiones"},
    "nav_compare": {"en": "Compare", "zh-Hant": "比較", "ja": "比較", "es": "Comparar"},
    "h2_compare": {"en": "How this compares", "zh-Hant": "與其他工具的比較", "ja": "他ツールとの比較", "es": "Comparación con otras herramientas"},
    "compare_intro": {"en": "This isn't a company or a product — it's a single-athlete dashboard built from your own synced Garmin data, free to run. These are the real, widely-used apps it gets compared to. Where they're genuinely stronger, this page says so.", "zh-Hant": "這不是一間公司或商業產品 — 而是根據你自己同步的Garmin資料所打造的單人專屬儀表板，免費運行。以下是實際上常被拿來比較的知名應用程式。若對方確實較強，本頁也會如實說明。", "ja": "これは企業や製品ではありません — あなた自身の同期されたGarminデータから作られた、単一選手向けダッシュボードで、無料で動いています。以下は実際によく比較される有名なアプリです。相手が本当に優れている点は、このページも正直に述べます。", "es": "Esto no es una empresa ni un producto — es un panel para un solo atleta, construido a partir de tus propios datos sincronizados de Garmin, y gratuito de ejecutar. Estas son las aplicaciones reales y muy usadas con las que se compara. Donde son genuinamente mejores, esta página lo dice."},
    "compare_they_have": {"en": "What it does well", "zh-Hant": "它的優勢", "ja": "得意なこと", "es": "Lo que hace bien"},
    "compare_instead": {"en": "What this app has instead", "zh-Hant": "本應用程式的替代優勢", "ja": "代わりにこのアプリが持つもの", "es": "Lo que esta app tiene en su lugar"},
    "compare_sources_label": {"en": "Sources", "zh-Hant": "資料來源", "ja": "出典", "es": "Fuentes"},
    "compare_apps_label": {"en": "Compared against", "zh-Hant": "比較對象", "ja": "比較対象", "es": "Comparado con"},
    "compare_cost_chart_label": {"en": "Annual cost", "zh-Hant": "年費", "ja": "年間費用", "es": "Coste anual"},
    "compare_cost_chart_note": {"en": "Cheapest tier that unlocks each app's core training features — cost isn't the same as value, see the cards below for what each price actually buys.", "zh-Hant": "解鎖各應用程式核心訓練功能所需的最低方案費用 — 價格不等於價值，實際能買到什麼請參考下方卡片。", "ja": "各アプリの主要なトレーニング機能を利用できる最安プランの料金です — 価格は価値と同じではありません。実際に何が得られるかは下のカードをご覧ください。", "es": "El nivel más económico que desbloquea las funciones de entrenamiento principales de cada app — el costo no equivale al valor, consulta las tarjetas de abajo para ver qué incluye cada precio."},
    "compare_matrix_label": {"en": "Feature at a glance", "zh-Hant": "功能一覽", "ja": "機能ひと目比較", "es": "Funciones de un vistazo"},
    "compare_legend_yes": {"en": "Yes", "zh-Hant": "有", "ja": "あり", "es": "Sí"},
    "compare_legend_partial": {"en": "Partial / paid tier only", "zh-Hant": "部分支援／僅限付費方案", "ja": "一部対応／有料プランのみ", "es": "Parcial / solo en el nivel de pago"},
    "compare_legend_no": {"en": "No", "zh-Hant": "無", "ja": "なし", "es": "No"},
    "compare_matrix_abbrev": {"en": "TP = TrainingPeaks · IC = intervals.icu", "zh-Hant": "TP = TrainingPeaks · IC = intervals.icu", "ja": "TP = TrainingPeaks · IC = intervals.icu", "es": "TP = TrainingPeaks · IC = intervals.icu"},
    "h2_compare_limits": {"en": "Where this app is behind", "zh-Hant": "本應用程式的不足之處", "ja": "このアプリが劣っている点", "es": "En qué se queda atrás esta app"},
    "h2_best_efforts": {"en": "Power curve", "zh-Hant": "功率曲線", "ja": "パワーカーブ", "es": "Curva de potencia"},
    "effort_duration": {"en": "Duration", "zh-Hant": "時長", "ja": "時間", "es": "Duración"},
    "effort_power": {"en": "Power", "zh-Hant": "功率", "ja": "パワー", "es": "Potencia"},
    "effort_wkg": {"en": "W/kg", "zh-Hant": "W/kg", "ja": "W/kg", "es": "W/kg"},
    "effort_note": {
        "en": "Your Garmin Edge does record real power (a power meter, not an estimate) — Garmin Connect's sync API just doesn't expose it, so it's pulled from Strava instead, which keeps the full power stream from the same rides. This is a manual, occasional snapshot (not part of the automated hourly sync), built from real device-power rides only — days the power meter didn't pair, Strava falls back to an estimate that carries no power curve, and those are excluded here. The best number in each row can come from a different ride.",
        "zh-Hant": "你的Garmin Edge確實有記錄真實功率（來自功率計，非估算值）— 只是Garmin Connect的同步API沒有提供這項資料，因此改從Strava取得，因為它保留了同一趟騎乘的完整功率數據串流。這是手動、不定期更新的快照（並非每小時自動同步的一部分），僅使用有真實裝置功率的騎乘 — 若某天功率計未配對成功，Strava會改用估算值，但估算值不含功率曲線，因此已排除。每一列的最佳數值可能來自不同的騎乘紀錄。",
        "ja": "あなたのGarmin Edgeは実際にパワー（推定値ではなく実際のパワーメーター）を記録していますが、Garmin ConnectのSync APIではそのデータが公開されていないため、同じライドの完全なパワーストリームを保持しているStravaから取得しています。これは（毎時自動同期の一部ではなく）手動で不定期に取得したスナップショットで、実デバイスのパワーデータがあるライドのみを使用しています — パワーメーターがペアリングされなかった日はStravaが推定値にフォールバックし、パワーカーブを持たないためここでは除外されています。各行の最良値は異なるライドから得られている場合があります。",
        "es": "Tu Garmin Edge sí registra potencia real (un medidor de potencia, no una estimación) — la API de sincronización de Garmin Connect simplemente no la expone, así que se obtiene de Strava, que conserva el flujo de potencia completo de esas mismas salidas. Esta es una instantánea manual y ocasional (no forma parte de la sincronización horaria automatizada), construida solo con salidas de potencia real del dispositivo — los días en que el medidor de potencia no se emparejó, Strava recurre a una estimación que no incluye curva de potencia, y esas quedan excluidas aquí. El mejor valor de cada fila puede provenir de una salida diferente.",
    },
    "effort_source": {"en": "Based on rides:", "zh-Hant": "資料來源騎乘：", "ja": "データ元のライド：", "es": "Basado en salidas:"},
    "h2_connections": {"en": "Connections", "zh-Hant": "連結", "ja": "連携", "es": "Conexiones"},
    "conn_garmin": {"en": "Garmin Connect", "zh-Hant": "Garmin Connect", "ja": "Garmin Connect", "es": "Garmin Connect"},
    "conn_status_connected": {"en": "Connected", "zh-Hant": "已連結", "ja": "接続済み", "es": "Conectado"},
    "conn_last_synced": {"en": "Last synced", "zh-Hant": "上次同步", "ja": "最終同期", "es": "Última sincronización"},
    "conn_history_span": {"en": "History synced", "zh-Hant": "已同步的歷史範圍", "ja": "同期済みの履歴期間", "es": "Historial sincronizado"},
    "conn_activities_count": {"en": "Activities synced", "zh-Hant": "已同步活動數", "ja": "同期済みアクティビティ数", "es": "Actividades sincronizadas"},
    "conn_wellness_days": {"en": "Wellness days synced", "zh-Hant": "已同步健康天數", "ja": "同期済みウェルネス日数", "es": "Días de bienestar sincronizados"},
    "conn_garmin_note": {
        "en": "Runs automatically every hour, pulling wellness (sleep, HRV, readiness, body battery, stress, steps) and activities read-only from your Garmin account. Nothing is ever written back to Garmin.",
        "zh-Hant": "每小時自動執行一次，唯讀方式從你的Garmin帳號拉取健康數據（睡眠、HRV、訓練準備度、身體能量指數、壓力、步數）與活動紀錄。絕不會對Garmin帳號做任何寫入。",
        "ja": "1時間ごとに自動実行され、あなたのGarminアカウントからウェルネスデータ（睡眠、HRV、レディネス、ボディバッテリー、ストレス、歩数）とアクティビティを読み取り専用で取得します。Garminへの書き込みは一切行いません。",
        "es": "Se ejecuta automáticamente cada hora, obteniendo datos de bienestar (sueño, VFC, preparación, batería corporal, estrés, pasos) y actividades de tu cuenta Garmin en modo solo lectura. Nunca se escribe nada de vuelta en Garmin.",
    },
    "conn_garmin_gap_note": {
        "en": "A Garmin Edge bike computer doesn't auto-upload the way a watch does — if a ride uploads to Garmin Connect a day or two late, the hourly sync (which only checks \"today\") can miss it, but it'll pick it up automatically on the next pass.",
        "zh-Hant": "Garmin Edge自行車碼錶不會像手錶那樣自動上傳 — 若某次騎乘延遲一兩天才上傳到Garmin Connect，每小時同步（僅檢查「今天」）可能會漏掉，但下一次同步會自動補上。",
        "ja": "Garmin Edgeサイクルコンピューターは腕時計のように自動アップロードされません — ライドのGarmin Connectへのアップロードが1〜2日遅れると、毎時の同期（「今日」のみ確認）では見逃す場合がありますが、次回の同期で自動的に取得されます。",
        "es": "Un ciclocomputador Garmin Edge no se sube automáticamente como un reloj — si una salida se sube a Garmin Connect con uno o dos días de retraso, la sincronización horaria (que solo comprueba \"hoy\") puede pasarla por alto, pero la recogerá automáticamente en la siguiente pasada.",
    },
    "conn_strava": {"en": "Strava", "zh-Hant": "Strava", "ja": "Strava", "es": "Strava"},
    "conn_strava_role": {"en": "Cross-check only", "zh-Hant": "僅供交叉核對", "ja": "照合専用", "es": "Solo verificación cruzada"},
    "conn_strava_note": {
        "en": "Not a data source for this dashboard — Strava is only used to spot-check for activities Garmin's sync missed (like an Edge ride that uploaded late). There's no toggle here because there's nothing to configure: it's a manual cross-reference, not an automated feed.",
        "zh-Hant": "並非本儀表板的數據來源 — Strava僅用於抽查Garmin同步遺漏的活動（例如Edge延遲上傳的騎乘紀錄）。這裡沒有開關可切換，因為沒有需要設定的項目：這是人工交叉核對，而非自動化資料來源。",
        "ja": "このダッシュボードのデータソースではありません — Strava使用は、Garminの同期で見逃されたアクティビティ（Edgeの遅延アップロードなど）を確認するためのみです。設定項目がないためトグルはありません：これは自動フィードではなく手動での照合です。",
        "es": "No es una fuente de datos para este panel — Strava solo se usa para verificar actividades que la sincronización de Garmin no captó (como una salida de Edge subida tarde). No hay nada que configurar aquí: es una verificación manual, no un feed automatizado.",
    },
    "h2_fitness": {"en": "Fitness, fatigue & form", "zh-Hant": "體能、疲勞與狀態", "ja": "フィットネス・疲労・フォーム", "es": "Forma física, fatiga y forma"},
    "fitness_fitness": {"en": "Fitness", "zh-Hant": "體能", "ja": "フィットネス", "es": "Forma física"},
    "fitness_fatigue": {"en": "Fatigue", "zh-Hant": "疲勞", "ja": "疲労", "es": "Fatiga"},
    "fitness_form": {"en": "Form", "zh-Hant": "狀態", "ja": "フォーム", "es": "Forma"},
    "fitness_empty": {"en": "Not enough synced history yet — check back after a few more activities.", "zh-Hant": "同步的歷史紀錄還不夠多 — 之後累積更多活動後再回來看看。", "ja": "まだ十分な同期履歴がありません — もう少しアクティビティが増えてから確認してください。", "es": "Aún no hay suficiente historial sincronizado — vuelve después de registrar más actividades."},
    "fitness_zone_transition": {"en": "Transition", "zh-Hant": "轉換期", "ja": "トランジション", "es": "Transición"},
    "fitness_zone_fresh": {"en": "Fresh", "zh-Hant": "體能充沛", "ja": "フレッシュ", "es": "Fresco"},
    "fitness_zone_grey": {"en": "Grey zone", "zh-Hant": "灰色地帶", "ja": "グレーゾーン", "es": "Zona gris"},
    "fitness_zone_optimal": {"en": "Optimal", "zh-Hant": "最佳狀態", "ja": "最適", "es": "Óptimo"},
    "fitness_zone_high_risk": {"en": "High risk", "zh-Hant": "高風險", "ja": "ハイリスク", "es": "Alto riesgo"},
    "fitness_note": {
        "en": "Fitness/Fatigue/Form is a training-load model (the same one intervals.icu and TrainingPeaks use), estimated from heart rate — there's no power meter here, so each ride's load comes from how far its average HR sat into your own observed heart-rate reserve, not an invented max HR. Fitness is a slow (42-day) rolling average of daily load, Fatigue a fast (7-day) one, and Form is Fitness minus Fatigue: positive and rising means you're recovered and ready to race; deeply negative for a stretch is the overtraining-risk zone.",
        "zh-Hant": "體能／疲勞／狀態是一種訓練負荷模型（與intervals.icu、TrainingPeaks使用的相同），依心率估算 — 由於沒有功率計，每次騎乘的負荷是依平均心率落在你自己觀測到的心率儲備範圍內的程度計算，而非憑空假設的最大心率。體能是每日負荷的慢速（42天）滾動平均，疲勞是快速（7天）滾動平均，狀態則是體能減去疲勞：數值為正且上升代表已恢復、適合比賽；長時間深度為負則是過度訓練風險區。",
        "ja": "フィットネス／疲労／フォームはトレーニング負荷モデル（intervals.icuやTrainingPeaksと同じ方式）で、心拍数から推定しています — パワーメーターがないため、各ライドの負荷は平均心拍数があなた自身の観測された心拍予備能のどこに位置するかで計算され、仮定の最大心拍数は使用しません。フィットネスは日々の負荷の遅い（42日）移動平均、疲労は速い（7日）移動平均、フォームはフィットネスから疲労を引いたものです：プラスで上昇していれば回復してレース準備が整った状態、長期間大きくマイナスならオーバートレーニングのリスクゾーンです。",
        "es": "Forma física/Fatiga/Forma es un modelo de carga de entrenamiento (el mismo que usan intervals.icu y TrainingPeaks), estimado a partir de la frecuencia cardíaca — no hay medidor de potencia, así que la carga de cada salida se calcula según cuánto se acercó tu FC media a tu propia reserva de FC observada, no una FC máxima inventada. Forma física es un promedio móvil lento (42 días) de la carga diaria, Fatiga uno rápido (7 días), y Forma es Forma física menos Fatiga: positivo y en aumento significa que estás recuperado y listo para competir; muy negativo durante un tramo es la zona de riesgo de sobreentrenamiento.",
    },
    "h2_today_drivers": {"en": "What is driving today", "zh-Hant": "今天的關鍵因素", "ja": "今日を左右しているもの", "es": "Qué está marcando hoy"},
    "h2_snapshot": {"en": "Snapshot", "zh-Hant": "總覽", "ja": "スナップショット", "es": "Resumen"},
    "h2_records": {"en": "Personal records", "zh-Hant": "個人紀錄", "ja": "自己記録", "es": "Récords personales"},
    "pr_longest_ride": {"en": "Longest ride", "zh-Hant": "最長騎乘", "ja": "最長ライド", "es": "Salida más larga"},
    "pr_most_climbing": {"en": "Most climbing", "zh-Hant": "最多爬升", "ja": "最大獲得標高", "es": "Mayor desnivel"},
    "pr_fastest_speed": {"en": "Fastest speed", "zh-Hant": "最快速度", "ja": "最速スピード", "es": "Velocidad más rápida"},
    "pr_longest_run": {"en": "Longest run", "zh-Hant": "最長跑步", "ja": "最長ラン", "es": "Carrera más larga"},
    "pr_fastest_run_pace": {"en": "Fastest pace", "zh-Hant": "最快配速", "ja": "最速ペース", "es": "Ritmo más rápido"},
    "pr_most_climbing_run": {"en": "Most climbing", "zh-Hant": "最多爬升", "ja": "最大獲得標高", "es": "Mayor desnivel"},
    "pr_longest_swim": {"en": "Longest swim", "zh-Hant": "最長游泳", "ja": "最長スイム", "es": "Nado más largo"},
    "pr_fastest_swim_pace": {"en": "Fastest pace", "zh-Hant": "最快配速", "ja": "最速ペース", "es": "Ritmo más rápido"},
    "pr_predicted_5k": {"en": "Predicted 5K", "zh-Hant": "預測5K", "ja": "予測5K", "es": "5K previsto"},
    "pr_predicted_10k": {"en": "Predicted 10K", "zh-Hant": "預測10K", "ja": "予測10K", "es": "10K previsto"},
    "h2_predictions": {"en": "Performance predictions", "zh-Hant": "表現預測", "ja": "パフォーマンス予測", "es": "Predicciones de rendimiento"},
    "predictions_note": {
        "en": "A modeled estimate (Riegel's formula: race time scales with distance to the power of 1.06), projected from each real run onto 5K/10K — not a race result, and not built from every run: a sprint has no business projecting a 10K, so only runs within a sane distance range of the target are used. Best case shown first; the trend line is your projected time improving (or not) as your training data changes.",
        "zh-Hant": "此為模型估算值（Riegel公式：比賽時間隨距離的1.06次方變化），依每次真實跑步推算至5K／10K — 並非比賽成績，也非每次跑步都會採用：短衝刺推算10K並不合理，因此僅採用與目標距離相差在合理範圍內的跑步紀錄。優先顯示最佳情況；趨勢線呈現你的預測時間隨訓練數據變化而進步（或退步）的走勢。",
        "ja": "これはモデルによる推定値です（Riegelの公式：レースタイムは距離の1.06乗に応じて変化）。実際の各ランから5K／10Kへ投影したもので、レース結果ではありません。またすべてのランを使用するわけではなく、短距離走から10Kを推定するのは無理があるため、目標距離と妥当な範囲内のランのみを使用しています。最良のケースを最初に表示し、トレンドラインはトレーニングデータの変化に伴い予測タイムが向上（または悪化）する様子を示します。",
        "es": "Una estimación modelada (fórmula de Riegel: el tiempo de carrera escala con la distancia elevada a 1.06), proyectada desde cada carrera real hacia 5K/10K — no es un resultado de carrera, y no se construye con todas las carreras: un sprint no puede proyectar razonablemente un 10K, así que solo se usan carreras dentro de un rango de distancia razonable respecto al objetivo. Se muestra primero el mejor caso; la línea de tendencia es tu tiempo proyectado mejorando (o no) a medida que cambian tus datos de entrenamiento.",
    },
    "pr_empty": {"en": "Not enough activities synced yet — check back after a few more.", "zh-Hant": "同步的活動紀錄還不夠多 — 之後再回來看看。", "ja": "まだ十分なアクティビティが同期されていません — また後で確認してください。", "es": "Aún no hay suficientes actividades sincronizadas — vuelve a comprobarlo más adelante."},
    "h2_triathlon": {"en": "Triathlon predictor", "zh-Hant": "三項全能預測", "ja": "トライアスロン予測", "es": "Predictor de triatlón"},
    "tri_swim": {"en": "Swim", "zh-Hant": "游泳", "ja": "スイム", "es": "Natación"},
    "tri_bike": {"en": "Bike", "zh-Hant": "自行車", "ja": "バイク", "es": "Ciclismo"},
    "tri_run": {"en": "Run", "zh-Hant": "跑步", "ja": "ラン", "es": "Carrera"},
    "tri_transitions": {"en": "Transitions (est.)", "zh-Hant": "轉換區（估計）", "ja": "トランジション（推定）", "es": "Transiciones (est.)"},
    "tri_not_enough": {"en": "Not enough data yet", "zh-Hant": "資料還不夠", "ja": "データ不足", "es": "Datos insuficientes"},
    "tri_missing_detail": {
        "en": "Needs a real effort in swim, bike, and run each within a sane distance range of this leg.",
        "zh-Hant": "需要在游泳、自行車、跑步三項都有落在此距離合理範圍內的真實紀錄。",
        "ja": "このレッグの妥当な距離範囲内で、スイム・バイク・ランそれぞれの実際の記録が必要です。",
        "es": "Necesita un esfuerzo real en natación, ciclismo y carrera dentro de un rango de distancia razonable para este tramo.",
    },
    "tri_note": {
        "en": "Same Riegel projection as the run predictions above, applied per leg — swim, bike, and run each pull from your best real effort within a sane distance range, with no allowance for pacing yourself across three disciplines back to back or the accumulated fatigue of racing them consecutively. Transitions are a flat estimate (not measured), since nothing in this sync logs T1/T2 splits. Treat this as a rough target, not a race plan.",
        "zh-Hant": "與上方跑步預測採用相同的Riegel推算方式，分別套用於游泳、自行車、跑步三項 — 各自取用落在合理距離範圍內的最佳真實紀錄，並未考慮連續完成三項運動所需的配速調整或累積疲勞。轉換區時間為固定估計值（並非實際量測），因為此同步資料並未記錄T1／T2的分段時間。請將此視為粗略目標，而非比賽計畫。",
        "ja": "上記のラン予測と同じRiegel推定を、種目ごとに適用しています — スイム、バイク、ランはそれぞれ妥当な距離範囲内でのあなたの最良の実記録から算出され、3種目を連続してこなす際のペース配分や蓄積疲労は考慮されていません。トランジションは固定の推定値であり（実測ではありません）、この同期データにはT1／T2の区間タイムが記録されていないためです。これは大まかな目標であり、レースプランではないものとして扱ってください。",
        "es": "La misma proyección de Riegel que las predicciones de carrera anteriores, aplicada por tramo — natación, ciclismo y carrera toman cada uno tu mejor esfuerzo real dentro de un rango de distancia razonable, sin tener en cuenta el ritmo necesario para completar tres disciplinas seguidas ni la fatiga acumulada de competir en ellas consecutivamente. Las transiciones son una estimación fija (no medida), ya que nada en esta sincronización registra los splits de T1/T2. Trátalo como un objetivo aproximado, no como un plan de carrera.",
    },
    "h2_bricks": {"en": "Brick sessions", "zh-Hant": "轉換訓練（Brick）", "ja": "ブリック練習", "es": "Sesiones brick"},
    "brick_bike": {"en": "Bike", "zh-Hant": "自行車", "ja": "バイク", "es": "Ciclismo"},
    "brick_run": {"en": "Run off the bike", "zh-Hant": "下車後跑步", "ja": "バイク後のラン", "es": "Carrera tras la bici"},
    "brick_transition": {"en": "Transition", "zh-Hant": "轉換區時間", "ja": "トランジション", "es": "Transición"},
    "brick_baseline": {"en": "Fastest standalone run pace", "zh-Hant": "最快單項跑步配速", "ja": "単独ランの最速ペース", "es": "Ritmo de carrera independiente más rápido"},
    "brick_reps": {"en": "Reps", "zh-Hant": "組數", "ja": "本数", "es": "Repeticiones"},
    "brick_note": {
        "en": "A brick day: every bike leg immediately followed by a run within 45 minutes, on the same calendar day — real transition time where Garmin logged it as its own activity (a multi-sport file), otherwise the raw gap between the two. Repeat bike/run pairs on the same day (an interval-brick session) are combined into one row. The percentage compares that run's pace against your fastest standalone run pace, not an average — this athlete's runs span sprints to easy jogs, so a mean pace isn't a meaningful baseline to fade from. Not a race-pace prediction, just how much slower (or faster) your legs are off the bike.",
        "zh-Hant": "轉換訓練日：同一天內，每段自行車後45分鐘內緊接著跑步的組合 — 若Garmin將轉換區記錄為獨立活動（複合式運動檔案）則採用其真實時間，否則採用兩者間的原始間隔。同一天內重複出現的自行車／跑步組合（如間歇式轉換訓練）會合併為一列。百分比是將該次跑步配速與你單項跑步中的最快配速比較，而非平均值 — 因為這位選手的跑步紀錄從短衝刺到輕鬆慢跑都有，平均配速並非有意義的比較基準。並非比賽配速預測，只是呈現下車後雙腿變慢（或變快）的幅度。",
        "ja": "ブリックの日：同じ暦日の中で、バイクの直後45分以内にランが続いた組み合わせ — Garminがトランジションを独立したアクティビティ（マルチスポーツファイル）として記録している場合は実際の時間を、そうでない場合は両者の間の実際のギャップを使用します。同日内で繰り返されるバイク／ランの組み合わせ（インターバル形式のブリック練習）は1行にまとめられます。パーセンテージは、そのランのペースを単独ランの中で最も速いペースと比較したものです（平均ではありません） — このアスリートのランはスプリントから楽なジョグまで幅広いため、平均ペースは比較の基準として意味がありません。レースペースの予測ではなく、バイクの後に脚がどれだけ遅く（あるいは速く）なるかを示すものです。",
        "es": "Un día brick: cada tramo en bici seguido inmediatamente de una carrera dentro de los 45 minutos, el mismo día del calendario — tiempo de transición real cuando Garmin lo registró como su propia actividad (un archivo multideporte), o si no, el intervalo real entre ambos. Los pares bici/carrera repetidos el mismo día (una sesión brick por intervalos) se combinan en una sola fila. El porcentaje compara el ritmo de esa carrera con tu ritmo independiente más rápido, no un promedio — las carreras de este atleta van desde sprints hasta trotes suaves, así que un ritmo medio no es una base significativa para medir la caída. No es una predicción de ritmo de carrera, solo cuánto más lentas (o rápidas) están tus piernas al bajar de la bici.",
    },
    "sport_bike": {"en": "Cycling", "zh-Hant": "自行車", "ja": "サイクリング", "es": "Ciclismo"},
    "sport_run": {"en": "Running", "zh-Hant": "跑步", "ja": "ランニング", "es": "Carrera"},
    "sport_swim": {"en": "Swimming", "zh-Hant": "游泳", "ja": "水泳", "es": "Natación"},
    "totals_distance": {"en": "Distance", "zh-Hant": "距離", "ja": "距離", "es": "Distancia"},
    "totals_time": {"en": "Time", "zh-Hant": "時間", "ja": "時間", "es": "Tiempo"},
    "totals_elevation": {"en": "Elevation", "zh-Hant": "爬升", "ja": "獲得標高", "es": "Desnivel"},
    "totals_activities": {"en": "Activities", "zh-Hant": "活動數", "ja": "アクティビティ数", "es": "Actividades"},
    "nav_totals": {"en": "Totals", "zh-Hant": "總計", "ja": "合計", "es": "Totales"},
    "h2_totals": {"en": "Totals", "zh-Hant": "總計", "ja": "合計", "es": "Totales"},
    "totals_weekly": {"en": "Weekly", "zh-Hant": "每週", "ja": "週別", "es": "Semanal"},
    "totals_monthly": {"en": "Monthly", "zh-Hant": "每月", "ja": "月別", "es": "Mensual"},
    "totals_intensity": {"en": "Time in intensity", "zh-Hant": "強度時數", "ja": "強度別時間", "es": "Tiempo por intensidad"},
    "intensity_moderate": {"en": "Moderate", "zh-Hant": "中等強度", "ja": "中強度", "es": "Moderada"},
    "intensity_vigorous": {"en": "Vigorous", "zh-Hant": "高強度", "ja": "高強度", "es": "Vigorosa"},
    "totals_intensity_note": {
        "en": "Moderate vs vigorous minutes, from Garmin's own intensity split per activity — the only “zone” breakdown this sync has. There's no HR or power stream to build real 5-zone buckets from, so this is coarser than intervals.icu's zone charts on purpose, not by oversight.",
        "zh-Hant": "中等與高強度分鐘數，來自Garmin每筆活動自身的強度分類 — 這是本同步資料唯一擁有的「區間」資訊。由於沒有心率或功率數據串流可用來建立真正的5區間分類，因此這裡刻意比intervals.icu的區間圖更粗略，而非疏漏。",
        "ja": "中強度と高強度の分数は、Garmin自身が各アクティビティに付与した強度区分によるものです — これは本同期データが持つ唯一の「ゾーン」情報です。実際の5ゾーン分類を作成できる心拍数やパワーのストリームデータがないため、意図的にintervals.icuのゾーンチャートより粗くなっています。",
        "es": "Minutos moderados frente a vigorosos, según la propia clasificación de intensidad de Garmin por actividad — el único desglose de “zonas” que tiene esta sincronización. No hay flujo de FC o potencia para construir zonas reales de 5 niveles, así que esto es intencionalmente más aproximado que los gráficos de zonas de intervals.icu, no por descuido.",
    },
    "h2_season": {"en": "Season", "zh-Hant": "賽季", "ja": "シーズン", "es": "Temporada"},
    "season_actual": {"en": "Actual", "zh-Hant": "實際", "ja": "実績", "es": "Real"},
    "season_note": {"en": "Left of today: actual weekly hours ridden. Right of today: planned phase leading into your next race.", "zh-Hant": "今天以左：實際每週騎乘時數。今天以右：通往下一場比賽的規劃訓練階段。", "ja": "今日より左：実際の週間走行時間。今日より右：次のレースに向けた計画フェーズ。", "es": "A la izquierda de hoy: horas semanales reales. A la derecha: fase planificada hacia tu próxima carrera."},
    "h2_weekly": {"en": "Weekly review", "zh-Hant": "每週回顧", "ja": "週間レビュー", "es": "Resumen semanal"},
    "weekly_range": {"en": "Mon–Sun", "zh-Hant": "週一至週日", "ja": "月曜〜日曜", "es": "Lun–Dom"},
    "weekly_rides": {"en": "Rides this week", "zh-Hant": "本週騎乘", "ja": "今週のライド", "es": "Salidas esta semana"},
    "weekly_readiness": {"en": "Avg readiness", "zh-Hant": "平均訓練準備度", "ja": "平均レディネス", "es": "Preparación media"},
    "weekly_nutrition": {"en": "Nutrition logged", "zh-Hant": "營養記錄", "ja": "栄養記録", "es": "Nutrición registrada"},
    "weekly_race": {"en": "Next race", "zh-Hant": "下一場比賽", "ja": "次のレース", "es": "Próxima carrera"},
    "weekly_vs_last": {"en": "vs last week", "zh-Hant": "與上週相比", "ja": "先週比", "es": "vs. semana pasada"},
    "weekly_no_data": {"en": "No data yet", "zh-Hant": "尚無資料", "ja": "データなし", "es": "Sin datos aún"},
    "weekly_no_race": {"en": "None scheduled", "zh-Hant": "尚未安排", "ja": "予定なし", "es": "Ninguna programada"},
    "weekly_days_logged": {"en": "days logged", "zh-Hant": "天有記錄", "ja": "日記録済み", "es": "días registrados"},
    "meal_breakfast": {"en": "Breakfast", "zh-Hant": "早餐", "ja": "朝食", "es": "Desayuno"},
    "meal_lunch": {"en": "Lunch", "zh-Hant": "午餐", "ja": "昼食", "es": "Almuerzo"},
    "meal_snack": {"en": "Snack", "zh-Hant": "點心", "ja": "間食", "es": "Merienda"},
    "meal_dinner": {"en": "Dinner", "zh-Hant": "晚餐", "ja": "夕食", "es": "Cena"},
    "meal_late_night": {"en": "Late night", "zh-Hant": "宵夜", "ja": "夜食", "es": "Noche"},
    "food_note_placeholder": {"en": "Optional note, just for you…", "zh-Hant": "選填備註，僅供自己參考…", "ja": "任意メモ（自分用）…", "es": "Nota opcional, solo para ti…"},
    "food_suggest_label": {"en": "Try:", "zh-Hant": "試試：", "ja": "おすすめ：", "es": "Prueba:"},
    "h2_calendar": {"en": "Training calendar", "zh-Hant": "訓練行事曆", "ja": "トレーニングカレンダー", "es": "Calendario de entrenamiento"},
    "cal_today_btn": {"en": "Today", "zh-Hant": "今天", "ja": "今日", "es": "Hoy"},
    "cal_phase_race": {"en": "Race day", "zh-Hant": "比賽日", "ja": "レース当日", "es": "Día de carrera"},
    "cal_phase_taper": {"en": "Taper", "zh-Hant": "減量期", "ja": "テーパー", "es": "Reducción"},
    "cal_phase_build": {"en": "Build", "zh-Hant": "建構期", "ja": "ビルド期", "es": "Construcción"},
    "cal_phase_base": {"en": "Base", "zh-Hant": "基礎期", "ja": "ベース期", "es": "Base"},
    "cal_phase_rest": {"en": "Rest", "zh-Hant": "休息", "ja": "休養", "es": "Descanso"},
    "cal_no_race": {"en": "No race scheduled yet — tell the coach chat below about an upcoming race and it'll add it here.", "zh-Hant": "尚未安排比賽 — 在下方的教練對話中告訴教練即將到來的比賽，它就會出現在這裡。", "ja": "予定されているレースはまだありません — 下のコーチチャットでレースを伝えると、ここに追加されます。", "es": "Aún no hay ninguna carrera programada — cuéntaselo al chat del entrenador abajo y la añadirá aquí."},
    "h2_race_manager": {"en": "Races", "zh-Hant": "比賽", "ja": "レース", "es": "Carreras"},
    "race_manager_name_label": {"en": "Race name", "zh-Hant": "比賽名稱", "ja": "レース名", "es": "Nombre de la carrera"},
    "race_manager_name_placeholder": {"en": "e.g. City Sprint Triathlon", "zh-Hant": "例如：城市短距離鐵人三項", "ja": "例：シティスプリントトライアスロン", "es": "p. ej. Triatlón Sprint de la Ciudad"},
    "race_manager_date_label": {"en": "Date", "zh-Hant": "日期", "ja": "日付", "es": "Fecha"},
    "race_manager_distance_label": {"en": "Distance", "zh-Hant": "距離", "ja": "距離", "es": "Distancia"},
    "race_manager_distance_placeholder": {"en": "e.g. Sprint, Olympic, 70.3, 5K", "zh-Hant": "例如：短距離、奧運距離、70.3、5K", "ja": "例：スプリント、オリンピック、70.3、5K", "es": "p. ej. Sprint, Olímpico, 70.3, 5K"},
    "race_manager_location_placeholder": {"en": "e.g. Taipei", "zh-Hant": "例如：台北", "ja": "例：台北", "es": "p. ej., Taipéi"},
    "race_manager_add_btn": {"en": "Add race", "zh-Hant": "新增比賽", "ja": "レースを追加", "es": "Añadir carrera"},
    "race_manager_error": {"en": "Needs a race name and a valid date.", "zh-Hant": "需要比賽名稱與有效日期。", "ja": "レース名と有効な日付が必要です。", "es": "Se necesita un nombre de carrera y una fecha válida."},
    "race_manager_upcoming": {"en": "Upcoming", "zh-Hant": "即將到來", "ja": "今後の予定", "es": "Próximas"},
    "race_manager_past": {"en": "Past", "zh-Hant": "已完成", "ja": "過去", "es": "Pasadas"},
    "race_manager_empty": {"en": "No races saved yet.", "zh-Hant": "尚未儲存任何比賽。", "ja": "保存されたレースはまだありません。", "es": "Aún no hay carreras guardadas."},
    "race_manager_remove": {"en": "Remove", "zh-Hant": "移除", "ja": "削除", "es": "Eliminar"},
    "race_manager_note": {"en": "You can also just tell the coach chat below about a race in plain language — this form is the quick, exact way to enter the date and distance yourself.", "zh-Hant": "你也可以直接在下方的教練對話中用文字告訴教練比賽資訊 — 這個表單則能讓你直接、精確地輸入日期與距離。", "ja": "下のコーチチャットに普段の言葉でレースについて伝えることもできます — このフォームは日付と距離を自分で正確に素早く入力する方法です。", "es": "También puedes simplemente contarle una carrera al chat del entrenador con tus propias palabras — este formulario es la forma rápida y exacta de ingresar tú mismo la fecha y la distancia."},
    "cal_note": {"en": "Past days show what you actually did. Future days show a general phase based on your nearest upcoming race — tell the coach chat below about a race to add it.", "zh-Hant": "過去的日期顯示實際完成的訓練；未來的日期則依最近的比賽顯示概略訓練階段 — 在下方的教練對話中告訴教練比賽資訊即可加入。", "ja": "過去の日付は実際に行ったトレーニングを表示します。未来の日付は直近のレースに基づいた大まかな期分けを表示します — 下のコーチチャットでレースを伝えると追加されます。", "es": "Los días pasados muestran lo que realmente hiciste. Los días futuros muestran una fase general según tu próxima carrera — cuéntaselo al chat del entrenador para añadirla."},
    "cal_detail_placeholder": {"en": "Tap a day to see details.", "zh-Hant": "點選日期以查看詳情。", "ja": "日付をタップすると詳細が表示されます。", "es": "Toca un día para ver los detalles."},
    "cal_no_data": {"en": "No data synced for this day yet.", "zh-Hant": "此日期尚無同步資料。", "ja": "この日のデータはまだ同期されていません。", "es": "Aún no hay datos sincronizados para este día."},
    "cal_days_away": {"en": "days away", "zh-Hant": "天後", "ja": "日後", "es": "días para"},
    "cal_phase_detail_race": {"en": "Race day. Good luck — see Fuel for today → Race day fueling for the pre-race and in-race plan.", "zh-Hant": "比賽日到了，加油！詳見「今日補給」→「賽事補給」的完整賽前與賽中計畫。", "ja": "レース当日です。頑張って — 詳細は「本日の補給」→「レース当日の補給」を参照。", "es": "Día de carrera. ¡Suerte! Consulta Nutrición de hoy → Nutrición del día de carrera para el plan completo."},
    "cal_phase_detail_taper": {"en": "Taper: cut volume, keep a few short sharp efforts, dial in race-day nutrition. Nothing new this close in.", "zh-Hant": "減量期：降低訓練量，保留幾次短而強度高的訓練，並確認比賽日的補給計畫。這階段不要嘗試新事物。", "ja": "テーパー期：ボリュームを落とし、短く鋭い練習を少し残し、レース補給を固めましょう。この時期に新しいことは試さないこと。", "es": "Reducción: baja el volumen, mantén algunos esfuerzos cortos e intensos y ajusta la nutrición de carrera. Nada nuevo tan cerca."},
    "cal_phase_detail_build": {"en": "Build: normal training load — make your key sessions count.", "zh-Hant": "建構期：維持正常訓練量，把握關鍵訓練課表。", "ja": "ビルド期：通常のトレーニング負荷 — 重要な練習をしっかりこなしましょう。", "es": "Construcción: carga de entrenamiento normal — aprovecha tus sesiones clave."},
    "cal_phase_detail_base": {"en": "Base: no race close yet — just follow your daily readiness.", "zh-Hant": "基礎期：目前沒有臨近的比賽，依每天的訓練準備度訓練即可。", "ja": "ベース期：近いレースはまだありません — 日々のレディネスに従いましょう。", "es": "Base: aún no hay carrera cercana — sigue tu preparación diaria."},
    "h2_race_checklist": {"en": "Race day checklist", "zh-Hant": "比賽日檢查清單", "ja": "レース当日チェックリスト", "es": "Lista de comprobación del día de carrera"},
    "race_checklist_note": {"en": "Checks off per race — a new race starts with a fresh list. Saved only on this device.", "zh-Hant": "每場比賽各自計算勾選狀態 — 新增比賽會從全新清單開始。僅儲存於此裝置。", "ja": "レースごとにチェック状態が分かれます — 新しいレースは新しいリストから始まります。この端末にのみ保存されます。", "es": "Se marca por carrera — una carrera nueva empieza con una lista en blanco. Se guarda solo en este dispositivo."},
    "race_group_taper": {"en": "2–3 days before", "zh-Hant": "賽前2-3天", "ja": "2〜3日前", "es": "2–3 días antes"},
    "race_group_night_before": {"en": "Night before", "zh-Hant": "前一晚", "ja": "前日の夜", "es": "La noche anterior"},
    "race_group_race_morning": {"en": "Race morning", "zh-Hant": "比賽當天早上", "ja": "レース当日の朝", "es": "Mañana de la carrera"},
    "race_item_carb_bump": {"en": "Slightly bump up carbs, keep meals familiar — no new foods this close to race day", "zh-Hant": "稍微增加碳水攝取，餐點保持熟悉 — 這麼接近比賽別嘗試新食物", "ja": "炭水化物を少し増やし、食事はいつも通りに — レース直前に新しい食べ物は試さない", "es": "Aumenta un poco los carbohidratos, mantén comidas familiares — nada nuevo tan cerca de la carrera"},
    "race_item_taper_sleep": {"en": "Prioritize sleep, keep training light", "zh-Hant": "優先睡眠，訓練保持輕鬆", "ja": "睡眠を優先し、練習は軽めに", "es": "Prioriza el sueño, mantén el entrenamiento ligero"},
    "race_item_kit_packed": {"en": "Race kit, nutrition, and bottles packed", "zh-Hant": "比賽裝備、補給品與水壺已打包", "ja": "レースキット、補給食、ボトルを準備完了", "es": "Equipo de carrera, nutrición y botellas listos"},
    "race_item_gear_checked": {"en": "Bike/gear checked over", "zh-Hant": "單車/裝備已檢查過", "ja": "バイク・ギアの点検済み", "es": "Bici/equipo revisado"},
    "race_item_course_confirmed": {"en": "Start time, course, and directions confirmed", "zh-Hant": "起跑時間、賽道與路線已確認", "ja": "スタート時刻・コース・行き方を確認済み", "es": "Hora de salida, recorrido e indicaciones confirmados"},
    "race_item_alarm_set": {"en": "Alarm set with time to spare", "zh-Hant": "鬧鐘已設定，預留充裕時間", "ja": "余裕を持ってアラームを設定済み", "es": "Alarma puesta con tiempo de sobra"},
    "race_item_premeal": {"en": "Pre-race meal eaten 3–4h before — easy carbs, low fat/fiber", "zh-Hant": "賽前3-4小時吃完賽前餐 — 易消化碳水，低脂低纖維", "ja": "レース3〜4時間前に食事を済ませる — 消化の良い炭水化物、低脂肪・低食物繊維", "es": "Comida previa 3–4h antes — carbohidratos fáciles, baja grasa/fibra"},
    "race_item_hydrate": {"en": "Steady hydration, add electrolytes if it's hot", "zh-Hant": "穩定補水，天氣熱時補充電解質", "ja": "こまめな水分補給、暑い日は電解質も追加", "es": "Hidratación constante, añade electrolitos si hace calor"},
    "race_item_fuel_plan": {"en": "In-race carb/fluid plan ready (~1.0–1.2 g/kg/hr)", "zh-Hant": "賽中碳水/水分補給計畫已備妥（約1.0-1.2 g/kg/小時）", "ja": "レース中の炭水化物・水分補給計画を準備（約1.0〜1.2 g/kg/時）", "es": "Plan de carbohidratos/líquidos durante la carrera listo (~1.0–1.2 g/kg/h)"},
    "race_item_arrive_early": {"en": "Arrived early with time to warm up", "zh-Hant": "提早抵達，留時間熱身", "ja": "早めに到着し、ウォームアップの時間を確保", "es": "Llegada con tiempo de sobra para calentar"},
    "h2_recovery": {"en": "Recovery", "zh-Hant": "恢復", "ja": "回復", "es": "Recuperación"},
    "recovery_checkin_title": {"en": "How are you feeling today?", "zh-Hant": "今天感覺如何？", "ja": "今日の調子は？", "es": "¿Cómo te sientes hoy?"},
    "recovery_soreness_label": {"en": "Soreness", "zh-Hant": "痠痛程度", "ja": "筋肉痛", "es": "Dolor muscular"},
    "recovery_soreness_note": {"en": "1 = fresh, 5 = very sore", "zh-Hant": "1 = 完全不痠，5 = 非常痠痛", "ja": "1 = 快調、5 = とても痛い", "es": "1 = fresco, 5 = muy dolorido"},
    "recovery_mood_label": {"en": "Mood", "zh-Hant": "心情", "ja": "気分", "es": "Ánimo"},
    "recovery_mood_note": {"en": "1 = rough, 5 = great", "zh-Hant": "1 = 不好，5 = 很棒", "ja": "1 = 悪い、5 = 絶好調", "es": "1 = mal, 5 = genial"},
    "recovery_note_placeholder": {"en": "Optional note…", "zh-Hant": "選填備註…", "ja": "任意メモ…", "es": "Nota opcional…"},
    "recovery_save": {"en": "Save today's check-in", "zh-Hant": "儲存今日記錄", "ja": "今日の記録を保存", "es": "Guardar el registro de hoy"},
    "recovery_saved": {"en": "Saved for today.", "zh-Hant": "已儲存今日記錄。", "ja": "今日の記録を保存しました。", "es": "Guardado para hoy."},
    "recovery_trend_title": {"en": "Last 7 days", "zh-Hant": "過去7天", "ja": "過去7日間", "es": "Últimos 7 días"},
    "recovery_trend_note": {"en": "Self-reported, not from Garmin — a grey tick means no check-in that day, not a good day.", "zh-Hant": "此為自我回報資料，非Garmin數據 — 灰色刻度代表當天未記錄，並非狀況良好。", "ja": "自己申告のデータで、Garminのものではありません — グレーの目盛りはその日記録がなかったことを意味し、調子が良かったという意味ではありません。", "es": "Autoinformado, no proviene de Garmin — una marca gris significa que no hubo registro ese día, no que fue un buen día."},
    "recovery_not_logged": {"en": "not logged", "zh-Hant": "未記錄", "ja": "未記録", "es": "sin registrar"},
    "h2_injury_log": {"en": "Injury / pain log", "zh-Hant": "傷痛記錄", "ja": "怪我・痛みの記録", "es": "Registro de lesiones/dolor"},
    "injury_log_note": {"en": "Log anything that hurts, however minor — catching it early beats training through it.", "zh-Hant": "記錄任何不適，無論多輕微 — 及早發現勝過硬撐訓練。", "ja": "どんなに軽くても痛みがあれば記録しましょう — 早めに気づく方が無理して練習するより良いです。", "es": "Registra cualquier molestia, por leve que sea — detectarla a tiempo es mejor que entrenar con dolor."},
    "injury_part_label": {"en": "Where", "zh-Hant": "部位", "ja": "部位", "es": "Dónde"},
    "injury_severity_label": {"en": "Severity", "zh-Hant": "嚴重程度", "ja": "程度", "es": "Gravedad"},
    "injury_severity_note": {"en": "1 = mild, 5 = severe", "zh-Hant": "1 = 輕微，5 = 嚴重", "ja": "1 = 軽度、5 = 重度", "es": "1 = leve, 5 = grave"},
    "injury_note_placeholder": {"en": "Optional note…", "zh-Hant": "選填備註…", "ja": "任意メモ…", "es": "Nota opcional…"},
    "injury_log_btn": {"en": "Log it", "zh-Hant": "記錄", "ja": "記録する", "es": "Registrar"},
    "injury_empty": {"en": "Nothing logged — good news.", "zh-Hant": "沒有記錄 — 好消息。", "ja": "記録なし — 良い兆候です。", "es": "Nada registrado — buena noticia."},
    "injury_mark_resolved": {"en": "Mark resolved", "zh-Hant": "標記為已痊癒", "ja": "解決済みにする", "es": "Marcar como resuelto"},
    "injury_resolved_label": {"en": "Resolved", "zh-Hant": "已痊癒", "ja": "解決済み", "es": "Resuelto"},
    "body_part_knee": {"en": "Knee", "zh-Hant": "膝蓋", "ja": "膝", "es": "Rodilla"},
    "body_part_ankle": {"en": "Ankle", "zh-Hant": "腳踝", "ja": "足首", "es": "Tobillo"},
    "body_part_shin": {"en": "Shin", "zh-Hant": "小腿前側（脛骨）", "ja": "すね", "es": "Espinilla"},
    "body_part_hip": {"en": "Hip", "zh-Hant": "髖部", "ja": "股関節", "es": "Cadera"},
    "body_part_back": {"en": "Back", "zh-Hant": "背部", "ja": "背中", "es": "Espalda"},
    "body_part_shoulder": {"en": "Shoulder", "zh-Hant": "肩膀", "ja": "肩", "es": "Hombro"},
    "body_part_achilles": {"en": "Achilles", "zh-Hant": "阿基里斯腱", "ja": "アキレス腱", "es": "Aquiles"},
    "body_part_other": {"en": "Other", "zh-Hant": "其他", "ja": "その他", "es": "Otro"},
    "h2_strength": {"en": "Strength training", "zh-Hant": "肌力訓練", "ja": "筋力トレーニング", "es": "Entrenamiento de fuerza"},
    "strength_log_title": {"en": "Log a strength session", "zh-Hant": "記錄肌力訓練", "ja": "筋力トレーニングを記録", "es": "Registrar una sesión de fuerza"},
    "strength_type_label": {"en": "Type", "zh-Hant": "類型", "ja": "種類", "es": "Tipo"},
    "strength_note_placeholder": {"en": "Optional note…", "zh-Hant": "選填備註…", "ja": "任意メモ…", "es": "Nota opcional…"},
    "strength_log_btn": {"en": "Log session", "zh-Hant": "記錄訓練", "ja": "記録する", "es": "Registrar sesión"},
    "strength_today_label": {"en": "Logged today", "zh-Hant": "今日已記錄", "ja": "今日記録済み", "es": "Registrado hoy"},
    "strength_trend_title": {"en": "Last 7 days", "zh-Hant": "過去7天", "ja": "過去7日間", "es": "Últimos 7 días"},
    "strength_trend_note": {"en": "Which days had a logged strength session — not from Garmin, self-tracked here since strength work isn't synced.", "zh-Hant": "顯示哪幾天有記錄肌力訓練 — 非Garmin資料，因肌力訓練未同步，故於此自行記錄。", "ja": "筋力トレーニングを記録した日を表示 — Garminのデータではなく、筋トレは同期されないためここで自己記録しています。", "es": "Qué días tuvieron una sesión de fuerza registrada — no proviene de Garmin, se registra aquí porque el entrenamiento de fuerza no se sincroniza."},
    "strength_type_full_body": {"en": "Full body", "zh-Hant": "全身", "ja": "全身", "es": "Cuerpo completo"},
    "strength_type_upper": {"en": "Upper body", "zh-Hant": "上半身", "ja": "上半身", "es": "Tren superior"},
    "strength_type_lower": {"en": "Lower body", "zh-Hant": "下半身", "ja": "下半身", "es": "Tren inferior"},
    "strength_type_core": {"en": "Core", "zh-Hant": "核心", "ja": "体幹", "es": "Core"},
    "strength_type_other": {"en": "Other", "zh-Hant": "其他", "ja": "その他", "es": "Otro"},
    "h2_strength_routine": {"en": "Strength program", "zh-Hant": "肌力訓練課表", "ja": "筋力トレーニングプログラム", "es": "Programa de fuerza"},
    "strength_routine_intro": {"en": "What to actually do in a strength session — chosen for where you are in your training, not a generic gym routine.", "zh-Hant": "肌力訓練該做什麼 — 根據你目前的訓練階段挑選，而不是通用的健身課表。", "ja": "筋力トレーニングで実際に何をすべきか — 汎用的なジムメニューではなく、今のトレーニング段階に合わせて選ばれています。", "es": "Qué hacer realmente en una sesión de fuerza — elegido según en qué punto de tu entrenamiento estás, no una rutina de gimnasio genérica."},
    "strength_routine_generate_btn": {"en": "Build my strength routine", "zh-Hant": "建立我的肌力課表", "ja": "筋力トレーニングメニューを作成", "es": "Crear mi rutina de fuerza"},
    "strength_routine_generating": {"en": "Building your routine…", "zh-Hant": "課表產生中…", "ja": "メニューを作成中…", "es": "Generando tu rutina…"},
    "strength_routine_error": {"en": "Couldn't build a routine — try again.", "zh-Hant": "無法建立課表 — 請再試一次。", "ja": "メニューを作成できませんでした — もう一度お試しください。", "es": "No se pudo crear la rutina — inténtalo de nuevo."},
    "strength_routine_exercises_label": {"en": "Exercises", "zh-Hant": "訓練動作", "ja": "エクササイズ", "es": "Ejercicios"},
    "strength_routine_regenerate_btn": {"en": "Regenerate", "zh-Hant": "重新產生", "ja": "再作成", "es": "Regenerar"},
    "strength_routine_regenerate_confirm": {"en": "Regenerate the strength routine? This replaces the current one.", "zh-Hant": "要重新產生肌力課表嗎？這會取代目前的課表。", "ja": "筋力トレーニングメニューを再作成しますか？現在のメニューが置き換えられます。", "es": "¿Regenerar la rutina de fuerza? Esto reemplaza la actual."},
    "strength_routine_note": {"en": "AI-generated from your current training phase and any logged injuries — a starting point to adjust with a coach or trainer, not a fixed prescription. Regenerate after your race phase changes or a new injury is logged.", "zh-Hant": "由AI根據你目前的訓練階段與已記錄的傷勢產生 — 是可與教練或訓練師一同調整的起點，並非固定處方。當訓練階段改變或有新傷勢記錄時，可重新產生。", "ja": "現在のトレーニング段階と記録されたケガからAIが生成 — コーチやトレーナーと調整するための出発点であり、固定の処方ではありません。レース段階が変わったり新しいケガが記録されたら再作成してください。", "es": "Generado por IA según tu fase de entrenamiento actual y cualquier lesión registrada — un punto de partida para ajustar con un entrenador, no una prescripción fija. Regenera cuando cambie tu fase de carrera o se registre una nueva lesión."},
    "h2_training_plan": {"en": "Training plan", "zh-Hant": "訓練計畫", "ja": "トレーニング計画", "es": "Plan de entrenamiento"},
    "plan_intro": {"en": "A week-by-week plan leading into this race, built from your actual recent training and readiness — not a generic template.", "zh-Hant": "根據你近期實際的訓練與訓練準備度，為這場比賽量身打造的每週訓練計畫 — 非通用範本。", "ja": "あなたの実際の最近のトレーニングとレディネスをもとに作成された、このレースに向けた週ごとの計画です — 汎用テンプレートではありません。", "es": "Un plan semana a semana hacia esta carrera, creado a partir de tu entrenamiento y preparación reales recientes — no una plantilla genérica."},
    "plan_generate_btn": {"en": "Generate training plan", "zh-Hant": "產生訓練計畫", "ja": "トレーニング計画を作成", "es": "Generar plan de entrenamiento"},
    "plan_generating": {"en": "Building your plan…", "zh-Hant": "計畫產生中…", "ja": "計画を作成中…", "es": "Generando tu plan…"},
    "plan_error": {"en": "Couldn't generate a plan — try again.", "zh-Hant": "無法產生計畫 — 請再試一次。", "ja": "計画を作成できませんでした — もう一度お試しください。", "es": "No se pudo generar un plan — inténtalo de nuevo."},
    "plan_this_week": {"en": "This week", "zh-Hant": "本週", "ja": "今週", "es": "Esta semana"},
    "plan_full_plan": {"en": "Full plan", "zh-Hant": "完整計畫", "ja": "計画全体", "es": "Plan completo"},
    "plan_regenerate_btn": {"en": "Regenerate", "zh-Hant": "重新產生", "ja": "再作成", "es": "Regenerar"},
    "plan_regenerate_confirm": {"en": "Regenerate the plan? This replaces the current one, including any days already checked off.", "zh-Hant": "要重新產生計畫嗎？這會取代目前的計畫，包含已勾選完成的天數。", "ja": "計画を再作成しますか？チェック済みの日を含め、現在の計画は置き換えられます。", "es": "¿Regenerar el plan? Esto reemplaza el actual, incluidos los días ya marcados."},
    "plan_note": {"en": "AI-generated from your synced data — a starting point to adjust, not a fixed prescription. Regenerate any time, especially after a race gets added, moved, or your training changes.", "zh-Hant": "由AI根據你的同步資料產生 — 是可調整的起點，並非固定不變的處方。你可以隨時重新產生，特別是在新增、變更比賽日期或訓練狀況改變之後。", "ja": "同期データからAIが生成 — 調整のための出発点であり、固定の処方ではありません。レースの追加・変更やトレーニング状況の変化があった際は、いつでも再作成してください。", "es": "Generado por IA a partir de tus datos sincronizados — un punto de partida para ajustar, no una prescripción fija. Regenera cuando quieras, sobre todo tras añadir o mover una carrera, o si cambia tu entrenamiento."},
    "plan_covers_note": {"en": "Covers up to 8 weeks out — regenerate as the race gets closer to extend it.", "zh-Hant": "計畫涵蓋未來最多8週 — 隨著比賽接近，可重新產生以延伸計畫。", "ja": "最大8週間先までをカバーします — レースが近づいたら再作成して延長してください。", "es": "Cubre hasta 8 semanas — regenera a medida que se acerque la carrera para extenderlo."},
    "plan_adherence_note": {"en": "The dot next to a past day shows whether a matching synced activity (or strength log entry) was found — the checkbox is still yours to control.", "zh-Hant": "過去日期旁的圓點顯示是否找到相符的同步活動（或肌力訓練記錄）— 勾選框仍由你自行控制。", "ja": "過去の日付の横のドットは、一致する同期済みアクティビティ（または筋力トレーニング記録）が見つかったかを示します — チェックボックスは引き続き自分で操作できます。", "es": "El punto junto a un día pasado indica si se encontró una actividad sincronizada coincidente (o un registro de fuerza) — la casilla sigue bajo tu control."},
    "plan_auto_matched": {"en": "Matches a synced activity", "zh-Hant": "與同步活動相符", "ja": "同期済みアクティビティと一致", "es": "Coincide con una actividad sincronizada"},
    "plan_auto_missed": {"en": "No matching activity synced yet", "zh-Hant": "尚未同步到相符的活動", "ja": "一致するアクティビティはまだ同期されていません", "es": "Aún no se ha sincronizado ninguna actividad coincidente"},
    "plan_type_brick": {"en": "Brick", "zh-Hant": "轉換訓練", "ja": "ブリック", "es": "Brick"},
    "plan_type_strength": {"en": "Strength", "zh-Hant": "肌力訓練", "ja": "筋力トレーニング", "es": "Fuerza"},
    "plan_type_rest": {"en": "Rest", "zh-Hant": "休息", "ja": "休養", "es": "Descanso"},
    "h2_race_playbook": {"en": "Race day playbook", "zh-Hant": "比賽日作戰計畫", "ja": "レースデイ・プレイブック", "es": "Guion del día de carrera"},
    "playbook_intro": {"en": "Target pacing per leg and a minute-by-minute fueling plan, built from your actual fitness and nutrition targets — not a generic race-day script.", "zh-Hant": "根據你實際的體能與營養目標，為每個賽段量身打造配速目標與逐分鐘補給計畫 — 非通用比賽日腳本。", "ja": "実際のフィットネスと栄養目標に基づいて作成された、各パートの目標ペースと分刻みの補給計画です — 汎用のレースデイ台本ではありません。", "es": "Ritmo objetivo por tramo y un plan de alimentación minuto a minuto, creado a partir de tu condición física y tus objetivos nutricionales reales — no un guion genérico."},
    "playbook_generate_btn": {"en": "Build race day playbook", "zh-Hant": "建立比賽日作戰計畫", "ja": "レースデイ・プレイブックを作成", "es": "Crear guion del día de carrera"},
    "playbook_generating": {"en": "Building your playbook…", "zh-Hant": "作戰計畫產生中…", "ja": "プレイブックを作成中…", "es": "Generando tu guion…"},
    "playbook_error": {"en": "Couldn't build a playbook — try again.", "zh-Hant": "無法建立作戰計畫 — 請再試一次。", "ja": "プレイブックを作成できませんでした — もう一度お試しください。", "es": "No se pudo crear el guion — inténtalo de nuevo."},
    "playbook_pacing_label": {"en": "Pacing plan", "zh-Hant": "配速計畫", "ja": "ペース計画", "es": "Plan de ritmo"},
    "playbook_fueling_label": {"en": "Fueling timeline", "zh-Hant": "補給時間表", "ja": "補給タイムライン", "es": "Cronograma de alimentación"},
    "playbook_morning_label": {"en": "Race morning", "zh-Hant": "比賽當天早上", "ja": "レース当日の朝", "es": "Mañana de la carrera"},
    "playbook_key_reminder_prefix": {"en": "Don't forget:", "zh-Hant": "別忘了：", "ja": "忘れずに：", "es": "No olvides:"},
    "playbook_regenerate_btn": {"en": "Regenerate", "zh-Hant": "重新產生", "ja": "再作成", "es": "Regenerar"},
    "playbook_regenerate_confirm": {"en": "Regenerate the playbook? This replaces the current pacing and fueling plan.", "zh-Hant": "要重新產生作戰計畫嗎？這會取代目前的配速與補給計畫。", "ja": "プレイブックを再作成しますか？現在のペースと補給計画が置き換えられます。", "es": "¿Regenerar el guion? Esto reemplaza el plan de ritmo y alimentación actual."},
    "playbook_note": {"en": "AI-generated from your synced fitness and nutrition targets — a starting point to adjust, not a fixed script. Regenerate any time your fitness or the race distance changes.", "zh-Hant": "由AI根據你的同步體能資料與營養目標產生 — 是可調整的起點，並非固定不變的腳本。當你的體能或比賽距離改變時，可隨時重新產生。", "ja": "同期済みのフィットネスと栄養目標からAIが生成 — 調整のための出発点であり、固定の台本ではありません。フィットネスやレース距離が変わったら、いつでも再作成してください。", "es": "Generado por IA a partir de tu condición física sincronizada y tus objetivos nutricionales — un punto de partida para ajustar, no un guion fijo. Regenera cuando cambie tu forma física o la distancia de la carrera."},
    "h2_carb_load": {"en": "Carb-load plan", "zh-Hant": "肝醣超補計畫", "ja": "カーボローディング計画", "es": "Plan de carga de carbohidratos"},
    "carbload_intro": {"en": "A day-by-day glycogen-loading plan for the 3 days before this race, tailored to this race's discipline — not a generic script.", "zh-Hant": "根據這場比賽的項目特性，為賽前3天量身打造逐日肝醣儲備計畫 — 非通用腳本。", "ja": "このレースの種目に合わせて作成された、レース前3日間の日別グリコーゲン・ローディング計画です — 汎用の台本ではありません。", "es": "Un plan de carga de glucógeno día a día para los 3 días previos a esta carrera, adaptado a la disciplina de la carrera — no un guion genérico."},
    "carbload_generate_btn": {"en": "Build carb-load plan", "zh-Hant": "建立肝醣超補計畫", "ja": "カーボローディング計画を作成", "es": "Crear plan de carga de carbohidratos"},
    "carbload_generating": {"en": "Building your carb-load plan…", "zh-Hant": "肝醣超補計畫產生中…", "ja": "カーボローディング計画を作成中…", "es": "Generando tu plan de carga de carbohidratos…"},
    "carbload_error": {"en": "Couldn't build a carb-load plan — try again.", "zh-Hant": "無法建立肝醣超補計畫 — 請再試一次。", "ja": "カーボローディング計画を作成できませんでした — もう一度お試しください。", "es": "No se pudo crear el plan de carga de carbohidratos — inténtalo de nuevo."},
    "carbload_days_label": {"en": "Day by day", "zh-Hant": "逐日安排", "ja": "日別プラン", "es": "Día a día"},
    "carbload_discipline_label": {"en": "This race", "zh-Hant": "本場賽事", "ja": "このレース", "es": "Esta carrera"},
    "carbload_hydration_label": {"en": "Hydration", "zh-Hant": "水分補充", "ja": "水分補給", "es": "Hidratación"},
    "carbload_key_reminder_prefix": {"en": "Don't forget:", "zh-Hant": "別忘了：", "ja": "忘れずに：", "es": "No olvides:"},
    "carbload_regenerate_btn": {"en": "Regenerate", "zh-Hant": "重新產生", "ja": "再作成", "es": "Regenerar"},
    "carbload_regenerate_confirm": {"en": "Regenerate the carb-load plan? This replaces the current day-by-day targets.", "zh-Hant": "要重新產生肝醣超補計畫嗎？這會取代目前的逐日目標。", "ja": "カーボローディング計画を再作成しますか？現在の日別目標が置き換えられます。", "es": "¿Regenerar el plan de carga de carbohidratos? Esto reemplaza los objetivos diarios actuales."},
    "carbload_note": {"en": "AI-generated general practical guidance, not from a specific study — a starting point to adjust, and always test the exact plan in training first.", "zh-Hant": "由AI產生的一般實務建議，非特定研究結果 — 是可調整的起點，請務必先在訓練中實際測試過。", "ja": "AIが生成した一般的な実践ガイダンスであり、特定の研究に基づくものではありません — 調整のための出発点として、必ず事前にトレーニングで試してください。", "es": "Orientación práctica general generada por IA, no basada en un estudio específico — un punto de partida para ajustar, y prueba siempre el plan exacto en los entrenamientos primero."},
    "plan_readiness_warning": {"en": "Your readiness is low today and a hard session is planned — consider swapping to something easier (spin, easy swim, or rest) instead.", "zh-Hant": "你今天的訓練準備度偏低，但計畫中是高強度課表 — 建議改成較輕鬆的內容（輕鬆踩踏、輕鬆游泳或休息）。", "ja": "今日はレディネスが低いのにハードなセッションが計画されています — 軽めの内容（イージーバイク、イージースイム、または休養）に変更を検討してください。", "es": "Tu preparación es baja hoy y hay una sesión dura planificada — considera cambiarla por algo más suave (rodaje suave, natación fácil o descanso)."},
    "h2_season_goal": {"en": "Season goal", "zh-Hant": "本季目標", "ja": "シーズン目標", "es": "Objetivo de temporada"},
    "goal_intro": {"en": "What are you working toward this season? Write it in your own words — a time, a distance, a feeling, whatever matters to you.", "zh-Hant": "這一季你正在努力達成什麼目標？用你自己的話寫下來 — 時間、距離、感受，任何對你重要的事。", "ja": "今シーズン、何を目指していますか？タイム、距離、感覚など、あなたにとって大切なことを自分の言葉で書いてください。", "es": "¿Hacia qué estás trabajando esta temporada? Escríbelo con tus propias palabras — un tiempo, una distancia, una sensación, lo que sea importante para ti."},
    "goal_placeholder": {"en": "e.g. Break 1:10 at my next sprint tri", "zh-Hant": "例如：下一場短距離鐵人三項破1:10", "ja": "例：次のスプリントトライアスロンで1:10を切る", "es": "p. ej. Bajar de 1:10 en mi próximo triatlón sprint"},
    "goal_save_btn": {"en": "Set goal", "zh-Hant": "設定目標", "ja": "目標を設定", "es": "Establecer objetivo"},
    "goal_progress_btn": {"en": "Check my progress", "zh-Hant": "檢視我的進度", "ja": "進捗を確認", "es": "Ver mi progreso"},
    "goal_edit_btn": {"en": "Change goal", "zh-Hant": "變更目標", "ja": "目標を変更", "es": "Cambiar objetivo"},
    "goal_progress_label": {"en": "Progress check", "zh-Hant": "進度檢視", "ja": "進捗チェック", "es": "Revisión de progreso"},
    "goal_note": {"en": "The progress check is AI-generated from your synced training data — an honest read, not a guarantee.", "zh-Hant": "進度檢視由AI根據你的同步訓練資料產生 — 是誠實的評估，並非保證。", "ja": "進捗チェックは同期済みのトレーニングデータからAIが生成 — 正直な評価であり、保証ではありません。", "es": "La revisión de progreso es generada por IA a partir de tus datos de entrenamiento sincronizados — una lectura honesta, no una garantía."},
    "goal_generating": {"en": "Checking your progress…", "zh-Hant": "進度檢視中…", "ja": "進捗を確認中…", "es": "Revisando tu progreso…"},
    "goal_error": {"en": "Couldn't check progress — try again.", "zh-Hant": "無法檢視進度 — 請再試一次。", "ja": "進捗を確認できませんでした — もう一度お試しください。", "es": "No se pudo revisar el progreso — inténtalo de nuevo."},
    "goal_no_ai": {"en": "AI progress checks need this page open as a Claude artifact.", "zh-Hant": "AI進度檢視需要以Claude artifact開啟此頁面。", "ja": "AIによる進捗チェックには、このページをClaude artifactとして開く必要があります。", "es": "Las revisiones de progreso con IA requieren abrir esta página como un artifact de Claude."},
    "h2_race_history": {"en": "Race history", "zh-Hant": "比賽紀錄", "ja": "レース履歴", "es": "Historial de carreras"},
    "race_history_intro": {"en": "Every race you have logged, with its result if you saved one.", "zh-Hant": "你所記錄的每一場比賽，若有儲存成績也會顯示。", "ja": "記録したすべてのレースと、保存した場合はその結果。", "es": "Todas las carreras que has registrado, con su resultado si lo guardaste."},
    "race_history_no_result": {"en": "No result logged", "zh-Hant": "尚未記錄成績", "ja": "結果未記録", "es": "Sin resultado registrado"},
    "h2_gear": {"en": "Gear", "zh-Hant": "裝備", "ja": "ギア", "es": "Equipo"},
    "gear_intro": {"en": "Track mileage on shoes or a bike drivetrain against your real synced km, so replacement isn't a guess.", "zh-Hant": "根據你實際同步的公里數追蹤跑鞋或自行車傳動系統的里程，讓更換不再只是猜測。", "ja": "実際に同期された走行距離に基づいて、シューズや自転車のドライブトレインの摩耗を追跡 — 交換タイミングを勘に頼りません。", "es": "Registra el kilometraje de tus zapatillas o la transmisión de tu bici con tus km reales sincronizados, para que reemplazarlos no sea una suposición."},
    "gear_type_shoes": {"en": "Running shoes", "zh-Hant": "跑鞋", "ja": "ランニングシューズ", "es": "Zapatillas de correr"},
    "gear_type_bike": {"en": "Bike (chain/drivetrain)", "zh-Hant": "自行車（鏈條／傳動系統）", "ja": "自転車（チェーン／ドライブトレイン）", "es": "Bicicleta (cadena/transmisión)"},
    "gear_name_placeholder": {"en": "e.g. Blue Nikes", "zh-Hant": "例如：藍色Nike", "ja": "例：ブルーのナイキ", "es": "p. ej. Nike azules"},
    "gear_start_date_label": {"en": "In use since", "zh-Hant": "啟用日期", "ja": "使用開始日", "es": "En uso desde"},
    "gear_add_btn": {"en": "Add gear", "zh-Hant": "新增裝備", "ja": "ギアを追加", "es": "Añadir equipo"},
    "gear_note": {"en": "Estimated from synced activity distance only — doesn't know about miles from before you registered the item, or use outside logged training.", "zh-Hant": "僅根據同步的活動距離估算 — 無法得知註冊前的里程，或記錄訓練以外的使用情況。", "ja": "同期されたアクティビティの距離のみから推定 — 登録前の走行距離や、記録対象外での使用は反映されません。", "es": "Estimado solo a partir de la distancia de actividad sincronizada — no sabe de los km previos al registro del artículo, ni del uso fuera del entrenamiento registrado."},
    "gear_empty": {"en": "No gear tracked yet.", "zh-Hant": "尚未追蹤任何裝備。", "ja": "まだギアが登録されていません。", "es": "Aún no hay equipo registrado."},
    "gear_replace_now": {"en": "replace soon", "zh-Hant": "建議盡快更換", "ja": "そろそろ交換", "es": "reemplazar pronto"},
    "gear_replace_watch": {"en": "watch it", "zh-Hant": "請留意", "ja": "様子を見て", "es": "vigilarlo"},
    "gear_km_suffix": {"en": "km", "zh-Hant": "公里", "ja": "km", "es": "km"},
    "gear_remove": {"en": "Remove", "zh-Hant": "移除", "ja": "削除", "es": "Eliminar"},
    "gear_add_error": {"en": "Give it a name and a start date.", "zh-Hant": "請輸入名稱與啟用日期。", "ja": "名前と使用開始日を入力してください。", "es": "Ponle un nombre y una fecha de inicio."},
    "h2_weekly_digest": {"en": "This week, in short", "zh-Hant": "本週摘要", "ja": "今週のまとめ", "es": "Esta semana, en resumen"},
    "digest_generate_btn": {"en": "Get this week's digest", "zh-Hant": "取得本週摘要", "ja": "今週のまとめを取得", "es": "Ver resumen de esta semana"},
    "digest_regenerate_btn": {"en": "Regenerate", "zh-Hant": "重新產生", "ja": "再作成", "es": "Regenerar"},
    "digest_generating": {"en": "Putting your week together…", "zh-Hant": "本週摘要整理中…", "ja": "今週のまとめを作成中…", "es": "Preparando tu resumen semanal…"},
    "digest_error": {"en": "Couldn't put your week together — try again.", "zh-Hant": "無法整理本週摘要 — 請再試一次。", "ja": "今週のまとめを作成できませんでした — もう一度お試しください。", "es": "No se pudo preparar tu resumen semanal — inténtalo de nuevo."},
    "h2_home_summary": {"en": "At a glance", "zh-Hant": "一覽", "ja": "ひと目で確認", "es": "De un vistazo"},
    "home_summary_adherence": {"en": "This week's plan", "zh-Hant": "本週計畫", "ja": "今週の計画", "es": "Plan de esta semana"},
    "home_summary_injuries": {"en": "Unresolved injuries", "zh-Hant": "未痊癒的傷勢", "ja": "未解決のケガ", "es": "Lesiones sin resolver"},
    "h2_why_tired": {"en": "Why do I feel like this today?", "zh-Hant": "為什麼我今天感覺這樣？", "ja": "今日はなぜこんな感じなのか？", "es": "¿Por qué me siento así hoy?"},
    "why_tired_btn": {"en": "Ask the coach", "zh-Hant": "詢問教練", "ja": "コーチに聞く", "es": "Preguntar al entrenador"},
    "why_tired_regenerate_btn": {"en": "Ask again", "zh-Hant": "再問一次", "ja": "もう一度聞く", "es": "Preguntar de nuevo"},
    "why_tired_generating": {"en": "Thinking it through…", "zh-Hant": "分析中…", "ja": "考え中…", "es": "Pensándolo…"},
    "why_tired_error": {"en": "Couldn't get an answer — try again.", "zh-Hant": "無法取得回覆 — 請再試一次。", "ja": "回答を取得できませんでした — もう一度お試しください。", "es": "No se pudo obtener una respuesta — inténtalo de nuevo."},
    "why_tired_no_ai": {"en": "This needs the page open as a Claude artifact.", "zh-Hant": "此功能需要以Claude artifact開啟此頁面。", "ja": "この機能にはこのページをClaude artifactとして開く必要があります。", "es": "Esto requiere abrir la página como un artifact de Claude."},
    "h2_race_debrief": {"en": "Race debrief", "zh-Hant": "賽後回顧", "ja": "レース後の振り返り", "es": "Análisis post-carrera"},
    "race_debrief_intro": {"en": "How did it go? A quick self-report, plus an AI debrief grounded in your actual training leading in.", "zh-Hant": "比賽表現如何？簡單自我回報，搭配根據你賽前實際訓練狀況產生的AI賽後回顧。", "ja": "レースはどうでしたか？簡単な自己申告に加え、実際のトレーニング状況に基づいたAIによる振り返りを提供します。", "es": "¿Cómo te fue? Un breve autoinforme, más un análisis de IA basado en tu entrenamiento real previo."},
    "race_debrief_finish_label": {"en": "Finish time (optional)", "zh-Hant": "完賽時間（選填）", "ja": "フィニッシュタイム（任意）", "es": "Tiempo de llegada (opcional)"},
    "race_debrief_finish_placeholder": {"en": "e.g. 1:12:45", "zh-Hant": "例如：1:12:45", "ja": "例：1:12:45", "es": "p. ej. 1:12:45"},
    "race_debrief_feeling_label": {"en": "How did it feel?", "zh-Hant": "感覺如何？", "ja": "感覚はどうでしたか？", "es": "¿Cómo se sintió?"},
    "race_debrief_feeling_note": {"en": "1 = rough day, 5 = best race yet", "zh-Hant": "1 = 狀況不佳，5 = 至今最佳表現", "ja": "1 = 不調、5 = 自己ベスト", "es": "1 = mal día, 5 = mi mejor carrera"},
    "race_debrief_notes_placeholder": {"en": "e.g. strong swim, cramp on the run", "zh-Hant": "例如：游泳很順、跑步抽筋", "ja": "例：スイムは好調、ランで足がつった", "es": "p. ej., buena natación, calambre en la carrera"},
    "race_debrief_submit": {"en": "Save & get a debrief", "zh-Hant": "儲存並取得回顧", "ja": "保存して振り返りを取得", "es": "Guardar y obtener análisis"},
    "race_debrief_generating": {"en": "Writing your debrief…", "zh-Hant": "回顧產生中…", "ja": "振り返りを作成中…", "es": "Escribiendo tu análisis…"},
    "race_debrief_error": {"en": "Couldn't write a debrief — your result is saved, try again for the write-up.", "zh-Hant": "無法產生回顧 — 你的成績已儲存，可再試一次產生文字回顧。", "ja": "振り返りを作成できませんでした — 記録は保存済みです。もう一度お試しください。", "es": "No se pudo escribir el análisis — tu resultado se guardó, inténtalo de nuevo para el texto."},
    "race_debrief_edit": {"en": "Edit", "zh-Hant": "編輯", "ja": "編集", "es": "Editar"},
    "race_debrief_note": {"en": "AI-generated from your self-report and synced training data — saved only for this race.", "zh-Hant": "由AI根據你的自我回報與同步訓練資料產生 — 僅為此場比賽儲存。", "ja": "自己申告と同期済みトレーニングデータからAIが生成 — このレースのみ保存されます。", "es": "Generado por IA a partir de tu autoinforme y datos de entrenamiento sincronizados — guardado solo para esta carrera."},
    "race_debrief_no_ai": {"en": "AI debrief needs this page open as a Claude artifact — your result is still saved.", "zh-Hant": "AI回顧需要以Claude artifact開啟此頁面 — 你的成績仍會儲存。", "ja": "AIによる振り返りにはClaude artifactとしてこのページを開く必要があります — 記録は保存されます。", "es": "El análisis de IA requiere abrir esta página como un artifact de Claude — tu resultado igualmente se guarda."},
    "h2_numbers": {"en": "The numbers", "zh-Hant": "數據總覽", "ja": "数値", "es": "Los números"},
    "h2_activities": {"en": "Latest activities", "zh-Hant": "最新活動", "ja": "最近のアクティビティ", "es": "Actividades recientes"},
    "h2_insights": {"en": "What your data shows", "zh-Hant": "數據解讀", "ja": "データからわかること", "es": "Lo que muestran tus datos"},
    "h2_nutrition": {"en": "Fuel for today", "zh-Hant": "今日補給", "ja": "今日の補給", "es": "Nutrición de hoy"},
    "fuel_slides_link": {"en": "View the nutrition slide deck", "zh-Hant": "查看營養簡報", "ja": "栄養スライドを見る", "es": "Ver la presentación de nutrición"},
    "h2_coach": {"en": "Ask your coach", "zh-Hant": "詢問教練", "ja": "コーチに聞く", "es": "Pregunta a tu entrenador"},
    "hero_eyebrow": {"en": "Today’s readiness", "zh-Hant": "今日訓練準備度", "ja": "今日のレディネス", "es": "Preparación de hoy"},
    "hero_hint": {"en": "Tap for the 7-day trend & notes", "zh-Hant": "點擊查看7天趨勢與備註", "ja": "タップで7日間の推移とメモを表示", "es": "Toca para ver la tendencia de 7 días y notas"},
    "chart_readiness": {"en": "Training readiness", "zh-Hant": "訓練準備度", "ja": "トレーニングレディネス", "es": "Preparación para entrenar"},
    "chart_volume": {"en": "Training volume (hours ridden per day)", "zh-Hant": "訓練量（每日騎乘時數）", "ja": "トレーニング量（1日の走行時間）", "es": "Volumen de entrenamiento (horas por día)"},
    "range_14d": {"en": "14 days", "zh-Hant": "14天", "ja": "14日間", "es": "14 días"},
    "range_30d": {"en": "30 days", "zh-Hant": "30天", "ja": "30日間", "es": "30 días"},
    "stat_sleep": {"en": "Sleep score", "zh-Hant": "睡眠分數", "ja": "睡眠スコア", "es": "Puntuación de sueño"},
    "stat_hrv": {"en": "Overnight HRV", "zh-Hant": "夜間心率變異度", "ja": "夜間HRV", "es": "VFC nocturna"},
    "stat_rhr": {"en": "Resting heart rate", "zh-Hant": "靜止心率", "ja": "安静時心拍数", "es": "Frecuencia cardíaca en reposo"},
    "stat_bodybattery": {"en": "Body battery", "zh-Hant": "身體能量指數", "ja": "ボディバッテリー", "es": "Batería corporal"},
    "stat_steps": {"en": "Steps", "zh-Hant": "步數", "ja": "歩数", "es": "Pasos"},
    "bb_sublabel": {"en": "low–high today", "zh-Hant": "今日低–高", "ja": "本日の低–高", "es": "mín–máx hoy"},
    "sleep_deep": {"en": "Deep", "zh-Hant": "深層睡眠", "ja": "深い睡眠", "es": "Profundo"},
    "sleep_light": {"en": "Light", "zh-Hant": "淺層睡眠", "ja": "浅い睡眠", "es": "Ligero"},
    "sleep_rem": {"en": "REM", "zh-Hant": "快速動眼期", "ja": "レム睡眠", "es": "REM"},
    "sleep_awake": {"en": "Awake", "zh-Hant": "清醒", "ja": "覚醒", "es": "Despierto"},
    "delta_flat": {"en": "flat vs 7d avg", "zh-Hant": "與7天平均持平", "ja": "7日平均と横ばい", "es": "igual que el promedio de 7 días"},
    "delta_vs_avg": {"en": "vs 7d avg", "zh-Hant": "與7天平均相比", "ja": "7日平均比", "es": "vs. promedio de 7 días"},
    "level_high": {"en": "High", "zh-Hant": "高", "ja": "高い", "es": "Alta"},
    "level_moderate": {"en": "Moderate", "zh-Hant": "中等", "ja": "中程度", "es": "Moderada"},
    "level_low": {"en": "Low", "zh-Hant": "低", "ja": "低い", "es": "Baja"},
    "level_poor": {"en": "Poor", "zh-Hant": "差", "ja": "低調", "es": "Muy baja"},
    "quality_excellent": {"en": "Excellent", "zh-Hant": "極佳", "ja": "非常に良い", "es": "Excelente"},
    "quality_good": {"en": "Good", "zh-Hant": "良好", "ja": "良い", "es": "Buena"},
    "quality_fair": {"en": "Fair", "zh-Hant": "尚可", "ja": "普通", "es": "Aceptable"},
    "quality_poor": {"en": "Poor", "zh-Hant": "不佳", "ja": "不良", "es": "Mala"},
    "hrv_balanced": {"en": "Balanced", "zh-Hant": "平衡", "ja": "バランス良好", "es": "Equilibrada"},
    "hrv_unbalanced": {"en": "Unbalanced", "zh-Hant": "失衡", "ja": "バランス不良", "es": "Desequilibrada"},
    "hrv_low": {"en": "Low", "zh-Hant": "偏低", "ja": "低い", "es": "Baja"},
    "hrv_high": {"en": "High", "zh-Hant": "偏高", "ja": "高い", "es": "Alta"},
    "ride_recovery": {"en": "Recovery", "zh-Hant": "輕鬆恢復", "ja": "リカバリー", "es": "Recuperación"},
    "ride_endurance": {"en": "Endurance", "zh-Hant": "耐力", "ja": "エンデュランス", "es": "Resistencia"},
    "ride_tempo": {"en": "Tempo", "zh-Hant": "節奏", "ja": "テンポ", "es": "Tempo"},
    "ride_long_endurance": {"en": "Long Endurance", "zh-Hant": "長距離耐力", "ja": "ロングエンデュランス", "es": "Resistencia larga"},
    "ride_interval": {"en": "Interval", "zh-Hant": "間歇", "ja": "インターバル", "es": "Series"},
    "ride_long_hard": {"en": "Long + Hard", "zh-Hant": "長距離高強度", "ja": "ロング＋高強度", "es": "Larga e intensa"},
    "ride_unclassified": {"en": "Unclassified", "zh-Hant": "未分類", "ja": "未分類", "es": "Sin clasificar"},
    "band_rest": {"en": "no training logged yet today — rest/easy-day range", "zh-Hant": "今日尚未記錄訓練 — 休息／輕鬆日區間", "ja": "本日のトレーニング記録なし — 休養／イージーデイの範囲", "es": "sin entrenamiento registrado hoy — rango de día de descanso/suave"},
    "band_moderate": {"en": "moderate day (~1h training)", "zh-Hant": "中等強度日（約1小時訓練）", "ja": "中程度の日（約1時間のトレーニング）", "es": "día moderado (~1h de entrenamiento)"},
    "band_high": {"en": "high-load endurance day (1h+ mod-high intensity)", "zh-Hant": "高負荷耐力日（1小時以上中高強度）", "ja": "高負荷の日（1時間以上・中〜高強度）", "es": "día de alta carga (1h+ de intensidad media-alta)"},
    "band_table_rest": {"en": "Rest / easy day", "zh-Hant": "休息／輕鬆日", "ja": "休養／イージーデイ", "es": "Día de descanso/suave"},
    "band_table_moderate": {"en": "Moderate (~1h)", "zh-Hant": "中等（約1小時）", "ja": "中程度（約1時間）", "es": "Moderado (~1h)"},
    "band_table_high": {"en": "High-load (1h+ mod-high)", "zh-Hant": "高負荷（1小時以上中高強度）", "ja": "高負荷（1時間以上・中〜高強度）", "es": "Alta carga (1h+ media-alta)"},
    "verdict_already": {"en": "Already trained today — focus on refuel and rest for the next one.", "zh-Hant": "今天已經訓練過了 — 專注補給與休息，為下一次做準備。", "ja": "本日はすでにトレーニング済み — 補給と休養に専念しましょう。", "es": "Ya entrenaste hoy — céntrate en recuperarte y descansar para el próximo."},
    "verdict_rest": {"en": "Rest or an easy walk only — recovery signals are low.", "zh-Hant": "只建議休息或輕鬆散步 — 恢復指標偏低。", "ja": "休養か軽い散歩のみ — 回復シグナルが低下しています。", "es": "Solo descanso o una caminata suave — las señales de recuperación son bajas."},
    "verdict_easy": {"en": "Easy spin at most today — skip intervals.", "zh-Hant": "今天最多輕鬆騎 — 避免間歇訓練。", "ja": "本日はイージーライドまで — インターバルは避けましょう。", "es": "Como mucho un paseo suave hoy — evita las series."},
    "verdict_moderate": {"en": "Good to train — moderate effort, see how the legs feel.", "zh-Hant": "適合訓練 — 中等強度，依雙腿感覺調整。", "ja": "トレーニング良好 — 中程度の強度で、脚の調子を見ながら。", "es": "Bien para entrenar — esfuerzo moderado, según cómo sientas las piernas."},
    "verdict_hard": {"en": "Green light — solid day for a hard session if it's on the plan.", "zh-Hant": "綠燈通行 — 適合安排高強度訓練的一天。", "ja": "ゴーサイン — 計画があればハードな練習に適した日です。", "es": "Luz verde — buen día para una sesión intensa si está en el plan."},
    "nutrition_carbs": {"en": "Carbs", "zh-Hant": "碳水化合物", "ja": "炭水化物", "es": "Carbohidratos"},
    "nutrition_protein": {"en": "Protein", "zh-Hant": "蛋白質", "ja": "タンパク質", "es": "Proteína"},
    "nutrition_calories": {"en": "Calories", "zh-Hant": "熱量", "ja": "カロリー", "es": "Calorías"},
    "nutrition_today": {"en": "today", "zh-Hant": "（今日）", "ja": "本日", "es": "hoy"},
    "nutrition_recovery_3r": {"en": "Post-workout recovery (3R)", "zh-Hant": "運動後恢復（3R原則）", "ja": "運動後の回復（3R）", "es": "Recuperación post-entreno (3R)"},
    "nutrition_keep_in_mind": {"en": "Keep in mind", "zh-Hant": "注意事項", "ja": "留意点", "es": "Ten en cuenta"},
    "nutrition_pre_ride": {"en": "Before a training ride", "zh-Hant": "訓練騎乘前", "ja": "トレーニングライド前", "es": "Antes de una salida de entrenamiento"},
    "nutrition_pre_ride_summary": {"en": "Meal timing and portion matter on any ride, not just race day.", "zh-Hant": "無論哪場騎乘，用餐時間與份量都很重要，不只是比賽日。", "ja": "食事のタイミングと量は、レース当日に限らずどのライドでも重要です。", "es": "El momento y la cantidad de la comida importan en cualquier salida, no solo el día de carrera."},
    "nutrition_race_day": {"en": "Race day fueling", "zh-Hant": "賽事補給", "ja": "レース当日の補給", "es": "Nutrición del día de carrera"},
    "nutrition_bone_health": {"en": "Bone health & micronutrients", "zh-Hant": "骨骼健康與微量營養素", "ja": "骨の健康と微量栄養素", "es": "Salud ósea y micronutrientes"},
    "nutrition_heat": {"en": "Heat & hydration (Taipei climate)", "zh-Hant": "高溫、濕度與補水（台北氣候）", "ja": "暑熱環境と水分補給", "es": "Calor e hidratación"},
    "nutrition_gut_training": {"en": "Gut training checklist", "zh-Hant": "腸胃訓練檢查清單", "ja": "腸内トレーニング・チェックリスト", "es": "Lista de entrenamiento intestinal"},
    "gut_item_breakfast": {"en": "Pre-race breakfast tested on a training morning", "zh-Hant": "賽前早餐已在訓練日試吃過", "ja": "レース前の朝食を練習日に試した", "es": "Desayuno pre-carrera probado en un entreno"},
    "gut_item_gel": {"en": "Race gel/drink brand tested on a long ride", "zh-Hant": "比賽用能量膠／飲品已於長騎試過", "ja": "レース用ジェル・ドリンクを長距離練習で試した", "es": "Gel/bebida de carrera probado en una salida larga"},
    "gut_item_carb_rate": {"en": "Practiced ~1.0–1.2 g/kg/hr carb intake on a brick workout", "zh-Hant": "已於Brick訓練練習每小時1.0–1.2 g/kg碳水攝取", "ja": "ブリック練習で1.0〜1.2 g/kg/時の炭水化物摂取を練習した", "es": "Practicado 1.0–1.2 g/kg/h de carbohidratos en un brick"},
    "gut_item_sodium": {"en": "Practiced sodium/electrolyte dosing during a hot ride", "zh-Hant": "已於高溫騎乘中練習鈉／電解質補充劑量", "ja": "暑い日のライドでナトリウム・電解質摂取を練習した", "es": "Practicada la dosis de sodio/electrolitos en una salida calurosa"},
    "gut_note": {"en": "Saved only on this device/browser — it doesn't sync anywhere.", "zh-Hant": "僅儲存於此裝置／瀏覽器，不會同步到其他地方。", "ja": "この端末・ブラウザにのみ保存され、他には同期されません。", "es": "Solo se guarda en este dispositivo/navegador — no se sincroniza."},
    "food_log_title": {"en": "Quick-add: what did you eat?", "zh-Hant": "快速記錄：你吃了什麼？", "ja": "クイック追加：何を食べましたか？", "es": "Añadir rápido: ¿qué comiste?"},
    "food_log_date_label": {"en": "Logging for", "zh-Hant": "記錄日期", "ja": "記録する日", "es": "Registrando para"},
    "date_today": {"en": "Today", "zh-Hant": "今天", "ja": "今日", "es": "Hoy"},
    "date_yesterday": {"en": "Yesterday", "zh-Hant": "昨天", "ja": "昨日", "es": "Ayer"},
    "food_log_reset": {"en": "Clear", "zh-Hant": "清除", "ja": "クリア", "es": "Borrar"},
    "food_log_note": {"en": "Rough estimates for quick tracking, not precise nutrition labels. Resets each day — saved only on this device.", "zh-Hant": "為快速追蹤的粗略估計值，非精確營養標示。每天重置，僅儲存於此裝置。", "ja": "簡易追跡用のおおよその値で、正確な栄養表示ではありません。毎日リセットされ、この端末にのみ保存されます。", "es": "Estimaciones aproximadas para un seguimiento rápido, no etiquetas nutricionales precisas. Se reinicia cada día — solo se guarda en este dispositivo."},
    "h2_nutrition_trend": {"en": "Last 7 days", "zh-Hant": "過去7天", "ja": "過去7日間", "es": "Últimos 7 días"},
    "nutrition_trend_note": {
        "en": "Carbs actually logged each day vs. that day's target band. Green means within band, amber means below it — a grey tick means nothing was logged that day, not zero eaten.",
        "zh-Hant": "每天實際記錄的碳水化合物量，對比當天的目標區間。綠色代表落在目標區間內，琥珀色代表低於目標 — 灰色刻度代表當天未記錄，並非攝取量為零。",
        "ja": "その日に実際に記録した炭水化物量と、その日の目標範囲を比較しています。緑は範囲内、琥珀色は範囲を下回っていることを示します — グレーの目盛りはその日記録がなかったことを意味し、摂取量ゼロではありません。",
        "es": "Carbohidratos realmente registrados cada día frente a la banda objetivo de ese día. Verde significa dentro de la banda, ámbar significa por debajo — una marca gris significa que no se registró nada ese día, no que se comió cero.",
    },
    "nutrition_trend_not_logged": {"en": "not logged", "zh-Hant": "未記錄", "ja": "未記録", "es": "sin registrar"},
    "h2_nutrition_history": {"en": "Nutrition history", "zh-Hant": "營養記錄歷史", "ja": "栄養履歴", "es": "Historial de nutrición"},
    "nutrition_history_water_label": {"en": "Water", "zh-Hant": "水分", "ja": "水分", "es": "Agua"},
    "nutrition_history_meal_label": {"en": "Meal timing", "zh-Hant": "用餐時間", "ja": "食事タイミング", "es": "Horario de comidas"},
    "nutrition_history_meal_note": {
        "en": "Which meals got logged each day — a quick way to spot a pattern like consistently skipped breakfasts.",
        "zh-Hant": "每天記錄了哪些餐點 — 快速看出像是經常不吃早餐這類的模式。",
        "ja": "毎日どの食事を記録したか — 朝食を頻繁に抜くようなパターンをすぐに見つけられます。",
        "es": "Qué comidas se registraron cada día — una forma rápida de detectar un patrón, como saltarse el desayuno con frecuencia.",
    },
    "nutrition_history_day_label": {"en": "Day by day", "zh-Hant": "每日明細", "ja": "日別詳細", "es": "Día a día"},
    "nutrition_history_not_logged": {"en": "Not logged", "zh-Hant": "未記錄", "ja": "未記録", "es": "No registrado"},
    "nutrition_history_note": {
        "en": "Tap a day below to open it in the food log above and see or edit exactly what was logged.",
        "zh-Hant": "點選下方任一天，即可在上方的飲食記錄中開啟，查看或編輯當天記錄的內容。",
        "ja": "下の日付をタップすると、上の食事記録でその日を開き、記録内容を確認・編集できます。",
        "es": "Toca un día abajo para abrirlo en el registro de comida de arriba y ver o editar exactamente lo que se registró.",
    },
    "food_log_empty": {"en": "Nothing logged yet today — tap a food above.", "zh-Hant": "今天還沒有記錄 — 點選上方的食物。", "ja": "今日はまだ記録がありません — 上の食品をタップしてください。", "es": "Nada registrado hoy todavía — toca un alimento arriba."},
    "food_recent_added": {"en": "Recently added", "zh-Hant": "最近新增", "ja": "最近追加した食品", "es": "Añadidos recientemente"},
    "food_recent_note": {"en": "Tap to log again", "zh-Hant": "點一下再記錄一次", "ja": "タップでもう一度記録", "es": "Toca para registrar de nuevo"},
    "food_recent_done": {"en": "Added ✓", "zh-Hant": "已加入 ✓", "ja": "追加しました ✓", "es": "Añadido ✓"},
    "food_your_foods": {"en": "Your foods (project list)", "zh-Hant": "你的食物（專題清單）", "ja": "あなたの食品（プロジェクトリスト）", "es": "Tus alimentos (lista del proyecto)"},
    "food_recent_more": {"en": "Show more ({n}) ▾", "zh-Hant": "顯示更多（{n}）▾", "ja": "もっと見る（{n}）▾", "es": "Ver más ({n}) ▾"},
    "food_recent_less": {"en": "Show fewer ▴", "zh-Hant": "收合 ▴", "ja": "閉じる ▴", "es": "Ver menos ▴"},
    "food_recent_aria": {"en": "Log again", "zh-Hant": "再記錄一次", "ja": "もう一度記録", "es": "Registrar de nuevo"},
    "food_more_show": {"en": "More foods ▾", "zh-Hant": "更多食物 ▾", "ja": "他の食品 ▾", "es": "Más alimentos ▾"},
    "food_more_hide": {"en": "Fewer foods ▴", "zh-Hant": "收合 ▴", "ja": "閉じる ▴", "es": "Menos alimentos ▴"},
    "food_typed_placeholder": {"en": "Not on the list? Type what you ate…", "zh-Hant": "清單上沒有？打字描述你吃了什麼…", "ja": "リストにない？食べたものを入力…", "es": "¿No está en la lista? Escribe qué comiste…"},
    "food_typed_submit": {"en": "Add", "zh-Hant": "新增", "ja": "追加", "es": "Añadir"},
    "food_typed_thinking": {"en": "Estimating…", "zh-Hant": "估算中…", "ja": "推定中…", "es": "Estimando…"},
    "food_typed_unavailable": {"en": "Typing what you ate only works when this page is open as a Claude artifact.", "zh-Hant": "輸入你吃的食物僅在此頁面以Claude artifact開啟時才可使用。", "ja": "食べたものを入力する機能は、このページをClaude artifactとして開いている場合のみ利用できます。", "es": "Escribir lo que comiste solo funciona cuando esta página está abierta como un artifact de Claude."},
    "food_typed_error": {"en": "Couldn't estimate that — try rephrasing or tap a food chip instead.", "zh-Hant": "無法估算 — 請換個說法，或改用食物按鈕新增。", "ja": "推定できませんでした — 表現を変えるか、食品チップをタップしてください。", "es": "No se pudo estimar — intenta reformularlo o usa un chip de alimento."},
    "food_typed_note": {"en": "Rough AI estimate from what you typed — same accuracy caveat as everything else here.", "zh-Hant": "根據你輸入的內容由AI粗略估算 — 準確度與其他項目相同，僅供參考。", "ja": "入力内容からAIがおおよそ推定した値です — 精度についての注意点は他の項目と同様です。", "es": "Estimación aproximada por IA a partir de lo que escribiste — misma advertencia de precisión que el resto."},
    "h2_recent_activity": {"en": "Recent activity", "zh-Hant": "最近活動", "ja": "最近のアクティビティ", "es": "Actividad reciente"},
    "home_see_all_activities": {"en": "See all activities", "zh-Hant": "查看所有活動", "ja": "すべてのアクティビティ", "es": "Ver todas las actividades"},
    "home_act_load": {"en": "load", "zh-Hant": "負荷", "ja": "負荷", "es": "carga"},
    "food_recent_search": {"en": "Search your foods…", "zh-Hant": "搜尋你的食物…", "ja": "食品を検索…", "es": "Busca tus alimentos…"},
    "food_recent_nomatch": {"en": "No foods match “{q}”.", "zh-Hant": "沒有符合「{q}」的食物。", "ja": "「{q}」に一致する食品はありません。", "es": "Ningún alimento coincide con «{q}»."},
    "food_photo_desc_label": {"en": "Describe it (optional)", "zh-Hant": "描述一下（選填）", "ja": "説明（任意）", "es": "Descríbelo (opcional)"},
    "food_photo_desc_ph": {"en": "e.g. big bowl, extra rice, left half the noodles, sauce on the side", "zh-Hant": "例如：大碗、加飯、麵剩一半、醬另外放", "ja": "例：大盛り、ご飯多め、麺を半分残した、ソースは別", "es": "p. ej.: plato grande, arroz extra, dejé la mitad de los fideos, salsa aparte"},
    "food_photo_go": {"en": "Estimate", "zh-Hant": "開始估算", "ja": "推定する", "es": "Estimar"},
    "food_photo_more": {"en": "+ Add another angle", "zh-Hant": "+ 加一張不同角度", "ja": "+ 別の角度を追加", "es": "+ Añadir otro ángulo"},
    "food_photo_cancel": {"en": "Cancel", "zh-Hant": "取消", "ja": "キャンセル", "es": "Cancelar"},
    "food_photo_count": {"en": "{n} photos of the same meal", "zh-Hant": "同一餐的 {n} 張照片", "ja": "同じ食事の写真 {n} 枚", "es": "{n} fotos de la misma comida"},
    "food_photo_remove_photo": {"en": "Remove this photo", "zh-Hant": "移除這張照片", "ja": "この写真を削除", "es": "Quitar esta foto"},
    "food_photo_max": {"en": "Up to {n} photos per meal.", "zh-Hant": "每餐最多 {n} 張照片。", "ja": "1食につき最大{n}枚です。", "es": "Hasta {n} fotos por comida."},
    "food_photo_btn": {"en": "Snap your meal", "zh-Hant": "拍下你的餐點", "ja": "食事を撮影", "es": "Fotografía tu comida"},
    "food_photo_sub": {"en": "Take or pick photos (add angles and a description for a better estimate)", "zh-Hant": "拍照或選擇照片（加上不同角度和描述，估算更準）", "ja": "撮影または写真を選択（別の角度や説明を加えるとより正確に）", "es": "Toma o elige fotos (añade ángulos y una descripción para estimar mejor)"},
    "food_photo_thinking": {"en": "Looking at your photo…", "zh-Hant": "分析照片中…", "ja": "写真を確認中…", "es": "Analizando tu foto…"},
    "food_photo_add_btn": {"en": "Add to log", "zh-Hant": "加入紀錄", "ja": "記録に追加", "es": "Añadir al registro"},
    "food_photo_discard_btn": {"en": "Discard", "zh-Hant": "捨棄", "ja": "破棄", "es": "Descartar"},
    "food_photo_default_label": {"en": "Food from photo", "zh-Hant": "照片中的食物", "ja": "写真の食事", "es": "Comida de la foto"},
    "food_photo_confidence_low": {"en": " (uncertain — check before adding)", "zh-Hant": "（不確定 — 新增前請確認）", "ja": "（不確実 — 追加前に確認してください）", "es": " (incierto — revisa antes de añadir)"},
    "food_photo_error": {"en": "Couldn't analyze that photo — try again or type what you ate instead.", "zh-Hant": "無法分析這張照片 — 請再試一次，或改用文字輸入你吃的食物。", "ja": "写真を分析できませんでした — もう一度試すか、代わりに食べたものを入力してください。", "es": "No se pudo analizar la foto — inténtalo de nuevo o escribe qué comiste."},
    "food_photo_unavailable": {"en": "Photos can't be sent to Claude in this view yet. Update the Claude app or open the page on claude.ai, or type what you ate below.", "zh-Hant": "此檢視畫面暫時無法傳送照片給Claude。請更新Claude應用程式或在claude.ai開啟，或在下方輸入你吃了什麼。", "ja": "この画面ではまだ写真をClaudeに送れません。Claudeアプリを更新するかclaude.aiで開くか、下に食べたものを入力してください。", "es": "En esta vista aún no se pueden enviar fotos a Claude. Actualiza la app de Claude o abre la página en claude.ai, o escribe abajo lo que comiste."},
    "food_photo_note": {"en": "Itemized by AI from a single pass over the photo — not reviewed by a dietitian, so double-check before adding, same accuracy caveat as everything else here.", "zh-Hant": "由AI單次分析照片並列出個別品項 — 未經營養師審核，新增前請再次確認，準確度與其他項目相同，僅供參考。", "ja": "写真を1回AIが解析し、品目ごとに分けたものです — 栄養士によるチェックは受けていないため、追加前にご確認ください。精度についての注意点は他の項目と同様です。", "es": "Desglosado por IA en una sola pasada sobre la foto — no revisado por un dietista, así que verifica antes de añadir; misma advertencia de precisión que el resto."},
    "food_photo_total_label": {"en": "Total", "zh-Hant": "總計", "ja": "合計", "es": "Total"},
    "food_photo_item_fallback": {"en": "Item", "zh-Hant": "品項", "ja": "品目", "es": "Elemento"},
    "food_rice": {"en": "Rice (1 bowl)", "zh-Hant": "白飯（1碗）", "ja": "ご飯（1杯）", "es": "Arroz (1 tazón)"},
    "food_toast": {"en": "Toast (1 slice)", "zh-Hant": "吐司（1片）", "ja": "トースト（1枚）", "es": "Tostada (1 rebanada)"},
    "food_oatmeal": {"en": "Oatmeal (1 cup)", "zh-Hant": "燕麥片（1杯）", "ja": "オートミール（1杯）", "es": "Avena (1 taza)"},
    "food_banana": {"en": "Banana", "zh-Hant": "香蕉", "ja": "バナナ", "es": "Plátano"},
    "food_egg": {"en": "Egg", "zh-Hant": "雞蛋", "ja": "卵", "es": "Huevo"},
    "food_chicken": {"en": "Chicken (100g)", "zh-Hant": "雞胸肉（100g）", "ja": "鶏肉（100g）", "es": "Pollo (100g)"},
    "food_milk": {"en": "Milk (1 cup)", "zh-Hant": "牛奶（1杯）", "ja": "牛乳（1杯）", "es": "Leche (1 taza)"},
    "food_yogurt": {"en": "Greek yogurt", "zh-Hant": "希臘優格", "ja": "ギリシャヨーグルト", "es": "Yogur griego"},
    "food_gel": {"en": "Energy gel", "zh-Hant": "能量膠", "ja": "エナジージェル", "es": "Gel energético"},
    "food_sports_drink": {"en": "Sports drink (500ml)", "zh-Hant": "運動飲料（500ml）", "ja": "スポーツドリンク（500ml）", "es": "Bebida deportiva (500ml)"},
    "food_noodles": {"en": "Noodles (1 bowl)", "zh-Hant": "麵（1碗）", "ja": "麺（1杯）", "es": "Fideos (1 tazón)"},
    "food_congee": {"en": "Congee (1 bowl)", "zh-Hant": "白粥（1碗）", "ja": "お粥（1杯）", "es": "Congee (1 tazón)"},
    "food_steamed_bun": {"en": "Steamed bun (mantou)", "zh-Hant": "饅頭", "ja": "マントウ（中華蒸しパン）", "es": "Bollo al vapor (mantou)"},
    "food_sweet_potato": {"en": "Sweet potato", "zh-Hant": "地瓜", "ja": "さつまいも", "es": "Batata"},
    "food_dumplings": {"en": "Dumplings (5 pcs)", "zh-Hant": "水餃（5顆）", "ja": "餃子（5個）", "es": "Empanadillas (5 uds)"},
    "food_instant_noodles": {"en": "Instant noodles", "zh-Hant": "泡麵", "ja": "インスタントラーメン", "es": "Fideos instantáneos"},
    "food_fish": {"en": "Fish (100g)", "zh-Hant": "魚（100g）", "ja": "魚（100g）", "es": "Pescado (100g)"},
    "food_beef": {"en": "Beef (100g)", "zh-Hant": "牛肉（100g）", "ja": "牛肉（100g）", "es": "Carne de res (100g)"},
    "food_tofu": {"en": "Tofu (100g)", "zh-Hant": "豆腐（100g）", "ja": "豆腐（100g）", "es": "Tofu (100g)"},
    "food_apple": {"en": "Apple", "zh-Hant": "蘋果", "ja": "りんご", "es": "Manzana"},
    "food_orange": {"en": "Orange", "zh-Hant": "橘子", "ja": "オレンジ", "es": "Naranja"},
    "food_peanut_butter": {"en": "Peanut butter (1 tbsp)", "zh-Hant": "花生醬（1湯匙）", "ja": "ピーナッツバター（大さじ1）", "es": "Mantequilla de cacahuete (1 cda)"},
    "food_cheese": {"en": "Cheese (1 slice)", "zh-Hant": "起司（1片）", "ja": "チーズ（1枚）", "es": "Queso (1 lonja)"},
    "food_almonds": {"en": "Almonds (handful)", "zh-Hant": "杏仁（一把）", "ja": "アーモンド（ひとつかみ）", "es": "Almendras (un puñado)"},
    "food_soy_milk": {"en": "Soy milk (1 cup)", "zh-Hant": "豆漿（1杯）", "ja": "豆乳（1杯）", "es": "Leche de soja (1 taza)"},
    "food_protein_bar": {"en": "Protein bar", "zh-Hant": "蛋白棒", "ja": "プロテインバー", "es": "Barrita de proteína"},
    "water_title": {"en": "Water", "zh-Hant": "水分", "ja": "水分", "es": "Agua"},
    "water_note": {"en": "Rough daily target: body-weight baseline plus extra for today's training hours — not a substitute for drinking to thirst on a hot ride.", "zh-Hant": "每日粗略目標：以體重為基準，加上今日訓練時數的額外需求 — 炎熱騎乘時仍應依口渴感補水，此數值僅供參考。", "ja": "おおよその1日の目標：体重を基準に、本日のトレーニング時間分を加算しています — 暑い日のライドでは喉の渇きに応じた補水も忘れずに。", "es": "Objetivo diario aproximado: base según tu peso más un extra por las horas de entreno de hoy — no sustituye a beber según la sed en una salida calurosa."},
    "food_cal_note": {
        "en": "Compared against what Garmin says you burned today (active + resting) — a sanity check that you're refueling something close to what you're spending, not a target to hit exactly.",
        "zh-Hant": "與Garmin計算出的今日消耗（活動＋基礎代謝）做比較 — 用來檢查你補充的熱量是否大致接近消耗量，並非要精準達成的目標。",
        "ja": "Garminが算出した本日の消費カロリー（活動＋安静時）と比較しています — 消費に見合った量を補給できているかの目安であり、厳密に達成すべき目標ではありません。",
        "es": "Comparado con lo que Garmin dice que quemaste hoy (activo + en reposo) — una comprobación de que estás reponiendo algo cercano a lo que gastas, no un objetivo exacto que cumplir.",
    },
    "food_kb_left": {"en": 'kcal left', "zh-Hant": '剩餘大卡', "ja": 'kcal 残り', "es": 'kcal restantes'},
    "food_kb_over": {"en": 'kcal over', "zh-Hant": '超出大卡', "ja": 'kcal オーバー', "es": 'kcal de más'},
    "food_kb_under": {"en": 'kcal under', "zh-Hant": '不足大卡', "ja": 'kcal 不足', "es": 'kcal por debajo'},
    "food_kb_nodata": {"en": 'no Garmin data', "zh-Hant": '無Garmin資料', "ja": 'Garminデータなし', "es": 'sin datos de Garmin'},
    "food_kb_eaten": {"en": 'Eaten', "zh-Hant": '已吃', "ja": '食べた量', "es": 'Comido'},
    "food_kb_budget": {"en": 'Body burns', "zh-Hant": '身體消耗', "ja": '消費量', "es": 'Tu cuerpo quema'},
    "food_kb_src": {"en": 'Garmin: {bmr} resting + {active} active.', "zh-Hant": 'Garmin：基礎代謝 {bmr} ＋ 活動 {active}。', "ja": 'Garmin：安静時 {bmr} ＋ 活動 {active}。', "es": 'Garmin: {bmr} en reposo + {active} de actividad.'},
    "food_kb_src_partial": {"en": 'Garmin so far: {so_far} kcal. Rest of today estimated from your usual days ({bmr} resting + ~{active} active).', "zh-Hant": 'Garmin目前為止：{so_far} 大卡。今天剩下的時間依你平常的日子估算（基礎代謝 {bmr} ＋ 活動約 {active}）。', "ja": 'Garminの現時点：{so_far} kcal。今日の残りはいつもの日から推定（安静時 {bmr} ＋ 活動 約{active}）。', "es": 'Garmin hasta ahora: {so_far} kcal. El resto del día se estima según tus días habituales ({bmr} en reposo + ~{active} de actividad).'},
    "food_kb_src_typical": {"en": 'No Garmin data for today yet, so this is your usual day: {bmr} resting + {active} active.', "zh-Hant": '今天還沒有Garmin資料，先用你平常的一天：基礎代謝 {bmr} ＋ 活動 {active}。', "ja": '今日のGarminデータはまだないため、いつもの1日を表示：安静時 {bmr} ＋ 活動 {active}。', "es": 'Aún no hay datos de Garmin de hoy, así que es tu día habitual: {bmr} en reposo + {active} de actividad.'},
    "food_kb_note": {"en": "Your budget is what Garmin says your body burns that day: resting energy plus steps and movement. Eating about this much keeps your weight steady. It's an estimate, so look at the trend over a week, not one day.", "zh-Hant": '你的預算是Garmin算出你這天身體消耗的熱量：基礎代謝加上步數與活動。吃到差不多這個量，體重就會維持穩定。這只是估算，請看一週的趨勢，而不是單一天。', "ja": '予算はGarminが算出したその日の消費カロリー（安静時エネルギー＋歩数や動き）です。これくらい食べれば体重は安定します。あくまで推定なので、1日ではなく1週間の傾向で見てください。', "es": 'Tu presupuesto es lo que Garmin dice que tu cuerpo quema ese día: energía en reposo más pasos y movimiento. Comer más o menos esto mantiene tu peso estable. Es una estimación: mira la tendencia de la semana, no un solo día.'},
    "food_photo_edit_hint": {"en": 'Tap a name to fix it, pick the portion you actually ate, or × to remove.', "zh-Hant": '點名稱可修改，選擇你實際吃的份量，或按 × 移除。', "ja": '名前をタップして修正、実際に食べた量を選択、×で削除。', "es": 'Toca un nombre para corregirlo, elige la porción que comiste o × para quitarlo.'},
    "food_photo_name_aria": {"en": 'Food name', "zh-Hant": '食物名稱', "ja": '食べ物の名前', "es": 'Nombre del alimento'},
    "food_photo_remove_aria": {"en": 'Remove this item', "zh-Hant": '移除此項目', "ja": 'この項目を削除', "es": 'Quitar este elemento'},
    "undo_removed": {"en": "Removed {x}", "zh-Hant": "已移除 {x}", "ja": "{x} を削除しました", "es": "Eliminado: {x}"},
    "race_manager_location_label": {"en": "Location (optional)", "zh-Hant": "地點（選填）", "ja": "場所（任意）", "es": "Lugar (opcional)"},
    "race_debrief_notes_label": {"en": "What stood out? (optional)", "zh-Hant": "有什麼印象深刻的？（選填）", "ja": "印象に残ったこと（任意）", "es": "¿Qué destacó? (opcional)"},
    "gear_name_label": {"en": "Name", "zh-Hant": "名稱", "ja": "名前", "es": "Nombre"},
    "save_failed": {"en": "Couldn't save to your dashboard. It's kept on this device for now.", "zh-Hant": "無法儲存到儀表板，目前先保存在這台裝置上。", "ja": "ダッシュボードに保存できませんでした。今はこの端末に保存されています。", "es": "No se pudo guardar en tu panel. Por ahora queda en este dispositivo."},
    "undo_btn": {"en": "Undo", "zh-Hant": "復原", "ja": "元に戻す", "es": "Deshacer"},
    "remove_item_aria": {"en": "Remove {x}", "zh-Hant": "移除 {x}", "ja": "{x} を削除", "es": "Quitar {x}"},
    "food_photo_all_removed": {"en": 'Everything removed. Discard, or snap another photo.', "zh-Hant": '已全部移除。請捨棄，或再拍一張。', "ja": 'すべて削除しました。破棄するか、別の写真を撮ってください。', "es": 'Todo eliminado. Descarta o toma otra foto.'},
    "h2_food_sleep": {"en": 'Food & sleep', "zh-Hant": '飲食與睡眠', "ja": '食事と睡眠', "es": 'Comida y sueño'},
    "food_sleep_note": {"en": "Matches what you logged each evening with that night's Garmin sleep score. Late food means anything logged as Late night, or within 2 hours of falling asleep. Caffeine means coffee, tea, cola or energy drinks after 2 pm. It's a pattern, not proof: a stressful day can cause both.", "zh-Hant": '把你每天晚上記錄的飲食和當晚的Garmin睡眠分數對照。「吃得晚」指記錄為宵夜，或在入睡前2小時內吃的東西。「咖啡因」指下午2點後的咖啡、茶、可樂或能量飲料。這是一種模式，不是證明：壓力大的一天可能同時造成兩者。', "ja": '毎晩記録した食事と、その夜のGarmin睡眠スコアを照らし合わせます。「遅い食事」は夜食として記録したもの、または寝る2時間以内に食べたもの。「カフェイン」は午後2時以降のコーヒー、お茶、コーラ、エナジードリンクです。傾向であって証明ではありません：ストレスの多い日は両方の原因になり得ます。', "es": 'Compara lo que registraste cada noche con la puntuación de sueño de Garmin de esa noche. Comida tardía es lo registrado como Noche o en las 2 horas antes de dormirte. Cafeína es café, té, cola o bebidas energéticas después de las 2 pm. Es un patrón, no una prueba: un día estresante puede causar ambas cosas.'},
    "food_sleep_need": {"en": 'Log food on {n} more evenings to see your pattern ({have}/{min}).', "zh-Hant": '再記錄 {n} 個晚上的飲食就能看到你的模式（{have}/{min}）。', "ja": 'あと{n}晩の食事を記録するとパターンが見られます（{have}/{min}）。', "es": 'Registra comida {n} noches más para ver tu patrón ({have}/{min}).'},
    "food_sleep_need_both": {"en": 'Need at least 2 nights with and 2 without to compare (now {yes} with, {no} without).', "zh-Hant": '需要至少2晚有、2晚沒有才能比較（目前有 {yes} 晚、沒有 {no} 晚）。', "ja": '比較には「あり」と「なし」がそれぞれ2晩以上必要です（現在：あり{yes}晩、なし{no}晩）。', "es": 'Hacen falta al menos 2 noches con y 2 sin para comparar (ahora {yes} con, {no} sin).'},
    "food_sleep_same": {"en": 'No clear difference so far ({yes} vs {no} nights).', "zh-Hant": '目前沒有明顯差異（{yes} 晚 vs {no} 晚）。', "ja": '今のところ明確な差はありません（{yes}晩 vs {no}晩）。', "es": 'Sin diferencia clara por ahora ({yes} vs {no} noches).'},
    "food_sleep_better": {"en": 'Your score was actually {d} points higher on those nights ({yes} vs {no} nights).', "zh-Hant": '那些晚上你的分數其實高了 {d} 分（{yes} 晚 vs {no} 晚）。', "ja": 'その夜のスコアは実は{d}点高めでした（{yes}晩 vs {no}晩）。', "es": 'Tu puntuación fue de hecho {d} puntos más alta esas noches ({yes} vs {no} noches).'},
    "food_sleep_late_worse": {"en": 'On nights you ate late, your sleep score was {d} points lower ({yes} vs {no} nights).', "zh-Hant": '吃得晚的晚上，你的睡眠分數低了 {d} 分（{yes} 晚 vs {no} 晚）。', "ja": '遅く食べた夜は睡眠スコアが{d}点低めでした（{yes}晩 vs {no}晩）。', "es": 'Las noches que comiste tarde, tu puntuación de sueño fue {d} puntos más baja ({yes} vs {no} noches).'},
    "food_sleep_caf_worse": {"en": 'After afternoon caffeine, your sleep score was {d} points lower ({yes} vs {no} nights).', "zh-Hant": '下午喝了咖啡因後，你的睡眠分數低了 {d} 分（{yes} 晚 vs {no} 晚）。', "ja": '午後にカフェインをとった日は睡眠スコアが{d}点低めでした（{yes}晩 vs {no}晩）。', "es": 'Tras cafeína por la tarde, tu puntuación de sueño fue {d} puntos más baja ({yes} vs {no} noches).'},
    "food_sleep_nodata": {"en": 'No Garmin sleep data yet. Wear your watch to bed and it will show up here.', "zh-Hant": '還沒有Garmin睡眠資料。戴著手錶睡覺，資料就會出現在這裡。', "ja": 'Garminの睡眠データはまだありません。時計をつけて寝るとここに表示されます。', "es": 'Aún no hay datos de sueño de Garmin. Duerme con el reloj y aparecerán aquí.'},
    "food_sleep_tip_title": {"en": 'Try to finish eating by', "zh-Hant": '建議在這之前吃完', "ja": 'この時間までに食べ終えよう', "es": 'Intenta terminar de comer antes de'},
    "food_sleep_tip_body": {"en": 'You usually fall asleep around {bed} (last 2 weeks), so 2 hours before.', "zh-Hant": '你通常在 {bed} 左右入睡（近2週），所以提前2小時。', "ja": 'いつもは{bed}ごろに寝ています（直近2週間）。その2時間前です。', "es": 'Sueles dormirte hacia las {bed} (últimas 2 semanas), así que 2 horas antes.'},
    "food_sleep_tag_late": {"en": 'late', "zh-Hant": '晚', "ja": '遅', "es": 'tarde'},
    "food_sleep_week": {"en": 'Last 7 nights: sleep score, then what you ate', "zh-Hant": '最近7晚：睡眠分數與飲食', "ja": '直近7晩：睡眠スコアと食事', "es": 'Últimas 7 noches: puntuación de sueño y lo que comiste'},
    "food_sleep_legend": {"en": 'late = food late in the evening · ☕ = caffeine after 2 pm · ✓ = neither · – = nothing logged that day', "zh-Hant": '晚 = 晚間吃得晚 · ☕ = 下午2點後咖啡因 · ✓ = 都沒有 · – = 當天沒記錄', "ja": '遅 = 夜遅い食事 · ☕ = 午後2時以降のカフェイン · ✓ = どちらもなし · – = 記録なし', "es": 'tarde = comida tarde · ☕ = cafeína después de las 2 pm · ✓ = ninguna · – = sin registro ese día'},
    "food_sleep_late_title": {"en": 'Late food', "zh-Hant": '吃得晚', "ja": '遅い食事', "es": 'Comida tardía'},
    "food_sleep_late_yes": {"en": 'Ate late', "zh-Hant": '吃得晚', "ja": '遅く食べた', "es": 'Comí tarde'},
    "food_sleep_late_no": {"en": 'Didn’t', "zh-Hant": '沒有', "ja": 'なし', "es": 'No'},
    "food_sleep_caf_title": {"en": 'Caffeine after 2 pm', "zh-Hant": '下午2點後的咖啡因', "ja": '午後2時以降のカフェイン', "es": 'Cafeína después de las 2 pm'},
    "food_sleep_caf_yes": {"en": 'Had some', "zh-Hant": '有喝', "ja": 'とった', "es": 'Tomé'},
    "food_sleep_caf_no": {"en": 'None', "zh-Hant": '沒有', "ja": 'なし', "es": 'Nada'},
    "food_micro_label": {"en": "Micronutrients", "zh-Hant": "微量營養素", "ja": "微量栄養素", "es": "Micronutrientes"},
    "food_fiber": {"en": "Fiber", "zh-Hant": "膳食纖維", "ja": "食物繊維", "es": "Fibra"},
    "food_calcium": {"en": "Calcium", "zh-Hant": "鈣質", "ja": "カルシウム", "es": "Calcio"},
    "food_iron": {"en": "Iron", "zh-Hant": "鐵質", "ja": "鉄分", "es": "Hierro"},
    "food_vitd": {"en": "Vitamin D", "zh-Hant": "維生素D", "ja": "ビタミンD", "es": "Vitamina D"},
    "food_micro_note": {
        "en": "General adolescent daily targets (not scaled to your weight like carbs/protein above). "
        "Iron's real target is 11mg (male) to 15mg (female); shown here as the midpoint — female "
        "athletes should lean toward the top of that range.",
        "zh-Hant": "一般青少年每日建議攝取量（不像上方碳水/蛋白質會依體重調整）。鐵質的實際目標為男性11mg、女性15mg，此處顯示為中間值 — 女性運動員應朝目標範圍的上限補充。",
        "ja": "一般的な思春期の1日の目標値です（上記の炭水化物/タンパク質のように体重に応じて調整されません）。鉄分の実際の目標は男性11mg、女性15mgで、ここでは中間値を表示しています — 女性アスリートはその範囲の上限を目指してください。",
        "es": "Objetivos diarios generales para adolescentes (no ajustados a tu peso como los carbohidratos/proteína de arriba). El objetivo real de hierro es 11mg (hombres) a 15mg (mujeres); aquí se muestra el punto medio — las atletas femeninas deberían acercarse al extremo superior de ese rango.",
    },
    "fuel_based_on": {"en": "Based on:", "zh-Hant": "依據：", "ja": "根拠：", "es": "Basado en:"},
    "detail_activity_type": {"en": "Garmin activity type", "zh-Hant": "Garmin活動類型", "ja": "Garminアクティビティ種別", "es": "Tipo de actividad Garmin"},
    "detail_avg_hr": {"en": "Avg heart rate", "zh-Hant": "平均心率", "ja": "平均心拍数", "es": "FC media"},
    "detail_max_hr": {"en": "Max heart rate", "zh-Hant": "最大心率", "ja": "最大心拍数", "es": "FC máxima"},
    "detail_calories": {"en": "Calories", "zh-Hant": "熱量", "ja": "カロリー", "es": "Calorías"},
    "detail_avg_speed": {"en": "Avg speed", "zh-Hant": "平均速度", "ja": "平均速度", "es": "Velocidad media"},
    "detail_training_effect": {"en": "Aerobic training effect", "zh-Hant": "有氧訓練效果", "ja": "有酸素トレーニング効果", "es": "Efecto de entrenamiento aeróbico"},
    "detail_elevation": {"en": "Elevation gain", "zh-Hant": "爬升高度", "ja": "獲得標高", "es": "Desnivel positivo"},
    "act_distance": {"en": "Distance", "zh-Hant": "距離", "ja": "距離", "es": "Distancia"},
    "act_moving_time": {"en": "Moving time", "zh-Hant": "移動時間", "ja": "移動時間", "es": "Tiempo en movimiento"},
    "act_elapsed": {"en": "Elapsed time", "zh-Hant": "總時間", "ja": "経過時間", "es": "Tiempo total"},
    "act_avg_speed": {"en": "Avg speed", "zh-Hant": "平均速度", "ja": "平均速度", "es": "Velocidad media"},
    "act_avg_pace": {"en": "Avg pace", "zh-Hant": "平均配速", "ja": "平均ペース", "es": "Ritmo medio"},
    "act_max_speed": {"en": "Max speed", "zh-Hant": "最高速度", "ja": "最高速度", "es": "Velocidad máx."},
    "act_elevation": {"en": "Elevation", "zh-Hant": "海拔", "ja": "標高", "es": "Elevación"},
    "act_heart_rate": {"en": "Heart rate", "zh-Hant": "心率", "ja": "心拍数", "es": "Frecuencia cardíaca"},
    "act_speed": {"en": "Speed", "zh-Hant": "速度", "ja": "速度", "es": "Velocidad"},
    "act_pace": {"en": "Pace", "zh-Hant": "配速", "ja": "ペース", "es": "Ritmo"},
    "act_power": {"en": "Power", "zh-Hant": "功率", "ja": "パワー", "es": "Potencia"},
    "act_avg_power": {"en": "Avg power", "zh-Hant": "平均功率", "ja": "平均パワー", "es": "Potencia media"},
    "act_np": {"en": "Normalized power", "zh-Hant": "標準化功率", "ja": "標準化パワー", "es": "Potencia normalizada"},
    "act_cadence": {"en": "Avg cadence", "zh-Hant": "平均踏頻", "ja": "平均ケイデンス", "es": "Cadencia media"},
    "act_te": {"en": "Training effect", "zh-Hant": "訓練效果", "ja": "トレーニング効果", "es": "Efecto del entrenamiento"},
    "act_load": {"en": "Training load", "zh-Hant": "訓練負荷", "ja": "トレーニング負荷", "es": "Carga de entrenamiento"},
    "act_temp": {"en": "Avg temperature", "zh-Hant": "平均溫度", "ja": "平均気温", "es": "Temperatura media"},
    "act_splits": {"en": "Splits", "zh-Hant": "分段", "ja": "スプリット", "es": "Parciales"},
    "act_zones": {"en": "Heart rate zones", "zh-Hant": "心率區間", "ja": "心拍ゾーン", "es": "Zonas de frecuencia cardíaca"},
    "act_scrub_hint": {"en": "Drag across the charts to trace the route", "zh-Hant": "在圖表上滑動，可在地圖上追蹤路線", "ja": "グラフをなぞるとルート上の位置が表示されます", "es": "Desliza por los gráficos para seguir la ruta"},
    "act_scrub_hint_nomap": {"en": "Drag across the charts to see each moment", "zh-Hant": "在圖表上滑動，查看每個時刻的數據", "ja": "グラフをなぞると各時点の値が表示されます", "es": "Desliza por los gráficos para ver cada momento"},
    "act_loop": {"en": "Loop", "zh-Hant": "環狀路線", "ja": "ループ", "es": "Circuito"},
    "act_privacy": {"en": "Start and finish hidden for privacy", "zh-Hant": "為保護隱私，起點與終點已隱藏", "ja": "プライバシー保護のため発着点を非表示", "es": "Inicio y final ocultos por privacidad"},
    "coach_loading": {"en": "Loading…", "zh-Hant": "載入中…", "ja": "読み込み中…", "es": "Cargando…"},
    "coach_send": {"en": "Send", "zh-Hant": "傳送", "ja": "送信", "es": "Enviar"},
    "coach_clear": {"en": "Clear chat", "zh-Hant": "清除對話", "ja": "チャットを削除", "es": "Borrar chat"},
    "coach_history_note": {"en": "Chat history is saved on this device only, up to your last ~20 exchanges.", "zh-Hant": "對話紀錄僅儲存於此裝置，保留最近約20次對話。", "ja": "チャット履歴はこの端末にのみ保存され、直近約20回のやり取りまで保持されます。", "es": "El historial del chat se guarda solo en este dispositivo, hasta tus últimos ~20 intercambios."},
    "coach_chip_1": {"en": "Should I train today?", "zh-Hant": "我今天該訓練嗎？", "ja": "今日トレーニングすべき？", "es": "¿Debo entrenar hoy?"},
    "coach_chip_2": {"en": "What's driving my readiness?", "zh-Hant": "是什麼影響了我的訓練準備度？", "ja": "レディネスに影響しているのは？", "es": "¿Qué afecta mi preparación?"},
    "coach_chip_3": {"en": "How's my sleep been?", "zh-Hant": "我的睡眠狀況如何？", "ja": "睡眠の調子は？", "es": "¿Cómo ha sido mi sueño?"},
    "coach_chip_4": {"en": "Summarize my week", "zh-Hant": "總結我這週的狀況", "ja": "今週のまとめ", "es": "Resume mi semana"},
    "coach_chip_5": {"en": "What's my plan for my next race?", "zh-Hant": "我下一場比賽的計畫是什麼？", "ja": "次のレースに向けたプランは？", "es": "¿Cuál es mi plan para mi próxima carrera?"},
    "coach_placeholder": {"en": "Ask about your training or recovery…", "zh-Hant": "詢問訓練或恢復相關問題…", "ja": "トレーニングや回復について質問…", "es": "Pregunta sobre tu entrenamiento o recuperación…"},
    "footer_text": {
        "en": "Built from your own Garmin data. Nothing here is written back to Garmin. The coach chat above only works when this page is open as a Claude artifact — it's inert on a plain web copy.",
        "zh-Hant": "本頁面完全基於你自己的Garmin數據建立，不會對Garmin帳號做任何寫入。上方的教練對話功能僅在此頁面以Claude artifact開啟時可用 — 在一般網頁版本中無作用。",
        "ja": "このページはあなた自身のGarminデータから作成されています。Garminへの書き込みは一切行いません。上部のコーチチャットはこのページがClaude artifactとして開かれている場合のみ機能します — 通常のWebコピーでは動作しません。",
        "es": "Creado a partir de tus propios datos de Garmin. No se escribe nada de vuelta en Garmin. El chat del entrenador de arriba solo funciona cuando esta página se abre como un artifact de Claude — no funciona en una copia web normal.",
    },
    "page_title": {"en": "Training & Recovery", "zh-Hant": "訓練與恢復", "ja": "トレーニング＆リカバリー", "es": "Entrenamiento y recuperación"},
    "coach_needs_artifact": {"en": "Coach chat only works when this page is opened as a Claude artifact.", "zh-Hant": "教練聊天只有在 Claude 裡以 artifact 開啟這個頁面時才能使用。", "ja": "コーチチャットは、このページを Claude のアーティファクトとして開いたときだけ使えます。", "es": "El chat con el entrenador solo funciona cuando esta página se abre como un artifact de Claude."},
    "demo_badge": {"en": "Demo", "zh-Hant": "示範", "ja": "デモ", "es": "Demo"},
    "demo_title": {"en": "Meet Alex, a made-up athlete", "zh-Hant": "認識 Alex：一位虛構的運動員", "ja": "架空のアスリート、Alexです", "es": "Conoce a Alex, un atleta ficticio"},
    "demo_text": {
        "en": "Alex is 17, races triathlon in Taipei and slept 5 hours last night. Everything here is simulated. Tap around: today's readiness and why, fuel, roll & stretch. Endural turns your watch data, food and recovery into one clear daily answer.",
        "zh-Hant": "Alex 17 歲，在台北練鐵人三項，昨晚只睡了 5 小時。這裡的所有數據都是模擬的。到處點點看：今天的訓練準備度和原因、飲食、放鬆伸展。Endural 把你的手錶數據、飲食和恢復變成每天一個清楚的答案。",
        "ja": "Alexは17歳、台北でトライアスロンをしていて、昨夜は5時間しか寝ていません。ここのデータはすべてシミュレーションです。今日のレディネスとその理由、栄養、ストレッチを見てみてください。",
        "es": "Alex tiene 17 años, hace triatlón en Taipéi y anoche durmió 5 horas. Todo aquí es simulado. Explora la preparación de hoy y su porqué, la nutrición y la recuperación.",
    },
    "demo_soon": {"en": "Beta coming soon", "zh-Hant": "Beta 版即將推出", "ja": "ベータ版近日公開", "es": "Beta muy pronto"},
    "demo_cta": {"en": "Try the beta", "zh-Hant": "試用 Beta", "ja": "ベータを試す", "es": "Prueba la beta"},
    "demo_cta_note": {"en": "No sign-up, no watch needed. Your data stays on your phone.", "zh-Hant": "不用註冊，也不需要手錶。資料只存在你的手機。", "ja": "登録不要、時計も不要。データはあなたのスマホだけに保存されます。", "es": "Sin registro ni reloj. Tus datos se quedan en tu teléfono."},
    "demo_footer": {
        "en": "Endural demo: Alex is a made-up athlete and every number is simulated. No real person's data is on this page. Food you log here stays on this device.",
        "zh-Hant": "Endural 示範：Alex 是虛構的運動員，所有數字都是模擬的，這個頁面上沒有任何真人的資料。你在這裡記錄的飲食只會存在這台裝置上。",
        "ja": "Endural デモ：Alexは架空のアスリートで、数値はすべてシミュレーションです。実在の人物のデータはありません。記録した食事はこの端末にのみ保存されます。",
        "es": "Demo de Endural: Alex es un atleta ficticio y todos los números son simulados. No hay datos de ninguna persona real. Lo que registres se guarda solo en este dispositivo.",
    },
    "settings_title": {"en": "Settings", "zh-Hant": "設定", "ja": "設定", "es": "Configuración"},
    "settings_language": {"en": "Language", "zh-Hant": "語言", "ja": "言語", "es": "Idioma"},
    "settings_note": {
        "en": "Translates labels, headers and fixed status words. Your synced notes and the coach's written explanations stay in English — but you can just ask the coach a question in your language and it'll reply in kind.",
        "zh-Hant": "會翻譯標籤、標題與固定狀態文字。已同步的紀錄與教練的文字說明仍為英文 — 但你可以直接用你的語言詢問教練，它會用同樣的語言回覆。",
        "ja": "ラベル、見出し、固定のステータス用語を翻訳します。同期されたメモやコーチの説明文は英語のままですが、コーチにはあなたの言語で質問すれば、その言語で返答してくれます。",
        "es": "Traduce etiquetas, encabezados y palabras de estado fijas. Tus notas sincronizadas y las explicaciones del entrenador permanecen en inglés, pero puedes preguntarle al entrenador en tu idioma y responderá en el mismo idioma.",
    },
}

RIDE_TYPE_STATUS = {
    "Recovery": "good",
    "Endurance": "good",
    "Tempo": "warning",
    "Long Endurance": "warning",
    "Interval": "serious",
    "Long + Hard": "critical",
}

# Garmin's activityType.typeKey values, grouped into the three disciplines
# this athlete actually trains — everything else (transitions, multi-sport
# brick sessions) falls back to "other" rather than being force-fit into one.
SPORT_GROUPS = {
    "road_biking": "bike", "cycling": "bike", "indoor_cycling": "bike",
    "mountain_biking": "bike", "gravel_cycling": "bike", "virtual_ride": "bike",
    "cyclocross": "bike", "track_cycling": "bike",
    "running": "run", "track_running": "run", "treadmill_running": "run",
    "trail_running": "run", "virtual_run": "run", "street_running": "run",
    "open_water_swimming": "swim", "lap_swimming": "swim", "pool_swimming": "swim",
}
SPORT_LABEL_KEYS = {
    "bike": ("sport_bike", "Cycling"), "run": ("sport_run", "Running"),
    "swim": ("sport_swim", "Swimming"),
}
SPORT_VERB = {"bike": "ride", "run": "run", "swim": "swim"}
SPORT_EASY_WORD = {"bike": "spin", "run": "jog", "swim": "swim"}
SPORT_PLAIN_LABEL = {"bike": "Cycling", "run": "Running", "swim": "Swimming"}
NO_DATA_HTML = '<p class="muted">Not enough data yet.</p>'


def sport_group(a: dict) -> str:
    type_key = (a.get("activityType") or {}).get("typeKey", "")
    return SPORT_GROUPS.get(type_key, "other")


def classify_ride(a: dict, sport: str = "bike") -> dict:
    """Tag a session's intensity from what Garmin itself already computed: it
    splits every activity's minutes into "moderate" vs "vigorous" based on
    the athlete's HR (garmin's own zone logic, not ours — we don't have their
    max HR or configured zones, so we never invent one). We combine that
    vigorous-minute ratio with duration; no other signal is fabricated.
    sport: "bike"/"run"/"swim"/"other" — only changes the wording, not the
    thresholds, since Garmin's own moderate/vigorous split already accounts
    for the activity type.
    """
    verb = SPORT_VERB.get(sport, "session")
    easy_word = SPORT_EASY_WORD.get(sport, "session")
    verb_zh = {"bike": "騎乘", "run": "跑步", "swim": "游泳"}.get(sport, "訓練")
    easy_zh = {"bike": "輕鬆騎", "run": "輕鬆慢跑", "swim": "輕鬆游"}.get(sport, "輕鬆訓練")
    mod = a.get("moderateIntensityMinutes") or 0
    vig = a.get("vigorousIntensityMinutes") or 0
    total_min = mod + vig
    hours = (a.get("duration") or 0) / 3600
    if total_min == 0:
        return {"label": "Unclassified", "reason": "Garmin didn't return intensity-minute data for this activity.",
                "reason_zh": "Garmin 沒有提供這次活動的強度分鐘數據。"}

    vig_ratio = vig / total_min
    long_session = hours >= 3

    if long_session and vig_ratio > 0.5:
        label = "Long + Hard"
        why = (
            f"{hours:.1f}h with {vig_ratio * 100:.0f}% of active minutes at vigorous "
            f"intensity ({vig} of {total_min} min) — both long AND hard, the kind of "
            f"session that drives readiness down for a day or two after."
        )
        why_zh = (
            f"{hours:.1f} 小時，其中 {vig_ratio * 100:.0f}% 的活動分鐘為高強度（{vig}/{total_min} 分鐘）"
            f"— 又長又硬，這種課通常會讓之後一兩天的訓練準備度下降。"
        )
    elif long_session:
        label = "Long Endurance"
        why = (
            f"{hours:.1f}h, mostly steady — {vig_ratio * 100:.0f}% vigorous "
            f"({vig} of {total_min} min). Volume was the stimulus here, not intensity."
        )
        why_zh = (
            f"{hours:.1f} 小時，大多是穩定強度 — 高強度佔 {vig_ratio * 100:.0f}%（{vig}/{total_min} 分鐘）。"
            f"這次的刺激來自訓練量，而不是強度。"
        )
    elif vig_ratio > 0.5:
        label = "Interval"
        why = f"{vig_ratio * 100:.0f}% of active minutes ({vig} of {total_min}) were vigorous intensity in {hours:.1f}h — a hard, punchy session."
        why_zh = f"{hours:.1f} 小時內有 {vig_ratio * 100:.0f}% 的活動分鐘（{vig}/{total_min}）為高強度 — 一次強度高、節奏緊湊的課。"
    elif vig_ratio < 0.3:
        label = "Recovery"
        why = f"Only {vig_ratio * 100:.0f}% vigorous minutes ({vig} of {total_min}) over {hours:.1f}h — an easy {easy_word}."
        why_zh = f"{hours:.1f} 小時內高強度只佔 {vig_ratio * 100:.0f}%（{vig}/{total_min} 分鐘）— 一次{easy_zh}。"
    else:
        label = "Tempo"
        why = f"{vig_ratio * 100:.0f}% vigorous minutes ({vig} of {total_min}) over {hours:.1f}h — a mixed, moderate-effort {verb}."
        why_zh = f"{hours:.1f} 小時內高強度佔 {vig_ratio * 100:.0f}%（{vig}/{total_min} 分鐘）— 一次中等強度、強弱混合的{verb_zh}。"

    return {"label": label, "reason": why, "reason_zh": why_zh, "vig_ratio": round(vig_ratio, 2)}


def load_data() -> dict:
    if not DATA_JSON.exists():
        raise SystemExit(f"No data yet at {DATA_JSON} — run sync_garmin.py first.")
    return json.loads(DATA_JSON.read_text())


def load_athlete_profile() -> dict:
    if ATHLETE_PROFILE_PATH.exists():
        try:
            return json.loads(ATHLETE_PROFILE_PATH.read_text())
        except json.JSONDecodeError:
            pass
    return {}


def load_strava_elevation() -> dict:
    """Garmin activityId -> elevation gain (meters), pulled from Strava.
    Garmin Connect's sync API doesn't return elevationGain for these
    activities at all (a gap in that endpoint, not a data-quality issue —
    the Edge/watch does record it), so it's backfilled from Strava's
    activity list (which has it for free, no extra per-activity calls),
    matched to the Garmin activity by date + distance. Like the power
    curve, this is a manual, occasionally-refreshed snapshot.
    """
    if STRAVA_ELEVATION_PATH.exists():
        try:
            return json.loads(STRAVA_ELEVATION_PATH.read_text())
        except json.JSONDecodeError:
            pass
    return {}


def load_strava_best_efforts() -> dict:
    """Power-curve best efforts pulled manually from Strava (see the note
    field in the file itself) — a separate, occasionally-refreshed snapshot,
    not part of the automated Garmin sync. Real device-power rides only.
    """
    if STRAVA_BEST_EFFORTS_PATH.exists():
        try:
            return json.loads(STRAVA_BEST_EFFORTS_PATH.read_text())
        except json.JSONDecodeError:
            pass
    return {}


def build_nutrition_plan(weight_kg, todays_activities: list[dict]) -> dict:
    """Today's fueling targets, scaled to body weight where the source
    literature gives a g/kg figure. Recomputed every sync, so it reflects
    whatever's actually logged for today so far — including a workout that
    synced an hour ago.
    """
    total_hours = sum((a.get("duration") or 0) for a in todays_activities) / 3600

    if total_hours <= 0:
        band = (3, 5, "no training logged yet today — rest/easy-day range", "band_rest")
    elif total_hours <= 1.2:
        band = (5, 7, "moderate day (~1h training)", "band_moderate")
    else:
        band = (6, 10, "high-load endurance day (1h+ mod-high intensity)", "band_high")

    carb_lo, carb_hi, band_label, band_key = band
    protein_lo, protein_hi = 1.2, 2.0

    plan = {
        "band_label": band_label,
        "band_key": band_key,
        "total_hours_today": round(total_hours, 1),
        "carb_range_gkg": (carb_lo, carb_hi),
        "protein_range_gkg": (protein_lo, protein_hi),
        "has_weight": weight_kg is not None,
    }
    if weight_kg:
        plan["carb_grams"] = (round(carb_lo * weight_kg), round(carb_hi * weight_kg))
        plan["protein_grams"] = (round(protein_lo * weight_kg), round(protein_hi * weight_kg))
        plan["refuel_grams"] = (round(1.0 * weight_kg), round(1.2 * weight_kg))

    plan["has_activity_today"] = total_hours > 0
    # Rough sweat-rate estimate from duration + how hard the band says today
    # was -- there's no weather/heat data synced anywhere in this app, so
    # this is duration/intensity only, explicitly not heat-or-humidity
    # adjusted (the UI says so wherever this number shows).
    sweat_rate_l_per_hr = {"band_rest": 0.0, "band_moderate": 0.6, "band_high": 0.9}[band_key]
    plan["fluid_loss_l"] = round(total_hours * sweat_rate_l_per_hr, 1) if total_hours > 0 else 0.0
    return plan


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def t_title(prefix: str, value) -> str:
    """Translatable version of a small-enum Garmin value (a level, a
    quality word, a ride type) — e.g. t_title("level", "HIGH") ->
    <span data-i18n="level_high">High</span>. Falls back to the plain
    title-cased English word if the JS dict has no entry for this key."""
    if not value:
        return ""
    title = str(value).replace("_", " ").title()
    slug = re.sub(r"[^a-z0-9]+", "_", str(value).lower()).strip("_")
    return t(f"{prefix}_{slug}", title)


def pixel_ecg_mask() -> str:
    """CSS url() of a one-beat pixel ECG (the same stepped-square language as
    the readiness hero's trace), used as a mask for the AI "thinking" loader."""
    beat = [0, 0, 0, 1, 1, 0, -1, 5, -3, -1, 0, 1, 1, 1, 0, 0, 0, 0]
    rows_top, rows_bottom = max(beat), -min(beat)
    rects, prev = [], 0
    for c, h in enumerate(beat):
        start = h if h == prev else prev + (1 if h > prev else -1)
        for k in range(min(h, start), max(h, start) + 1):
            rects.append(f"<rect x='{c + .11:.2f}' y='{rows_top - k + .11:.2f}' width='.78' height='.78'/>")
        prev = h
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {len(beat)} {rows_top + rows_bottom + 1}'>"
           + "".join(rects) + "</svg>")
    return 'url("data:image/svg+xml,' + svg.replace("<", "%3C").replace(">", "%3E") + '")'


def humanize_code(code) -> str:
    """Garmin enum-style phrases ("LISTEN_TO_YOUR_BODY") as plain words
    ("Listen to your body"); anything that isn't an all-caps code passes
    through untouched."""
    if not code or not re.fullmatch(r"[A-Z0-9_]+", str(code)):
        return code or ""
    words = str(code).lower().replace("_", " ").strip()
    words = re.sub(r"\bhrv\b", "HRV", words)
    return words[:1].upper() + words[1:]


def tz(en: str, zh: str, tag: str = "span") -> str:
    """A generated sentence (numbers already filled in) with its Chinese
    version; the page switches it with the language (see applyLang)."""
    return f'<{tag} data-zh="{esc(zh)}">{esc(en)}</{tag}>'


def bi(en_html: str, zh_html: str, tag: str = "span") -> str:
    """Markup (bold labels, several paragraphs) in English and Chinese; CSS
    shows the one matching <html lang>, which applyLang sets."""
    return f'<{tag} class="bi-en">{en_html}</{tag}><{tag} class="bi-zh" lang="zh-Hant">{zh_html}</{tag}>'


# Garmin's readiness feedback phrases, in Chinese.
FEEDBACK_ZH = {
    "BALANCE_YOUR_TRAINING_LOAD": "平衡你的訓練負荷", "BOOSTED_BY_GOOD_SLEEP": "良好睡眠帶來提升",
    "BOOSTED_BY_LIGHTER_TRAINING": "較輕的訓練帶來提升", "BOOSTED_BY_NAPPING": "小睡帶來提升",
    "ENERGIZING_NAP": "小睡補充了能量", "EXCELLENT_RECOVERY": "恢復極佳", "FIND_TIME_TO_RELAX": "找時間放鬆",
    "FOCUS_ON_ENERGY_LEVELS": "留意能量狀態", "FOCUS_ON_RECOVERY": "專注恢復",
    "FOCUS_ON_SLEEP_PATTERNS": "留意睡眠規律", "FOCUS_ON_SLEEP_QUALITY": "留意睡眠品質",
    "GOOD_RECOVERY": "恢復良好", "GOOD_SLEEP_HISTORY": "近期睡眠良好", "GOOD_SLEEP_LAST_NIGHT": "昨晚睡得好",
    "HIGH_RECOVERY_NEEDS": "需要較多恢復", "IMPROVED_BY_NAPPING": "小睡改善了狀態",
    "LET_YOUR_BODY_RECOVER": "讓身體恢復", "LISTEN_TO_YOUR_BODY": "聆聽身體的聲音",
    "LOW_RECOVERY_NEEDS": "恢復需求低", "RECOVERED_AND_READY": "已恢復，準備就緒",
    "RECOVERY_IN_PROGRESS": "恢復中", "RESTED_AND_READY": "休息充足，準備就緒", "TAKE_IT_EASY": "放輕鬆",
    "TIME_TO_RECHARGE": "該充電了", "WELL_RECOVERED": "恢復充分", "WELL_RESTED": "休息充足",
    "WORKING_HARD": "訓練很努力", "UNKNOWN": "未知",
}

# Garmin activityType.typeKey values, in Chinese (English shows the raw key).
TYPEKEY_ZH = {
    "cycling": "騎乘", "road_biking": "公路騎乘", "indoor_cycling": "室內騎乘", "virtual_ride": "虛擬騎乘",
    "mountain_biking": "登山車", "gravel_cycling": "礫石騎乘", "running": "跑步", "track_running": "田徑場跑步",
    "treadmill_running": "跑步機", "trail_running": "越野跑", "lap_swimming": "泳池游泳",
    "open_water_swimming": "開放水域游泳", "multi_sport": "多項運動", "walking": "健走", "hiking": "健行",
    "strength_training": "肌力訓練", "private": "私人", "uncategorized": "未分類",
}

TRI_LABEL_ZH = {"Sprint": "短距離", "Olympic": "標準距離（奧運）", "70.3 (Half)": "70.3（半程超鐵）",
                "140.6 (Full)": "140.6（全程超鐵）"}


def feedback_html(code) -> str:
    en = humanize_code(code)
    zh = FEEDBACK_ZH.get(str(code or ""))
    return tz(en, zh) if zh else esc(en)


def act_name(a: dict) -> str:
    """An activity's name; the demo's made-up sessions carry a Chinese one."""
    name = a.get("activityName") or "Activity"
    zh = a.get("activityName_zh")
    return tz(name, zh) if zh else esc(name)


def t(key: str, fallback_en: str) -> str:
    """Wrap a piece of static/enum UI text so the page-side language
    switcher (see the I18N dict in the <script> block) can swap it. The
    English fallback is the actual rendered text until JS picks a
    different language, so the page still reads correctly with JS off.
    """
    return f'<span data-i18n="{esc(key)}">{esc(fallback_en)}</span>'


# --- small SVG bar-chart helper --------------------------------------------
def bar_chart(
    points: list[dict],
    *,
    width: int = 640,
    height: int = 200,
    bar_max_w: int = 24,
    value_fmt=lambda v: str(round(v)),
    label_every: int = 1,
) -> str:
    """points: [{"label": str, "value": float, "color": hex, "tooltip": str?}]
    Renders a simple column chart: rounded top, square baseline, value on cap,
    date label under each bar, hairline gridline at 0. Each column is a
    focusable/hoverable hit target carrying a tooltip (delegated to a
    page-level handler — see the <script> in main()) and an aria-label, so
    the same detail reaches mouse, keyboard and screen-reader use.

    label_every: print the under-bar date label only every Nth bar (plus
    always the last/most-recent one) — a 30-bar month chart in the same
    640px width has no room for 30 date strings without them colliding, and
    the tooltip already carries the full date on every bar regardless.
    """
    pad_l, pad_r, pad_t, pad_b = 8, 8, 24, 28
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    n = max(len(points), 1)
    slot_w = plot_w / n
    bar_w = min(bar_max_w, slot_w - 6)
    max_val = max((p["value"] for p in points), default=1) or 1
    max_val *= 1.15  # headroom for the value label above each bar

    # --base: the axis line, so the page's grow-in animation scales every
    # bar from the chart's shared baseline rather than each bar's own box.
    svg = [
        f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" '
        f'aria-label="bar chart" style="--base:{pad_t + plot_h}px">'
    ]
    baseline_y = pad_t + plot_h
    svg.append(
        f'<line x1="{pad_l}" y1="{baseline_y}" x2="{width - pad_r}" y2="{baseline_y}" '
        f'class="axis" />'
    )
    for i, p in enumerate(points):
        cx = pad_l + slot_w * i + slot_w / 2
        h = 0 if not p["value"] else max((p["value"] / max_val) * plot_h, 2)
        x = cx - bar_w / 2
        y = baseline_y - h
        r = min(4, h)
        color = p.get("color", SERIES_BLUE)
        tooltip = p.get("tooltip") or f"{p['label']}: {value_fmt(p['value'])}"
        slot_x = pad_l + slot_w * i

        svg.append(
            f'<g class="bar-col" tabindex="0" data-tip="{esc(tooltip)}" aria-label="{esc(tooltip)}">'
        )
        # Full-column transparent hit target — wider than the visible bar so
        # the pointer/keyboard target is bigger than the painted pixels.
        svg.append(
            f'<rect class="bar-hit" x="{slot_x:.1f}" y="{pad_t}" width="{slot_w:.1f}" '
            f'height="{plot_h}" fill="transparent" />'
        )
        # rounded top, square bottom: rounded rect, then a plain rect over
        # the bottom r px so the baseline edge stays square.
        svg.append(
            f'<rect class="bar-fill" x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{h:.1f}" '
            f'rx="{r:.1f}" ry="{r:.1f}" fill="{color}" />'
        )
        if h > r:
            svg.append(
                f'<rect class="bar-fill" x="{x:.1f}" y="{baseline_y - r:.1f}" width="{bar_w:.1f}" '
                f'height="{r:.1f}" fill="{color}" />'
            )
        if p["value"]:
            svg.append(
                f'<text x="{cx:.1f}" y="{y - 6:.1f}" class="bar-value" '
                f'text-anchor="middle">{esc(value_fmt(p["value"]))}</text>'
            )
        if i % label_every == 0 or i == len(points) - 1:
            svg.append(
                f'<text x="{cx:.1f}" y="{baseline_y + 16}" class="bar-label" '
                f'text-anchor="middle">{esc(p["label"])}</text>'
            )
        svg.append("</g>")
    svg.append("</svg>")
    return "".join(svg)


def sparkline_svg(
    points: list[dict], *, color: str = None, width: int = 280, height: int = 64,
    value_fmt=lambda v: f"{v:.0f}",
) -> str:
    """A compact line-plus-area trend, oldest to newest: a faint dashed line
    at the window's own average as a baseline, and the most recent point
    emphasized with its value labeled. No axis — the point is the shape and
    the latest number, not precise reading of old values (a trend-list
    alongside it, where one exists, carries those)."""
    pts = [p for p in points if isinstance(p.get("value"), (int, float))]
    if len(pts) < 2:
        return ""
    color = color or SERIES_BLUE
    pad_l, pad_r, pad_t, pad_b = 4, 4, 12, 4
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    values = [p["value"] for p in pts]
    v_min, v_max = min(values), max(values)
    if v_min == v_max:
        v_min, v_max = v_min - 1, v_max + 1
    v_pad = (v_max - v_min) * 0.15
    v_lo, v_hi = v_min - v_pad, v_max + v_pad
    n = len(pts)

    def x_at(i):
        return pad_l + (i / (n - 1)) * plot_w

    def y_at(v):
        return pad_t + (1 - (v - v_lo) / (v_hi - v_lo)) * plot_h

    line_pts = [(x_at(i), y_at(v)) for i, v in enumerate(values)]
    line_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in line_pts)
    baseline_y = y_at(sum(values) / len(values))
    floor_y = pad_t + plot_h
    area_path = (
        f"M{line_pts[0][0]:.1f},{floor_y:.1f} "
        + " ".join(f"L{x:.1f},{y:.1f}" for x, y in line_pts)
        + f" L{line_pts[-1][0]:.1f},{floor_y:.1f} Z"
    )
    last_x, last_y = line_pts[-1]
    svg = [
        f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" role="img" aria-label="trend">',
        f'<path d="{area_path}" fill="{color}" opacity="0.12" />',
        f'<line x1="{pad_l}" y1="{baseline_y:.1f}" x2="{width - pad_r}" y2="{baseline_y:.1f}" '
        f'stroke="var(--grid)" stroke-width="1" stroke-dasharray="3 3" />',
        f'<polyline points="{line_str}" fill="none" stroke="{color}" stroke-width="1.8" '
        f'stroke-linejoin="round" stroke-linecap="round" />',
        f'<circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="3.2" fill="{color}" stroke="var(--surface-1)" stroke-width="1.2" />',
        f'<text x="{last_x:.1f}" y="{max(last_y - 8, 10):.1f}" text-anchor="end" class="bar-label">'
        f'{esc(value_fmt(values[-1]))}</text>',
        '</svg>',
    ]
    return "".join(svg)


def stacked_bar_chart(
    periods: list[dict],
    categories: list[tuple[str, str, str]],
    *,
    width: int = 640,
    height: int = 200,
    bar_max_w: int = 26,
    value_fmt=lambda v: f"{v:.0f}",
    label_every: int = 1,
) -> str:
    """A column per period, each stacked from real per-category values —
    the Totals page's volume-by-discipline / time-in-intensity charts.
    periods: [{"label": str, <category_key>: float, ...}, ...]
    categories: [(key, color, tooltip_label), ...], bottom of the stack first.
    """
    pad_l, pad_r, pad_t, pad_b = 8, 8, 22, 28
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    n = max(len(periods), 1)
    slot_w = plot_w / n
    bar_w = min(bar_max_w, slot_w - 6)
    totals = [sum(p.get(key, 0) or 0 for key, _c, _l in categories) for p in periods]
    max_val = max(totals, default=1) or 1
    max_val *= 1.15

    svg = [f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" aria-label="stacked bar chart" '
           f'style="--base:{pad_t + plot_h}px">']
    baseline_y = pad_t + plot_h
    svg.append(f'<line x1="{pad_l}" y1="{baseline_y}" x2="{width - pad_r}" y2="{baseline_y}" class="axis" />')
    for i, p in enumerate(periods):
        cx = pad_l + slot_w * i + slot_w / 2
        x = cx - bar_w / 2
        y_cursor = baseline_y
        tip_bits = []
        bars = []
        for key, color, cat_label in categories:
            v = p.get(key, 0) or 0
            if not v:
                continue
            h = max((v / max_val) * plot_h, 1)
            y = y_cursor - h
            bars.append(f'<rect class="bar-fill" x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{h:.1f}" fill="{color}" />')
            y_cursor = y
            tip_bits.append(f"{cat_label} {value_fmt(v)}")
        total = totals[i]
        tooltip = f"{p['label']}: " + (", ".join(tip_bits) if tip_bits else "no activity")
        svg.append(f'<g class="bar-col" tabindex="0" data-tip="{esc(tooltip)}" aria-label="{esc(tooltip)}">')
        svg.append(
            f'<rect class="bar-hit" x="{pad_l + slot_w * i:.1f}" y="{pad_t}" width="{slot_w:.1f}" '
            f'height="{plot_h}" fill="transparent" />'
        )
        svg.extend(bars)
        svg.append("</g>")
        if total:
            svg.append(
                f'<text x="{cx:.1f}" y="{y_cursor - 6:.1f}" class="bar-value" text-anchor="middle">{esc(value_fmt(total))}</text>'
            )
        if i % label_every == 0 or i == len(periods) - 1:
            svg.append(
                f'<text x="{cx:.1f}" y="{baseline_y + 16}" class="bar-label" text-anchor="middle">{esc(p["label"])}</text>'
            )
    svg.append("</svg>")
    return "".join(svg)


def legend(items: list[tuple[str, str]]) -> str:
    """items: (label_html, color) — label_html is pre-built (use t())."""
    chips = "".join(
        f'<span class="legend-chip"><i style="background:{color}"></i>{label_html}</span>'
        for label_html, color in items
    )
    return f'<div class="legend">{chips}</div>'


def _nice_step(max_val: float, target_lines: int = 4) -> float:
    if max_val <= 0:
        return 1
    raw = max_val / target_lines
    magnitude = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 5, 10):
        step = m * magnitude
        if step >= raw:
            return step
    return magnitude * 10


def pmc_chart(
    series: list[dict],
    *,
    width: int = 640,
    top_h: int = 170,
    form_h: int = 140,
    label_every: int | None = None,
) -> str:
    """The Fitness/Fatigue/Form chart (a "performance management chart" —
    same model intervals.icu and TrainingPeaks use): a top panel of daily
    Fitness (filled area) and Fatigue (line), and a bottom panel of Form
    (Fitness minus Fatigue) as a zone-colored line over shaded reference
    bands. series: build_training_load()'s per-day list, oldest first.
    """
    if not series:
        return ""
    n = len(series)
    if label_every is None:
        label_every = max(1, round(n / 8))
    pad_l, pad_r, pad_t, gap, pad_b = 40, 8, 10, 22, 26
    plot_w = width - pad_l - pad_r
    slot_w = plot_w / n

    def x_at(i):
        return pad_l + slot_w * i + slot_w / 2

    # --- top panel: Fitness (area) + Fatigue (line) ------------------------
    top_max = max(
        (max(p["fitness"], p["fatigue"]) for p in series), default=1
    ) * 1.2 or 1
    top_base_y = pad_t + top_h
    step = _nice_step(top_max)
    grid_lines = []
    gv = 0.0
    while gv <= top_max:
        gy = top_base_y - (gv / top_max) * top_h
        grid_lines.append(
            f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{width - pad_r}" y2="{gy:.1f}" class="axis" stroke-dasharray="2 3" opacity="0.5" />'
            f'<text x="{pad_l - 6}" y="{gy + 3:.1f}" text-anchor="end" class="bar-label">{gv:.0f}</text>'
        )
        gv += step

    def fitness_y(v):
        return top_base_y - (v / top_max) * top_h

    fitness_pts = [(x_at(i), fitness_y(p["fitness"])) for i, p in enumerate(series)]
    fatigue_pts = [(x_at(i), fitness_y(p["fatigue"])) for i, p in enumerate(series)]
    area_d = (
        f"M {fitness_pts[0][0]:.1f},{top_base_y:.1f} "
        + " ".join(f"L {x:.1f},{y:.1f}" for x, y in fitness_pts)
        + f" L {fitness_pts[-1][0]:.1f},{top_base_y:.1f} Z"
    )
    fitness_line = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in fitness_pts)
    fatigue_line = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in fatigue_pts)

    top_svg = [
        "".join(grid_lines),
        f'<path d="{area_d}" fill="{SERIES_BLUE}" opacity="0.18" />',
        f'<path d="{fitness_line}" fill="none" stroke="{SERIES_BLUE}" stroke-width="2.2" stroke-linejoin="round" />',
        f'<path d="{fatigue_line}" fill="none" stroke="#8b6fd6" stroke-width="1.8" stroke-linejoin="round" stroke-dasharray="0" />',
    ]

    # --- bottom panel: Form, zone-shaded bands + zone-colored line ---------
    form_top_y = pad_t + top_h + gap
    form_base_y = form_top_y + form_h
    form_vals = [p["form"] for p in series]
    y_max = max(30.0, max(form_vals) + 5)
    y_min = min(-40.0, min(form_vals) - 5)
    y_span = y_max - y_min

    def form_y(v):
        v = max(y_min, min(y_max, v))
        return form_top_y + (y_max - v) / y_span * form_h

    band_svg = []
    floors = [f for f, _k, _l in FORM_ZONES]
    for idx, (floor, key, _label) in enumerate(FORM_ZONES):
        band_top_val = y_max if idx == 0 else floors[idx - 1]
        band_bottom_val = max(floor, y_min)
        if band_top_val <= y_min or band_bottom_val >= y_max:
            continue
        y_top = form_y(min(band_top_val, y_max))
        y_bot = form_y(max(band_bottom_val, y_min))
        band_svg.append(
            f'<rect x="{pad_l}" y="{y_top:.1f}" width="{plot_w}" height="{(y_bot - y_top):.1f}" '
            f'fill="{FORM_ZONE_COLOR[key]}" opacity="0.10" />'
        )
    zero_y = form_y(0)
    band_svg.append(
        f'<line x1="{pad_l}" y1="{zero_y:.1f}" x2="{width - pad_r}" y2="{zero_y:.1f}" class="axis" opacity="0.6" />'
    )

    form_pts = [(x_at(i), form_y(p["form"])) for i, p in enumerate(series)]
    form_segments = []
    for i in range(len(form_pts) - 1):
        x1, y1 = form_pts[i]
        x2, y2 = form_pts[i + 1]
        color = FORM_ZONE_COLOR[series[i]["zone"]]
        form_segments.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{color}" stroke-width="2.2" stroke-linecap="round" />'
        )
    last = series[-1]
    last_x, last_y = form_pts[-1]
    form_segments.append(
        f'<circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="3.5" fill="{FORM_ZONE_COLOR[last["zone"]]}" />'
    )

    # --- shared date axis ----------------------------------------------
    labels = []
    for i, p in enumerate(series):
        if i % label_every == 0 or i == n - 1:
            labels.append(
                f'<text x="{x_at(i):.1f}" y="{form_base_y + 16}" text-anchor="middle" class="bar-label">{esc(p["date"][5:])}</text>'
            )

    height = form_base_y + pad_b
    svg = [f'<svg viewBox="0 0 {width} {height:.0f}" width="100%" role="img" aria-label="Fitness, Fatigue and Form chart">']
    svg.extend(top_svg)
    svg.extend(band_svg)
    svg.extend(form_segments)
    svg.extend(labels)
    svg.append("</svg>")
    return "".join(svg)


# --- insight generation (rule-based, cites real numbers only) --------------
def build_insights(wellness_by_date: dict, activities: list[dict]) -> list[dict]:
    insights = []
    days = sorted(wellness_by_date.items())  # [(date, summary), ...]

    # 1. Training readiness streak
    low_days = [(d, s) for d, s in days if s["tr_level"] in ("LOW", "POOR") and s["tr_score"] is not None]
    if len(low_days) >= 3 and len(low_days) == len([d for d, s in days if s["tr_score"] is not None]):
        scores = ", ".join(f"{s['tr_score']} ({s['tr_level'].title()})" for _, s in low_days)
        lvl_zh = {"LOW": "低", "POOR": "差"}
        scores_zh = "、".join(f"{s['tr_score']}（{lvl_zh.get(s['tr_level'], s['tr_level'])}）" for _, s in low_days)
        avg = sum(s["tr_score"] for _, s in low_days) / len(low_days)
        insights.append({
            "headline": f"Training readiness has been Low or Poor for {len(low_days)} straight days",
            "body": (
                f"From {low_days[0][0]} to {low_days[-1][0]}, readiness scored "
                f"{scores}, averaging {avg:.0f}/100. That's a sustained signal, "
                f"not a single bad night — worth an easy day or two before the "
                f"next hard session."
            ),
            "headline_zh": f"訓練準備度已連續 {len(low_days)} 天處於低或差",
            "body_zh": (
                f"從 {low_days[0][0]} 到 {low_days[-1][0]}，訓練準備度分別為 {scores_zh}，平均 {avg:.0f}/100。"
                f"這是持續的訊號，不是單一晚沒睡好 — 下一次高強度訓練前，值得先安排一兩天輕鬆日。"
            ),
            "detail": "".join(
                f"<li><span>{d}</span><span>{s['tr_score']} ({t_title('level', s['tr_level'])})</span></li>"
                for d, s in low_days
            ),
        })

    # 2. Training volume vs. the readiness dip
    if activities:
        total_km = sum((a.get("distance") or 0) for a in activities) / 1000
        total_h = sum((a.get("duration") or 0) for a in activities) / 3600
        sorted_acts = sorted(activities, key=lambda a: a.get("distance") or 0, reverse=True)
        biggest = sorted_acts[0]
        span_days = (
            max(a["startTimeLocal"][:10] for a in activities)
            if activities else None
        )
        first_day = min(a["startTimeLocal"][:10] for a in activities)
        last_day = max(a["startTimeLocal"][:10] for a in activities)
        insights.append({
            "headline": f"{len(activities)} sessions totaling {total_km:.0f} km in this window",
            "body": (
                f"Between {first_day} and {last_day}: {total_h:.1f} hours of "
                f"training, including a {(biggest.get('distance') or 0) / 1000:.0f} km "
                f"session on {biggest.get('startTimeLocal', '')[:10]}. Back-to-back "
                f"volume like that, without a rest day between, lines up with "
                f"the readiness scores staying low across the same stretch."
            ),
            "headline_zh": f"這段期間共 {len(activities)} 次訓練，合計 {total_km:.0f} 公里",
            "body_zh": (
                f"{first_day} 至 {last_day}：共訓練 {total_h:.1f} 小時，包含 "
                f"{biggest.get('startTimeLocal', '')[:10]} 一次 {(biggest.get('distance') or 0) / 1000:.0f} 公里的訓練。"
                f"像這樣連續累積訓練量、中間沒有休息日，和同一段期間訓練準備度一直偏低的情況吻合。"
            ),
            "detail": "".join(
                f"<li><span>{(a.get('startTimeLocal') or '')[:10]} — {act_name(a)}</span>"
                f"<span>{fmt_seconds(a.get('duration')) or '?'}, {(a.get('distance') or 0) / 1000:.1f}km</span></li>"
                for a in sorted(activities, key=lambda a: a.get("startTimeLocal", ""))
            ),
        })

    # 3. Stress peaks
    peak_days = [(d, s["stress_peak"]) for d, s in days if s["stress_peak"] is not None]
    high_peaks = [p for _, p in peak_days if p >= 85]
    if peak_days and len(high_peaks) >= len(peak_days) * 0.6:
        insights.append({
            "headline": f"Stress peaked above 85 on {len(high_peaks)} of {len(peak_days)} days",
            "body": (
                "Consistently hitting the top of the stress range most days "
                "is also consistent with readiness staying depressed — stress "
                "and recovery draw from the same tank."
            ),
            "headline_zh": f"{len(peak_days)} 天中有 {len(high_peaks)} 天壓力峰值超過 85",
            "body_zh": "大多數日子都碰到壓力範圍的頂端，也和訓練準備度一直偏低的情況一致 — 壓力和恢復用的是同一個油箱。",
            "detail": "".join(f"<li><span>{d}</span><span>{tz(f'peak {p:.0f}', f'峰值 {p:.0f}')}</span></li>" for d, p in peak_days),
        })

    return insights


def build_personal_records(activities: list[dict]) -> dict:
    """Per-sport totals (distance/elevation/time/count) from the athlete's
    own synced history — grouped by sport (bike/run/swim) so a run never
    contaminates a cycling total or vice versa. The individual records
    themselves (longest, fastest, most climbing, ...) live in the
    Records > Analysis explorer (see sport_explorer_html) instead of here.
    """
    by_sport: dict[str, list[dict]] = {"bike": [], "run": [], "swim": []}
    for a in activities:
        g = sport_group(a)
        if g in by_sport:
            by_sport[g].append(a)

    result: dict = {}
    for sport, acts in by_sport.items():
        if not acts:
            continue
        result[sport] = {
            "totals": {
                "count": len(acts),
                "distance_km": sum((a.get("distance") or 0) for a in acts) / 1000,
                "elevation_m": sum((a.get("elevationGain") or 0) for a in acts) if sport != "swim" else 0,
                "hours": sum((a.get("duration") or 0) for a in acts) / 3600,
            },
        }
    return result


# --- Records > Analysis explorer: a per-metric podium + trend-over-time chart
# + dated list, one real value per activity — not just the single best. -----
RECORD_METRICS = {
    "bike": [
        ("longest_ride", "pr_longest_ride", "Longest ride", "distance_km", "desc"),
        ("most_climbing", "pr_most_climbing", "Most climbing", "elevation_m", "desc"),
        ("fastest_speed", "pr_fastest_speed", "Fastest speed", "speed_kmh", "desc"),
    ],
    "run": [
        ("longest_run", "pr_longest_run", "Longest run", "distance_km", "desc"),
        ("fastest_run_pace", "pr_fastest_run_pace", "Fastest pace", "pace_sec_per_km", "asc"),
        ("most_climbing_run", "pr_most_climbing_run", "Most climbing", "elevation_m", "desc"),
    ],
    "swim": [
        ("longest_swim", "pr_longest_swim", "Longest swim", "distance_m", "desc"),
        ("fastest_swim_pace", "pr_fastest_swim_pace", "Fastest pace", "pace_sec_per_100m", "asc"),
    ],
}
# Modeled race-time estimates (Riegel's formula: t2 = t1 * (d2/d1)^1.06),
# projected from each real run — not a record, a prediction, so it gets its
# own subsection (see build_race_predictions) rather than living alongside
# actual bests. Same podium/chart/list machinery, different framing.
PREDICTION_METRICS = {
    "run": [
        ("predicted_5k", "pr_predicted_5k", "Predicted 5K", "predicted_5k_sec", "asc"),
        ("predicted_10k", "pr_predicted_10k", "Predicted 10K", "predicted_10k_sec", "asc"),
    ],
}
RIEGEL_EXPONENT = 1.06
MEDAL_COLORS = ["#d4af37", "#9aa0a6", "#b8732e"]  # gold, silver, bronze


def _metric_value(a: dict, field: str):
    if field == "distance_km":
        d = a.get("distance")
        return d / 1000 if isinstance(d, (int, float)) else None
    if field == "distance_m":
        d = a.get("distance")
        return float(d) if isinstance(d, (int, float)) else None
    if field == "elevation_m":
        e = a.get("elevationGain")
        return float(e) if isinstance(e, (int, float)) else None
    if field == "speed_kmh":
        # Garmin's sync doesn't return averageSpeed for these activities (the
        # same gap as elevationGain) — derived from distance/duration, both
        # of which are always present, rather than left blank.
        dist = a.get("distance")
        dur = a.get("duration") or 0
        # 20-minute floor keeps a short, noisy GPS blip from winning "fastest".
        if isinstance(dist, (int, float)) and dist > 0 and dur >= 1200:
            return (dist / dur) * 3.6
        return None
    if field == "pace_sec_per_km":
        dist = a.get("distance")
        dur = a.get("duration") or 0
        if isinstance(dist, (int, float)) and dist > 0 and dur >= 600:
            return dur / (dist / 1000)
        return None
    if field == "pace_sec_per_100m":
        dist = a.get("distance")
        dur = a.get("duration") or 0
        # 200m floor — a single-length blip shouldn't win "fastest pace".
        if isinstance(dist, (int, float)) and dist >= 200 and dur > 0:
            return dur / (dist / 100)
        return None
    if field in ("predicted_5k_sec", "predicted_10k_sec"):
        target_m = 5000 if field == "predicted_5k_sec" else 10000
        dist = a.get("distance")
        dur = a.get("duration") or 0
        if not isinstance(dist, (int, float)) or dist < 400 or dur <= 0:
            return None
        ratio = target_m / dist
        # Riegel degrades fast outside roughly a 0.4x-3x distance jump —
        # a 400m sprint has no business projecting a 10K time.
        if ratio < 0.4 or ratio > 3.0:
            return None
        return dur * (ratio ** RIEGEL_EXPONENT)
    return None


def format_metric_value(field: str, value: float) -> str:
    if field == "distance_km":
        return f"{value:.1f} km"
    if field == "distance_m":
        return f"{value / 1000:.2f} km" if value >= 1000 else f"{value:.0f} m"
    if field == "elevation_m":
        return f"{value:.0f} m"
    if field == "speed_kmh":
        return f"{value:.1f} km/h"
    if field == "pace_sec_per_km":
        return f"{int(value // 60)}:{int(value % 60):02d} /km"
    if field == "pace_sec_per_100m":
        return f"{int(value // 60)}:{int(value % 60):02d} /100m"
    if field in ("predicted_5k_sec", "predicted_10k_sec"):
        return _format_hms(value)
    return f"{value:.1f}"


def _format_hms(seconds: float) -> str:
    total = int(round(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


# --- Strava-style activity detail ---------------------------------------------
# Built from what the sync caches per activity: garmin/details/<id>.json (a
# downsampled GPS track + streams, Garmin's full summary, splits, HR zones)
# and garmin/maps/<id>.webp (the basemap under the route, same projection
# as maps.project). Activities without that cache keep the plain summary.
PRIVACY_TRIM_KM = 0.25  # route ends hidden, like a Strava privacy zone — the page link is shareable
CHART_POINTS = 240
ZONE_COLORS = ["#8e8e93", "#0a84ff", "#34c759", "#ff9500", "#ff3b30"]
ACT_SERIES = [
    # key, i18n key, label, colour, filled area
    ("alt", "act_elevation", "Elevation", "#8e8e93", True),
    ("hr", "act_heart_rate", "Heart rate", "#ff2d55", False),
    ("spd", "act_speed", "Speed", "#0a84ff", False),
    ("pwr", "act_power", "Power", "#af52de", False),
]


def load_activity_details() -> dict:
    out = {}
    if DETAILS_DIR.exists():
        for path in DETAILS_DIR.glob("*.json"):
            try:
                detail = json.loads(path.read_text())
            except (OSError, json.JSONDecodeError):
                continue
            out[str(detail.get("id") or path.stem)] = detail
    return out


def _act_speed(sport: str, mps) -> str:
    if not isinstance(mps, (int, float)) or mps <= 0:
        return "–"
    if sport == "run":
        sec = 1000 / mps
        return f"{int(sec // 60)}:{int(sec % 60):02d} /km"
    if sport == "swim":
        sec = 100 / mps
        return f"{int(sec // 60)}:{int(sec % 60):02d} /100m"
    return f"{mps * 3.6:.1f} km/h"


def _act_duration(secs) -> str:
    return _format_hms(secs) if isinstance(secs, (int, float)) and secs > 0 else "–"


def _last(vals):
    return next((v for v in reversed(vals or []) if v is not None), None)


def _thin(n: int, k: int) -> list[int]:
    return list(range(n)) if n <= k else [round(i * (n - 1) / (k - 1)) for i in range(k)]


def _privacy_window(track: dict) -> tuple[int, int]:
    """First/last sample index outside the hidden zone at each end."""
    d = track.get("d") or []
    n = track.get("n") or len(d)
    total = _last(d)
    if not d or not total or total < PRIVACY_TRIM_KM * 4:
        return 0, n - 1
    lo = next((i for i, v in enumerate(d) if v is not None and v >= PRIVACY_TRIM_KM), 0)
    hi = next((i for i in range(n - 1, -1, -1) if d[i] is not None and d[i] <= total - PRIVACY_TRIM_KM), n - 1)
    return (lo, hi) if lo < hi else (0, n - 1)


def _route_thumb(track: dict) -> str:
    lats, lons = track.get("lat") or [], track.get("lon") or []
    lo, hi = _privacy_window(track)
    pts = [(lats[i], lons[i]) for i in _thin(hi - lo + 1, 90) for i in [i + lo] if lats[i] is not None and lons[i] is not None]
    if len(pts) < 2:
        return ""
    k = math.cos(math.radians(sum(p[0] for p in pts) / len(pts)))
    xs, ys = [p[1] * k for p in pts], [-p[0] for p in pts]
    span = max(max(xs) - min(xs), (max(ys) - min(ys)) * 1.6, 1e-9)
    sx, sy = 60 / span, 60 / span
    ox = 32 - (max(xs) + min(xs)) / 2 * sx
    oy = 20 - (max(ys) + min(ys)) / 2 * sy
    d = "M" + " L".join(f"{x * sx + ox:.1f},{y * sy + oy:.1f}" for x, y in zip(xs, ys))
    return (f'<svg class="act-thumb" viewBox="0 0 64 40" aria-hidden="true">'
            f'<path d="{d}" fill="none" stroke="currentColor" stroke-width="2.2" '
            f'stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>')


def _act_chart(xs: list, ys: list, color: str, area: bool, label: str) -> tuple[str, list]:
    """One stacked profile chart. Plotted in a stretchable viewBox with
    non-scaling strokes, so it fills any width without distorting lines."""
    W, H = 600, 92
    pts = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    if len(pts) < 2:
        return "", []
    xmin, xmax = xs[0], _last(xs)
    ymin, ymax = min(p[1] for p in pts), max(p[1] for p in pts)
    pad = (ymax - ymin) * 0.12 or 1
    lo, hi = (0 if area and ymin >= 0 and ymin < (ymax - ymin) else ymin - pad), ymax + pad
    span_x = (xmax - xmin) or 1

    def px(x):
        return (x - xmin) / span_x * W

    def py(y):
        return H - (y - lo) / (hi - lo) * H

    segs, cur = [], []
    for x, y in zip(xs, ys):
        if x is None or y is None:
            if cur:
                segs.append(cur)
            cur = []
        else:
            cur.append(f"{px(x):.1f},{py(y):.1f}")
    if cur:
        segs.append(cur)
    line = " ".join("M" + " L".join(seg) for seg in segs if len(seg) > 1)
    fill = ""
    if area:
        fill = "".join(
            f'<path d="M{seg[0].split(",")[0]},{H} L{" L".join(seg)} L{seg[-1].split(",")[0]},{H} Z" '
            f'fill="{color}" fill-opacity=".22" stroke="none"/>'
            for seg in segs if len(seg) > 1
        )
    svg = (f'<svg class="act-chart-svg" viewBox="0 0 {W} {H}" preserveAspectRatio="none" role="img" aria-label="{esc(label)}">'
           f'{fill}<path d="{line}" fill="none" stroke="{color}" stroke-width="1.8" stroke-linejoin="round" '
           f'stroke-linecap="round" vector-effect="non-scaling-stroke"/></svg>')
    return svg, [round(lo, 2), round(hi, 2)]


def _act_splits(track: dict, sport: str) -> list[dict]:
    d = track.get("d") or []
    tt = track.get("mv") or track.get("t") or []
    total = _last(d)
    if not d or not tt or not total or sport == "swim":
        return []
    step = 1.0 if sport == "run" or total < 20 else 5.0
    if total < step * 1.5:
        return []
    hr, alt = track.get("hr") or [], track.get("alt") or []
    known = [v for v in alt if v is not None]
    if not known or max(known) - min(known) <= 0.5:
        alt = []  # all-zero altitude means Garmin had none: no elevation column
    out, start, target = [], 0, step
    for i, v in enumerate(d):
        last = i == len(d) - 1
        if v is None or (v < target and not last):
            continue
        dist = (v or 0) - (d[start] or 0)
        if last and dist < step * 0.3:
            break
        secs = (tt[i] or 0) - (tt[start] or 0) if i < len(tt) else None
        hrs = [h for h in hr[start:i + 1] if h]
        a0, a1 = (alt[start] if start < len(alt) else None), (alt[i] if i < len(alt) else None)
        if secs and secs > 0 and dist > 0:
            out.append({"km": round(v if last else target, 2), "dist": dist, "secs": secs, "mps": dist * 1000 / secs,
                        "hr": round(sum(hrs) / len(hrs)) if hrs else None,
                        "elev": round(a1 - a0) if a0 is not None and a1 is not None else None})
        start, target = i, target + step
        if last:
            break
    return out


def _basemap_html(base: dict, W: int, H: int, z: int = 12) -> str:
    """Strava-style basemap: land, forest/urban tint, hillshade relief,
    water, main roads, then place names as crisp HTML labels."""
    roads = base.get("roads") or {}
    road_layers = "".join(
        f'<path class="r-{tier}-c" d="{roads[tier]}"/><path class="r-{tier}" d="{roads[tier]}"/>'
        for tier in ("minor", "mid", "major") if roads.get(tier)
    )
    relief = (f'<image class="relief" href="data:image/webp;base64,{base["relief"]}" x="0" y="0" '
              f'width="{W}" height="{H}" preserveAspectRatio="none"/>' if base.get("relief") and z < 16 else "")  # terrain data is too coarse to shade street-level maps
    svg = (f'<svg class="act-basemap" viewBox="0 0 {W} {H}" aria-hidden="true">'
           f'<rect width="{W}" height="{H}" class="land"/>'
           f'<path class="wood" d="{base.get("wood", "")}"/><path class="urban" d="{base.get("urban", "")}"/>'
           f'{relief}<path class="water" d="{base.get("water", "")}"/>{road_layers}</svg>')
    # Place names, most important first, skipping any that would collide
    # with another label, the locator inset or the credit line. Checked at
    # two sizes: tier "a" fits a phone-width map, tier "b" only a wider one
    # (phones hide it).
    def boxes(p, css_w, font):
        k = css_w / W  # view units -> CSS px
        wide = (sum(1.9 if ord(ch) > 0x2E80 else 1 for ch in p["name"]) * font * 0.6 + 10) / k
        tall = (font + 6) / k
        return (p["x"] - wide / 2, p["y"] - tall / 2, p["x"] + wide / 2, p["y"] + tall / 2)

    def clear(box, taken, css_w):
        k = css_w / W
        reserved = [(0, H - 92 / k, 92 / k, H), (W - 250 / k, H - 26 / k, W, H)]  # locator, credit
        return all(box[2] < b[0] or box[0] > b[2] or box[3] < b[1] or box[1] > b[3] for b in taken + reserved)

    phone, wide_taken, phone_taken, labels = [], [], [], []
    for p in base.get("places") or []:
        font = 13 if p["p"] == 0 else 11
        wbox = boxes(p, 620, font)
        if not clear(wbox, wide_taken, 620):
            continue
        pbox = boxes(p, 330, font - 1.5)
        tier = "a" if len(phone_taken) < 6 and clear(pbox, phone_taken, 330) else "b"
        if tier == "a":
            phone_taken.append(pbox)
        wide_taken.append(wbox)
        labels.append(f'<span class="act-place t{tier}{" big" if p["p"] == 0 else ""}" '
                      f'style="left:{p["x"] / W * 100:.2f}%;top:{p["y"] / H * 100:.2f}%">{esc(p["name"])}</span>')
        if len(labels) >= 14:
            break
    # The map ships as inert text and is only built into SVG the first time
    # its activity is opened (see the 'act-basemap-src' toggle handler), so
    # opening the dashboard doesn't construct every route map up front.
    if "</script" not in svg.lower():
        svg = f'<script type="text/plain" class="act-basemap-src">{svg}</script>'
    return svg + "".join(labels)


def _fromto_html(base: dict, start: tuple, end: tuple) -> str:
    """"Taitung → Dulan" (or "Loop · Gongguan"): the nearest named places to
    where the visible route begins and ends."""
    places = base.get("places") or []
    if not places:
        return ""

    def nearest(pt):
        # prefer places with a Latin name, matching the labels on the map
        close = [p for p in places if math.hypot(p["x"] - pt[0], p["y"] - pt[1]) < 220]
        latin = [p for p in close if p["name"].isascii()] or close
        if not latin:
            return None
        return min(latin, key=lambda p: math.hypot(p["x"] - pt[0], p["y"] - pt[1]))["name"]

    a, b = nearest(start), nearest(end)
    loop = math.hypot(start[0] - end[0], start[1] - end[1]) < 40
    if loop or (a and a == b):
        name = a or b
        return (f'<span class="act-fromto"><i class="s"></i>{t("act_loop", "Loop")}'
                f'{f" · {esc(name)}" if name else ""}</span>') if name or loop else ""
    if not a or not b:
        return ""
    return (f'<span class="act-fromto"><i class="s"></i>{esc(a)}<span class="arrow">→</span>'
            f'<i class="e"></i>{esc(b)}</span>')


def _locator_html(base: dict) -> str:
    loc = base.get("locator") or {}
    if not loc.get("water"):
        return ""
    size = loc.get("size", 220)
    cx, cy = loc.get("dot", [size / 2, size / 2])
    return (f'<span class="act-locator" aria-hidden="true"><svg viewBox="0 0 {size} {size}">'
            f'<rect width="{size}" height="{size}" class="land"/><path class="water" d="{loc["water"]}"/>'
            f'<circle cx="{cx}" cy="{cy}" r="13" class="halo"/><circle cx="{cx}" cy="{cy}" r="6.5" class="dot"/></svg></span>')


def activity_detail_html(a: dict, det: dict, sport: str) -> tuple[str, str]:
    """(expanded detail HTML, summary-row thumbnail) for one activity."""
    s = det.get("summary") or {}
    track = det.get("track") or {}
    n = track.get("n") or 0

    def pick(*keys):
        for k in keys:
            v = s.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return v
            v = a.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                return v
        return None

    dist_m = pick("distance")
    moving = pick("movingDuration", "duration")
    elapsed = pick("elapsedDuration", "duration")
    avg_spd = pick("averageMovingSpeed", "averageSpeed") if sport != "swim" else pick("averageSpeed")
    if (avg_spd is None or avg_spd <= 0) and dist_m and moving:
        avg_spd = dist_m / moving
    alts = [v for v in (track.get("alt") or []) if v is not None]
    has_alt = len(alts) > 10 and max(alts) - min(alts) > 0.5  # Garmin sends all-zero altitude when it has none
    elev = pick("elevationGain")
    if not elev and not has_alt:
        # Garmin's API returned no altitude for this one; use the Strava
        # backfill the activity list already carries, or leave it out.
        elev = a.get("elevationGain") or None
    speed_label = t("act_avg_pace", "Avg pace") if sport in ("run", "swim") else t("act_avg_speed", "Avg speed")
    if isinstance(dist_m, (int, float)):
        dist_txt = f"{dist_m:.0f} m" if sport == "swim" and dist_m < 1000 else f"{dist_m / 1000:.2f} km"
    else:
        dist_txt = "–"
    hero = [
        (t("act_distance", "Distance"), dist_txt),
        (t("act_moving_time", "Moving time"), _act_duration(moving)),
        (speed_label, _act_speed(sport, avg_spd)),
    ]
    if isinstance(elev, (int, float)) and sport != "swim":
        hero.append((t("act_elevation", "Elevation"), f"{elev:.0f} m"))
    hero_html = "".join(f'<div class="act-hero-stat"><span>{lbl}</span><b>{esc(val)}</b></div>' for lbl, val in hero)

    more = []

    def add(lbl, val):
        if val:
            more.append(f'<div class="act-stat"><span>{lbl}</span><b>{esc(val)}</b></div>')

    avg_hr, max_hr = pick("averageHR"), pick("maxHR")
    add(t("detail_avg_hr", "Avg heart rate"), f"{avg_hr:.0f} bpm" if avg_hr else None)
    add(t("detail_max_hr", "Max heart rate"), f"{max_hr:.0f} bpm" if max_hr else None)
    avg_pwr, np_pwr = pick("averagePower", "avgPower"), pick("normalizedPower", "normPower")
    add(t("act_avg_power", "Avg power"), f"{avg_pwr:.0f} W" if avg_pwr else None)
    add(t("act_np", "Normalized power"), f"{np_pwr:.0f} W" if np_pwr else None)
    max_spd = pick("maxSpeed")
    if sport != "swim" and max_spd and (not avg_spd or max_spd >= avg_spd):  # Garmin's list summary sometimes carries a bogus max
        add(t("act_max_speed", "Max speed"), f"{max_spd * 3.6:.1f} km/h")
    cad = pick("averageBikeCadence", "averageBikingCadenceInRevPerMinute") if sport == "bike" else pick("averageRunCadence", "averageRunningCadenceInStepsPerMinute")
    add(t("act_cadence", "Avg cadence"), f"{cad:.0f} {'rpm' if sport == 'bike' else 'spm'}" if cad else None)
    cal = pick("calories")
    add(t("detail_calories", "Calories"), f"{cal:.0f}" if cal else None)
    te, ate = pick("trainingEffect", "aerobicTrainingEffect"), pick("anaerobicTrainingEffect")
    if te:
        add(t("act_te", "Training effect"), f"{te:.1f}" + (f" · {ate:.1f}" if ate else ""))
    load = pick("activityTrainingLoad")
    add(t("act_load", "Training load"), f"{load:.0f}" if load else None)
    temp = pick("averageTemperature")
    add(t("act_temp", "Avg temperature"), f"{temp:.0f}°C" if isinstance(temp, (int, float)) else None)
    if elapsed and moving and elapsed - moving > 60:
        add(t("act_elapsed", "Elapsed time"), _act_duration(elapsed))
    more_html = f'<div class="act-stats">{"".join(more)}</div>' if more else ""

    # --- map ---------------------------------------------------------------
    map_html, thumb = "", ""
    lats, lons = track.get("lat") or [], track.get("lon") or []
    has_gps = sum(1 for v in lats if v is not None) > 10
    lo, hi = _privacy_window(track) if has_gps else (0, n - 1)
    view = None
    if has_gps:
        thumb = _route_thumb(track)
        view = det.get("map") if (det.get("map") or {}).get("style") == maps.STYLE else maps.fit_view(lats, lons)
    if view:
        W, H = view["w"], view["h"]
        route_idx = [i + lo for i in _thin(hi - lo + 1, 500) if lats[i + lo] is not None and lons[i + lo] is not None]
        pts = [maps.project(view, lats[i], lons[i]) for i in route_idx]
        route = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        # cumulative on-screen length along the drawn route, for the flyby
        route_cum = [0.0]
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            route_cum.append(route_cum[-1] + math.hypot(bx - ax, by - ay))
        image, base = "", None
        current = det.get("map") and det["map"].get("style") == maps.STYLE
        map_file = MAPS_DIR / det["map"].get("file", "") if current else None
        if map_file and map_file.is_file():
            try:
                base = json.loads(map_file.read_text())
            except (OSError, json.JSONDecodeError):
                base = None
            if base:
                image = _basemap_html(base, W, H, view.get("z", 12))
        (sx, sy), (ex, ey) = pts[0], pts[-1]
        locator = _locator_html(base) if image and base else ""
        fromto = _fromto_html(base, (sx, sy), (ex, ey)) if base else ""
        map_html = (
            f'<div class="act-map{"" if image else " no-tiles"}" style="aspect-ratio:{W}/{H}">{image}'
            f'<svg class="act-route" viewBox="0 0 {W} {H}" aria-hidden="true">'
            f'<path class="rc" d="{route}" fill="none" stroke="var(--route-casing)" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<path class="rl" d="{route}" fill="none" stroke="var(--route)" stroke-width="3.8" stroke-linecap="round" stroke-linejoin="round"/>'
            f'</svg>'
            f'<span class="act-pin start" style="left:{sx / W * 100:.2f}%;top:{sy / H * 100:.2f}%"></span>'
            f'<span class="act-pin end" style="left:{ex / W * 100:.2f}%;top:{ey / H * 100:.2f}%"></span>'
            f'<span class="act-pin marker" hidden></span>'
            f'{fromto}<span class="act-live" hidden></span>'
            f'<button type="button" class="act-play" data-state="idle" aria-label="Play the route">'
            f'<svg class="i-play" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l11-6.5z"/></svg>'
            f'<svg class="i-pause" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z"/></svg>'
            f'<svg class="i-replay" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5V2L7.5 6.5 12 11V8a5 5 0 1 1-5 5H5a7 7 0 1 0 7-8z"/></svg>'
            f'</button>'
            f'{locator}<span class="act-map-attr">{esc(maps.ATTRIBUTION) if image else ""}</span>'
            f'</div>'
            f'<p class="act-map-note">{fromto.replace("act-fromto", "act-fromto-inline", 1) if fromto else ""}'
            f'{t("act_privacy", "Start and finish hidden for privacy")}</p>'
        )

    # --- charts + scrub data --------------------------------------------------
    charts_html, data_json = "", ""
    d = track.get("d") or []
    use_dist = bool(d) and (_last(d) or 0) > 0.2
    xs_full = d if use_dist else [(v / 60 if v is not None else None) for v in (track.get("t") or [])]
    if n > 1 and xs_full:
        idx = _thin(n, CHART_POINTS)
        xs = [xs_full[i] if i < len(xs_full) else None for i in idx]
        # keep x monotone and defined for the scrubber
        for i in range(len(xs)):
            if xs[i] is None:
                xs[i] = xs[i - 1] if i else 0
        blocks, series, ranges = [], {}, {}
        for key, i18n_key, label, color, area in ACT_SERIES:
            col = track.get(key) or []
            if sum(1 for v in col if v) < 10 or (key == "alt" and not has_alt):
                continue
            ys = [col[i] if i < len(col) else None for i in idx]
            if key == "spd":
                ys = [v * 3.6 if v is not None else None for v in ys] if sport != "run" else [v if v and v > 0.5 else None for v in ys]
            svg, rng = _act_chart(xs, ys, color, area, label)
            if not svg:
                continue
            vals = [v for v in ys if v is not None]
            if key == "spd":
                name = t("act_pace", "Pace") if sport == "run" else t("act_speed", "Speed")
                avg_txt = _act_speed(sport, avg_spd)
                max_txt = "" if sport == "run" else f" · max {max(vals):.1f}"
            else:
                name = t(i18n_key, label)
                unit = {"alt": "m", "hr": "bpm", "pwr": "W"}[key]
                avg_txt = (f"{min(vals):.0f}–{max(vals):.0f} {unit}" if key == "alt"
                           else f"avg {sum(vals) / len(vals):.0f} {unit}")
                max_txt = "" if key == "alt" else f" · max {max(vals):.0f}"
            blocks.append(
                f'<div class="act-chart" data-key="{key}" style="--c:{color}"><div class="act-chart-head">'
                f'<span>{name}</span><span>{esc(avg_txt + max_txt)}</span></div>'
                f'<div class="act-plot">{svg}<i class="act-dot" hidden></i></div></div>'
            )
            series[key] = [round(v, 1) if v is not None else None for v in ys]
            ranges[key] = rng
        if blocks:
            x_end = _last(xs) or 0
            unit = "km" if use_dist else "min"
            ticks = "".join(f"<span>{x_end * f:.{1 if use_dist and x_end < 20 else 0}f} {unit}</span>" for f in (0, 0.25, 0.5, 0.75, 1))
            charts_html = (
                f'<div class="act-charts"><div class="act-readout" hidden></div><i class="act-cursor" hidden></i>'
                f'{"".join(blocks)}<div class="act-axis">{ticks}</div></div>'
                + (f'<p class="act-hint">{t("act_scrub_hint", "Drag across the charts to trace the route")}</p>' if view
                   else f'<p class="act-hint">{t("act_scrub_hint_nomap", "Drag across the charts to see each moment")}</p>')
            )
            mx, my = [], []
            for i in idx:
                if view and lo <= i <= hi and i < len(lats) and lats[i] is not None and lons[i] is not None:
                    x, y = maps.project(view, lats[i], lons[i])
                    mx.append(round(x / view["w"] * 100, 2))
                    my.append(round(y / view["h"] * 100, 2))
                else:
                    mx.append(None)
                    my.append(None)
            payload = {"x": [round(v, 3) for v in xs], "xu": unit, "sport": sport, "s": series,
                       "r": ranges, "mx": mx, "my": my}
            tt = track.get("t") or []
            if tt:
                payload["tt"] = [round(tt[i]) if i < len(tt) and tt[i] is not None else None for i in idx]
            if view and route_idx and route_cum[-1] > 0:
                rf = []
                for i in idx:
                    k = bisect.bisect_right(route_idx, i) - 1
                    rf.append(0 if k < 0 else round(route_cum[min(k, len(route_cum) - 1)] / route_cum[-1], 4))
                payload["rf"] = rf
                # where along the activity each drawn route point sits (same
                # axis as the charts), so the flyby can draw the line exactly
                # up to the dot and no further
                rd, prev = [], 0.0
                for i in route_idx:
                    v = xs_full[i] if i < len(xs_full) else None
                    prev = v if v is not None else prev
                    rd.append(round(prev, 3))
                payload["rd"] = rd
            data_json = json.dumps(payload, separators=(",", ":"))

    # --- splits + zones --------------------------------------------------------
    splits = _act_splits(track, sport)
    splits_html = ""
    if splits:
        fastest = max(sp["mps"] for sp in splits)
        rows = []
        for k, sp in enumerate(splits):
            # Bars relative to the fastest split (Strava-style), so small
            # pace differences read as small, not exaggerated by a min–max stretch.
            frac = max(0.18, sp["mps"] / fastest) if fastest > 0 else 1
            label = f'{sp["km"]:.0f}' if abs(sp["km"] - round(sp["km"])) < 0.05 else f'{sp["km"]:.1f}'
            elev_txt = f'{sp["elev"]:+d} m' if sp["elev"] is not None else ""
            rows.append(
                f'<div class="act-split" style="--i:{min(k, 20)}"><span class="km">{label}</span>'
                f'<span class="bar"><i style="width:{frac * 100:.0f}%"></i><b>{esc(_act_speed(sport, sp["mps"]))}</b></span>'
                f'<span class="hr">{sp["hr"] or ""}</span><span class="el">{elev_txt}</span></div>'
            )
        splits_html = (f'<div class="act-section"><div class="act-section-head">{t("act_splits", "Splits")}'
                       f'<small>km · {"pace" if sport == "run" else "speed"} · bpm · elev</small></div>{"".join(rows)}</div>')
    zones = [z for z in det.get("zones") or [] if isinstance(z.get("secs"), (int, float))]
    zones_html = ""
    total_z = sum(z["secs"] for z in zones)
    if zones and total_z > 0:
        rows = []
        for k, z in enumerate(sorted(zones, key=lambda z: z["zone"])):
            pct = z["secs"] / total_z
            color = ZONE_COLORS[min(max(int(z["zone"]) - 1, 0), 4)]
            low = f'{z["low"]:.0f}+ bpm' if isinstance(z.get("low"), (int, float)) else ""
            rows.append(
                f'<div class="act-zone" style="--i:{k}"><span class="z" style="--zc:{color}">Z{z["zone"]}</span>'
                f'<span class="lo">{low}</span>'
                f'<span class="bar"><i style="width:{max(pct * 100, 1.5):.1f}%;background:{color}"></i></span>'
                f'<span class="tm">{_act_duration(z["secs"])}</span><span class="pc">{pct * 100:.0f}%</span></div>'
            )
        zones_html = (f'<div class="act-section"><div class="act-section-head">{t("act_zones", "Heart rate zones")}</div>'
                      f'{"".join(rows)}</div>')

    data_tag = f'<script type="application/json" class="act-data">{data_json}</script>' if data_json else ""
    body = (f'{map_html}<div class="act-hero">{hero_html}</div>{more_html}{charts_html}'
            f'{splits_html}{zones_html}{data_tag}')
    return f'<div class="act-detail">{body}</div>', thumb


# --- Triathlon predictor: swim/bike/run legs of a standard race distance, ---
# each projected independently with the same Riegel formula as the run
# predictions above, then summed with a flat (unmeasured) transition
# estimate — a rough target, not a simulation of racing three disciplines
# back to back.
TRIATHLON_DISTANCES = [
    {"key": "sprint", "label": "Sprint",
     "swim_m": 750, "swim_disp": "750m",
     "bike_m": 20000, "bike_disp": "20km",
     "run_m": 5000, "run_disp": "5km",
     "transition_sec": 180},
    {"key": "olympic", "label": "Olympic",
     "swim_m": 1500, "swim_disp": "1.5km",
     "bike_m": 40000, "bike_disp": "40km",
     "run_m": 10000, "run_disp": "10km",
     "transition_sec": 240},
    {"key": "half", "label": "70.3 (Half)",
     "swim_m": 1900, "swim_disp": "1.9km",
     "bike_m": 90000, "bike_disp": "90km",
     "run_m": 21097, "run_disp": "21.1km",
     "transition_sec": 360},
    {"key": "full", "label": "140.6 (Full)",
     "swim_m": 3800, "swim_disp": "3.8km",
     "bike_m": 180000, "bike_disp": "180km",
     "run_m": 42195, "run_disp": "42.2km",
     "transition_sec": 600},
]
_LEG_MIN_DIST = {"swim": 200, "run": 400, "bike": 0}
_LEG_MIN_DUR = {"swim": 0, "run": 600, "bike": 1200}


def _project_leg_time(activities: list[dict], sport: str, target_m: float):
    """Fastest Riegel projection onto target_m from any real activity of this
    sport within a sane distance range (same 0.4x-3x guard as predicted_5k/10k)."""
    best = None
    min_dist = _LEG_MIN_DIST[sport]
    min_dur = _LEG_MIN_DUR[sport]
    for a in activities:
        if sport_group(a) != sport:
            continue
        dist = a.get("distance")
        dur = a.get("duration") or 0
        if not isinstance(dist, (int, float)) or dist <= 0 or dist < min_dist or dur < min_dur:
            continue
        ratio = target_m / dist
        if ratio < 0.4 or ratio > 3.0:
            continue
        projected = dur * (ratio ** RIEGEL_EXPONENT)
        if best is None or projected < best:
            best = projected
    return best


def build_triathlon_predictions(activities: list[dict]) -> list[dict]:
    results = []
    for entry in TRIATHLON_DISTANCES:
        swim_sec = _project_leg_time(activities, "swim", entry["swim_m"])
        bike_sec = _project_leg_time(activities, "bike", entry["bike_m"])
        run_sec = _project_leg_time(activities, "run", entry["run_m"])
        total_sec = (
            swim_sec + bike_sec + run_sec + entry["transition_sec"]
            if swim_sec and bike_sec and run_sec else None
        )
        results.append({**entry, "swim_sec": swim_sec, "bike_sec": bike_sec,
                         "run_sec": run_sec, "total_sec": total_sec})
    return results


def triathlon_predictions_html(preds: list[dict]) -> str:
    if not any(p["total_sec"] for p in preds):
        return ""
    cards = []
    for p in preds:
        if p["total_sec"] is None:
            cards.append(
                f'<details class="activity-card">'
                f'<summary><div class="activity-row">'
                f'<span class="activity-name">{tz(p["label"], TRI_LABEL_ZH.get(p["label"], p["label"]))}</span>'
                f'<span class="activity-meta">{t("tri_not_enough", "Not enough data yet")}</span>'
                f'</div></summary>'
                f'<div class="stat-detail"><p class="muted">'
                f'{t("tri_missing_detail", "Needs a real effort in swim, bike, and run each within a sane distance range of this leg.")}'
                f'</p></div></details>'
            )
            continue
        rows = [
            f'<li><span>{t("tri_swim", "Swim")} ({esc(p["swim_disp"])})</span><span>{_format_hms(p["swim_sec"])}</span></li>',
            f'<li><span>{t("tri_bike", "Bike")} ({esc(p["bike_disp"])})</span><span>{_format_hms(p["bike_sec"])}</span></li>',
            f'<li><span>{t("tri_run", "Run")} ({esc(p["run_disp"])})</span><span>{_format_hms(p["run_sec"])}</span></li>',
            f'<li><span>{t("tri_transitions", "Transitions (est.)")}</span><span>{_format_hms(p["transition_sec"])}</span></li>',
        ]
        detail = f'<ul class="trend-list">{"".join(rows)}</ul>'
        cards.append(
            f'<details class="activity-card">'
            f'<summary><div class="activity-row">'
            f'<span class="activity-name">{tz(p["label"], TRI_LABEL_ZH.get(p["label"], p["label"]))}</span>'
            f'<span class="activity-meta">{_format_hms(p["total_sec"])}</span>'
            f'</div></summary>'
            f'<div class="stat-detail">{detail}</div></details>'
        )
    return "".join(cards)


# --- Brick sessions: real bike-to-run transitions, grouped by day, with -----
# the run pace off the bike compared against a standalone-run baseline.
BRICK_MAX_GAP_SEC = 2700  # 45 min — the widest gap still called a "brick"


def _brick_leg_sport(a: dict) -> str:
    """Same sport bucket as sport_group, but keeps Garmin's own transition_v2
    legs (the real T1/T2 activities a multi-sport file splits out) distinct
    from "other" so a brick's transition time can be read off real data."""
    key = (a.get("activityType") or {}).get("typeKey", "")
    if key == "transition_v2":
        return "transition"
    return sport_group(a)


def detect_brick_days(activities: list[dict]):
    """Walks activities in time order and pairs each bike leg with the run
    that follows it within BRICK_MAX_GAP_SEC — bridging a real transition_v2
    activity in between when Garmin logged one, and using its real duration
    as the transition time instead of guessing. Repeat bike/run pairs on the
    same calendar day (an interval-brick session) collapse into one row.
    Returns (brick_days, brick_run_ids) — the run activityIds consumed by a
    brick, so the standalone-run baseline can exclude them.
    """
    legs = []
    for a in activities:
        start_raw = a.get("startTimeLocal")
        if not start_raw:
            continue
        try:
            start = datetime.fromisoformat(start_raw)
        except ValueError:
            continue
        dur = a.get("duration") or 0
        legs.append({"a": a, "sport": _brick_leg_sport(a), "start": start,
                      "end": start + timedelta(seconds=dur)})
    legs.sort(key=lambda leg: leg["start"])

    days: dict[str, dict] = {}
    brick_run_ids = set()
    n = len(legs)
    i = 0
    while i < n - 1:
        leg = legs[i]
        if leg["sport"] != "bike":
            i += 1
            continue
        j = i + 1
        transition_sec = 0.0
        if legs[j]["sport"] == "transition" and legs[j]["start"] >= leg["end"]:
            transition_sec += (legs[j]["end"] - legs[j]["start"]).total_seconds()
            j += 1
        if j >= n or legs[j]["sport"] != "run":
            i += 1
            continue
        run_leg = legs[j]
        gap = (run_leg["start"] - leg["end"]).total_seconds()
        if gap < 0 or gap > BRICK_MAX_GAP_SEC:
            i += 1
            continue
        if transition_sec == 0.0:
            transition_sec = gap
        day = leg["start"].date().isoformat()
        bucket = days.setdefault(day, {
            "date": day, "bike_sec": 0.0, "bike_km": 0.0,
            "run_sec": 0.0, "run_km": 0.0, "transition_sec": 0.0, "reps": 0,
        })
        bucket["bike_sec"] += leg["a"].get("duration") or 0
        bucket["bike_km"] += (leg["a"].get("distance") or 0) / 1000
        bucket["run_sec"] += run_leg["a"].get("duration") or 0
        bucket["run_km"] += (run_leg["a"].get("distance") or 0) / 1000
        bucket["transition_sec"] += transition_sec
        bucket["reps"] += 1
        brick_run_ids.add(run_leg["a"].get("activityId"))
        i = j + 1
    return sorted(days.values(), key=lambda b: b["date"], reverse=True), brick_run_ids


def standalone_run_pace(activities: list[dict], brick_run_ids: set) -> float | None:
    """Fastest pace among real runs not consumed by a brick — the baseline a
    brick's off-the-bike pace is measured against. Not an average: this
    athlete's runs range from sprints to easy long jogs, and a mean pace
    across all of them isn't a meaningful "expected" pace to fade from —
    the fastest standalone effort is."""
    paces = [
        _metric_value(a, "pace_sec_per_km")
        for a in activities
        if sport_group(a) == "run" and a.get("activityId") not in brick_run_ids
    ]
    paces = [p for p in paces if p is not None]
    return min(paces) if paces else None


def brick_sessions_html(brick_days: list[dict], baseline_pace: float | None) -> str:
    if not brick_days:
        return ""
    cards = []
    for b in brick_days:
        run_pace = b["run_sec"] / b["run_km"] if b["run_km"] > 0 else None
        if run_pace and baseline_pace:
            fade_pct = (run_pace - baseline_pace) / baseline_pace * 100
            sign = "+" if fade_pct >= 0 else ""
            meta = f'{format_metric_value("pace_sec_per_km", run_pace)} ({sign}{fade_pct:.0f}%)'
        elif run_pace:
            meta = format_metric_value("pace_sec_per_km", run_pace)
        else:
            meta = t("tri_not_enough", "Not enough data yet")
        rows = [
            f'<li><span>{t("brick_bike", "Bike")}</span><span>{format_metric_value("distance_km", b["bike_km"])} · {_format_hms(b["bike_sec"])}</span></li>',
            f'<li><span>{t("brick_transition", "Transition")}</span><span>{_format_hms(b["transition_sec"])}</span></li>',
        ]
        if run_pace:
            rows.append(
                f'<li><span>{t("brick_run", "Run off the bike")}</span>'
                f'<span>{format_metric_value("distance_km", b["run_km"])} · {_format_hms(b["run_sec"])} · '
                f'{format_metric_value("pace_sec_per_km", run_pace)}</span></li>'
            )
        if baseline_pace:
            rows.append(
                f'<li><span>{t("brick_baseline", "Standalone run pace")}</span>'
                f'<span>{format_metric_value("pace_sec_per_km", baseline_pace)}</span></li>'
            )
        if b["reps"] > 1:
            rows.append(f'<li><span>{t("brick_reps", "Reps")}</span><span>{b["reps"]}</span></li>')
        detail = f'<ul class="trend-list">{"".join(rows)}</ul>'
        cards.append(
            f'<details class="activity-card">'
            f'<summary><div class="activity-row">'
            f'<span class="activity-name">{esc(b["date"])}</span>'
            f'<span class="activity-meta">{meta}</span>'
            f'</div></summary>'
            f'<div class="stat-detail">{detail}</div></details>'
        )
    return "".join(cards)


def build_metric_series(activities: list[dict], sport: str, field: str) -> list[dict]:
    """Every real activity's value for this metric, oldest first."""
    series = []
    for a in activities:
        if sport_group(a) != sport:
            continue
        v = _metric_value(a, field)
        if v is None:
            continue
        d = (a.get("startTimeLocal") or "")[:10]
        if not d:
            continue
        series.append({"date": d, "value": v, "name": a.get("activityName") or "Activity"})
    series.sort(key=lambda p: p["date"])
    return series


def metric_podium(series: list[dict], direction: str) -> list[dict]:
    ordered = sorted(series, key=lambda p: p["value"], reverse=(direction == "desc"))
    return ordered[:3]


def metric_trend_chart(
    series: list[dict], podium_entries: list[dict], direction: str, field: str,
    *, width: int = 640, height: int = 200,
) -> str:
    """A dot per activity, positioned by real calendar date (not just index,
    so a training gap shows as a visual gap) and by value — plus a line
    tracking the running personal-best up to that point. Podium (top 3)
    dots are medal-colored; everything else is a plain accent dot.
    """
    if not series:
        return ""
    pad_l, pad_r, pad_t, pad_b = 46, 10, 12, 24
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    dates = [date.fromisoformat(p["date"]) for p in series]
    d_min, d_max = min(dates), max(dates)
    span_days = max((d_max - d_min).days, 1)

    def x_at(d):
        return pad_l + ((d - d_min).days / span_days) * plot_w

    values = [p["value"] for p in series]
    v_min, v_max = min(values), max(values)
    if v_min == v_max:
        v_min, v_max = v_min - 1, v_max + 1
    v_pad = (v_max - v_min) * 0.12
    v_lo, v_hi = max(v_min - v_pad, 0), v_max + v_pad

    def y_at(v):
        frac = (v - v_lo) / (v_hi - v_lo)
        return pad_t + ((1 - frac) if direction == "desc" else frac) * plot_h

    podium_keys = {(p["date"], p["value"]): i for i, p in enumerate(podium_entries)}

    best = None
    line_pts = []
    dots = []
    for p, d in zip(series, dates):
        v = p["value"]
        best = v if best is None else (max(best, v) if direction == "desc" else min(best, v))
        x, y = x_at(d), y_at(best)
        line_pts.append(f"{x:.1f},{y:.1f}")
        rank = podium_keys.get((p["date"], p["value"]))
        dot_x, dot_y = x_at(d), y_at(v)
        if rank is not None:
            color = MEDAL_COLORS[rank]
            r = 5.5
        else:
            color = SERIES_BLUE
            r = 2.6
        tip = f"{p['date']}: {format_metric_value(field, v)} — {p['name']}"
        dots.append(
            f'<circle cx="{dot_x:.1f}" cy="{dot_y:.1f}" r="{r}" fill="{color}" '
            f'stroke="var(--surface-1)" stroke-width="1"><title>{esc(tip)}</title></circle>'
        )

    y_labels = [
        f'<text x="{pad_l - 6}" y="{pad_t + 4}" text-anchor="end" class="bar-label">{esc(format_metric_value(field, v_hi))}</text>',
        f'<text x="{pad_l - 6}" y="{pad_t + plot_h + 4}" text-anchor="end" class="bar-label">{esc(format_metric_value(field, v_lo))}</text>',
    ]
    date_range_label = f'{d_min.isoformat()} – {d_max.isoformat()}'

    svg = [f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" aria-label="Trend over time">']
    svg.extend(y_labels)
    svg.append(f'<polyline points="{" ".join(line_pts)}" fill="none" stroke="{SERIES_BLUE}" stroke-width="1.6" opacity="0.6" />')
    svg.extend(dots)
    svg.append(
        f'<text x="{pad_l}" y="{height - 4}" class="bar-label">{esc(date_range_label)}</text>'
    )
    svg.append("</svg>")
    return "".join(svg)


def metric_podium_html(podium_entries: list[dict], field: str, first_label: str = "PR") -> str:
    if not podium_entries:
        return ""
    parts = ['<div class="podium-row">']
    for i, p in enumerate(podium_entries):
        cls = ("gold", "silver", "bronze")[i]
        badge = first_label if i == 0 else str(i + 1)
        size_cls = "podium-lg" if i == 0 else "podium-sm"
        parts.append(
            f'<div class="podium-item {size_cls}">'
            f'<span class="medal-badge {cls}">{badge}</span>'
            f'<div class="podium-value">{esc(format_metric_value(field, p["value"]))}</div>'
            f'<div class="podium-date">{esc(p["date"])}</div>'
            f'</div>'
        )
    parts.append('</div>')
    return "".join(parts)


def metric_list_html(series: list[dict], field: str) -> str:
    by_year: dict[str, list] = {}
    for p in series:
        by_year.setdefault(p["date"][:4], []).append(p)
    parts = []
    for year in sorted(by_year.keys()):
        rows = "".join(
            f'<li><span>{esc(p["date"][5:])}</span><span>{esc(format_metric_value(field, p["value"]))}</span></li>'
            for p in by_year[year]
        )
        parts.append(f'<div class="year-head">{esc(year)}</div><ul class="trend-list">{rows}</ul>')
    return "".join(parts)


def sport_record_cards(
    sport: str, activities: list[dict], *,
    metrics_by_sport: dict = RECORD_METRICS, id_prefix: str = "metric", first_label: str = "PR",
) -> list[str]:
    """One closed <details class="activity-card"> per metric with real data —
    label + current best value in the summary; opening it reveals the
    podium, trend-over-time chart, and full chronological history. Same
    pattern as the activity list and Triathlon predictor, so the page stays
    short until you actually tap into something.
    """
    metrics = metrics_by_sport.get(sport, [])
    cards = []
    for key, i18n_key, fallback, field, direction in metrics:
        series = build_metric_series(activities, sport, field)
        if not series:
            continue
        podium_entries = metric_podium(series, direction)
        best_value = esc(format_metric_value(field, podium_entries[0]["value"])) if podium_entries else ""
        panel_body = (
            metric_podium_html(podium_entries, field, first_label)
            + metric_trend_chart(series, podium_entries, direction, field)
            + metric_list_html(series, field)
        )
        cards.append(
            f'<details class="activity-card" id="{id_prefix}-{sport}-{key}">'
            f'<summary><div class="activity-row">'
            f'<span class="activity-name">{t(i18n_key, fallback)}</span>'
            f'<span class="activity-meta">{best_value}</span>'
            f'</div></summary>'
            f'<div class="stat-detail">{panel_body}</div>'
            f'</details>'
        )
    return cards


def sport_explorer_html(
    sport: str, activities: list[dict], *,
    metrics_by_sport: dict = RECORD_METRICS, id_prefix: str = "metric", first_label: str = "PR",
) -> str:
    cards = sport_record_cards(
        sport, activities, metrics_by_sport=metrics_by_sport, id_prefix=id_prefix, first_label=first_label,
    )
    if not cards:
        return ""
    return f'<div class="activity-list">{"".join(cards)}</div>'


def build_totals_by_period(activities: list[dict], period: str, num_periods: int) -> list[dict]:
    """Real per-period (week or month) totals, split by discipline — the
    Totals page's raw material. Each bucket carries distance/hours/elevation
    per sport plus moderate/vigorous minutes (Garmin's own coarse intensity
    split — the only "zone" data this sync actually has; there's no HR/power
    stream to build real 5-zone buckets from).
    """
    buckets: dict = {}
    for a in activities:
        sport = sport_group(a)
        if sport not in ("bike", "run", "swim"):
            continue
        d_str = (a.get("startTimeLocal") or "")[:10]
        if not d_str:
            continue
        try:
            d = date.fromisoformat(d_str)
        except ValueError:
            continue
        if period == "week":
            key = d - timedelta(days=d.weekday())
            label = f"{key.month}/{key.day}"
        else:
            key = date(d.year, d.month, 1)
            label = key.strftime("%b")
        b = buckets.setdefault(key, {
            "label": label,
            "bike_km": 0.0, "run_km": 0.0, "swim_km": 0.0,
            "bike_hr": 0.0, "run_hr": 0.0, "swim_hr": 0.0,
            "bike_elev": 0.0, "run_elev": 0.0,
            "moderate_min": 0.0, "vigorous_min": 0.0,
        })
        b[f"{sport}_km"] += (a.get("distance") or 0) / 1000
        b[f"{sport}_hr"] += (a.get("duration") or 0) / 3600
        if sport in ("bike", "run"):
            b[f"{sport}_elev"] += a.get("elevationGain") or 0
        b["moderate_min"] += (a.get("moderateIntensityMinutes") or 0)
        b["vigorous_min"] += (a.get("vigorousIntensityMinutes") or 0)
    keys = sorted(buckets.keys())[-num_periods:]
    return [buckets[k] for k in keys]


def build_season_weeks(activities: list[dict], num_weeks: int = 12) -> list[dict]:
    """Actual training hours per Mon-Sun week, most recent num_weeks that
    have synced data — the "real" half of the season timeline. The "planned"
    half (future weeks' base/build/taper phase, from the nearest saved race)
    is computed client-side, since races live in the artifact's db, never in
    this sync data.
    """
    if not activities:
        return []
    week_hours: dict = {}
    for a in activities:
        d = (a.get("startTimeLocal") or "")[:10]
        if not d:
            continue
        try:
            day = date.fromisoformat(d)
        except ValueError:
            continue
        monday = day - timedelta(days=day.weekday())
        week_hours[monday] = week_hours.get(monday, 0) + (a.get("duration") or 0) / 3600
    weeks = sorted(week_hours.keys())[-num_weeks:]
    return [{"week_start": w.isoformat(), "hours": round(week_hours[w], 1)} for w in weeks]


# Form (Fitness minus Fatigue) zone thresholds — the same bands intervals.icu
# and TrainingPeaks use for TSB, ordered highest to lowest.
FORM_ZONES = [
    (25, "transition", "Transition"),
    (5, "fresh", "Fresh"),
    (-10, "grey", "Grey zone"),
    (-30, "optimal", "Optimal"),
    (float("-inf"), "high_risk", "High risk"),
]
FORM_ZONE_COLOR = {
    "transition": "#e0912e",
    "fresh": "#3aa0e0",
    "grey": "#8b8fa6",
    "optimal": "#0ca30c",
    "high_risk": "#d03b3b",
}
FORM_ZONE_LABEL = {key: label for _floor, key, label in FORM_ZONES}


# Minimal monoline nav icons (inner <path>/<rect> markup only — wrapped in a
# shared <svg> shell by nav_icon() below), one per sidebar item.
NAV_ICON_PATHS = {
    "home": '<path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/>',
    "fitness": '<path pathLength="1" d="M3 12h4l1.5-4L11 18l2-10 1.5 4H21"/>',
    "metrics": '<path d="M4 20V11"/><path d="M12 20V4"/><path d="M20 20v-7"/><path d="M2 20h20"/>',
    "totals": '<rect x="4" y="3" width="16" height="6" rx="1"/><rect x="4" y="11" width="16" height="4" rx="1"/><rect x="4" y="17" width="16" height="4" rx="1"/>',
    "calendar": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18"/><path d="M8 3v4"/><path d="M16 3v4"/>',
    "season": '<path d="M5 3v18"/><path d="M5 4h13l-3 4 3 4H5"/>',
    "activities": '<path d="M13 2 3 14h8l-1 8 10-12h-8z"/>',
    "records": '<path d="M6 4h12v3a6 6 0 0 1-12 0V4z"/><path d="M9 20h6"/><path d="M12 13v7"/>',
    "insights": '<path d="M9 18h6"/><path d="M10 21h4"/><path d="M12 3a6 6 0 0 0-3.5 10.9c.5.4.8 1 .8 1.6h5.4c0-.6.3-1.2.8-1.6A6 6 0 0 0 12 3z"/>',
    "fuel": '<path d="M6 2v8a2 2 0 0 0 4 0V2"/><path d="M8 10v12"/><path d="M17 2c-1.7 0-3 2-3 5s1.3 5 3 5v10"/>',
    "recovery": '<path d="M12 21s-7-4.35-9.5-8.5C.5 8.5 2.5 5 6 5c2 0 3.5 1.2 4.5 2.8C11.5 6.2 13 5 15 5c3.5 0 5.5 3.5 3.5 7.5C16 16.65 12 21 12 21z"/><path d="M3.5 12h3l1.5-2.5L10 15l1.5-5 1.2 2.5h4.3"/>',
    "coach": '<path d="M4 4h16v12H8l-4 4V4z"/>',
    "connections": '<path d="M9 15l6-6"/><path d="M7 12a4 4 0 0 1 0-6l2-2a4 4 0 0 1 6 6l-1 1"/><path d="M17 12a4 4 0 0 1 0 6l-2 2a4 4 0 0 1-6-6l1-1"/>',
    "compare": '<path d="M12 3v18"/><path d="M5 7L2 13a4 4 0 0 0 8 0L5 7z"/><path d="M19 7l-3 6a4 4 0 0 0 8 0l-3-6"/><path d="M5 7h14"/><path d="M9 21h6"/>',
    "rollstretch": '<rect x="3" y="14" width="18" height="6" rx="3"/><path d="M7 14v6"/><path d="M17 14v6"/><path d="M12 3c-2 2.2-2 4.8 0 7c2-2.2 2-4.8 0-7z"/>',
    "school": '<path d="M4 5.5A1.5 1.5 0 0 1 5.5 4H11v16H5.5A1.5 1.5 0 0 1 4 18.5z"/><path d="M20 5.5A1.5 1.5 0 0 0 18.5 4H13v16h5.5a1.5 1.5 0 0 0 1.5-1.5z"/><path d="M7 8h2M15 8h2M7 11h2M15 11h2"/>',
    "project": '<path d="M9 4h6v3H9z"/><path d="M15 5.5h2.5a1.5 1.5 0 0 1 1.5 1.5v13a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 5 20V7a1.5 1.5 0 0 1 1.5-1.5H9"/><path d="M8.5 13l2.2 2.2 4.8-4.7"/>',
    "more": '<circle cx="5" cy="12" r="1.6" fill="currentColor"/><circle cx="12" cy="12" r="1.6" fill="currentColor"/><circle cx="19" cy="12" r="1.6" fill="currentColor"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.6-1 1.7 1.7 0 0 0-.3-1.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.9.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.9V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
}


def nav_icon(key: str) -> str:
    return (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
        f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{NAV_ICON_PATHS[key]}</svg>'
    )


def form_zone(value: float) -> str:
    for floor, key, _label in FORM_ZONES:
        if value >= floor:
            return key
    return "high_risk"


def build_training_load(wellness_raw: dict, activities: list[dict]) -> dict:
    """Daily training load and the Fitness/Fatigue/Form curve — the same
    exponentially-weighted model intervals.icu and TrainingPeaks use (a
    Banister TRIMP-style daily load, 42-day EWMA "Fitness", 7-day EWMA
    "Fatigue", Fitness-minus-Fatigue "Form"). There's no power meter here, so
    the load signal is heart rate: each activity's HRR (heart-rate reserve)
    fraction from the athlete's own observed resting/max HR — real values
    Garmin already recorded for this athlete, never an invented age-based
    max HR.
    """
    hr_max = 0.0
    for w in wellness_raw.values():
        mhr = dig(w.get("raw") or {}, ("user_summary", "maxHeartRate"))
        if isinstance(mhr, (int, float)) and mhr > hr_max:
            hr_max = mhr
    for a in activities:
        ahr = a.get("averageHR")
        if isinstance(ahr, (int, float)) and ahr > hr_max:
            hr_max = ahr

    if not activities or not hr_max:
        return {"hr_max": hr_max, "series": []}

    known_rhr = [
        dig(w.get("raw") or {}, ("user_summary", "restingHeartRate"))
        for w in wellness_raw.values()
    ]
    known_rhr = [v for v in known_rhr if isinstance(v, (int, float))]
    fallback_rhr = sum(known_rhr) / len(known_rhr) if known_rhr else 50.0

    def rhr_for(d: str) -> float:
        w = wellness_raw.get(d)
        if w:
            v = dig(w.get("raw") or {}, ("user_summary", "restingHeartRate"))
            if isinstance(v, (int, float)):
                return v
        return fallback_rhr

    daily_load: dict[str, float] = {}
    for a in activities:
        d = (a.get("startTimeLocal") or "")[:10]
        avg_hr = a.get("averageHR")
        dur_min = (a.get("duration") or 0) / 60
        if not d or not isinstance(avg_hr, (int, float)) or dur_min <= 0:
            continue
        rhr = rhr_for(d)
        if hr_max <= rhr:
            continue
        hrr = max(0.0, min(1.0, (avg_hr - rhr) / (hr_max - rhr)))
        # Banister TRIMP, male exponential weighting (0.64 * e^(1.92x)) —
        # the athlete's sex per their own settings elsewhere in this project.
        trimp = dur_min * hrr * 0.64 * math.exp(1.92 * hrr)
        daily_load[d] = daily_load.get(d, 0.0) + trimp

    if not daily_load:
        return {"hr_max": hr_max, "series": []}

    start = date.fromisoformat(min(daily_load))
    end = date.today()
    fitness = 0.0
    fatigue = 0.0
    fitness_decay = 1 - math.exp(-1 / 42)
    fatigue_decay = 1 - math.exp(-1 / 7)
    series = []
    d = start
    while d <= end:
        iso = d.isoformat()
        load = daily_load.get(iso, 0.0)
        fitness += (load - fitness) * fitness_decay
        fatigue += (load - fatigue) * fatigue_decay
        form = fitness - fatigue
        series.append({
            "date": iso,
            "load": round(load, 1),
            "fitness": round(fitness, 1),
            "fatigue": round(fatigue, 1),
            "form": round(form, 1),
            "zone": form_zone(form),
        })
        d += timedelta(days=1)

    return {"hr_max": round(hr_max), "series": series}


# --- Narrative insights: a handful of auto-generated "why" sentences for --
# the Home page, each gated on a real, thresholded signal in the data
# already computed above (sleep, training load, form) — not always-on
# commentary. No insight qualifying means the section renders nothing,
# same honesty rule as every other "not enough data yet" spot in this app.
SLEEP_TARGET_HOURS = 8.5  # AASM guidance for a 13-18yo is 8-10h; this is the floor, not a personal target


def sleep_debt_insight(wellness_by_date: dict, recent_dates: list[str]) -> dict | None:
    window = recent_dates[-7:]
    secs = [wellness_by_date[d].get("sleep_total_secs") for d in window]
    secs = [s for s in secs if isinstance(s, (int, float))]
    if len(secs) < 4:
        return None
    target_secs = SLEEP_TARGET_HOURS * 3600
    debt_secs = sum(max(0.0, target_secs - s) for s in secs)
    if debt_secs < 3600:
        return None
    avg_h = (sum(secs) / len(secs)) / 3600
    debt_h, debt_m = divmod(int(round(debt_secs / 60)), 60)
    debt_str = f"{debt_h}h{debt_m:02d}m" if debt_h else f"{debt_m}m"
    return {
        "status": "warning",
        "lead": f"You're carrying {debt_str} of sleep debt",
        "body": (
            f"Across your last {len(secs)} logged nights you've averaged {avg_h:.1f}h against an "
            f"{SLEEP_TARGET_HOURS:g}h floor — the typical recommendation for a teenage endurance athlete."
        ),
        "lead_zh": f"你累積了 {debt_h} 小時 {debt_m:02d} 分的睡眠負債" if debt_h else f"你累積了 {debt_m} 分鐘的睡眠負債",
        "body_zh": (f"最近 {len(secs)} 晚平均只睡 {avg_h:.1f} 小時，低於 {SLEEP_TARGET_HOURS:g} 小時的底線"
                    f"（這是青少年耐力運動員常見的建議睡眠量）。"),
    }


def hard_recovery_insight(load_series: list[dict], window_days: int = 14) -> dict | None:
    window = [d for d in load_series[-window_days:] if d["load"] > 0]
    if len(window) < 6:
        return None
    loads_sorted = sorted(d["load"] for d in window)
    threshold = loads_sorted[int(len(loads_sorted) * 0.75)]
    if threshold <= 0:
        return None
    hits = [d for d in window if d["load"] >= threshold and d["zone"] in ("grey", "high_risk")]
    if len(hits) < 2:
        return None
    worst_key = "high_risk" if any(h["zone"] == "high_risk" for h in hits) else "grey"
    zone_label = FORM_ZONE_LABEL[worst_key].lower()
    return {
        "status": "serious" if worst_key == "high_risk" else "warning",
        "lead": f"{len(hits)} hard days on a tired body lately",
        "body": (
            f"{len(hits)} times in the last {window_days} days you trained hard — near the top of your "
            f"own recent training-load range — on a day your form was already in the {zone_label}. That's "
            f"the pattern that turns a good block into an overreached one."
        ),
        "lead_zh": f"最近有 {len(hits)} 天在疲勞狀態下練得很硬",
        "body_zh": (f"過去 {window_days} 天裡，有 {len(hits)} 次在狀態已經處於"
                    f"「{ {'grey': '灰色地帶', 'high_risk': '高風險'}[worst_key] }」時，仍做了接近你近期最高負荷的訓練。"
                    f"這種模式容易讓一段好的訓練期變成過度訓練。"),
    }


def good_form_insight(load_series: list[dict], window_days: int = 14) -> dict | None:
    window = load_series[-window_days:]
    if len(window) < 7:
        return None
    good_days = sum(1 for d in window if d["zone"] in ("optimal", "fresh"))
    if good_days < len(window) * 0.5:
        return None
    return {
        "status": "good",
        "lead": f"{good_days} of your last {len(window)} days in good form",
        "body": "Fitness building, fatigue under control — a reasonable window to push a key session if one's on the plan.",
        "lead_zh": f"最近 {len(window)} 天中有 {good_days} 天狀態良好",
        "body_zh": "體能在累積、疲勞在控制範圍內 — 如果計畫中有關鍵課表，現在是適合衝一下的時機。",
    }


def narrative_insights_html(insights: list[dict]) -> str:
    if not insights:
        return ""
    cards = "".join(
        f'<div class="narrative-insight" style="--insight-color:{STATUS.get(ins["status"], STATUS["unknown"])}">'
        f'<div class="narrative-insight-lead">{tz(ins["lead"], ins.get("lead_zh") or ins["lead"])}</div>'
        f'<div class="narrative-insight-body">{tz(ins["body"], ins.get("body_zh") or ins["body"])}</div>'
        f'</div>'
        for ins in insights
    )
    return f'<div class="narrative-insights">{cards}</div>'


def build_weekly_review(wellness_by_date: dict, activities: list[dict]) -> dict:
    """Rolls up training + readiness for the current Mon-Sun week vs. the
    week before, from real synced Garmin data. Nutrition/water adherence and
    next-race status are computed client-side (JS) instead — that data lives
    in the browser's localStorage/db, never in this sync data, so this
    script can't see it at build time.
    """
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    week_dates = [(monday + timedelta(days=i)).isoformat() for i in range(7)]
    prev_monday = monday - timedelta(days=7)
    prev_week_dates = [(prev_monday + timedelta(days=i)).isoformat() for i in range(7)]

    def week_stats(dates):
        acts = [a for a in activities if (a.get("startTimeLocal") or "")[:10] in dates]
        scores = [
            wellness_by_date[d]["tr_score"] for d in dates
            if d in wellness_by_date and wellness_by_date[d].get("tr_score") is not None
        ]
        return {
            "ride_count": len(acts),
            "total_hours": sum((a.get("duration") or 0) for a in acts) / 3600,
            "total_km": sum((a.get("distance") or 0) for a in acts) / 1000,
            "avg_readiness": (sum(scores) / len(scores)) if scores else None,
        }

    this_week = week_stats(week_dates)
    last_week = week_stats(prev_week_dates)

    hours_delta = (
        this_week["total_hours"] - last_week["total_hours"]
        if this_week["ride_count"] or last_week["ride_count"] else None
    )
    readiness_delta = (
        this_week["avg_readiness"] - last_week["avg_readiness"]
        if this_week["avg_readiness"] is not None and last_week["avg_readiness"] is not None
        else None
    )

    if this_week["ride_count"]:
        headline = (
            f"{this_week['ride_count']} session{'s' if this_week['ride_count'] != 1 else ''}, "
            f"{this_week['total_hours']:.1f}h, {this_week['total_km']:.0f}km so far this week"
        )
        headline_zh = (
            f"本週目前 {this_week['ride_count']} 次訓練，{this_week['total_hours']:.1f} 小時、"
            f"{this_week['total_km']:.0f} 公里"
        )
        if this_week["avg_readiness"] is not None:
            headline += f" — averaging {this_week['avg_readiness']:.0f}/100 readiness"
            headline_zh += f" — 平均訓練準備度 {this_week['avg_readiness']:.0f}/100"
            if readiness_delta is not None and abs(readiness_delta) >= 1:
                sign = "+" if readiness_delta > 0 else ""
                headline += f" ({sign}{readiness_delta:.0f} vs last week)"
                headline_zh += f"（比上週 {sign}{readiness_delta:.0f}）"
        headline += "."
        headline_zh += "。"
    else:
        headline = "No sessions logged yet this week."
        headline_zh = "本週還沒有訓練紀錄。"

    return {
        "week_start": week_dates[0],
        "week_end": week_dates[-1],
        "week_dates": week_dates,
        "this_week": this_week,
        "last_week": last_week,
        "hours_delta": hours_delta,
        "readiness_delta": readiness_delta,
        "headline": headline,
        "headline_zh": headline_zh,
    }


def build_athlete_context(
    wellness_by_date: dict, recent_dates: list, activities: list, insights: list,
    nutrition: dict | None = None, weight_kg=None,
) -> str:
    """A compact, plain-text briefing embedded in the page for the in-artifact
    coach chat (the `sample` capability). This is the ONLY data Claude sees
    when answering — no live fetch, no other tools — so it has to carry
    everything relevant, in a form small enough to fit the prompt budget.
    """
    lines = [
        "You are this athlete's AI training coach. Below is their real data, "
        "synced read-only from Garmin Connect, plus body-weight-scaled "
        "nutrition targets from a cited adolescent-triathlete nutrition "
        "literature review the athlete provided. Answer like a coach texting "
        "back: direct, specific, cite real numbers from this data when "
        "relevant (including nutrition questions — you have real targets "
        "below, use them). If something isn't covered by this data, say so "
        "plainly instead of guessing. Keep answers short unless asked for "
        "detail. Never suggest caffeine or unverified supplements for this "
        "athlete; flag energy-availability/RED-S risk if training volume "
        "looks high relative to how much they're eating.",
        "",
        "DAILY WELLNESS:",
    ]
    for d in recent_dates:
        s = wellness_by_date[d]
        parts = []
        if s.get("tr_score") is not None:
            parts.append(f"readiness {s['tr_score']} ({s.get('tr_level', '?')})")
        if s.get("sleep_score") is not None:
            parts.append(f"sleep {s['sleep_score']} ({s.get('sleep_quality', '?')})")
        if s.get("hrv_last_night") is not None:
            parts.append(f"HRV {s['hrv_last_night']}ms")
        if s.get("resting_hr") is not None:
            parts.append(f"RHR {s['resting_hr']:.0f}bpm")
        if s.get("bb_low") is not None:
            parts.append(f"body battery {s['bb_low']}-{s['bb_high']}")
        if s.get("stress_avg") is not None:
            parts.append(f"stress avg {s['stress_avg']}/peak {s.get('stress_peak', '?')}")
        if s.get("steps") is not None:
            parts.append(f"{s['steps']:,} steps")
        lines.append(f"  {d}: " + ", ".join(parts))

    lines.append("")
    lines.append("RECENT ACTIVITIES:")
    for a in activities[:15]:
        name = a.get("activityName", "Activity")
        atype = (a.get("activityType") or {}).get("typeKey", "")
        start = (a.get("startTimeLocal") or "")[:16].replace("T", " ")
        dur = fmt_seconds(a.get("duration")) or "?"
        dist = a.get("distance")
        dist_txt = f"{dist / 1000:.1f}km" if isinstance(dist, (int, float)) else "?"
        hr = a.get("averageHR")
        hr_txt = f", avg HR {hr:.0f}bpm" if isinstance(hr, (int, float)) else ""
        ride = classify_ride(a, sport_group(a))
        lines.append(f"  {start} — {name} ({atype}): {dur}, {dist_txt}{hr_txt} — [{ride['label']}] {ride.get('reason', '')}")

    if insights:
        lines.append("")
        lines.append("ALREADY-COMPUTED OBSERVATIONS (you can reference these directly):")
        for i in insights:
            lines.append(f"  - {i['headline']}: {i['body']}")

    if nutrition:
        lines.append("")
        lines.append(f"NUTRITION (athlete weight: {weight_kg}kg):")
        lines.append(f"  Today's training band: {nutrition['band_label']}")
        c_lo, c_hi = nutrition["carb_range_gkg"]
        p_lo, p_hi = nutrition["protein_range_gkg"]
        if nutrition.get("has_weight"):
            g_lo, g_hi = nutrition["carb_grams"]
            pg_lo, pg_hi = nutrition["protein_grams"]
            lines.append(f"  Carb target today: {c_lo}-{c_hi} g/kg = {g_lo}-{g_hi}g total")
            lines.append(f"  Protein target today: {p_lo}-{p_hi} g/kg = {pg_lo}-{pg_hi}g total, in 20-40g servings")
            if nutrition.get("has_activity_today"):
                r_lo, r_hi = nutrition["refuel_grams"]
                lines.append(
                    f"  Post-workout (has trained today): Rehydrate ~150% of weight lost; "
                    f"Refuel {r_lo}-{r_hi}g fast carbs within 30 min (repeat q2h if training again); "
                    f"Repair with 20-40g protein"
                )
        lines.append(
            "  Source guidance also covers: pre-race meal timing (3-4h before, "
            "low-fat/fiber complex carbs), in-race carbs ~1.0-1.2 g/kg/hr, hydration "
            "~1.0-1.5L/hr for teens with 300-600mg sodium/L, glycogen-loading taper "
            "1-2 days pre-race. Ask if relevant."
        )
        lines.append("  Safety: " + " | ".join(note for note, _ in NUTRITION_SAFETY_NOTES))

    return "\n".join(lines)


FOOD_SLEEP_NOTE = (
    "Matches what you logged each evening with that night's Garmin sleep score. Late food means anything logged as Late night, or within 2 hours of falling asleep. Caffeine means coffee, tea, cola or energy drinks after 2 pm. It's a pattern, not proof: a stressful day can cause both."
)

def _median(vals):
    vals = sorted(v for v in vals if isinstance(v, (int, float)))
    if not vals:
        return None
    mid = len(vals) // 2
    return vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2


def energy_budgets(wellness_raw: dict) -> tuple[dict, dict | None]:
    """Per-day calorie burn straight from Garmin (resting + active). The
    newest day is usually still in progress — Garmin prorates its resting
    burn by the clock — so that day is projected to a full day: the full
    resting burn plus active-so-far plus the usual share of active burn for
    the hours still to come. Returns ({date: budget}, typical day)."""
    days = {}
    for d, w in sorted(wellness_raw.items()):
        us = (w.get("raw") or {}).get("user_summary") or {}
        bmr, active, total = us.get("bmrKilocalories"), us.get("activeKilocalories"), us.get("totalKilocalories")
        if isinstance(bmr, (int, float)) and bmr > 0:
            days[d] = (float(bmr), float(active or 0), float(total or bmr + (active or 0)))
    if not days:
        return {}, None
    dates = sorted(days)
    complete = dates[:-1][-14:]
    bmr_full = _median([days[d][0] for d in complete]) or days[dates[-1]][0]
    active_typ = _median([days[d][1] for d in complete]) or 0
    out = {}
    for d in dates:
        bmr, active, total = days[d]
        rec = {"burn": round(total), "bmr": round(bmr), "active": round(active), "partial": False}
        if d == dates[-1] and bmr < bmr_full * 0.97:
            elapsed = bmr / bmr_full
            active_proj = active + active_typ * (1 - elapsed)
            rec = {
                "burn": round(bmr_full + active_proj), "bmr": round(bmr_full),
                "active": round(active_proj), "partial": True, "so_far": round(total),
            }
        out[d] = rec
    return out, {"burn": round(bmr_full + active_typ), "bmr": round(bmr_full), "active": round(active_typ)}


def sleep_nights(wellness_raw: dict) -> list[dict]:
    """When each night's sleep started (minutes after midnight of the
    evening it began, so 00:30 reads as 1470) and its Garmin sleep score,
    keyed by that evening's date — the day whose food could affect it."""
    out = []
    for d, w in sorted(wellness_raw.items()):
        dto = ((w.get("raw") or {}).get("sleep") or {}).get("dailySleepDTO") or {}
        ts = dto.get("sleepStartTimestampLocal")
        score = dig(dto, ("sleepScores", "overall", "value"))
        if not isinstance(ts, (int, float)) or not isinstance(score, (int, float)):
            continue
        # Garmin's "local" epoch is local wall-clock time written as if UTC.
        start = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).replace(tzinfo=None)
        evening = start.date() if start.hour >= 12 else start.date() - timedelta(days=1)
        mins = int((start - datetime.combine(evening, datetime.min.time())).total_seconds() // 60)
        out.append({"night": evening.isoformat(), "start": mins, "score": round(score),
                    "secs": dto.get("sleepTimeSeconds")})
    return out


# Burke et al. (2011) daily carbohydrate ranges by training volume — the
# Personal Project's target formula (success criterion 3). Kept separate
# from build_nutrition_plan() so the Fuel page stays exactly as it was.
PROJECT_CARB_BANDS = [
    # (max hours, g/kg low, g/kg high, label)
    (0.0, 3, 5, "Rest / light day"),
    (1.2, 5, 7, "Moderate (about 1 h)"),
    (4.0, 6, 10, "High (1-3 h, moderate-high intensity)"),
    (None, 8, 12, "Very high (4-5 h or more)"),
]


def project_days(activities: list[dict], load_series: list[dict], weight_kg, days: int = 120) -> list[dict]:
    """One row per day for the Project page: training time, the HR-based
    training load already used on the Fitness page, and the day's carb
    target with its working written out so it can be checked by hand."""
    load_by_date = {r["date"]: r["load"] for r in load_series}
    acts_by_date: dict[str, list] = {}
    for a in activities:
        d = (a.get("startTimeLocal") or "")[:10]
        if d:
            acts_by_date.setdefault(d, []).append(a)
    end = date.today() + timedelta(days=1)
    out = []
    for i in range(days, -1, -1):
        d = (end - timedelta(days=i)).isoformat()
        acts = acts_by_date.get(d, [])
        hours = sum((a.get("duration") or 0) for a in acts) / 3600
        for max_h, lo, hi, label in PROJECT_CARB_BANDS:
            if max_h is None or hours <= max_h:
                break
        row = {
            "date": d, "hours": round(hours, 2), "load": round(load_by_date.get(d, 0.0)),
            "gkg": [lo, hi], "band": label,
            "acts": [
                {"name": a.get("activityName") or "Activity",
                 "type": (a.get("activityType") or {}).get("typeKey", ""),
                 "mins": round((a.get("duration") or 0) / 60)}
                for a in sorted(acts, key=lambda a: a.get("startTimeLocal") or "")
            ],
        }
        if weight_kg:
            row["target"] = [round(lo * weight_kg), round(hi * weight_kg)]
        out.append(row)
    return out


def demo_page(html_out: str, span_txt: str, food_seed: dict | None = None) -> str:
    """Turn the rendered dashboard into the public demo: drop the personal
    pages, relabel the header and footer, and add the "meet Alex" banner.
    food_seed: Alex's made-up food log (see demo_data.food_seed), written
    into the visitor's browser so the Fuel page has something to show."""
    for page in DEMO_HIDDEN_PAGES:
        html_out = re.sub(rf'\n  <section class="page" id="page-{page}" hidden>.*?\n  </section>\n', "\n", html_out, flags=re.S)
    html_out = re.sub(r'<div class="subtitle">Synced from Garmin Connect[^<]*</div>',
                      f'<div class="subtitle">{tz("Demo athlete · simulated data · " + span_txt, "示範運動員 · 模擬數據 · " + span_txt)}</div>',
                      html_out, count=1)
    # Language switch at the top of every page: the demo is shown to people
    # who read English or Chinese first.
    switch = ('<div class="lang-switch" role="group" aria-label="Language">'
              '<button type="button" class="lang-btn" data-lang="en">EN</button>'
              '<button type="button" class="lang-btn" data-lang="zh-Hant">中文</button></div>')
    html_out = html_out.replace('<div class="head-row">\n    <div>', '<div class="head-row">\n    ' + switch + '\n    <div>', 1)
    cta = (f'<a class="demo-cta" href="{esc(DEMO_CTA_URL)}" target="_blank" rel="noopener">{t("demo_cta", "Try the beta")} →</a>'
           f'<span class="demo-cta-note">{t("demo_cta_note", I18N["demo_cta_note"]["en"])}</span>'
           if DEMO_CTA_URL else f'<span class="demo-soon">{t("demo_soon", "Beta coming soon")}</span>')
    banner = (
        '<div class="card demo-banner">'
        f'<div class="demo-banner-head"><span class="demo-badge">{t("demo_badge", "Demo")}</span>'
        f'<b>{t("demo_title", "Meet Alex, a made-up athlete")}</b></div>'
        f'<p>{t("demo_text", I18N["demo_text"]["en"])}</p>{cta}</div>'
    )
    html_out = html_out.replace('<section class="page" id="page-home">', '<section class="page" id="page-home">\n  ' + banner, 1)
    html_out = re.sub(r'<footer>.*?</footer>', f'<footer>{t("demo_footer", I18N["demo_footer"]["en"])}</footer>', html_out, count=1, flags=re.S)
    css = (
        "<style>\n"
        ".demo-banner { margin-bottom: 22px; display: flex; flex-direction: column; gap: 8px; }\n"
        ".demo-banner-head { display: flex; align-items: center; gap: 10px; font-family: var(--font-display); font-size: 17px; }\n"
        ".demo-badge { font-size: 11px; font-weight: 750; letter-spacing: .05em; text-transform: uppercase; padding: 3px 9px; border-radius: 999px;"
        " background: color-mix(in srgb, var(--accent) 16%, transparent); color: var(--accent); }\n"
        ".demo-banner p { margin: 0; font-size: 14px; line-height: 1.5; color: var(--text-secondary); }\n"
        ".demo-cta { align-self: flex-start; margin-top: 4px; font-weight: 650; font-size: 15px; text-decoration: none; padding: 10px 18px;"
        " border-radius: 999px; background: var(--accent); color: var(--on-accent); }\n"
        ".demo-cta-note { font-size: 12.5px; color: var(--text-secondary); }\n"
        ".demo-soon { align-self: flex-start; font-size: 13px; font-weight: 650; color: var(--accent); }\n"
        ".head-row { flex-wrap: wrap-reverse; }\n"
        ".lang-switch { order: 2; flex: none; display: inline-flex; gap: 2px; padding: 3px; border-radius: 999px; background: var(--fill); }\n"
        ".lang-switch .lang-btn { font: inherit; font-size: 13.5px; font-weight: 650; padding: 6px 14px; border-radius: 999px; border: 0;"
        " background: transparent; color: var(--text-secondary); cursor: pointer; }\n"
        ".lang-switch .lang-btn.active { background: var(--accent); color: var(--on-accent); box-shadow: none; font-weight: 700; }\n"
        "</style>\n</head>"
    )
    html_out = html_out.replace("<title>Endural</title>", "<title>Endural Demo</title>", 1)
    if food_seed:
        # Runs before the page's own scripts read the food logs. Re-seeds once
        # per build (dates move with the demo) and never overwrites a day the
        # visitor has logged themselves (their saves drop the "demo" flag).
        seed = {"build": date.today().isoformat(), "days": food_seed}
        css = css.replace("</head>", (
            "<script>(function () {\n"
            "  var S = " + json.dumps(seed, ensure_ascii=False).replace("</", "<\\/") + ";\n"
            "  try {\n"
            "    if (localStorage.getItem('dawnpatrol-demo-seed') === S.build) return;\n"
            "    Object.keys(S.days).forEach(function (d) {\n"
            "      var k = 'dawnpatrol-foodlog-' + d, cur = null;\n"
            "      try { cur = JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { cur = null; }\n"
            "      var own = cur && !cur.demo && (Array.isArray(cur) ? cur.length : (cur.entries || []).length);\n"
            "      if (!own) localStorage.setItem(k, JSON.stringify({ entries: S.days[d].entries, water: S.days[d].water, demo: true }));\n"
            "    });\n"
            "    localStorage.setItem('dawnpatrol-demo-seed', S.build);\n"
            "  } catch (e) { /* storage blocked: the Fuel page just starts empty */ }\n"
            "})();</script>\n"
        ) + "</head>")
    return html_out.replace("</head>", css, 1)


_SPORT_FAMILY = {
    "cycling": "bike", "road_biking": "bike", "indoor_cycling": "bike", "virtual_ride": "bike",
    "mountain_biking": "bike", "gravel_cycling": "bike",
    "running": "run", "treadmill_running": "run", "trail_running": "run", "track_running": "run",
    "virtual_run": "run", "indoor_running": "run",
    "lap_swimming": "swim", "open_water_swimming": "swim",
}


def drop_duplicate_recordings(activities_raw: dict) -> dict:
    """One session recorded twice (e.g. ROUVY on the trainer and the watch
    at the same time) arrives as two activities and would count its load
    twice. Two activities are the same session when they are the same sport,
    start within 5 minutes of each other, last about as long, and both carry
    their own training load (multisport legs carry none, so a race's parts
    are never merged). The fuller recording is kept: power, then heart rate,
    then the trainer app's own record, then the longer one."""
    def start(a):
        s = str(a.get("startTimeLocal", "")).replace("T", " ")[:19]
        try:
            return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None

    def family(a):
        key = (a.get("activityType") or {}).get("typeKey", "")
        return _SPORT_FAMILY.get(key, key)

    def score(a):
        return ((a.get("avgPower") or 0) > 0, (a.get("averageHR") or 0) > 0,
                (a.get("activityType") or {}).get("typeKey") in ("virtual_ride", "virtual_run"),
                a.get("duration") or 0)

    items = [(k, a, start(a)) for k, a in activities_raw.items()]
    items = sorted([x for x in items if x[2]], key=lambda x: x[2]) + [x for x in items if not x[2]]
    dropped = set()
    for i, (ka, a, ta) in enumerate(items):
        if ka in dropped or not ta or not (a.get("activityTrainingLoad") or 0) > 0:
            continue
        for kb, b, tb in items[i + 1:]:
            if not tb or (tb - ta).total_seconds() > 300:
                break
            if kb in dropped or family(a) != family(b) or not (b.get("activityTrainingLoad") or 0) > 0:
                continue
            da, db = a.get("duration") or 0, b.get("duration") or 0
            if not da or not db or min(da, db) / max(da, db) < 0.6:
                continue
            loser = kb if score(a) >= score(b) else ka
            dropped.add(loser)
            if loser == ka:
                break
    return {k: a for k, a in activities_raw.items() if k not in dropped}


def main() -> None:
    data = load_data()
    wellness_raw = data.get("wellness", {})
    activities_raw = drop_duplicate_recordings(data.get("activities", {}))

    wellness_by_date = {
        d: summarize_wellness(w["raw"]) for d, w in sorted(wellness_raw.items())
    }
    ordered_dates = sorted(wellness_by_date.keys())
    recent_dates = ordered_dates[-14:]
    recent_dates_30 = ordered_dates[-30:]

    activities = sorted(
        activities_raw.values(), key=lambda a: a.get("startTimeLocal", ""), reverse=True
    )

    strava_elevation = load_strava_elevation()
    for a in activities:
        if a.get("elevationGain") is None:
            elev = strava_elevation.get(str(a.get("activityId")))
            if elev is not None:
                a["elevationGain"] = elev

    latest_date = ordered_dates[-1] if ordered_dates else None
    latest = wellness_by_date.get(latest_date, {}) if latest_date else {}

    # Which Garmin source is working (written by sync_garmin.py each run).
    try:
        api_status = json.loads((DATA_JSON.parent / "api_status.json").read_text())
    except (OSError, json.JSONDecodeError):
        api_status = {}
    official_state = api_status.get("official") or "not configured"
    api_status_txt = {
        "official": {"ok": "Working", "not configured": "Not set up"}.get(official_state, "Not working"),
        "login": {"ok": "Working", "unavailable": "Not working"}.get(api_status.get("login") or "", "–"),
    }
    served = api_status.get("sources") or {}
    via_official = sorted(k.replace("_", " ") for k, v in served.items() if v == "official")
    api_status_html = (
        f'<p class="muted" style="font-size:12px;line-height:1.5;margin-top:10px">'
        f'From the official API in the latest sync: {esc(", ".join(via_official))}, plus the activity list. '
        f'Training Readiness, sleep, stress, GPS maps and splits still come through the password login.</p>'
        if via_official else ""
    )
    api_alert_html = ""
    if official_state.startswith("key rejected"):
        api_alert_html = (
            '<div class="card" style="margin-bottom:14px;border:1px solid rgba(255,69,58,.45)">'
            '<b>Your Garmin API key stopped working.</b>'
            '<p class="muted" style="margin:6px 0 0;font-size:13px;line-height:1.5">It has probably expired or been deleted. '
            'Make a new one in Garmin Connect → Settings → Personal API, then replace the <code>GARMIN_API_KEY</code> '
            'secret in GitHub (repo Settings → Secrets and variables → Actions). The sync keeps running on the '
            'password login meanwhile.</p></div>'
        )

    profile = load_athlete_profile()
    weight_kg = profile.get("weight_kg")
    athlete_weight_phrase = f"{weight_kg}kg " if weight_kg else ""
    today_str = date.today().isoformat()
    todays_activities = [a for a in activities if (a.get("startTimeLocal") or "")[:10] == today_str]
    nutrition = build_nutrition_plan(weight_kg, todays_activities)

    # --- fitness / fatigue / form (PMC) ------------------------------------
    training_load = build_training_load(wellness_raw, activities)
    project_days_json = json.dumps(project_days(activities, training_load["series"], weight_kg))
    load_series = training_load["series"]
    latest_load = load_series[-1] if load_series else None

    narrative_insights = [
        ins for ins in (
            sleep_debt_insight(wellness_by_date, recent_dates),
            hard_recovery_insight(load_series),
            good_form_insight(load_series),
        ) if ins
    ][:3]
    insights_html = narrative_insights_html(narrative_insights)

    # --- best efforts (power curve, from a manual Strava pull) ------------
    strava_efforts = load_strava_best_efforts()
    power_curve = strava_efforts.get("power_curve") or []
    if power_curve:
        rows = "".join(
            f'<div class="effort-row"><span>{esc(p["label"])}</span>'
            f'<span>{p["watts"]:.0f}w</span>'
            f'<span>{(p["watts"] / weight_kg):.1f}</span></div>'
            if weight_kg else
            f'<div class="effort-row"><span>{esc(p["label"])}</span>'
            f'<span>{p["watts"]:.0f}w</span><span>–</span></div>'
            for p in power_curve
        )
        sources = ", ".join(
            f'{esc(a["name"])} ({esc(a["date"])})' for a in strava_efforts.get("source_activities", [])
        )
        effort_note_fallback = (
            "Your Garmin Edge does record real power (a power meter, not an estimate) — Garmin "
            "Connect’s sync API just doesn’t expose it, so it’s pulled from Strava "
            "instead, which keeps the full power stream from the same rides. This is a manual, "
            "occasional snapshot (not part of the automated hourly sync), built from real "
            "device-power rides only — days the power meter didn’t pair, Strava falls back "
            "to an estimate that carries no power curve, and those are excluded here. The best "
            "number in each row can come from a different ride."
        )
        effort_note_html = t("effort_note", effort_note_fallback)
        power_curve_detail = (
            '<div class="effort-table">'
            f'<div class="effort-head"><span>{t("effort_duration", "Duration")}</span>'
            f'<span>{t("effort_power", "Power")}</span><span>{t("effort_wkg", "W/kg")}</span></div>'
            f'{rows}</div>'
            f'<p class="muted" style="font-size:11px;margin-top:12px">{t("effort_source", "Based on rides:")} {esc(sources)}</p>'
            f'<p class="muted" style="font-size:11.5px;line-height:1.5;margin-top:10px">{effort_note_html}</p>'
        )
        # 20min is the closest thing to a sustainable-power headline; fall
        # back to the longest duration pulled if 20min wasn't in the curve.
        headline = next((p for p in power_curve if p.get("seconds") == 1200), power_curve[-1])
        headline_meta = f'{headline["watts"]:.0f}w @ {esc(headline["label"])}'
        power_curve_card = (
            '<details class="activity-card">'
            f'<summary><div class="activity-row">'
            f'<span class="activity-name">{t("h2_best_efforts", "Power curve")}</span>'
            f'<span class="activity-meta">{headline_meta}</span>'
            f'</div></summary>'
            f'<div class="stat-detail">{power_curve_detail}</div>'
            '</details>'
        )
    else:
        power_curve_card = ""

    # --- stat tiles ---------------------------------------------------
    def recent_trend(field, fmt=str, limit=7):
        rows = []
        for d in reversed(recent_dates):
            v = wellness_by_date[d].get(field)
            if v is not None:
                rows.append(f"<li><span>{esc(d)}</span><span>{esc(fmt(v))}</span></li>")
            if len(rows) >= limit:
                break
        return f'<ul class="trend-list">{"".join(rows)}</ul>' if rows else ""

    def recent_sparkline(field, fmt=lambda v: f"{v:.0f}"):
        points = [{"date": d, "value": wellness_by_date[d].get(field)} for d in recent_dates]
        chart = sparkline_svg(points, value_fmt=fmt)
        return f'<div class="stat-sparkline">{chart}</div>' if chart else ""

    def trend_delta(field, current, fmt=lambda v: f"{v:+.0f}"):
        """Signed delta vs. the trailing 7-day average (today excluded).
        Purely descriptive — arrow direction, no "good/bad" judgment baked
        in, since that reads differently per metric (a rise in RHR isn't
        the same story as a rise in steps).
        """
        hist = [
            wellness_by_date[d].get(field) for d in recent_dates[:-1]
            if wellness_by_date[d].get(field) is not None
        ][-7:]
        if not hist or current is None:
            return ""
        diff = current - (sum(hist) / len(hist))
        if abs(diff) < 0.5:
            return f'<span class="stat-delta">{t("delta_flat", "flat vs 7d avg")}</span>'
        arrow = "&#9650;" if diff > 0 else "&#9660;"
        return (
            f'<span class="stat-delta">{arrow} {esc(fmt(diff))} '
            f'{t("delta_vs_avg", "vs 7d avg")}</span>'
        )

    def stat_tile(label_html, value, sublabel_html=None, status=None, detail_html=None, delta_html=None,
                  trace=None):
        """label_html/sublabel_html: pre-built HTML (use t() for translatable
        text) since they carry <span data-i18n> markup, not raw strings.
        trace: optional (kind, color, bpm) for a live pixel-trace strip."""
        dot = (
            f'<span class="dot" style="background:{STATUS.get(status, STATUS["unknown"])};'
            f'--dot-color:{STATUS.get(status, STATUS["unknown"])}"></span>'
            if status else ""
        )
        sub = f'<div class="stat-sub">{sublabel_html}</div>' if sublabel_html else ""
        delta = delta_html or ""
        head = (
            f'<div class="stat-label">{dot}{label_html}</div><div class="stat-value">{esc(value)}</div>'
            f'{sub}{delta}'
        )
        cls = "stat-tile"
        if trace:
            kind, color, bpm = trace
            head += (f'<canvas class="tile-trace" data-trace="{kind}" data-bpm="{bpm or 60:.0f}" '
                     f'style="--trace-color:{color}" aria-hidden="true"></canvas>')
            cls += " has-trace"
        if detail_html:
            return f'<details class="{cls}"><summary>{head}</summary><div class="stat-detail">{detail_html}</div></details>'
        return f'<div class="{cls}">{head}</div>'

    def fitness_range_block(range_id: str, days: int) -> str:
        window = load_series[-days:] if load_series else []
        chart = pmc_chart(window) if window else ""
        empty = (
            '<p class="muted">Not enough synced history yet for this range.</p>' if not chart else ""
        )
        hidden_attr = "" if range_id == "42" else " hidden"
        return f'<div id="fitness-{range_id}"{hidden_attr}>{chart}{empty}</div>'

    fitness_ranges = [("14", 14), ("42", 42), ("90", 90)]
    fitness_range_blocks = "".join(fitness_range_block(rid, d) for rid, d in fitness_ranges)
    fitness_range_btns = "".join(
        f'<button type="button" class="chip-btn fitness-range-btn{" active" if rid == "42" else ""}" '
        f'data-range="{rid}">{rid}D</button>'
        for rid, _d in fitness_ranges
    )
    fitness_zone_legend = legend([
        (t_title("fitness_zone", key), FORM_ZONE_COLOR[key]) for _floor, key, _label in FORM_ZONES
    ])
    FITNESS_ZONE_STATUS = {
        "fresh": "good", "transition": "warning", "grey": "unknown",
        "optimal": "good", "high_risk": "critical",
    }
    if latest_load:
        fitness_numbers_html = (
            '<div class="stat-grid">'
            + stat_tile(t("fitness_fitness", "Fitness"), latest_load["fitness"])
            + stat_tile(t("fitness_fatigue", "Fatigue"), latest_load["fatigue"])
            + stat_tile(
                t("fitness_form", "Form"), latest_load["form"],
                t_title("fitness_zone", latest_load["zone"]),
                status=FITNESS_ZONE_STATUS.get(latest_load["zone"]),
            )
            + "</div>"
        )
    else:
        fitness_numbers_html = f'<p class="muted">{t("fitness_empty", "Not enough synced history yet — check back after a few more activities.")}</p>'

    # --- hero: today's readiness as an instrument gauge -------------------
    def radial_gauge(score, color, size=168, stroke=13):
        r = (size - stroke) / 2
        c = 2 * 3.14159265 * r
        frac = max(0, min(1, score / 100))
        dash = c * frac
        cx = cy = size / 2
        return (
            f'<svg viewBox="0 0 {size} {size}" width="{size}" height="{size}" class="hero-ring-svg">'
            f'<circle cx="{cx}" cy="{cy}" r="{r:.1f}" fill="none" stroke="var(--surface-2)" stroke-width="{stroke}" />'
            f'<circle cx="{cx}" cy="{cy}" r="{r:.1f}" fill="none" stroke="{color}" stroke-width="{stroke}" '
            f'stroke-linecap="round" stroke-dasharray="{dash:.1f} {c:.1f}" '
            f'transform="rotate(-90 {cx} {cy})" />'
            f'<text x="{cx}" y="{cy - 4}" text-anchor="middle" class="hero-number">{score}</text>'
            f'<text x="{cx}" y="{cy + 18}" text-anchor="middle" class="hero-max">/ 100</text>'
            f"</svg>"
        )

    def compute_verdict(tr_level, tr_score, trained_today):
        if trained_today:
            return "good", "verdict_already", "Already trained today — focus on refuel and rest for the next one."
        if tr_level == "POOR" or (tr_score is not None and tr_score < 30):
            return "critical", "verdict_rest", "Rest or an easy walk only — recovery signals are low."
        if tr_level == "LOW":
            return "serious", "verdict_easy", "Easy spin at most today — skip intervals."
        if tr_level == "MODERATE":
            return "warning", "verdict_moderate", "Good to train — moderate effort, see how the legs feel."
        if tr_level == "HIGH":
            return "good", "verdict_hard", "Green light — solid day for a hard session if it's on the plan."
        return None, None, ""

    hero_html = ""
    if latest.get("tr_score") is not None:
        tr_status = TR_LEVEL_STATUS.get(latest.get("tr_level"), "unknown")
        tr_color = STATUS.get(tr_status, STATUS["unknown"])
        tr_detail = "".join([
            f'<p>{feedback_html(latest.get("tr_feedback_short") or latest["tr_feedback"])}</p>'
            if (latest.get("tr_feedback_short") or latest.get("tr_feedback")) else "",
            recent_trend("tr_score", lambda v: f"{v}"),
        ])
        verdict_status, verdict_key, verdict_fallback = compute_verdict(
            latest.get("tr_level"), latest.get("tr_score"), bool(todays_activities)
        )
        verdict_color = STATUS.get(verdict_status, tr_color)
        verdict_html = (
            f'<div class="narrative-insight" style="--insight-color:{verdict_color};margin-top:10px">'
            f'<div class="narrative-insight-lead">{t(verdict_key, verdict_fallback)}</div></div>'
            if verdict_key else ""
        )
        hero_html = f'''<details class="hero" style="--hero-color:{tr_color}">
  <summary>
    <canvas class="hero-ecg" aria-hidden="true"></canvas>
    <div class="hero-eyebrow">{t("hero_eyebrow", "Today’s readiness")}</div>
    <div class="hero-ring">{radial_gauge(latest["tr_score"], tr_color)}</div>
    <div class="hero-status">{t_title("level", latest.get("tr_level"))}</div>
    <div class="hero-hint">{t("hero_hint", "Tap for the 7-day trend & notes")}</div>
  </summary>
  <div class="hero-detail">{tr_detail}</div>
</details>
{verdict_html}'''
    elif latest_date:
        # Garmin works out today's readiness only after the watch has synced
        # last night's sleep, so early in the morning there's no score yet:
        # keep the ring in place (empty) instead of the section vanishing.
        prev = next(((d, wellness_by_date[d]) for d in reversed(ordered_dates[:-1])
                     if wellness_by_date[d].get("tr_score") is not None), None)
        prev_html = ""
        if prev:
            prev_color = STATUS.get(TR_LEVEL_STATUS.get(prev[1].get("tr_level"), "unknown"), STATUS["unknown"])
            prev_html = (f'<div class="hero-prev">{t("hero_pending_prev", "Last score")}: '
                         f'<b style="color:{prev_color}">{prev[1]["tr_score"]}</b> '
                         f'{t_title("level", prev[1].get("tr_level"))} · {esc(prev[0])}</div>')
        hero_html = f'''<div class="hero hero-pending" style="--hero-color:{STATUS["unknown"]}">
    <div class="hero-eyebrow">{t("hero_eyebrow", "Today’s readiness")}</div>
    <div class="hero-pending-ring" aria-hidden="true">–</div>
    <div class="hero-status">{t("hero_pending", "Waiting for Garmin")}</div>
    <div class="hero-hint">{t("hero_pending_hint", "Garmin works out today's readiness after your watch syncs last night's sleep, usually by mid-morning. Open Garmin Connect, then ask Claude to Sync.")}</div>
    {prev_html}
</div>'''

    tiles = []
    if latest.get("sleep_score") is not None:
        breakdown = "".join(
            f"<li><span>{t(key_, label)}</span><span>{fmt_seconds(latest[field]) or '–'}</span></li>"
            for label, key_, field in [
                ("Deep", "sleep_deep", "sleep_deep_secs"), ("Light", "sleep_light", "sleep_light_secs"),
                ("REM", "sleep_rem", "sleep_rem_secs"), ("Awake", "sleep_awake", "sleep_awake_secs"),
            ]
            if latest.get(field) is not None
        )
        sleep_detail = (
            (f'<ul class="trend-list">{breakdown}</ul>' if breakdown else "")
            + recent_sparkline("sleep_score")
            + recent_trend("sleep_score", lambda v: f"{v}")
        )
        tiles.append(stat_tile(
            t("stat_sleep", "Sleep score"), latest["sleep_score"], t_title("quality", latest.get("sleep_quality")),
            SLEEP_QUALITY_STATUS.get(latest.get("sleep_quality"), "unknown"), sleep_detail,
            delta_html=trend_delta("sleep_score", latest["sleep_score"]),
            trace=("breath", TRACE_SLEEP, None),
        ))
    if latest.get("hrv_last_night") is not None:
        tiles.append(stat_tile(
            t("stat_hrv", "Overnight HRV"), f"{latest['hrv_last_night']} ms", t_title("hrv", latest.get("hrv_status")),
            detail_html=recent_sparkline("hrv_last_night", lambda v: f"{v:.0f}ms") + recent_trend("hrv_last_night", lambda v: f"{v}ms"),
            delta_html=trend_delta("hrv_last_night", latest["hrv_last_night"], lambda v: f"{v:+.0f}ms"),
            trace=("hrv", TRACE_HEART, latest.get("resting_hr")),
        ))
    if latest.get("resting_hr") is not None:
        tiles.append(stat_tile(
            t("stat_rhr", "Resting heart rate"), f"{latest['resting_hr']:.0f} bpm",
            detail_html=recent_sparkline("resting_hr", lambda v: f"{v:.0f}bpm") + recent_trend("resting_hr", lambda v: f"{v:.0f}bpm"),
            delta_html=trend_delta("resting_hr", latest["resting_hr"], lambda v: f"{v:+.0f}bpm"),
            trace=("ecg", TRACE_HEART, latest["resting_hr"]),
        ))
    if latest.get("bb_high") is not None:
        bb_note = (
            '<p>' + tz(f'Charged +{latest["bb_charged"]}, drained -{latest["bb_drained"]} today.',
                       f'今日充電 +{latest["bb_charged"]}，消耗 -{latest["bb_drained"]}。') + '</p>'
            if latest.get("bb_charged") is not None else ""
        )
        bb_rows = []
        for d in reversed(recent_dates):
            s = wellness_by_date[d]
            if s.get("bb_low") is not None:
                bb_rows.append(f"<li><span>{esc(d)}</span><span>{s['bb_low']}–{s['bb_high']}</span></li>")
            if len(bb_rows) >= 7:
                break
        bb_trend = f'<ul class="trend-list">{"".join(bb_rows)}</ul>' if bb_rows else ""
        tiles.append(stat_tile(
            t("stat_bodybattery", "Body battery"), f"{latest['bb_low']}–{latest['bb_high']}",
            t("bb_sublabel", "low–high today"),
            detail_html=bb_note + bb_trend,
        ))
    if latest.get("steps") is not None:
        if isinstance(latest.get("steps_goal"), (int, float)):
            met = latest["steps"] >= latest["steps_goal"]
            short = latest["steps_goal"] - latest["steps"]
            goal_note = "<p>" + tz(
                f'Goal {latest["steps_goal"]:,} — ' + ("met" if met else f"{short:,} short") + ".",
                f'目標 {latest["steps_goal"]:,} 步 — ' + ("已達成" if met else f"還差 {short:,} 步") + "。",
            ) + "</p>"
        else:
            goal_note = ""
        tiles.append(stat_tile(
            t("stat_steps", "Steps"), f"{latest['steps']:,}",
            detail_html=goal_note + recent_sparkline("steps", lambda v: f"{v:,.0f}") + recent_trend("steps", lambda v: f"{v:,}"),
            delta_html=trend_delta("steps", latest["steps"], lambda v: f"{v:+,.0f}"),
        ))

    # --- charts ---------------------------------------------------------
    def tr_tooltip(d, s):
        bits = [f"{d}: readiness {s['tr_score']} ({s['tr_level'].title()})"]
        if s.get("tr_feedback_short") or s.get("tr_feedback"):
            bits.append(humanize_code(s.get("tr_feedback_short") or s["tr_feedback"]))
        if s.get("sleep_score") is not None:
            bits.append(f"sleep {s['sleep_score']} ({s.get('sleep_quality', '?').title()})")
        if s.get("hrv_last_night") is not None:
            bits.append(f"HRV {s['hrv_last_night']}ms")
        return " · ".join(bits)

    tr_points = [
        {
            "label": d[5:],
            "value": wellness_by_date[d]["tr_score"] or 0,
            "color": STATUS.get(TR_LEVEL_STATUS.get(wellness_by_date[d]["tr_level"]), STATUS["unknown"]),
            "tooltip": tr_tooltip(d, wellness_by_date[d]),
        }
        for d in recent_dates if wellness_by_date[d]["tr_score"] is not None
    ]
    tr_chart = bar_chart(tr_points) if tr_points else ""
    tr_legend = legend([
        (t_title("level", "HIGH"), STATUS["good"]), (t_title("level", "MODERATE"), STATUS["warning"]),
        (t_title("level", "LOW"), STATUS["serious"]), (t_title("level", "POOR"), STATUS["critical"]),
    ])

    vol_by_date: dict[str, float] = {}
    acts_by_date: dict[str, list] = {}
    for a in activities:
        d = (a.get("startTimeLocal") or "")[:10]
        if d:
            vol_by_date[d] = vol_by_date.get(d, 0) + (a.get("duration") or 0) / 3600
            acts_by_date.setdefault(d, []).append(a)

    def vol_tooltip(d):
        hrs = vol_by_date.get(d, 0)
        if not hrs:
            return f"{d}: no activity logged"
        names = ", ".join(
            f"{a.get('activityName', 'Activity')} ({(a.get('distance') or 0) / 1000:.0f}km)"
            for a in acts_by_date.get(d, [])
        )
        return f"{d}: {hrs:.1f}h — {names}"

    vol_points = [
        {"label": d[5:], "value": round(vol_by_date.get(d, 0), 2), "color": SERIES_BLUE, "tooltip": vol_tooltip(d)}
        for d in recent_dates
    ]
    vol_chart = bar_chart(vol_points, value_fmt=lambda v: f"{v:.1f}h" if v else "") if vol_points else ""

    # 30-day versions of the same two charts — same tooltip/color logic,
    # just a wider date window with sparser under-bar labels so 30 bars
    # don't collide in the same 640px width.
    tr_points_30 = [
        {
            "label": d[5:],
            "value": wellness_by_date[d]["tr_score"] or 0,
            "color": STATUS.get(TR_LEVEL_STATUS.get(wellness_by_date[d]["tr_level"]), STATUS["unknown"]),
            "tooltip": tr_tooltip(d, wellness_by_date[d]),
        }
        for d in recent_dates_30 if wellness_by_date[d]["tr_score"] is not None
    ]
    tr_chart_30 = bar_chart(tr_points_30, label_every=5) if tr_points_30 else ""
    vol_points_30 = [
        {"label": d[5:], "value": round(vol_by_date.get(d, 0), 2), "color": SERIES_BLUE, "tooltip": vol_tooltip(d)}
        for d in recent_dates_30
    ]
    vol_chart_30 = bar_chart(vol_points_30, value_fmt=lambda v: f"{v:.1f}h" if v else "", label_every=5) if vol_points_30 else ""

    # --- activities table -------------------------------------------------
    activity_details = load_activity_details()

    def activity_card(a):
        name = a.get("activityName", "Activity")
        atype = (a.get("activityType") or {}).get("typeKey", "")
        sport = sport_group(a)
        start = (a.get("startTimeLocal") or "")[:16].replace("T", " ")
        dur = fmt_seconds(a.get("duration")) or "–"
        dist = a.get("distance")
        if isinstance(dist, (int, float)):
            dist_txt = f"{dist:.0f} m" if sport == "swim" and dist < 1000 else f"{dist / 1000:.1f} km"
        else:
            dist_txt = "–"
        hr = a.get("averageHR")
        hr_txt = f"{hr:.0f} bpm" if isinstance(hr, (int, float)) else "–"

        ride = classify_ride(a, sport)
        ride_color = STATUS.get(RIDE_TYPE_STATUS.get(ride["label"]), STATUS["unknown"])
        dot = f'<span class="dot" style="background:{ride_color};--dot-color:{ride_color}"></span>'
        ride_label_html = t_title("ride", ride["label"])
        ride_reason_html = tz(ride.get("reason", ""), ride.get("reason_zh") or ride.get("reason", ""))

        detail_rows = [
            f'<li><span>{t("detail_activity_type", "Garmin activity type")}</span><span>{tz(atype, TYPEKEY_ZH.get(atype, atype))}</span></li>',
            f'<li><span>{t("detail_avg_hr", "Avg heart rate")}</span><span>{hr_txt}</span></li>',
        ]
        max_hr = a.get("maxHR")
        if isinstance(max_hr, (int, float)):
            detail_rows.append(f'<li><span>{t("detail_max_hr", "Max heart rate")}</span><span>{max_hr:.0f} bpm</span></li>')
        cal = a.get("calories")
        if isinstance(cal, (int, float)):
            detail_rows.append(f'<li><span>{t("detail_calories", "Calories")}</span><span>{cal:.0f}</span></li>')
        speed = a.get("averageSpeed")
        if isinstance(speed, (int, float)) and speed > 0:
            detail_rows.append(f'<li><span>{t("detail_avg_speed", "Avg speed")}</span><span>{speed:.2f} m/s</span></li>')
        effect = a.get("aerobicTrainingEffect")
        if isinstance(effect, (int, float)):
            detail_rows.append(f'<li><span>{t("detail_training_effect", "Aerobic training effect")}</span><span>{effect:.1f}</span></li>')
        elev = a.get("elevationGain")
        if isinstance(elev, (int, float)):
            detail_rows.append(f'<li><span>{t("detail_elevation", "Elevation gain")}</span><span>{elev:.0f} m</span></li>')
        det = activity_details.get(str(a.get("activityId")))
        thumb = ""
        if det:
            rich, thumb = activity_detail_html(a, det, sport)
            detail = f'<p class="act-type-note"><b>{ride_label_html}</b> — {ride_reason_html}</p>{rich}'
        else:
            detail = (
                f'<p><b>{ride_label_html}</b> — {ride_reason_html}</p>'
                f'<ul class="trend-list">{"".join(detail_rows)}</ul>'
            )

        thumb_cls = ' class="has-thumb"' if thumb else ""
        summary = (
            f'<summary{thumb_cls}><div class="activity-row"><span class="activity-name">{dot}{act_name(a)} '
            f'<span class="ride-type">{ride_label_html}</span></span>'
            f'<span class="activity-meta">{esc(start)} · {esc(dur)} · {esc(dist_txt)}</span></div>{thumb}</summary>'
        )
        cls = "activity-card act-rich" if det else "activity-card"
        return f'<details class="{cls}" data-start="{esc(start)}">{summary}<div class="stat-detail">{detail}</div></details>'

    activity_cards = "".join(activity_card(a) for a in activities[:10])

    def home_recent_activity_html() -> str:
        """Home: the last few sessions (transitions left out), linking to Activities."""
        recent = [a for a in activities
                  if (a.get("activityType") or {}).get("typeKey") not in ("transition_v2", "transition")][:4]
        if not recent:
            return ""
        rows = []
        for a in recent:
            sport = sport_group(a)
            ride = classify_ride(a, sport)
            color = STATUS.get(RIDE_TYPE_STATUS.get(ride["label"]), STATUS["unknown"])
            start = (a.get("startTimeLocal") or "")[:16].replace("T", " ")
            dist = a.get("distance")
            if isinstance(dist, (int, float)) and dist > 0:
                dist_txt = f"{dist:.0f} m" if sport == "swim" and dist < 1000 else f"{dist / 1000:.1f} km"
            else:
                dist_txt = ""
            hr = a.get("averageHR")
            hr_txt = f"{hr:.0f} bpm" if isinstance(hr, (int, float)) else ""
            meta = " · ".join(esc(x) for x in (start, fmt_seconds(a.get("duration")) or "", dist_txt, hr_txt) if x)
            load = a.get("activityTrainingLoad")
            load_html = (f'<span class="home-act-load">{load:.0f} {t("home_act_load", "load")}</span>'
                         if isinstance(load, (int, float)) and load > 0 else "")
            rows.append(
                f'<div class="home-act" data-start="{esc(start)}"><span class="dot" style="background:{color};--dot-color:{color}"></span>'
                f'<div class="grow"><div class="home-act-name">{act_name(a)} <span class="ride-type">{t_title("ride", ride["label"])}</span></div>'
                f'<div class="home-act-meta">{meta}</div></div>{load_html}</div>'
            )
        return (
            f'<h2>{t("h2_recent_activity", "Recent activity")}</h2>'
            f'<div class="card home-acts" id="home-acts">{"".join(rows)}'
            f'<button type="button" class="home-acts-all" data-goto="activities">{t("home_see_all_activities", "See all activities")}</button></div>'
        )

    home_recent_activity = home_recent_activity_html()

    # --- personal records, per sport: totals + a Strava-style Analysis --------
    # explorer (metric chips -> podium + trend-over-time chart + dated list)
    # instead of a flat "best value" tile, with the power curve folded in.
    sport_records = build_personal_records(activities)

    def sport_totals_html(totals: dict, sport: str) -> str:
        rows = [
            f'<li><span>{t("totals_distance", "Distance")}</span><span>{totals["distance_km"]:.0f} km</span></li>',
            f'<li><span>{t("totals_time", "Time")}</span><span>{totals["hours"]:.0f}h</span></li>',
        ]
        if sport != "swim":
            rows.append(f'<li><span>{t("totals_elevation", "Elevation")}</span><span>{totals["elevation_m"]:.0f} m</span></li>')
        rows.append(f'<li><span>{t("totals_activities", "Activities")}</span><span>{totals["count"]}</span></li>')
        return f'<ul class="trend-list">{"".join(rows)}</ul>'

    sport_sections = []
    for sport in ("bike", "run", "swim"):
        data = sport_records.get(sport)
        if not data:
            continue
        i18n_key, fallback = SPORT_LABEL_KEYS[sport]
        head_class = "subsection-head first" if not sport_sections else "subsection-head"
        section = [f'<div class="{head_class}">{t(i18n_key, fallback)}</div>']
        section.append(sport_totals_html(data["totals"], sport))
        cards = sport_record_cards(sport, activities)
        if sport == "bike" and power_curve_card:
            cards.append(power_curve_card)
        if cards:
            section.append(f'<div class="activity-list" style="margin-top:14px">{"".join(cards)}</div>')
        sport_sections.append("".join(section))
        if sport == "run":
            predictions_explorer = sport_explorer_html(
                "run", activities, metrics_by_sport=PREDICTION_METRICS,
                id_prefix="predict", first_label="Est",
            )
            if predictions_explorer:
                predictions_note_fallback = (
                    "A modeled estimate (Riegel’s formula: race time scales with distance to the "
                    "power of 1.06), projected from each real run onto 5K/10K — not a race result, "
                    "and not built from every run: a sprint has no business projecting a 10K, so "
                    "only runs within a sane distance range of the target are used. Best case shown "
                    "first; the trend line is your projected time improving (or not) as your "
                    "training data changes."
                )
                predictions_note_html = t("predictions_note", predictions_note_fallback)
                sport_sections.append(
                    f'<div class="subsection-head">{t("h2_predictions", "Performance predictions")}</div>'
                    f'{predictions_explorer}'
                    f'<p class="muted" style="font-size:11.5px;line-height:1.5;margin-top:12px">{predictions_note_html}</p>'
                )

    tri_predictions = build_triathlon_predictions(activities)
    tri_html = triathlon_predictions_html(tri_predictions)
    if tri_html:
        tri_note_html = t("tri_note", (
            "Same Riegel projection as the run predictions above, applied per leg — swim, bike, "
            "and run each pull from your best real effort within a sane distance range, with no "
            "allowance for pacing yourself across three disciplines back to back or the accumulated "
            "fatigue of racing them consecutively. Transitions are a flat estimate (not measured), "
            "since nothing in this sync logs T1/T2 splits. Treat this as a rough target, not a race plan."
        ))
        sport_sections.append(
            f'<div class="subsection-head">{t("h2_triathlon", "Triathlon predictor")}</div>'
            f'<div class="activity-list">{tri_html}</div>'
            f'<p class="muted" style="font-size:11.5px;line-height:1.5;margin-top:12px">{tri_note_html}</p>'
        )

    brick_days, brick_run_ids = detect_brick_days(activities)
    brick_html = brick_sessions_html(brick_days, standalone_run_pace(activities, brick_run_ids))
    if brick_html:
        brick_note_html = t("brick_note", (
            "A brick day: every bike leg immediately followed by a run within 45 minutes, on the "
            "same calendar day — real transition time where Garmin logged it as its own activity "
            "(a multi-sport file), otherwise the raw gap between the two. Repeat bike/run pairs on "
            "the same day (an interval-brick session) are combined into one row. The percentage "
            "compares that run's pace against your average pace across every standalone run not "
            "part of a brick — not a race-pace prediction, just how much slower (or faster) your "
            "legs are off the bike."
        ))
        sport_sections.append(
            f'<div class="subsection-head">{t("h2_bricks", "Brick sessions")}</div>'
            f'<div class="activity-list">{brick_html}</div>'
            f'<p class="muted" style="font-size:11.5px;line-height:1.5;margin-top:12px">{brick_note_html}</p>'
        )

    records_html = (
        "".join(sport_sections) if sport_sections
        else f'<p class="muted">{t("pr_empty", "Not enough activities synced yet — check back after a few more.")}</p>'
    )

    # --- totals: weekly/monthly volume by discipline + coarse intensity ------
    TOTALS_METRIC_FIELDS = {
        "distance": {"bike": "bike_km", "run": "run_km", "swim": "swim_km"},
        "time": {"bike": "bike_hr", "run": "run_hr", "swim": "swim_hr"},
        "elevation": {"bike": "bike_elev", "run": "run_elev", "swim": None},
    }
    TOTALS_VALUE_FMT = {
        "distance": lambda v: f"{v:.0f}km" if v else "",
        "time": lambda v: f"{v:.1f}h" if v else "",
        "elevation": lambda v: f"{v:.0f}m" if v else "",
    }

    def totals_categories(metric: str):
        cats = [
            ("bike", SPORT_COLORS["bike"], SPORT_PLAIN_LABEL["bike"]),
            ("run", SPORT_COLORS["run"], SPORT_PLAIN_LABEL["run"]),
        ]
        if metric != "elevation":
            cats.append(("swim", SPORT_COLORS["swim"], SPORT_PLAIN_LABEL["swim"]))
        return cats

    totals_vol_panels = []
    totals_intensity_panels = []
    for period, num in (("week", 12), ("month", 6)):
        buckets = build_totals_by_period(activities, period, num)
        for metric in ("distance", "time", "elevation"):
            fields = TOTALS_METRIC_FIELDS[metric]
            periods_data = [
                {
                    "label": b["label"],
                    "bike": b.get(fields["bike"], 0) if fields.get("bike") else 0,
                    "run": b.get(fields["run"], 0) if fields.get("run") else 0,
                    "swim": b.get(fields["swim"], 0) if fields.get("swim") else 0,
                }
                for b in buckets
            ]
            chart = (
                stacked_bar_chart(
                    periods_data, totals_categories(metric),
                    value_fmt=TOTALS_VALUE_FMT[metric], label_every=(2 if period == "week" else 1),
                )
                if buckets else ""
            )
            is_default = period == "week" and metric == "distance"
            totals_vol_panels.append(
                f'<div class="totals-vol-panel" id="totals-vol-{period}-{metric}"{"" if is_default else " hidden"}>'
                f'{chart or NO_DATA_HTML}</div>'
            )
        intensity_periods = [
            {"label": b["label"], "moderate": b["moderate_min"], "vigorous": b["vigorous_min"]}
            for b in buckets
        ]
        intensity_chart = (
            stacked_bar_chart(
                intensity_periods,
                [("moderate", INTENSITY_COLORS["moderate"], "Moderate"), ("vigorous", INTENSITY_COLORS["vigorous"], "Vigorous")],
                value_fmt=lambda v: f"{v:.0f}m" if v else "",
                label_every=(2 if period == "week" else 1),
            )
            if buckets else ""
        )
        totals_intensity_panels.append(
            f'<div class="totals-intensity-panel" id="totals-intensity-{period}"{"" if period == "week" else " hidden"}>'
            f'{intensity_chart or NO_DATA_HTML}</div>'
        )
    totals_vol_panels_html = "".join(totals_vol_panels)
    totals_intensity_panels_html = "".join(totals_intensity_panels)
    totals_sport_legend = legend([
        (t(*SPORT_LABEL_KEYS["bike"]), SPORT_COLORS["bike"]),
        (t(*SPORT_LABEL_KEYS["run"]), SPORT_COLORS["run"]),
        (t(*SPORT_LABEL_KEYS["swim"]), SPORT_COLORS["swim"]),
    ])
    intensity_legend = legend([
        (t("intensity_moderate", "Moderate"), INTENSITY_COLORS["moderate"]),
        (t("intensity_vigorous", "Vigorous"), INTENSITY_COLORS["vigorous"]),
    ])

    # --- calendar -----------------------------------------------------------
    # Per-date summary for the client-side month calendar: past/today cells
    # render from this (real synced data); future cells are computed in JS
    # from race dates stored in the artifact's `db` (not available at build
    # time — this script never sees that store). Capped to the last 180 days
    # so the embedded payload doesn't grow unbounded as the sync history does.
    calendar_dates = ordered_dates[-180:]
    calendar_days = {}
    for d in calendar_dates:
        w = wellness_by_date[d]
        day_activities = [a for a in activities if (a.get("startTimeLocal") or "")[:10] == d]
        ride_label = None
        if day_activities:
            longest = max(day_activities, key=lambda a: a.get("duration") or 0)
            ride_label = classify_ride(longest, sport_group(longest))["label"]
        calendar_days[d] = {
            "score": w.get("tr_score"),
            "level": w.get("tr_level"),
            "ride": ride_label,
        }
    calendar_days_json = json.dumps(calendar_days)
    ride_type_status_json = json.dumps(RIDE_TYPE_STATUS)
    status_colors_json = json.dumps(STATUS)
    season_weeks_json = json.dumps(build_season_weeks(activities))
    food_items_json = json.dumps([
        {
            "key": key, "i18nKey": i18n_key, "en": label, "carbs": c, "protein": p, "cal": cal,
            "fiber": fiber, "calcium": calcium, "iron": iron, "vitd": vitd,
        }
        for key, i18n_key, label, c, p, cal, fiber, calcium, iron, vitd in FOOD_ITEMS
    ])
    recent_cut = (date.today() - timedelta(days=3)).isoformat()
    rollstretch_html, rollstretch_css, rollstretch_js = rollstretch_page.render([
        {"date": (a.get("startTimeLocal") or "")[:10], "sport": sport_group(a), "mins": round((a.get("duration") or 0) / 60)}
        for a in activities if (a.get("startTimeLocal") or "")[:10] >= recent_cut
    ])
    if project_page is not None and "project" not in HIDDEN_PAGES:
        project_html, project_css, project_js = project_page.render(
            project_days_json, weight_kg,
            [{"name": label, "carbs": c, "protein": pr, "cal": cal} for _k, _i, label, c, pr, cal, *_rest in FOOD_ITEMS],
        )
    else:
        project_html = project_css = project_js = ""
    power_html, power_css, power_js = power_page.render(weight_kg)
    if school_page is not None and "school" not in HIDDEN_PAGES:
        school_html, school_home_html, ask_calendar_html, school_css, school_js = school_page.render()
    else:
        school_html = school_home_html = ask_calendar_html = school_css = school_js = ""
    body_parts_json = json.dumps([
        {"key": key, "i18nKey": i18n_key, "en": label} for key, i18n_key, label in BODY_PARTS
    ])
    strength_types_json = json.dumps([
        {"key": key, "i18nKey": i18n_key, "en": label} for key, i18n_key, label in STRENGTH_TYPES
    ])
    gear_types_json = json.dumps([
        {"key": key, "i18nKey": i18n_key, "en": label, "sport": sport, "yellowKm": thresh[0], "redKm": thresh[1]}
        for key, i18n_key, label, sport, thresh in GEAR_TYPES
    ])
    plan_session_types_json = json.dumps(PLAN_SESSION_TYPES)
    plan_session_colors_json = json.dumps(PLAN_SESSION_COLORS)

    # --- plan-vs-actual: which real sports were synced on each day, so the
    # training plan can show whether a planned session actually happened
    # without the athlete having to remember to check it off. Every synced
    # date, not just the last 14 days, since "this week" in the plan can
    # reach a few days into the current week even on a build from Monday.
    plan_actuals_by_date: dict[str, list[str]] = {}
    for a in activities:
        d = (a.get("startTimeLocal") or "")[:10]
        if not d:
            continue
        sport = sport_group(a)
        if sport == "other":
            continue
        plan_actuals_by_date.setdefault(d, []).append(sport)
    plan_actuals_json = json.dumps(plan_actuals_by_date)

    # --- today's readiness, exposed to client JS: the hero gauge already
    # renders this server-side as markup, but a couple of client features
    # (the readiness-aware plan warning, the "why am I tired" explainer)
    # need the raw numbers to reason about, not rendered HTML.
    today_readiness_json = json.dumps({
        "date": latest_date,
        "tr_score": latest.get("tr_score"),
        "tr_level": latest.get("tr_level"),
        "sleep_score": latest.get("sleep_score"),
    })

    # --- gear mileage: per-activity date/sport/distance so the gear tracker
    # can sum real synced km against whatever start date each gear item was
    # registered with, entirely client-side (gear items themselves live in
    # the artifact's db, not here — this is just the synced-distance feed).
    gear_activities = []
    for a in activities:
        d = (a.get("startTimeLocal") or "")[:10]
        sport = sport_group(a)
        dist = a.get("distance")
        if not d or sport not in ("bike", "run") or not isinstance(dist, (int, float)):
            continue
        gear_activities.append({"date": d, "sport": sport, "km": round(dist / 1000, 2)})
    gear_activities_json = json.dumps(gear_activities)

    # --- nutrition trend: real per-day carb targets (same band logic as ----
    # "today"'s target) for the last 7 days — the food log itself only lives
    # in the browser's localStorage, so this just hands the client each
    # day's real target band; it reads its own logged grams back out.
    nutrition_trend_days = recent_dates[-7:]
    acts_by_day_nutrition: dict[str, list] = {}
    for a in activities:
        d = (a.get("startTimeLocal") or "")[:10]
        if d in nutrition_trend_days:
            acts_by_day_nutrition.setdefault(d, []).append(a)
    nutrition_trend_targets = []
    for d in nutrition_trend_days:
        carb_lo, carb_hi, water_t = None, None, None
        if weight_kg:
            day_plan = build_nutrition_plan(weight_kg, acts_by_day_nutrition.get(d, []))
            carb_lo, carb_hi = day_plan["carb_grams"]
            water_t = round(35 * weight_kg + day_plan["total_hours_today"] * 1200)
        nutrition_trend_targets.append({
            "date": d, "carb_lo": carb_lo, "carb_hi": carb_hi, "water_target": water_t,
        })
    nutrition_trend_targets_json = json.dumps(nutrition_trend_targets)

    # --- backfill targets: the fuller per-day target bundle (carbs, ---------
    # protein, water, and real Garmin burn), for a longer 14-day window than
    # the trend chart above — lets "log for a previous day" show the real
    # target for THAT day instead of silently reusing today's.
    nutrition_backfill_days = recent_dates[-14:]
    acts_by_day_backfill: dict[str, list] = {}
    for a in activities:
        d = (a.get("startTimeLocal") or "")[:10]
        if d in nutrition_backfill_days:
            acts_by_day_backfill.setdefault(d, []).append(a)
    nutrition_day_bundles = []
    for d in nutrition_backfill_days:
        day_acts = acts_by_day_backfill.get(d, [])
        carb_lo = carb_hi = protein_lo = protein_hi = water_t = None
        if weight_kg:
            day_plan = build_nutrition_plan(weight_kg, day_acts)
            carb_lo, carb_hi = day_plan["carb_grams"]
            protein_lo, protein_hi = day_plan["protein_grams"]
            day_hours = day_plan["total_hours_today"]
            water_t = round(35 * weight_kg + day_hours * 1200)
        nutrition_day_bundles.append({
            "date": d,
            "carb_lo": carb_lo, "carb_hi": carb_hi,
            "protein_lo": protein_lo, "protein_hi": protein_hi,
            "water_target": water_t,
            "burned_kcal": None,
        })
    nutrition_day_bundles_json = json.dumps(nutrition_day_bundles)
    energy_by_date, energy_typical = energy_budgets(wellness_raw)
    for b in nutrition_day_bundles:
        b["burned_kcal"] = (energy_by_date.get(b["date"]) or {}).get("burn")
    energy_json = json.dumps({"days": energy_by_date, "typical": energy_typical})
    sleep_nights_json = json.dumps(sleep_nights(wellness_raw))
    demo_food = None
    if DEMO:
        import demo_data
        demo_food = demo_data.food_seed(nutrition_backfill_days, sleep_nights(wellness_raw), activities, FOOD_ITEMS)

    # --- insights ---------------------------------------------------------
    # Scoped to the same recent_dates window as the wellness data, not the
    # full synced activity history — otherwise "N rides in this window"
    # silently mixes a 14-day readiness lookback with months of rides.
    recent_activities = [a for a in activities if (a.get("startTimeLocal") or "")[:10] in recent_dates]
    insights = build_insights(
        {d: wellness_by_date[d] for d in recent_dates}, recent_activities
    )
    def insight_card(i):
        head = f'<summary><h3>{tz(i["headline"], i.get("headline_zh") or i["headline"])}</h3></summary>'
        body_p = f'<p>{tz(i["body"], i.get("body_zh") or i["body"])}</p>'
        rows = f'<ul class="trend-list">{i["detail"]}</ul>' if i.get("detail") else ""
        return f'<details class="insight">{head}<div class="stat-detail">{body_p}{rows}</div></details>'

    insight_html = "".join(insight_card(i) for i in insights) or (
        '<p class="muted">' + tz("Not enough of a pattern yet — check back after a few more days sync.",
                                 "目前還看不出明顯的趨勢 — 多同步幾天後再回來看看。") + '</p>'
    )

    # --- weekly review ------------------------------------------------------
    weekly = build_weekly_review(wellness_by_date, activities)
    weekly_dates_json = json.dumps(weekly["week_dates"])
    # Dates this week with a ride starting before 9am — the days a logged
    # breakfast would actually matter for pre-ride fueling. Cross-referenced
    # client-side against the (client-only) food log to flag a missed one.
    early_ride_dates = sorted({
        (a.get("startTimeLocal") or "")[:10]
        for a in activities
        if (a.get("startTimeLocal") or "")[:10] in weekly["week_dates"]
        and (a.get("startTimeLocal") or "")[11:13].isdigit()
        and int(a["startTimeLocal"][11:13]) < 9
    })
    early_ride_dates_json = json.dumps(early_ride_dates)

    def week_delta_html(diff, fmt=lambda v: f"{v:+.0f}"):
        if diff is None or abs(diff) < 0.5:
            return ""
        arrow = "&#9650;" if diff > 0 else "&#9660;"
        return f'<span class="stat-delta">{arrow} {esc(fmt(diff))} {t("weekly_vs_last", "vs last week")}</span>'

    weekly_rides_tile = stat_tile(
        t("weekly_rides", "Rides this week"),
        weekly["this_week"]["ride_count"],
        f'{weekly["this_week"]["total_hours"]:.1f}h · {weekly["this_week"]["total_km"]:.0f}km',
        delta_html=week_delta_html(weekly["hours_delta"], lambda v: f"{v:+.1f}h"),
    )
    weekly_readiness_tile = stat_tile(
        t("weekly_readiness", "Avg readiness"),
        f'{weekly["this_week"]["avg_readiness"]:.0f}' if weekly["this_week"]["avg_readiness"] is not None else "–",
        delta_html=week_delta_html(weekly["readiness_delta"]),
    )
    weekly_nutrition_tile = (
        f'<div class="stat-tile" id="weekly-nutrition-tile">'
        f'<div class="stat-label">{t("weekly_nutrition", "Nutrition logged")}</div>'
        f'<div class="stat-value">–</div></div>'
    )
    weekly_race_tile = (
        f'<div class="stat-tile" id="weekly-race-tile">'
        f'<div class="stat-label">{t("weekly_race", "Next race")}</div>'
        f'<div class="stat-value" style="font-size:15px">{t("weekly_no_race", "None scheduled")}</div></div>'
    )

    # --- nutrition -------------------------------------------------------
    CARB_BANDS_TABLE = (
        f'<ul class="trend-list"><li><span>{t("band_table_rest", "Rest / easy day")}</span><span>3–5 g/kg</span></li>'
        f'<li><span>{t("band_table_moderate", "Moderate (~1h)")}</span><span>5–7 g/kg</span></li>'
        f'<li><span>{t("band_table_high", "High-load (1h+ mod-high)")}</span><span>6–10 g/kg</span></li></ul>'
    )

    def detail_card(title_html, summary_p, detail_html):
        return (
            f'<details class="insight"><summary><h3>{title_html}</h3></summary>'
            f'<div class="stat-detail"><p>{summary_p}</p>{detail_html}</div></details>'
        )

    def food_log_html(n: dict) -> str:
        """A tap-not-type food log: not a real diet log, just fast enough
        that the athlete might actually use it. Always visible (not tucked
        in a collapsed <details> like the reference cards below) since a
        feature this low-friction defeats its own point if it's also hidden.
        """
        carb_target = n["carb_grams"][1] if n["has_weight"] else None
        protein_target = n["protein_grams"][1] if n["has_weight"] else None
        carb_target_txt = f' / {carb_target}g' if carb_target else ''
        protein_target_txt = f' / {protein_target}g' if protein_target else ''
        # Real numbers from Garmin (active + resting energy expenditure),
        # not an invented target — the calorie row below compares logged
        # food against what the watch says was actually burned today, so
        # it reads as a sanity check, not a diet target to hit exactly.
        burned_kcal = (energy_by_date.get(latest_date) or {}).get("burn")
        # ~35ml/kg baseline (a general hydration guideline, not from the
        # literature review) plus the review's own in-race rate (1.0-1.5L/hr,
        # midpoint 1.2L/hr) for however long was actually trained today.
        water_target = (
            round(35 * weight_kg + n["total_hours_today"] * 1200) if weight_kg else None
        )
        water_target_txt = f' / {water_target}ml' if water_target else ''
        water_buttons = "".join(
            f'<button type="button" class="food-chip water-btn" data-ml="{ml}">+{ml}ml</button>'
            for ml in (250, 500, 750)
        )
        food_micro_note_html = t(
            "food_micro_note",
            "General adolescent daily targets (not scaled to your weight like carbs/protein above). "
            "Iron's real target is 11mg (male) to 15mg (female); shown here as the midpoint — female "
            "athletes should lean toward the top of that range.",
        )
        return (
            f'<div class="food-log" id="food-log" data-carb-target="{carb_target or ""}" '
            f'data-protein-target="{protein_target or ""}" data-water-target="{water_target or ""}" '
            f'data-burned-kcal="{burned_kcal if isinstance(burned_kcal, (int, float)) else ""}" '
            f'data-fiber-target="{MICRONUTRIENT_TARGETS["fiber_g"]}" '
            f'data-calcium-target="{MICRONUTRIENT_TARGETS["calcium_mg"]}" '
            f'data-iron-target="{MICRONUTRIENT_TARGETS["iron_mg"]}" '
            f'data-vitd-target="{MICRONUTRIENT_TARGETS["vitd_mcg"]}">'
            f'<div class="food-log-head"><h3 data-i18n="food_log_title">Quick-add: what did you eat?</h3>'
            f'<button type="button" id="food-log-reset" class="food-log-reset" data-i18n="food_log_reset">Clear</button></div>'
            f'<div class="food-log-daterow">'
            f'<label for="food-log-date" data-i18n="food_log_date_label">Logging for</label>'
            f'<select id="food-log-date" class="food-log-date"></select>'
            f'</div>'
            f'<div class="kb" id="kcal-budget">'
            f'<div class="kb-dial"><svg viewBox="0 0 120 120" aria-hidden="true">'
            f'<circle class="kb-track" cx="60" cy="60" r="52"/>'
            f'<circle class="kb-fill" id="kb-fill" cx="60" cy="60" r="52" stroke-dasharray="0 400" transform="rotate(-90 60 60)"/></svg>'
            f'<div class="kb-center"><b id="kb-left">–</b><span id="kb-left-label">kcal left</span></div></div>'
            f'<div class="kb-side">'
            f'<div class="kb-row"><span data-i18n="food_kb_eaten">Eaten</span><b><span id="food-cal-total">0</span> kcal</b></div>'
            f'<div class="kb-row"><span data-i18n="food_kb_budget">Body burns</span><b id="kb-budget">–</b></div>'
            f'<p class="kb-src" id="kb-src"></p>'
            f'</div></div>'
            f'<p class="muted kb-note" data-i18n="food_kb_note">Your budget is what Garmin says your body burns that day: resting energy plus steps and movement. Eating about this much keeps your weight steady. It\'s an estimate, so look at the trend over a week, not one day.</p>'
            f'<div class="pill-select-row" id="food-meal-row">' + "".join(
                f'<button type="button" class="pill-select-btn" data-meal="{slot}" data-i18n="meal_{slot}">{label}</button>'
                for slot, label in (
                    ("breakfast", "Breakfast"), ("lunch", "Lunch"), ("snack", "Snack"),
                    ("dinner", "Dinner"), ("late_night", "Late night"),
                )
            ) + '</div>'
            f'<div class="snap" id="food-photo-row" hidden>'
            f'<label for="food-photo-input" id="food-photo-label" class="snap-btn">'
            f'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 8.5A2.5 2.5 0 0 1 6.5 6h1.6l1.4-2h5l1.4 2h1.6A2.5 2.5 0 0 1 20 8.5v8A2.5 2.5 0 0 1 17.5 19h-11A2.5 2.5 0 0 1 4 16.5z"/><circle cx="12" cy="12.4" r="3.6"/></svg>'
            f'<span data-i18n="food_photo_btn">Snap your meal</span></label>'
            f'<span class="snap-sub" data-i18n="food_photo_sub">Take or pick photos (add angles and a description for a better estimate)</span>'
            f'<input id="food-photo-input" type="file" accept="image/*" multiple hidden />'
            f'</div>'
            f'<div class="snap-card" id="food-photo-card" hidden>'
            f'<div class="snap-photo"><img id="food-photo-preview" alt=""><i class="snap-scan" aria-hidden="true"></i></div>'
            f'<div class="snap-body">'
            f'<div id="food-photo-compose" hidden>'
            f'<div class="snap-thumbs" id="food-photo-thumbs"></div>'
            f'<p class="snap-count" id="food-photo-count"></p>'
            f'<label class="snap-desc-label" for="food-photo-desc" data-i18n="food_photo_desc_label">Describe it (optional)</label>'
            f'<textarea id="food-photo-desc" class="snap-desc" rows="3" maxlength="300" data-i18n-placeholder="food_photo_desc_ph" '
            f'placeholder="e.g. big bowl, extra rice, left half the noodles, sauce on the side"></textarea>'
            f'<div class="snap-actions">'
            f'<button type="button" id="food-photo-go" data-i18n="food_photo_go">Estimate</button>'
            f'<label for="food-photo-more" id="food-photo-more-label" class="snap-more" data-i18n="food_photo_more">+ Add another angle</label>'
            f'<input id="food-photo-more" type="file" accept="image/*" multiple hidden />'
            f'<button type="button" id="food-photo-cancel" class="food-log-reset" data-i18n="food_photo_cancel">Cancel</button>'
            f'</div></div>'
            f'<p class="muted" id="food-photo-status" hidden></p>'
            f'<div id="food-photo-confirm" hidden>'
            f'<div id="food-photo-summary"></div>'
            f'<div class="snap-actions">'
            f'<button type="button" id="food-photo-add-btn" data-i18n="food_photo_add_btn">Add to log</button>'
            f'<button type="button" id="food-photo-discard-btn" class="food-log-reset" data-i18n="food_photo_discard_btn">Discard</button>'
            f'</div></div></div></div>'
            f'<p class="muted" id="food-photo-note" style="font-size:10.5px;margin:6px 2px 14px" data-i18n="food_photo_note" hidden>'
            f'Rough AI estimate from the photo — same accuracy caveat as everything else here.</p>'
            f'<div class="food-progress-row"><span data-i18n="water_title">Water</span>'
            f'<span><span id="water-total">0</span>ml{water_target_txt}</span></div>'
            f'<div class="progress-track"><div class="progress-fill" id="water-fill" style="width:0%;background:{SERIES_AQUA}"></div></div>'
            f'<div class="food-chips" style="margin-top:8px">{water_buttons}</div>'
            f'<p class="muted" style="font-size:11px;margin:2px 0 14px" data-i18n="water_note">Rough daily target: '
            f'body-weight baseline plus extra for today\'s training hours — not a substitute for drinking to '
            f'thirst on a hot ride.</p>'
            f'<div class="recent-added" id="food-recent-added" hidden>'
            f'<div class="recent-added-head"><p class="recent-added-title" data-i18n="food_recent_added">Recently added</p>'
            f'<span class="recent-added-note" data-i18n="food_recent_note">Tap to log again</span></div>'
            f'<input type="search" id="food-recent-search" class="ra-search" autocomplete="off" '
            f'data-i18n-placeholder="food_recent_search" placeholder="Search your foods…" aria-label="Search your foods">'
            f'<p class="ra-nomatch" id="food-recent-nomatch" hidden></p>'
            f'<div class="recent-added-list" id="food-recent-added-list"></div>'
            f'<button type="button" id="food-recent-more" class="food-more-toggle" aria-expanded="false" hidden>Show more</button></div>'
            f'<p class="recent-added-title food-chips-title" id="food-chips-title" data-i18n="food_your_foods" hidden>Your foods (project list)</p>'
            f'<div class="food-chips" id="food-chips-recent"></div>'
            f'<button type="button" id="food-more-toggle" class="food-more-toggle" data-i18n="food_more_show" aria-expanded="false">More foods</button>'
            f'<div class="food-chips food-chips-more" id="food-chips-more" hidden></div>'
            f'<form id="food-typed-form" class="coach-form" style="margin-top:10px" hidden>'
            f'<input id="food-typed-input" type="text" autocomplete="off" data-i18n-placeholder="food_typed_placeholder" '
            f'placeholder="Not on the list? Type what you ate…" />'
            f'<button type="submit" id="food-typed-submit" data-i18n="food_typed_submit">Add</button>'
            f'</form>'
            f'<p class="muted" id="food-typed-status" style="font-size:11px;margin-top:6px" hidden></p>'
            f'<p class="muted" id="food-typed-note" style="font-size:10.5px;margin-top:4px" data-i18n="food_typed_note" hidden>'
            f'Rough AI estimate from what you typed — same accuracy caveat as everything else here.</p>'
            f'<div class="food-progress">'
            f'<div class="food-progress-row"><span>{t("nutrition_carbs", "Carbs")}</span>'
            f'<span><span id="food-carbs-total">0</span>g{carb_target_txt}</span></div>'
            f'<div class="progress-track"><div class="progress-fill" id="food-carbs-fill" style="width:0%;background:var(--accent)"></div></div>'
            f'<div class="food-progress-row"><span>{t("nutrition_protein", "Protein")}</span>'
            f'<span><span id="food-protein-total">0</span>g{protein_target_txt}</span></div>'
            f'<div class="progress-track"><div class="progress-fill" id="food-protein-fill" style="width:0%;background:var(--accent-2)"></div></div>'
            f'</div>'
            f'<p class="nutrition-history-label" style="margin-top:14px">{t("food_micro_label", "Micronutrients")}</p>'
            f'<div class="food-progress">'
            f'<div class="food-progress-row"><span>{t("food_fiber", "Fiber")}</span>'
            f'<span><span id="food-fiber-total">0</span>g / {MICRONUTRIENT_TARGETS["fiber_g"]}g</span></div>'
            f'<div class="progress-track"><div class="progress-fill" id="food-fiber-fill" style="width:0%;background:{SERIES_AQUA}"></div></div>'
            f'<div class="food-progress-row"><span>{t("food_calcium", "Calcium")}</span>'
            f'<span><span id="food-calcium-total">0</span>mg / {MICRONUTRIENT_TARGETS["calcium_mg"]}mg</span></div>'
            f'<div class="progress-track"><div class="progress-fill" id="food-calcium-fill" style="width:0%;background:var(--accent)"></div></div>'
            f'<div class="food-progress-row"><span>{t("food_iron", "Iron")}</span>'
            f'<span><span id="food-iron-total">0</span>mg / {MICRONUTRIENT_TARGETS["iron_mg"]}mg</span></div>'
            f'<div class="progress-track"><div class="progress-fill" id="food-iron-fill" style="width:0%;background:var(--accent-2)"></div></div>'
            f'<div class="food-progress-row"><span>{t("food_vitd", "Vitamin D")}</span>'
            f'<span><span id="food-vitd-total">0</span>mcg / {MICRONUTRIENT_TARGETS["vitd_mcg"]}mcg</span></div>'
            f'<div class="progress-track"><div class="progress-fill" id="food-vitd-fill" style="width:0%;background:var(--text-muted)"></div></div>'
            f'<p class="muted" style="font-size:11px;line-height:1.5;margin:6px 0 0">{food_micro_note_html}</p>'
            f'</div>'
            f'<div id="food-suggest" class="food-suggest" hidden>'
            f'<span class="food-suggest-label" data-i18n="food_suggest_label">Try:</span>'
            f'<span id="food-suggest-chips" class="food-suggest-chips"></span>'
            f'</div>'
            f'<div id="food-log-list" class="food-log-list"></div>'
            f'<p class="muted" style="font-size:11px;margin-top:10px" data-i18n="food_log_note">Rough estimates for quick tracking, not precise nutrition labels. Resets each day — saved only on this device.</p>'
            f'</div>'
        )

    def nutrition_trend_html() -> str:
        if not weight_kg or not nutrition_trend_days:
            return ""
        trend_note_fallback = (
            "Carbs actually logged each day vs. that day's target band. Green means within "
            "band, amber means below it — a grey tick means nothing was logged that day, not "
            "zero eaten."
        )
        trend_note_html = t("nutrition_trend_note", trend_note_fallback)
        return (
            f'<div class="subsection-head">{t("h2_nutrition_trend", "Last 7 days")}</div>'
            f'<div id="nutrition-trend-strip" class="season-strip"></div>'
            f'<div id="nutrition-trend-labels" class="season-labels"></div>'
            f'<p class="muted" style="font-size:11px;line-height:1.5;margin-top:8px">{trend_note_html}</p>'
        )

    def nutrition_history_html() -> str:
        # A second, broader history view alongside the carb trend above:
        # hydration over the same 7 days, which meals actually got logged
        # each day, and a scannable day-by-day list over the fuller 14-day
        # backfill window — all read from the same per-day localStorage
        # food logs, nothing new stored server-side.
        if not weight_kg or not nutrition_trend_days:
            return ""
        return (
            f'<div class="subsection-head">{t("h2_nutrition_history", "Nutrition history")}</div>'
            f'<p class="nutrition-history-label">{t("nutrition_history_water_label", "Water")}</p>'
            f'<div id="hydration-trend-strip" class="season-strip"></div>'
            f'<div id="hydration-trend-labels" class="season-labels"></div>'
            f'<p class="nutrition-history-label" style="margin-top:16px">{t("nutrition_history_meal_label", "Meal timing")}</p>'
            f'<div id="meal-timing-grid" class="meal-timing-grid"></div>'
            f'<p class="muted" style="font-size:11px;line-height:1.5;margin-top:8px">'
            f'{t("nutrition_history_meal_note", "Which meals got logged each day — a quick way to spot a pattern like consistently skipped breakfasts.")}</p>'
            f'<p class="nutrition-history-label" style="margin-top:16px">{t("nutrition_history_day_label", "Day by day")}</p>'
            f'<div id="nutrition-history-list" class="nutrition-history-list"></div>'
            f'<p class="muted" style="font-size:11px;line-height:1.5;margin-top:8px">'
            f'{t("nutrition_history_note", "Tap a day below to open it in the food log above and see or edit exactly what was logged.")}</p>'
        )

    def food_sleep_html() -> str:
        return (
            f'<div class="subsection-head">{t("h2_food_sleep", "Food & sleep")}</div>'
            f'<div id="food-sleep" class="food-sleep"></div>'
            f'<p class="muted" style="font-size:11px;line-height:1.5;margin-top:8px">'
            f'{t("food_sleep_note", FOOD_SLEEP_NOTE)}</p>'
        )

    def nutrition_html(n: dict) -> str:
        parts = [
            food_log_html(n),
            food_sleep_html(),
            nutrition_trend_html(),
            nutrition_history_html(),
            f'<p class="muted">{t("fuel_based_on", "Based on:")} '
            f'{t(n["band_key"], n["band_label"])}.</p>'
        ]
        if n["has_weight"]:
            c_lo, c_hi = n["carb_grams"]
            p_lo, p_hi = n["protein_grams"]
            parts.append(detail_card(
                f'{t("nutrition_carbs", "Carbs")}: {c_lo}–{c_hi}g {t("nutrition_today", "today")}',
                bi(f'{n["carb_range_gkg"][0]}–{n["carb_range_gkg"][1]} g/kg at {weight_kg}kg. '
                   "Spread across meals; lean toward the top of the range on harder days.",
                   f'{n["carb_range_gkg"][0]}–{n["carb_range_gkg"][1]} g/kg（以體重 {weight_kg} 公斤計）。'
                   "分配到各餐；訓練較重的日子取區間上限。"),
                bi("<p>Full band, for reference:</p>", "<p>完整區間參考：</p>", "div") + CARB_BANDS_TABLE,
            ))
            parts.append(detail_card(
                f'{t("nutrition_protein", "Protein")}: {p_lo}–{p_hi}g {t("nutrition_today", "today")}',
                bi(f'{n["protein_range_gkg"][0]}–{n["protein_range_gkg"][1]} g/kg, split into '
                   "20–40g servings across 3–4 meals (including post-workout).",
                   f'{n["protein_range_gkg"][0]}–{n["protein_range_gkg"][1]} g/kg，分成每份 20–40g，'
                   "分配在 3–4 餐（包含訓練後）。"),
                bi("<p>~20–40g per serving is enough leucine to activate the mTORC1 muscle-protein-synthesis "
                   "pathway; multiple sources (whey, eggs, lean meat, dairy) covers essential amino acids "
                   "like leucine and lysine that matter most during growth.</p>",
                   "<p>每份約 20–40g 就有足夠的白胺酸（leucine）啟動 mTORC1 肌肉蛋白質合成路徑；"
                   "搭配多種來源（乳清、蛋、瘦肉、乳製品），可以補足成長期最重要的必需胺基酸，例如白胺酸和離胺酸。</p>",
                   "div"),
            ))
        else:
            parts.append(detail_card(
                f'{t("nutrition_carbs", "Carbs")}: {n["carb_range_gkg"][0]}–{n["carb_range_gkg"][1]} g/kg '
                f'{t("nutrition_today", "today")}',
                bi("Add your weight to garmin-ai/athlete_profile.json (or tell Claude) for exact grams.",
                   "在 garmin-ai/athlete_profile.json 加入你的體重（或告訴 Claude），就能算出精確的克數。"),
                bi("<p>Full band, for reference:</p>", "<p>完整區間參考：</p>", "div") + CARB_BANDS_TABLE,
            ))
        fluid_est_txt = (
            f" Roughly ~{n['fluid_loss_l']}L of that from today's training by duration/intensity alone "
            f"(not adjusted for heat or humidity — this app doesn't track weather)."
            if n.get("fluid_loss_l") else ""
        )
        fluid_est_zh = (
            f"其中約 {n['fluid_loss_l']}L 來自今天的訓練（只依時間和強度估算，"
            f"沒有考慮高溫或濕度 — 這個 App 不追蹤天氣）。"
            if n.get("fluid_loss_l") else ""
        )
        glut4_html = bi(
            "<p>The 30-minute window matters because exercise itself moves glucose transporters "
            "(GLUT4) to the muscle cell surface without needing insulin — so glycogen refills "
            "fastest right after finishing, before that effect fades.</p>",
            "<p>30 分鐘的黃金時間很重要，因為運動本身就會把葡萄糖轉運蛋白（GLUT4）移到肌肉細胞表面，"
            "不需要胰島素 — 所以剛結束時肝醣回補最快，之後這個效果會逐漸消退。</p>",
            "div",
        )
        if n["has_activity_today"] and n["has_weight"]:
            r_lo, r_hi = n["refuel_grams"]
            parts.append(detail_card(
                t("nutrition_recovery_3r", "Post-workout recovery (3R)"),
                bi(f"<b>Rehydrate:</b> ~150% of weight lost.{fluid_est_txt} <b>Refuel:</b> {r_lo}–{r_hi}g fast carbs "
                   f"within 30 min (repeat q2h if training again). <b>Repair:</b> 20–40g protein.",
                   f"<b>補水：</b>約流失體重的 150%。{fluid_est_zh}<b>補充：</b>30 分鐘內攝取 {r_lo}–{r_hi}g 快速碳水"
                   f"（若還要再訓練，每 2 小時重複一次）。<b>修復：</b>20–40g 蛋白質。"),
                glut4_html,
            ))
        elif n["has_activity_today"]:
            parts.append(detail_card(
                t("nutrition_recovery_3r", "Post-workout recovery (3R)"),
                bi(f"Rehydrate (~150% of weight lost).{fluid_est_txt} Refuel with 1.0–1.2 g/kg fast carbs within 30 min, "
                   "repair with 20–40g protein. Add your weight for exact grams.",
                   f"補水（約流失體重的 150%）。{fluid_est_zh}30 分鐘內以 1.0–1.2 g/kg 快速碳水補充，"
                   "再以 20–40g 蛋白質修復。加入體重就能算出精確克數。"),
                glut4_html,
            ))
        # General practical guidance for an ordinary training ride, distinct
        # from the athlete's cited literature review below — no specific
        # study behind this one, just widely-agreed practical advice, and
        # the card says so.
        parts.append(detail_card(
            t("nutrition_pre_ride", "Before a training ride"),
            t("nutrition_pre_ride_summary", "Meal timing and portion matter on any ride, not just race day."),
            bi(
                "<p><b>Timing:</b> finish your main meal ~2h before riding so it's digested; heading out "
                "within 90 minutes of eating, keep it light. A small easy-to-digest snack 30–45 min before "
                "can help avoid starting on empty without feeling stuffed.</p>"
                "<p><b>Portion:</b> smaller, more frequent food in the hours before a ride beats one large "
                "meal — a heavy meal close to the start pulls blood flow toward digestion instead of the legs.</p>"
                "<p><b>What to eat:</b> lean toward carbs for a short or hard ride; a longer, easier ride can "
                "include more fat and protein for sustained energy. Keep pre-ride food low-fiber either way — "
                "it slows digestion and can cause GI discomfort mid-ride.</p>"
                "<p><b>Longer rides:</b> past about 90 minutes, no amount of pre-eating replaces fueling "
                "during the ride itself — glycogen stores are finite, so keep taking in carbs as you go.</p>"
                "<p style='color:var(--text-muted)'>General practical guidance, not from a specific study — "
                "test it in training and adjust to what actually works for you, same as any race-day plan.</p>",
                "<p><b>時間：</b>主餐在騎車前約 2 小時吃完，讓它消化；如果吃完 90 分鐘內就要出發，就吃清淡一點。"
                "出發前 30–45 分鐘吃一點好消化的小點心，可以避免空腹上路，又不會覺得太撐。</p>"
                "<p><b>份量：</b>騎車前幾小時少量多餐，比一頓大餐好 — 太接近出發時吃得太飽，"
                "血液會流向消化系統，而不是雙腿。</p>"
                "<p><b>吃什麼：</b>短程或高強度的騎乘以碳水為主；較長、較輕鬆的騎乘可以多一點脂肪和蛋白質，"
                "提供持久的能量。不論哪一種，騎前都吃低纖食物 — 纖維會減慢消化，騎到一半容易腸胃不適。</p>"
                "<p><b>較長的騎乘：</b>超過約 90 分鐘後，騎前吃再多也無法取代騎乘中的補給 — "
                "肝醣存量有限，所以要邊騎邊持續補充碳水。</p>"
                "<p style='color:var(--text-muted)'>一般實務建議，並非出自特定研究 — "
                "和任何比賽日計畫一樣，先在訓練中測試，再依自己的實際狀況調整。</p>",
                "div",
            ),
        ))
        # Standing reference material (not tied to today's specific sync) —
        # pre-race/in-race fueling and bone-health/micronutrients, both
        # straight from the athlete's nutrition literature review.
        parts.append(detail_card(
            t("nutrition_race_day", "Race day fueling"),
            bi("Glycogen loading, pre-race meal timing, in-race carb/fluid targets.",
               "肝醣超補、賽前餐的時間、比賽中的碳水與水分目標。"),
            bi(
                "<p><b>1–2 days before:</b> mild increase in carb ratio plus a training taper to top up "
                "glycogen stores. Keep the diet familiar — don't overhaul what you eat right before a race.</p>"
                "<p><b>3–4h before the start:</b> easy-to-digest complex carbs (white rice, oats, toast), "
                "low fat and low fiber, dosed to body weight, timed to finish digesting before the gun. "
                "Practice this exact meal in training — never for the first time on race day.</p>"
                "<p><b>During the race:</b> ~1.0–1.2 g/kg/hr of carbs as a starting point, adjusted to "
                "gut tolerance built up in training. Past ~60g/hr, a glucose+fructose mix absorbs faster "
                "than either sugar alone (they use different gut transporters — SGLT1 and GLUT5 — so they "
                "don't compete for the same pathway). Do most of the fueling on the bike leg; running "
                "slows gut absorption.</p>"
                "<p><b>Hydration during the race:</b> 9–12yo ~100–250ml every 20 min; teens up to "
                "1.0–1.5L/hr. Pair with sodium (~300–600mg per liter) — plain water alone risks diluting "
                "blood sodium on a big fluid day.</p>"
                "<p><b>The specific 3-day carb-up:</b> Day -3/-2 → ~70% of calories from carbs, paired with "
                "the training taper; Day -1 → 75–80% of calories from carbs, almost full rest, refined/"
                "low-fiber carbs only (fiber-heavy food risks race-morning GI trouble).</p>"
                "<p><b>Marathon vs. triathlon/cycling — worth knowing since this athlete does both:</b> "
                "running's GI jostling calls for an earlier, lighter dinner (12–14h before the start) and "
                "a smaller race-morning carb window (1–2 g/kg); cycling's smoother motion tolerates a "
                "heavier carb dinner and leans more on fueling during the ride itself.</p>"
                "<p><b>Why the loading needs water, not just food:</b> each gram of stored glycogen binds "
                "roughly 3–4g of water — that's the mechanism behind the carb-up, not a side effect, so "
                "pair the higher-carb days with extra fluid too.</p>"
                "<p style='color:var(--text-muted)'>General practical guidance, not from a specific study — "
                "same as any race-day plan, test it in training and never for the first time on race day.</p>",
                "<p><b>賽前 1–2 天：</b>稍微提高碳水比例，再搭配減量訓練，把肝醣存量補滿。"
                "飲食維持熟悉的內容 — 不要在比賽前大幅改變吃的東西。</p>"
                "<p><b>開賽前 3–4 小時：</b>吃好消化的複合碳水（白飯、燕麥、吐司），低脂、低纖，"
                "份量依體重調整，時間抓在鳴槍前消化完畢。這一餐一定要先在訓練中練習過 — 絕不要在比賽當天第一次嘗試。</p>"
                "<p><b>比賽中：</b>以每小時約 1.0–1.2 g/kg 碳水為起點，再依訓練中建立的腸胃耐受度調整。"
                "超過每小時約 60g 時，葡萄糖加果糖的組合比單一種糖吸收得更快（兩者使用不同的腸道轉運蛋白 — "
                "SGLT1 和 GLUT5 — 不會搶同一條路徑）。大部分的補給放在自行車段；跑步會減慢腸胃吸收。</p>"
                "<p><b>比賽中的補水：</b>9–12 歲約每 20 分鐘 100–250ml；青少年每小時最多 1.0–1.5L。"
                "搭配鈉（每公升約 300–600mg）— 大量喝水的日子只喝白開水，有稀釋血鈉的風險。</p>"
                "<p><b>三天碳水超補做法：</b>賽前第 3、2 天 → 約 70% 的熱量來自碳水，搭配減量訓練；"
                "賽前 1 天 → 75–80% 的熱量來自碳水，幾乎完全休息，只吃精緻、低纖的碳水"
                "（高纖食物容易造成比賽當天早上腸胃不適）。</p>"
                "<p><b>馬拉松與鐵人三項／自行車的差別 — 兩種都練的話值得知道：</b>"
                "跑步時腸胃震動大，晚餐要早一點、清淡一點（開賽前 12–14 小時），比賽當天早上的碳水也要少一點（1–2 g/kg）；"
                "騎車的動作比較平穩，可以接受較豐盛的碳水晚餐，也更依賴騎乘中的補給。</p>"
                "<p><b>為什麼超補需要水，而不只是食物：</b>每克儲存的肝醣大約會結合 3–4 克的水 — "
                "這正是碳水超補的機制，不是副作用，所以高碳水的日子也要多喝水。</p>"
                "<p style='color:var(--text-muted)'>一般實務建議，並非出自特定研究 — "
                "和任何比賽日計畫一樣，先在訓練中測試，絕不要在比賽當天第一次嘗試。</p>",
                "div",
            ),
        ))
        parts.append(detail_card(
            t("nutrition_bone_health", "Bone health & micronutrients"),
            bi("Calcium, vitamin D, and iron — why the growth years are the window that matters.",
               "鈣、維生素 D 和鐵 — 為什麼成長期是關鍵時期。"),
            bi(
                "<p><b>Calcium &amp; vitamin D:</b> support bone density buildup; training mostly indoors "
                "or with little sun exposure raises the risk of low vitamin D.</p>"
                "<p><b>Iron:</b> growth itself raises iron needs (more blood volume, more muscle), on top "
                "of monthly losses for female athletes and the extra breakdown endurance training causes "
                "(footstrike impact, plus an exercise-triggered hormone called hepcidin that blocks iron "
                "absorption). Worth checking ferritin periodically, especially for female endurance "
                "athletes.</p>"
                "<p><b>Why now, not later:</b> about 90% of peak bone mass is built by age 18, and "
                "40–60% of that specifically during the teenage growth spurt — a deficit here doesn't "
                "fully catch up afterward.</p>",
                "<p><b>鈣與維生素 D：</b>幫助骨質密度累積；大多在室內訓練或很少曬太陽，會提高維生素 D 不足的風險。</p>"
                "<p><b>鐵：</b>成長本身就會提高鐵的需求（更多血量、更多肌肉），女性運動員還有每個月的流失，"
                "加上耐力訓練造成的額外消耗（落地衝擊，以及運動引發、會阻礙鐵吸收的荷爾蒙「鐵調素」hepcidin）。"
                "值得定期檢查鐵蛋白，特別是女性耐力運動員。</p>"
                "<p><b>為什麼是現在，而不是以後：</b>大約 90% 的骨量高峰在 18 歲前就已建立，"
                "其中 40–60% 集中在青春期的生長高峰 — 這段時間的不足，之後很難完全補回來。</p>",
                "div",
            ),
        ))
        parts.append(detail_card(
            t("nutrition_heat", "Heat & hydration (Taipei climate)"),
            bi("Riding in Taipei's heat and humidity most of the year — why more frequent, smaller sips beat big gulps.",
               "台北一年大部分時間都又熱又濕 — 為什麼少量多次比大口猛喝更好。"),
            bi(
                "<p><b>Why teenagers handle heat differently:</b> sweat rate is lower than an adult's, but "
                "a bigger skin-surface-to-body-weight ratio lets more heat escape passively through radiation "
                "and convection — so overall heat tolerance isn't actually worse. That balance breaks down "
                "fast once humidity climbs, since sweat can't evaporate as efficiently to carry heat away.</p>"
                "<p><b>What that means for a hot, humid ride:</b> drink on a schedule, don't wait for thirst "
                "— by the time thirst kicks in, fluid losses are already ahead of intake. Smaller, more frequent "
                "sips (roughly every 15–20 min) keep pace with sweat losses better than large infrequent gulps, "
                "and pairing fluids with sodium matters more here than on a cool, dry ride.</p>"
                "<p><b>Warning signs to stop for:</b> a sudden pace drop with no matching effort drop, chills or "
                "goosebumps in the heat, confusion, or stopping sweating altogether — the last one is a heat-illness "
                "red flag, not a good sign.</p>",
                "<p><b>為什麼青少年應對高溫的方式不同：</b>流汗量比成人少，但體表面積相對體重較大，"
                "能透過輻射和對流被動散掉更多熱 — 所以整體耐熱度其實沒有比較差。"
                "不過濕度一升高，這個平衡很快就會被打破，因為汗水沒辦法有效蒸發、把熱帶走。</p>"
                "<p><b>對又熱又濕的騎乘來說：</b>按時喝水，不要等口渴 — 等到覺得渴時，流失的水分已經超過喝進去的了。"
                "少量多次（大約每 15–20 分鐘一次）比偶爾大口猛喝更能跟上流汗的速度，"
                "而且在這種天氣，搭配鈉的補充比涼爽乾燥時更重要。</p>"
                "<p><b>需要停下來的警訊：</b>速度突然掉下來、但感覺沒有比較輕鬆，在高溫中發冷或起雞皮疙瘩、"
                "意識混亂，或完全停止流汗 — 最後一項是熱傷害的危險訊號，不是好現象。</p>",
                "div",
            ),
        ))
        long_effort_dates = {
            (a.get("startTimeLocal") or "")[:10]
            for a in activities
            if (a.get("startTimeLocal") or "")[:10] in recent_dates
            and (a.get("duration") or 0) >= 90 * 60
        }
        long_effort_count = len(long_effort_dates)
        if long_effort_count:
            gut_lead = (
                f"You've logged {long_effort_count} session{'s' if long_effort_count != 1 else ''} of 90+ minutes "
                "in the last 14 days — each one is a free rehearsal for whatever you plan to eat and drink on "
                "race day. Check these off once you've actually tested them, not just planned them:"
            )
            gut_lead_zh = (
                f"過去 14 天你有 {long_effort_count} 次 90 分鐘以上的訓練 — 每一次都是免費的演練，"
                "可以測試比賽當天打算吃喝的東西。真正測試過再打勾，不要只是計畫好就算："
            )
        else:
            gut_lead = (
                "No sessions of 90+ minutes in the last 14 days yet to rehearse on — the golden rule still holds "
                "once one comes up: never try something new on race day."
            )
            gut_lead_zh = (
                "過去 14 天還沒有 90 分鐘以上的訓練可以演練 — 等有機會時，黃金原則一樣適用：絕不要在比賽當天嘗試新東西。"
            )
        gut_items = [
            ("breakfast", "gut_item_breakfast", "Pre-race breakfast tested on a training morning"),
            ("gel", "gut_item_gel", "Race gel/drink brand tested on a long ride"),
            ("carb_rate", "gut_item_carb_rate", "Practiced ~1.0–1.2 g/kg/hr carb intake on a brick workout"),
            ("sodium", "gut_item_sodium", "Practiced sodium/electrolyte dosing during a hot ride"),
        ]
        gut_rows = "".join(
            f'<li class="gut-item" data-key="{key}"><label><input type="checkbox" class="gut-check" '
            f'data-key="{key}" /><span data-i18n="{i18n_key}">{esc(fallback)}</span></label></li>'
            for key, i18n_key, fallback in gut_items
        )
        parts.append(
            f'<details class="insight" id="gut-checklist" data-total="{len(gut_items)}">'
            f'<summary><h3>{t("nutrition_gut_training", "Gut training checklist")} '
            f'<span class="gut-badge" id="gut-badge">0/{len(gut_items)}</span></h3></summary>'
            f'<div class="stat-detail"><p>{tz(gut_lead, gut_lead_zh)}</p><ul class="gut-list">{gut_rows}</ul>'
            f'<p class="muted" style="font-size:11.5px;margin-top:10px" data-i18n="gut_note">'
            f'Saved only on this device/browser — it doesn\'t sync anywhere.</p></div></details>'
        )
        safety_rows = "".join(
            f"<li><span>{tz(note, note_zh)}</span><span class='muted'>{tz(cite, cite_zh)}</span></li>"
            for (note, cite), (note_zh, cite_zh) in zip(NUTRITION_SAFETY_NOTES, NUTRITION_SAFETY_NOTES_ZH)
        )
        parts.append(
            f'<details class="insight"><summary><h3>{t("nutrition_keep_in_mind", "Keep in mind")} '
            f'({len(NUTRITION_SAFETY_NOTES)})</h3></summary>'
            f'<div class="stat-detail"><ul class="citation-list">{safety_rows}</ul></div></details>'
        )
        return "".join(parts)

    nutrition_section = nutrition_html(nutrition)

    def race_manager_html() -> str:
        # A direct add/remove form for the race calendar — races could only
        # be added via the coach chat before, which meant hoping the AI
        # parsed a distance mentioned in passing; this is the reliable way
        # to type the date and distance in yourself. Both paths write to
        # the same db collection, so either keeps the other in sync.
        note_html = t(
            "race_manager_note",
            "You can also just tell the coach chat below about a race in plain language — this "
            "form is the quick, exact way to enter the date and distance yourself.",
        )
        return (
            f'<div class="card" id="race-manager-card">'
            f'<div class="subsection-head first">{t("h2_race_manager", "Races")}</div>'
            f'<label class="nutrition-history-label" for="race-add-name">{t("race_manager_name_label", "Race name")}</label>'
            f'<div class="coach-form" style="margin-bottom:10px">'
            f'<input id="race-add-name" type="text" autocomplete="off" maxlength="200" '
            f'data-i18n-placeholder="race_manager_name_placeholder" placeholder="e.g. City Sprint Triathlon" />'
            f'</div>'
            f'<div style="display:flex;gap:10px;margin-bottom:10px">'
            f'<div style="flex:1;min-width:0"><label class="nutrition-history-label" for="race-add-date">{t("race_manager_date_label", "Date")}</label>'
            f'<div class="coach-form"><input id="race-add-date" type="date" /></div></div>'
            f'<div style="flex:1;min-width:0"><label class="nutrition-history-label" for="race-add-distance">{t("race_manager_distance_label", "Distance")}</label>'
            f'<div class="coach-form"><input id="race-add-distance" type="text" autocomplete="off" maxlength="60" '
            f'data-i18n-placeholder="race_manager_distance_placeholder" placeholder="e.g. Sprint, Olympic, 70.3, 5K" /></div></div>'
            f'</div>'
            f'<label class="nutrition-history-label" for="race-add-location">{t("race_manager_location_label", "Location (optional)")}</label>'
            f'<div class="coach-form">'
            f'<input id="race-add-location" type="text" autocomplete="off" maxlength="200" '
            f'data-i18n-placeholder="race_manager_location_placeholder" placeholder="e.g. Taipei" />'
            f'<button type="button" id="race-add-btn" data-i18n="race_manager_add_btn">Add race</button>'
            f'</div>'
            f'<p class="muted" id="race-add-status" style="font-size:11.5px;margin-top:8px" hidden></p>'
            f'<div id="race-manager-list" style="margin-top:14px"></div>'
            f'<p class="muted" style="font-size:11px;line-height:1.5;margin-top:12px">{note_html}</p>'
            f'</div>'
        )

    race_manager_section = race_manager_html()

    def race_checklist_html() -> str:
        # Static prep checklist (same text for every race) shown/hidden and
        # checked off client-side, since race dates themselves only live in
        # the artifact's db (added via the coach chat below) — nothing here
        # is known at build time except the checklist copy itself.
        rows_by_group: dict[str, list[str]] = {}
        for key, group, i18n_key, fallback in RACE_CHECKLIST_ITEMS:
            rows_by_group.setdefault(group, []).append(
                f'<li class="gut-item race-check-item" data-key="{key}"><label><input type="checkbox" '
                f'class="race-check" data-key="{key}" /><span data-i18n="{i18n_key}">{esc(fallback)}</span>'
                f'</label></li>'
            )
        groups_html = "".join(
            f'<div class="race-checklist-group-label">{t(group_i18n, group_fallback)}</div>'
            f'<ul class="gut-list">{"".join(rows_by_group.get(group_key, []))}</ul>'
            for group_key, group_i18n, group_fallback in RACE_CHECKLIST_GROUPS
        )
        note_html = t("race_checklist_note", "Checks off per race — a new race starts with a fresh list. Saved only on this device.")
        return (
            f'<div class="card" id="race-checklist-card" hidden>'
            f'<div class="subsection-head first">{t("h2_race_checklist", "Race day checklist")} '
            f'<span class="gut-badge" id="race-checklist-badge">0/{len(RACE_CHECKLIST_ITEMS)}</span></div>'
            f'<div id="race-checklist-header" class="stat-sub" style="margin-bottom:12px"></div>'
            f'{groups_html}'
            f'<p class="muted" style="font-size:11.5px;margin-top:10px">{note_html}</p>'
            f'</div>'
        )

    race_checklist_section = race_checklist_html()

    def training_plan_html() -> str:
        # The plan itself is entirely client-side (AI-generated via the
        # "sample" capability, stored in the artifact's db) — this is just
        # the static shell both the empty and generated states render into.
        note_html = t(
            "plan_note",
            "AI-generated from your synced data — a starting point to adjust, not a fixed "
            "prescription. Regenerate any time, especially after a race gets added, moved, "
            "or your training changes.",
        )
        return (
            f'<div class="card" id="training-plan-card" hidden>'
            f'<div class="subsection-head first">{t("h2_training_plan", "Training plan")} '
            f'<span id="plan-race-label" class="stat-sub"></span></div>'
            f'<div id="plan-empty">'
            f'<p class="muted" style="font-size:11.5px;line-height:1.5;margin-bottom:12px">'
            f'{t("plan_intro", "A week-by-week plan leading into this race, built from your actual recent training and readiness — not a generic template.")}</p>'
            f'<button type="button" id="plan-generate-btn" data-i18n="plan_generate_btn">Generate training plan</button>'
            f'<p class="muted" id="plan-status" style="font-size:11.5px;margin-top:10px" hidden></p>'
            f'</div>'
            f'<div id="plan-content" hidden>'
            f'<p class="muted" id="plan-readiness-warning" style="font-size:11.5px;line-height:1.5;margin-bottom:10px;color:var(--accent)" hidden></p>'
            f'<p class="nutrition-history-label">{t("plan_this_week", "This week")} '
            f'<span id="plan-week-adherence" class="gut-badge"></span></p>'
            f'<div id="plan-week-list" class="injury-list"></div>'
            f'<p class="muted" style="font-size:11px;line-height:1.5;margin-top:8px">{t("plan_adherence_note", "The dot next to a past day shows whether a matching synced activity (or strength log entry) was found — the checkbox is still yours to control.")}</p>'
            f'<details id="plan-full-details" style="margin-top:16px">'
            f'<summary>{t("plan_full_plan", "Full plan")}</summary>'
            f'<div id="plan-full-list" style="margin-top:10px"></div>'
            f'</details>'
            f'<button type="button" id="plan-regenerate-btn" class="food-log-reset" style="margin-top:14px" data-i18n="plan_regenerate_btn">Regenerate</button>'
            f'<p class="muted" id="plan-status-2" style="font-size:11.5px;margin-top:8px" hidden></p>'
            f'<p class="muted" style="font-size:11px;line-height:1.5;margin-top:12px">{note_html}</p>'
            f'</div>'
            f'</div>'
        )

    training_plan_section = training_plan_html()

    def race_playbook_html() -> str:
        # Per-leg pacing targets and a minute-by-minute fueling timeline for
        # the nearest upcoming race — entirely client-side (AI-generated via
        # "sample", stored in the artifact's db), this is just the shell.
        note_html = t(
            "playbook_note",
            "AI-generated from your synced fitness and nutrition targets — a starting point to adjust, "
            "not a fixed script. Regenerate any time your fitness or the race distance changes.",
        )
        return (
            f'<div class="card" id="race-playbook-card" hidden>'
            f'<div class="subsection-head first">{t("h2_race_playbook", "Race day playbook")} '
            f'<span id="playbook-race-label" class="stat-sub"></span></div>'
            f'<div id="playbook-empty">'
            f'<p class="muted" style="font-size:11.5px;line-height:1.5;margin-bottom:12px">'
            f'{t("playbook_intro", "Target pacing per leg and a minute-by-minute fueling plan, built from your actual fitness and nutrition targets — not a generic race-day script.")}</p>'
            f'<button type="button" id="playbook-generate-btn" data-i18n="playbook_generate_btn">Build race day playbook</button>'
            f'<p class="muted" id="playbook-status" style="font-size:11.5px;margin-top:10px" hidden></p>'
            f'</div>'
            f'<div id="playbook-content" hidden>'
            f'<p class="nutrition-history-label">{t("playbook_pacing_label", "Pacing plan")}</p>'
            f'<div id="playbook-legs-list" class="injury-list"></div>'
            f'<p class="nutrition-history-label" style="margin-top:16px">{t("playbook_fueling_label", "Fueling timeline")}</p>'
            f'<div id="playbook-fueling-list" class="injury-list"></div>'
            f'<div id="playbook-morning" style="margin-top:14px"></div>'
            f'<div id="playbook-key-reminder" style="margin-top:10px"></div>'
            f'<button type="button" id="playbook-regenerate-btn" class="food-log-reset" style="margin-top:14px" data-i18n="playbook_regenerate_btn">Regenerate</button>'
            f'<p class="muted" id="playbook-status-2" style="font-size:11.5px;margin-top:8px" hidden></p>'
            f'<p class="muted" style="font-size:11px;line-height:1.5;margin-top:12px">{note_html}</p>'
            f'</div>'
            f'</div>'
        )

    race_playbook_section = race_playbook_html()

    def carb_load_html() -> str:
        # A separate, standalone card (not more paragraphs bolted onto the
        # Fuel page) for the pre-race glycogen-loading window itself: a
        # day-by-day plan for the 3 days leading into the nearest upcoming
        # race, discipline-aware (marathon vs. triathlon/cycling read
        # differently) — AI-generated via "sample", same durable-store
        # pattern as the playbook above, just for the days before race day
        # instead of race day itself.
        note_html = t(
            "carbload_note",
            "AI-generated general practical guidance, not from a specific study — a starting point to adjust, "
            "and always test the exact plan in training first.",
        )
        intro_html = t(
            "carbload_intro",
            "A day-by-day glycogen-loading plan for the 3 days before this race, tailored to this "
            "race's discipline — not a generic script.",
        )
        return (
            f'<div class="card" id="carb-load-card" hidden>'
            f'<div class="subsection-head first">{t("h2_carb_load", "Carb-load plan")} '
            f'<span id="carbload-race-label" class="stat-sub"></span></div>'
            f'<div id="carbload-empty">'
            f'<p class="muted" style="font-size:11.5px;line-height:1.5;margin-bottom:12px">'
            f'{intro_html}</p>'
            f'<button type="button" id="carbload-generate-btn" data-i18n="carbload_generate_btn">Build carb-load plan</button>'
            f'<p class="muted" id="carbload-status" style="font-size:11.5px;margin-top:10px" hidden></p>'
            f'</div>'
            f'<div id="carbload-content" hidden>'
            f'<p class="nutrition-history-label">{t("carbload_days_label", "Day by day")}</p>'
            f'<div id="carbload-days-list" class="injury-list"></div>'
            f'<div id="carbload-discipline" style="margin-top:14px"></div>'
            f'<div id="carbload-hydration" style="margin-top:10px"></div>'
            f'<div id="carbload-key-reminder" style="margin-top:10px"></div>'
            f'<button type="button" id="carbload-regenerate-btn" class="food-log-reset" style="margin-top:14px" data-i18n="carbload_regenerate_btn">Regenerate</button>'
            f'<p class="muted" id="carbload-status-2" style="font-size:11.5px;margin-top:8px" hidden></p>'
            f'<p class="muted" style="font-size:11px;line-height:1.5;margin-top:12px">{note_html}</p>'
            f'</div>'
            f'</div>'
        )

    carb_load_section = carb_load_html()

    def race_debrief_html() -> str:
        # Shown for whichever past race has no result logged yet — the form
        # is entirely client-side (races and results both live in the
        # artifact's db); this is just the shell it renders into.
        feeling_btns = "".join(f'<button type="button" class="scale-btn" data-value="{i}">{i}</button>' for i in range(1, 6))
        note_html = t(
            "race_debrief_note",
            "AI-generated from your self-report and synced training data — saved only for this race.",
        )
        return (
            f'<div class="card" id="race-debrief-card" hidden>'
            f'<div class="subsection-head first">{t("h2_race_debrief", "Race debrief")} '
            f'<span id="debrief-race-label" class="stat-sub"></span></div>'
            f'<p class="muted" style="font-size:11.5px;line-height:1.5;margin-bottom:12px">'
            f'{t("race_debrief_intro", "How did it go? A quick self-report, plus an AI debrief grounded in your actual training leading in.")}</p>'
            f'<label class="nutrition-history-label" for="debrief-finish-time">{t("race_debrief_finish_label", "Finish time (optional)")}</label>'
            f'<div class="coach-form" style="margin-bottom:14px">'
            f'<input id="debrief-finish-time" type="text" autocomplete="off" maxlength="20" '
            f'data-i18n-placeholder="race_debrief_finish_placeholder" placeholder="e.g. 1:12:45" />'
            f'</div>'
            f'<p class="nutrition-history-label">{t("race_debrief_feeling_label", "How did it feel?")}</p>'
            f'<div class="scale-row" id="debrief-feeling-row">{feeling_btns}</div>'
            f'<p class="scale-note">{t("race_debrief_feeling_note", "1 = rough day, 5 = best race yet")}</p>'
            f'<label class="nutrition-history-label" for="debrief-notes">{t("race_debrief_notes_label", "What stood out? (optional)")}</label>'
            f'<div class="coach-form">'
            f'<input id="debrief-notes" type="text" autocomplete="off" maxlength="200" '
            f'data-i18n-placeholder="race_debrief_notes_placeholder" placeholder="e.g. strong swim, cramp on the run" />'
            f'<button type="button" id="debrief-submit-btn" data-i18n="race_debrief_submit">Save &amp; get a debrief</button>'
            f'</div>'
            f'<p class="muted" id="debrief-status" style="font-size:11.5px;margin-top:8px" hidden></p>'
            f'<div id="debrief-result" hidden style="margin-top:14px">'
            f'<p class="nutrition-history-label">{t("h2_race_debrief", "Race debrief")}</p>'
            f'<p id="debrief-text" style="font-size:12.5px;line-height:1.6;color:var(--text-primary)"></p>'
            f'<button type="button" id="debrief-edit-btn" class="food-log-reset" data-i18n="race_debrief_edit">Edit</button>'
            f'</div>'
            f'<p class="muted" style="font-size:11px;line-height:1.5;margin-top:12px">{note_html}</p>'
            f'</div>'
        )

    race_debrief_section = race_debrief_html()

    def season_goal_html() -> str:
        # One free-text season goal, entirely client-side (db-backed
        # singleton doc, same pattern as the injury log). "Check my
        # progress" asks the AI to weigh it against the same real synced
        # data everything else here uses, rather than the athlete having
        # to self-assess.
        note_html = t(
            "goal_note",
            "The progress check is AI-generated from your synced training data — an honest read, not a guarantee.",
        )
        return (
            f'<div class="card" id="season-goal-card">'
            f'<div class="subsection-head first">{t("h2_season_goal", "Season goal")}</div>'
            f'<div id="goal-empty">'
            f'<p class="muted" style="font-size:11.5px;line-height:1.5;margin-bottom:12px">'
            f'{t("goal_intro", "What are you working toward this season? Write it in your own words — a time, a distance, a feeling, whatever matters to you.")}</p>'
            f'<div class="coach-form">'
            f'<input id="goal-input" type="text" autocomplete="off" maxlength="200" '
            f'data-i18n-placeholder="goal_placeholder" placeholder="e.g. Break 1:10 at my next sprint tri" />'
            f'<button type="button" id="goal-save-btn" data-i18n="goal_save_btn">Set goal</button>'
            f'</div>'
            f'</div>'
            f'<div id="goal-content" hidden>'
            f'<p id="goal-text" style="font-size:13px;font-weight:600;color:var(--text-primary);line-height:1.4"></p>'
            f'<div class="coach-form" style="margin-top:10px">'
            f'<button type="button" id="goal-progress-btn" class="food-log-reset" data-i18n="goal_progress_btn">Check my progress</button>'
            f'<button type="button" id="goal-edit-btn" class="food-log-reset" data-i18n="goal_edit_btn">Change goal</button>'
            f'</div>'
            f'<p class="muted" id="goal-status" style="font-size:11.5px;margin-top:8px" hidden></p>'
            f'<div id="goal-progress-result" hidden style="margin-top:14px">'
            f'<p class="nutrition-history-label">{t("goal_progress_label", "Progress check")}</p>'
            f'<p id="goal-progress-text" style="font-size:12.5px;line-height:1.6;color:var(--text-primary)"></p>'
            f'</div>'
            f'<p class="muted" style="font-size:11px;line-height:1.5;margin-top:12px">{note_html}</p>'
            f'</div>'
            f'</div>'
        )

    season_goal_section = season_goal_html()

    def race_history_html() -> str:
        # Every logged race result in one timeline, newest first -- the
        # debrief card only ever shows the single most recent past race, so
        # this is the only place trends across races become visible.
        return (
            f'<div class="card" id="race-history-card" hidden>'
            f'<div class="subsection-head first">{t("h2_race_history", "Race history")}</div>'
            f'<p class="muted" style="font-size:11.5px;line-height:1.5;margin-bottom:4px">'
            f'{t("race_history_intro", "Every race you have logged, with its result if you saved one.")}</p>'
            f'<div id="race-history-list" class="injury-list" style="margin-top:10px"></div>'
            f'</div>'
        )

    race_history_section = race_history_html()

    def gear_tracker_html() -> str:
        # Cumulative km since a gear item was registered, summed from real
        # synced activities client-side -- entirely derived, nothing here is
        # self-reported except the item's name and start date.
        type_chips = "".join(
            f'<button type="button" class="pill-select-btn" data-gear-type="{key}" data-i18n="{i18n_key}">{fallback}</button>'
            for key, i18n_key, fallback, _sport, _thresh in GEAR_TYPES
        )
        return (
            f'<div class="card" style="margin-top:14px" id="gear-tracker-card">'
            f'<div class="subsection-head first">{t("h2_gear", "Gear")}</div>'
            f'<p class="muted" style="font-size:11.5px;line-height:1.5;margin-bottom:10px">'
            f'{t("gear_intro", "Track mileage on shoes or a bike drivetrain against your real synced km, so replacement isn’t a guess.")}</p>'
            f'<div class="pill-select-row" id="gear-type-row">{type_chips}</div>'
            f'<label class="nutrition-history-label" for="gear-name" style="margin-top:10px">{t("gear_name_label", "Name")}</label>'
            f'<div class="coach-form">'
            f'<input id="gear-name" type="text" autocomplete="off" maxlength="60" '
            f'data-i18n-placeholder="gear_name_placeholder" placeholder="e.g. Blue Nikes" />'
            f'</div>'
            f'<label class="nutrition-history-label" for="gear-start-date" style="margin-top:10px">{t("gear_start_date_label", "In use since")}</label>'
            f'<div class="coach-form">'
            f'<input id="gear-start-date" type="date" />'
            f'<button type="button" id="gear-add-btn" data-i18n="gear_add_btn">Add gear</button>'
            f'</div>'
            f'<p class="muted" id="gear-add-status" style="font-size:11.5px;margin-top:8px" hidden></p>'
            f'<div id="gear-list" class="injury-list" style="margin-top:12px"></div>'
            f'<p class="muted" style="font-size:11px;line-height:1.5;margin-top:12px" data-i18n="gear_note">Estimated from synced activity distance only — doesn’t know about miles from before you registered the item, or use outside logged training.</p>'
            f'</div>'
        )

    gear_tracker_section = gear_tracker_html()

    def weekly_digest_html() -> str:
        # A single AI-written paragraph tying together plan adherence,
        # recovery trend and nutrition for the current week -- everything
        # else here is a separate card you'd have to visit on its own.
        note_html = t(
            "digest_note",
            "AI-generated from this week's synced training, recovery check-ins and nutrition — regenerate any time, it always reads the latest.",
        )
        return (
            f'<div class="card" style="margin-bottom:14px" id="weekly-digest-card">'
            f'<div class="subsection-head first">{t("h2_weekly_digest", "This week, in short")}</div>'
            f'<div id="digest-empty">'
            f'<button type="button" id="digest-generate-btn" data-i18n="digest_generate_btn">Get this week’s digest</button>'
            f'<p class="muted" id="digest-status" style="font-size:11.5px;margin-top:10px" hidden></p>'
            f'</div>'
            f'<div id="digest-content" hidden>'
            f'<p id="digest-text" style="font-size:12.5px;line-height:1.6;color:var(--text-primary)"></p>'
            f'<button type="button" id="digest-regenerate-btn" class="food-log-reset" style="margin-top:10px" data-i18n="digest_regenerate_btn">Regenerate</button>'
            f'<p class="muted" id="digest-status-2" style="font-size:11.5px;margin-top:8px" hidden></p>'
            f'<p class="muted" style="font-size:11px;line-height:1.5;margin-top:12px">{note_html}</p>'
            f'</div>'
            f'</div>'
        )

    weekly_digest_section = weekly_digest_html()

    def home_summary_html() -> str:
        # A compact, computed-not-AI snapshot near the top of Home -- next
        # race and taper status, this week's plan adherence if a plan
        # exists, and any unresolved injuries. Meant to be glanceable by
        # anyone who opens this page, not just the athlete mid-workout.
        return (
            f'<div class="card" id="home-summary-card" hidden style="margin-bottom:14px">'
            f'<div class="subsection-head first">{t("h2_home_summary", "At a glance")}</div>'
            f'<ul id="home-summary-list" class="trend-list"></ul>'
            f'</div>'
        )

    home_summary_section = home_summary_html()

    def why_tired_html() -> str:
        return (
            f'<div class="card" id="why-tired-card" style="margin-bottom:14px">'
            f'<div class="subsection-head first">{t("h2_why_tired", "Why do I feel like this today?")}</div>'
            f'<div id="why-tired-empty">'
            f'<button type="button" id="why-tired-btn" data-i18n="why_tired_btn">Ask the coach</button>'
            f'<p class="muted" id="why-tired-status" style="font-size:11.5px;margin-top:10px" hidden></p>'
            f'</div>'
            f'<div id="why-tired-content" hidden>'
            f'<p id="why-tired-text" style="font-size:12.5px;line-height:1.6;color:var(--text-primary)"></p>'
            f'<button type="button" id="why-tired-regenerate-btn" class="food-log-reset" style="margin-top:10px" data-i18n="why_tired_regenerate_btn">Ask again</button>'
            f'</div>'
            f'</div>'
        )

    why_tired_section = why_tired_html()

    def recovery_checkin_html() -> str:
        # Subjective self-report (soreness/mood), separate from the
        # objective Garmin readiness gauge on Home — the watch can't tell
        # you your legs feel heavy or your motivation is low, only this can.
        scale_btns = "".join(f'<button type="button" class="scale-btn" data-value="{i}">{i}</button>' for i in range(1, 6))
        trend_note = t(
            "recovery_trend_note",
            "Self-reported, not from Garmin — a grey tick means no check-in that day, not a good day.",
        )
        return (
            f'<div class="card">'
            f'<div class="subsection-head first">{t("recovery_checkin_title", "How are you feeling today?")}</div>'
            f'<p class="nutrition-history-label">{t("recovery_soreness_label", "Soreness")}</p>'
            f'<div class="scale-row" id="recovery-soreness-row">{scale_btns}</div>'
            f'<p class="scale-note">{t("recovery_soreness_note", "1 = fresh, 5 = very sore")}</p>'
            f'<p class="nutrition-history-label">{t("recovery_mood_label", "Mood")}</p>'
            f'<div class="scale-row" id="recovery-mood-row">{scale_btns}</div>'
            f'<p class="scale-note">{t("recovery_mood_note", "1 = rough, 5 = great")}</p>'
            f'<div class="coach-form">'
            f'<input id="recovery-note" type="text" autocomplete="off" maxlength="140" '
            f'data-i18n-placeholder="recovery_note_placeholder" placeholder="Optional note…" />'
            f'<button type="button" id="recovery-save" data-i18n="recovery_save">Save today’s check-in</button>'
            f'</div>'
            f'<p class="muted" id="recovery-status" style="font-size:11px;margin-top:8px" hidden></p>'
            f'<div class="subsection-head">{t("recovery_trend_title", "Last 7 days")}</div>'
            f'<p class="nutrition-history-label">{t("recovery_soreness_label", "Soreness")}</p>'
            f'<div id="recovery-soreness-trend-strip" class="season-strip"></div>'
            f'<div id="recovery-soreness-trend-labels" class="season-labels"></div>'
            f'<p class="nutrition-history-label" style="margin-top:16px">{t("recovery_mood_label", "Mood")}</p>'
            f'<div id="recovery-mood-trend-strip" class="season-strip"></div>'
            f'<div id="recovery-mood-trend-labels" class="season-labels"></div>'
            f'<p class="muted" style="font-size:11px;line-height:1.5;margin-top:8px">{trend_note}</p>'
            f'</div>'
        )

    def injury_log_html() -> str:
        part_chips = "".join(
            f'<button type="button" class="pill-select-btn" data-part="{key}" data-i18n="{i18n_key}">{fallback}</button>'
            for key, i18n_key, fallback in BODY_PARTS
        )
        severity_btns = "".join(f'<button type="button" class="scale-btn" data-value="{i}">{i}</button>' for i in range(1, 6))
        log_note = t(
            "injury_log_note",
            "Log anything that hurts, however minor — catching it early beats training through it.",
        )
        return (
            f'<div class="card">'
            f'<div class="subsection-head first">{t("h2_injury_log", "Injury / pain log")}</div>'
            f'<p class="muted" style="font-size:11.5px;line-height:1.5;margin-bottom:12px">{log_note}</p>'
            f'<p class="nutrition-history-label">{t("injury_part_label", "Where")}</p>'
            f'<div class="pill-select-row" id="injury-part-row">{part_chips}</div>'
            f'<p class="nutrition-history-label" style="margin-top:14px">{t("injury_severity_label", "Severity")}</p>'
            f'<div class="scale-row" id="injury-severity-row">{severity_btns}</div>'
            f'<p class="scale-note">{t("injury_severity_note", "1 = mild, 5 = severe")}</p>'
            f'<div class="coach-form">'
            f'<input id="injury-note" type="text" autocomplete="off" maxlength="140" '
            f'data-i18n-placeholder="injury_note_placeholder" placeholder="Optional note…" />'
            f'<button type="button" id="injury-log-btn" data-i18n="injury_log_btn">Log it</button>'
            f'</div>'
            f'<div id="injury-list" class="injury-list"></div>'
            f'</div>'
        )

    def strength_log_html() -> str:
        # Strava/Garmin only sync swim/bike/run here — strength work never
        # shows up as an activity, so it's tracked the same lightweight way
        # as everything else self-reported in this app: tap, store locally.
        type_chips = "".join(
            f'<button type="button" class="pill-select-btn" data-type="{key}" data-i18n="{i18n_key}">{fallback}</button>'
            for key, i18n_key, fallback in STRENGTH_TYPES
        )
        trend_note = t(
            "strength_trend_note",
            "Which days had a logged strength session — not from Garmin, self-tracked here since strength work isn't synced.",
        )
        return (
            f'<div class="card">'
            f'<div class="subsection-head first">{t("strength_log_title", "Log a strength session")}</div>'
            f'<p class="nutrition-history-label">{t("strength_type_label", "Type")}</p>'
            f'<div class="pill-select-row" id="strength-type-row">{type_chips}</div>'
            f'<div class="coach-form">'
            f'<input id="strength-note" type="text" autocomplete="off" maxlength="140" '
            f'data-i18n-placeholder="strength_note_placeholder" placeholder="Optional note…" />'
            f'<button type="button" id="strength-log-btn" data-i18n="strength_log_btn">Log session</button>'
            f'</div>'
            f'<p class="nutrition-history-label" style="margin-top:14px">{t("strength_today_label", "Logged today")}</p>'
            f'<div id="strength-today-list" class="pill-select-row"></div>'
            f'<div class="subsection-head">{t("strength_trend_title", "Last 7 days")}</div>'
            f'<div id="strength-trend-grid" class="meal-timing-grid"></div>'
            f'<p class="muted" style="font-size:11px;line-height:1.5;margin-top:8px">{trend_note}</p>'
            f'</div>'
        )

    recovery_section = recovery_checkin_html() + injury_log_html()
    strength_log_section = strength_log_html()

    def strength_routine_html() -> str:
        # AI-generated strength work (via "sample") appropriate to the
        # current race phase (base/build/taper) and any logged injuries —
        # the log above tracks THAT sessions happened, this is the only
        # place that says WHAT to actually do in one. A single routine,
        # not tied to a specific race, stored as one db doc (same singleton
        # pattern as the injury log and season goal).
        note_html = t(
            "strength_routine_note",
            "AI-generated from your current training phase and any logged injuries — a starting point to adjust "
            "with a coach or trainer, not a fixed prescription. Regenerate after your race phase changes or a "
            "new injury is logged.",
        )
        return (
            f'<div class="card" style="margin-top:14px" id="strength-routine-card">'
            f'<div class="subsection-head first">{t("h2_strength_routine", "Strength program")} '
            f'<span id="strength-routine-phase-label" class="stat-sub"></span></div>'
            f'<div id="strength-routine-empty">'
            f'<p class="muted" style="font-size:11.5px;line-height:1.5;margin-bottom:12px">'
            f'{t("strength_routine_intro", "What to actually do in a strength session — chosen for where you are in your training, not a generic gym routine.")}</p>'
            f'<button type="button" id="strength-routine-generate-btn" data-i18n="strength_routine_generate_btn">Build my strength routine</button>'
            f'<p class="muted" id="strength-routine-status" style="font-size:11.5px;margin-top:10px" hidden></p>'
            f'</div>'
            f'<div id="strength-routine-content" hidden>'
            f'<p style="font-size:13px;font-weight:600;color:var(--text-primary);line-height:1.4" id="strength-routine-focus"></p>'
            f'<p class="nutrition-history-label" style="margin-top:12px">{t("strength_routine_exercises_label", "Exercises")} '
            f'<span id="strength-routine-sessions" class="gut-badge"></span></p>'
            f'<div id="strength-routine-list" class="injury-list"></div>'
            f'<p class="muted" style="font-size:11.5px;line-height:1.5;margin-top:10px" id="strength-routine-tie-note"></p>'
            f'<button type="button" id="strength-routine-regenerate-btn" class="food-log-reset" style="margin-top:14px" data-i18n="strength_routine_regenerate_btn">Regenerate</button>'
            f'<p class="muted" id="strength-routine-status-2" style="font-size:11.5px;margin-top:8px" hidden></p>'
            f'<p class="muted" style="font-size:11px;line-height:1.5;margin-top:12px">{note_html}</p>'
            f'</div>'
            f'</div>'
        )

    strength_routine_section = strength_routine_html()

    def compare_html() -> str:
        # Entirely static, server-rendered reference content — no AI, no
        # per-viewer data — researched against each app's own current
        # pricing/help pages (see each card's sources) rather than guessed
        # from memory, same standard as the nutrition literature review.
        # Categorical hues per the dataviz skill's validated dark-mode
        # order (blue/orange/aqua/yellow/magenta) — passes CVD separation
        # and normal-vision floor checks for 5 adjacent categories on this
        # app's dark surface (validated via scripts/validate_palette.js).
        CHART_HUES = ["#ff9500", "#0a84ff", "#30b0c7", "#5e5ce6", "#ff2d55"]
        # bar_chart() treats a falsy value as "nothing to show" (no bar, no
        # label) — right for "0 activities that day" elsewhere, wrong here,
        # where 0 means "free" and deserves a visible bar and label just as
        # much as a paid tier. A tiny nonzero placeholder (< $1, so it never
        # collides with a real price) sidesteps that without touching the
        # shared helper's behavior for its other callers.
        FREE_PLACEHOLDER = 0.01
        cost_points = [{
            "label": "Endural",
            "value": FREE_PLACEHOLDER,
            "color": CHART_HUES[0],
            "tooltip": "Endural: free",
        }]
        for (key, name, _tagline, pricing, cost_usd, _they_have, _instead, _sources), hue in zip(COMPARE_APPS, CHART_HUES[1:]):
            cost_points.append({
                "label": name,
                "value": cost_usd or FREE_PLACEHOLDER,
                "color": hue,
                "tooltip": f"{name}: {'free (core toolset)' if not cost_usd else f'${cost_usd:,.2f}/yr'} — {pricing}",
            })
        cost_chart_svg = bar_chart(
            cost_points, width=640, height=200, bar_max_w=48,
            value_fmt=lambda v: "Free" if v < 1 else f"${v:,.0f}",
        )

        app_cards = []
        for key, name, tagline, pricing, _cost_usd, they_have, instead, sources in COMPARE_APPS:
            they_have_html = "".join(f"<li>{esc(item)}</li>" for item in they_have)
            instead_html = "".join(f"<li>{esc(item)}</li>" for item in instead)
            sources_html = "".join(
                f"<li><a href=\"{esc(url)}\" target=\"_blank\" rel=\"noopener\" class=\"muted\">{esc(title)}</a></li>"
                for title, url in sources
            )
            app_cards.append(
                f'<details class="insight" id="compare-{key}">'
                f'<summary><h3>{esc(name)} <span class="stat-sub">{esc(tagline)}</span></h3></summary>'
                f'<div class="stat-detail">'
                f'<p class="muted" style="font-size:11.5px">{esc(pricing)}</p>'
                f'<p style="font-size:12px;font-weight:600;margin-top:10px" data-i18n="compare_they_have">What it does well</p>'
                f'<ul class="citation-list" style="font-size:12.5px">{they_have_html}</ul>'
                f'<p style="font-size:12px;font-weight:600;margin-top:10px" data-i18n="compare_instead">What this app has instead</p>'
                f'<ul class="citation-list" style="font-size:12.5px">{instead_html}</ul>'
                f'<p class="muted" style="font-size:10.5px;margin-top:10px" data-i18n="compare_sources_label">Sources</p>'
                f'<ul class="citation-list" style="font-size:10.5px">{sources_html}</ul>'
                f'</div></details>'
            )
        # Feature-at-a-glance matrix: reuses the meal-timing grid's existing
        # flex-column layout (already proven at this phone width elsewhere
        # in the app) rather than a wide table, which wouldn't fit. Status
        # is shape-plus-color (✓/~/✗, not a plain colored dot) so it never
        # reads as color alone, using the app's existing reserved status
        # palette (good/warning/critical) for exactly the state-encoding
        # job it's meant for.
        MATRIX_ICONS = {
            "yes": ("✓", STATUS["good"]),
            "partial": ("~", STATUS["warning"]),
            "no": ("✕", STATUS["critical"]),
        }
        matrix_header_html = "".join(
            f'<div class="meal-timing-day"><span class="meal-timing-day-label" '
            f'style="font-size:10px;font-weight:700;color:var(--text-secondary)">{esc(col)}</span></div>'
            for col in COMPARE_MATRIX_COLUMNS
        )
        matrix_rows_html = ""
        for feature, states in COMPARE_FEATURE_MATRIX:
            cells_html = "".join(
                f'<div class="meal-timing-day"><span style="font-size:16px;font-weight:700;'
                f'color:{MATRIX_ICONS[s][1]}">{MATRIX_ICONS[s][0]}</span></div>'
                for s in states
            )
            matrix_rows_html += (
                f'<p class="nutrition-history-label" style="margin-top:14px">{esc(feature)}</p>'
                f'<div class="meal-timing-grid">{cells_html}</div>'
            )
        matrix_legend_html = (
            f'<div style="display:flex;gap:14px;flex-wrap:wrap;margin-top:12px">'
            f'<span style="font-size:11px;color:var(--text-secondary)">'
            f'<span style="color:{STATUS["good"]};font-weight:700">✓</span> {t("compare_legend_yes", "Yes")}</span>'
            f'<span style="font-size:11px;color:var(--text-secondary)">'
            f'<span style="color:{STATUS["warning"]};font-weight:700">~</span> {t("compare_legend_partial", "Partial / paid tier only")}</span>'
            f'<span style="font-size:11px;color:var(--text-secondary)">'
            f'<span style="color:{STATUS["critical"]};font-weight:700">✕</span> {t("compare_legend_no", "No")}</span>'
            f'</div>'
            f'<p class="muted" style="font-size:10px;margin-top:6px" data-i18n="compare_matrix_abbrev">'
            f'TP = TrainingPeaks · IC = intervals.icu</p>'
        )

        limits_items = [
            "Single athlete only — no browsing, following, or comparing anyone else's training",
            "The AI coach is grounded in this athlete's real data, but it isn't a certified coach's judgment",
            "Depends entirely on Garmin's hourly sync — a ride Garmin hasn't picked up yet won't show here until the next pass",
            "No structured workout files pushed to a bike computer or watch — a generated plan is read and followed manually",
            "No dedicated wearable — recovery numbers use whatever the Garmin device already reports, not a purpose-built sensor",
            "A web dashboard, not an installed phone app — no push notifications, no offline mode",
        ]
        limits_html = "".join(f"<li>{esc(item)}</li>" for item in limits_items)
        return (
            f'<div class="card">'
            f'<div class="subsection-head first">{t("compare_apps_label", "Compared against")}</div>'
            f'<p class="muted" style="font-size:11.5px;line-height:1.5;margin-bottom:14px">'
            f'{t("compare_intro", "This isn’t a company or a product — it’s a single-athlete dashboard built from your own synced Garmin data, free to run. These are the real, widely-used apps it gets compared to. Where they’re genuinely stronger, this page says so.")}</p>'
            f'<p class="nutrition-history-label">{t("compare_cost_chart_label", "Annual cost")}</p>'
            f'{cost_chart_svg}'
            f'<p class="muted" style="font-size:10.5px;line-height:1.5;margin:6px 0 16px" data-i18n="compare_cost_chart_note">'
            f'Cheapest tier that unlocks each app’s core training features — cost isn’t the same as value, see the cards below for what each price actually buys.</p>'
            f'<p class="nutrition-history-label" style="margin-top:6px">{t("compare_matrix_label", "Feature at a glance")}</p>'
            f'<div class="meal-timing-grid">{matrix_header_html}</div>'
            f'{matrix_rows_html}'
            f'{matrix_legend_html}'
            f'{"".join(app_cards)}'
            f'</div>'
            f'<div class="card" style="margin-top:14px">'
            f'<div class="subsection-head first">{t("h2_compare_limits", "Where this app is behind")}</div>'
            f'<ul class="citation-list" style="font-size:12.5px">{limits_html}</ul>'
            f'</div>'
        )

    compare_section = compare_html()

    # Sidebar nav: each item gets a trailing dot span, shown/hidden client
    # side by the unread-indicator IIFE below rather than at build time
    # (whether a page has "new since last visit" content is a per-viewer,
    # per-page-load fact, not something the build knows).
    NAV_ITEMS = [
        ("home", "home", "nav_home", "Home"),
        ("fitness", "fitness", "nav_fitness", "Fitness"),
        ("metrics", "metrics", "nav_numbers", "Metrics"),
        ("totals", "totals", "nav_totals", "Totals"),
        ("calendar", "calendar", "nav_calendar", "Calendar"),
        ("season", "season", "nav_season", "Season"),
        ("activities", "activities", "nav_activities", "Activities"),
        ("records", "records", "nav_records", "Records"),
        ("insights", "insights", "nav_insights", "Insights"),
        ("fuel", "fuel", "nav_fuel", "Fuel"),
        ("rollstretch", "rollstretch", "nav_rollstretch", "Roll & Stretch"),
        ("school", "school", "nav_school", "School"),
        ("project", "project", "nav_project", "Project"),
        ("recovery", "recovery", "nav_recovery", "Recovery"),
        ("coach", "coach", "nav_coach", "Coach"),
        ("connections", "connections", "nav_connections", "Connections"),
        ("compare", "compare", "nav_compare", "Compare"),
    ]
    NAV_ITEMS = [n for n in NAV_ITEMS if n[0] not in HIDDEN_PAGES]
    TAB_ITEMS = [("home", "nav_home", "Home"), ("fitness", "nav_fitness", "Fitness"),
                 ("activities", "nav_activities", "Activities"), ("fuel", "nav_fuel", "Fuel"),
                 ("more", "nav_more", "More")]
    tabbar_html = (
        '<nav id="tabbar" class="tabbar" aria-label="Sections"><span class="tabbar-lens" aria-hidden="true"></span>'
        + "".join(
            f'<button type="button" class="tab" data-tab="{key}">{nav_icon(key)}<span>{t(i18n_key, fallback)}</span></button>'
            for key, i18n_key, fallback in TAB_ITEMS
        )
        + "</nav>"
    )
    nav_items_html = "".join(
        f'<button type="button" class="nav-item{" active" if page == "home" else ""}" data-page="{page}">'
        f'{nav_icon(icon)}<span>{t(i18n_key, fallback)}</span>'
        f'<span class="nav-dot" aria-hidden="true"></span></button>'
        for page, icon, i18n_key, fallback in NAV_ITEMS
    )

    athlete_context = build_athlete_context(
        wellness_by_date, recent_dates, activities, insights, nutrition, weight_kg
    )
    athlete_context_js = json.dumps(athlete_context)
    school_js = school_js.replace("__ATHLETE_CONTEXT__", athlete_context_js.replace("</", "<\\/"))
    i18n_json = json.dumps(I18N, ensure_ascii=False)

    generated = datetime.now().strftime("%Y-%m-%d %H:%M")
    span_txt = f"{ordered_dates[0]} → {ordered_dates[-1]}" if ordered_dates else "no data yet"

    html_out = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Endural</title>
<link rel="icon" type="image/svg+xml" href="{FAVICON_HREF}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&amp;display=swap">
<script>
  // Hide the shell until the entrance timeline starts (see the failsafe in CSS).
  if (!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches)) {{
    document.documentElement.classList.add("entry-pending");
  }}
</script>
<style>
  /* ======================================================================
     Endural — iOS-style system. Grouped backgrounds, rounded cards, system
     type, generous spacing. No grids, brackets, glows or filters: every
     effect here is cheap to paint, so expanding/scrolling stays smooth.
     ====================================================================== */
  :root {{
    color-scheme: light;
    --page: #F0F9FF;
    --surface-1: #ffffff;
    --surface-2: #f2f2f7;
    --fill: rgba(118,118,128,.12);
    --fill-strong: rgba(118,118,128,.2);
    --seg-active: #ffffff;
    --text-primary: #000000;
    --text-secondary: rgba(60,60,67,.64);
    --text-muted: rgba(60,60,67,.46);
    --grid: rgba(60,60,67,.12);
    --axis: rgba(60,60,67,.24);
    --border: rgba(60,60,67,.12);
    --accent: #f28a00;
    --accent-2: #5856d6;
    --on-accent: #ffffff;
    --ring: rgba(242,138,0,.14);
    --sidebar-bg: rgba(255,255,255,.72);
    --card-shadow: 0 1px 1px rgba(0,0,0,.02), 0 4px 18px rgba(0,0,0,.045);
    /* Liquid Glass materials. Content cards are translucent with a specular
       rim (no backdrop blur — the ambient light behind them is already soft,
       so blur would cost frames for nothing); floating chrome gets real blur. */
    --glass-fill: rgba(255,255,255,.58);
    --glass-sheen: linear-gradient(160deg, rgba(255,255,255,.6) 0%, rgba(255,255,255,.14) 32%, rgba(255,255,255,0) 58%);
    --glass-rim: inset 0 1px 0 rgba(255,255,255,.95), inset 0 0 0 1px rgba(255,255,255,.55);
    --glass-shadow: 0 1px 2px rgba(20,20,50,.04), 0 14px 34px -14px rgba(30,30,80,.2);
    --chrome-fill: rgba(255,255,255,.52);
    --chrome-rim: inset 1px 1px 0 rgba(255,255,255,.9), inset -1px -1px 0 rgba(255,255,255,.4), inset 0 0 0 1px rgba(255,255,255,.35);
    --chrome-shadow: 0 10px 34px -8px rgba(20,20,60,.22), 0 2px 6px rgba(0,0,0,.04);
    --inset-fill: rgba(118,118,128,.08);
    --lens-fill: rgba(118,118,128,.16);
    --map-land: #e7ecdf;
    --map-wood: #cfe2c1;
    --map-urban: #e4e2dd;
    --map-water: #a7cde6;
    --map-road: #ffffff;
    --map-road-casing: #cdc8bd;
    --map-road-minor: #fbfaf6;
    --map-label: #3f4549;
    --map-label-halo: rgba(255,255,255,.85);
    --map-relief-opacity: .7;
    --route: #fc5200;
    --route-casing: #ffffff;
    /* Sky background: a soft sky-blue wash at the top settling into very light blue. */
    --ambient:
      linear-gradient(180deg, rgba(135,206,235,.42) 0%, rgba(186,226,246,.22) 34%, rgba(240,249,255,0) 62%),
      radial-gradient(55% 42% at 88% 0%, rgba(59,130,246,.16), transparent 70%),
      radial-gradient(48% 38% at 4% 100%, rgba(135,206,235,.22), transparent 70%);
    /* Corner sizes: one small scale used everywhere. Parts sitting tightly
       inside another rounded part use the outer size minus the gap. */
    --r-xl: 28px; --r-card: 20px; --r-tile: 14px; --r-inner: 10px; --r-sm: 6px;
    --radius-card: var(--r-card);
    --radius-tile: var(--r-tile);
    --ease-ios: cubic-bezier(.32,.72,0,1);
    --ease-out: cubic-bezier(.22,1,.36,1);
    --font-display: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Inter", "Helvetica Neue", "Segoe UI", Roboto, sans-serif;
    --font-body: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Inter", "Helvetica Neue", "Segoe UI", Roboto, sans-serif;
    --font-num: ui-rounded, "SF Pro Rounded", -apple-system, BlinkMacSystemFont, "Inter", "Helvetica Neue", sans-serif;
    /* Legacy name kept for the many rules/charts that use it: numbers now
       use the system face with tabular figures, not a monospace font. */
    --font-mono: var(--font-body);
  }}
  @media (prefers-color-scheme: dark) {{
    :root:not([data-theme="light"]) {{
      color-scheme: dark;
      --page: #0A1628;
      --surface-1: #1c1c1e;
      --surface-2: #2c2c2e;
      --fill: rgba(118,118,128,.24);
      --fill-strong: rgba(118,118,128,.34);
      --seg-active: #636366;
      --text-primary: #ffffff;
      --text-secondary: rgba(235,235,245,.64);
      --text-muted: rgba(235,235,245,.42);
      --grid: rgba(84,84,88,.6);
      --axis: rgba(235,235,245,.22);
      --border: rgba(255,255,255,.08);
      --accent: #ff9f0a;
      --accent-2: #5e5ce6;
      --ring: rgba(255,159,10,.16);
      --sidebar-bg: rgba(28,28,30,.78);
      --card-shadow: none;
    --glass-fill: rgba(40,40,46,.5);
    --glass-sheen: linear-gradient(160deg, rgba(255,255,255,.1) 0%, rgba(255,255,255,.025) 32%, rgba(255,255,255,0) 58%);
    --glass-rim: inset 0 1px 0 rgba(255,255,255,.16), inset 0 0 0 1px rgba(255,255,255,.07);
    --glass-shadow: 0 18px 40px -18px rgba(0,0,0,.8);
    --chrome-fill: rgba(44,44,50,.46);
    --chrome-rim: inset 1px 1px 0 rgba(255,255,255,.2), inset -1px -1px 0 rgba(255,255,255,.06), inset 0 0 0 1px rgba(255,255,255,.08);
    --chrome-shadow: 0 12px 36px -8px rgba(0,0,0,.6);
    --inset-fill: rgba(255,255,255,.055);
    --lens-fill: rgba(255,255,255,.14);
    --map-land: #5b7a72;
    --map-wood: #587f6f;
    --map-urban: #6c7779;
    --map-water: #4f7590;
    --map-road: rgba(255,255,255,.78);
    --map-road-casing: rgba(30,45,50,.22);
    --map-road-minor: rgba(255,255,255,.4);
    --map-label: #ffffff;
    --map-label-halo: rgba(30,48,54,.6);
    --map-relief-opacity: .55;
    --route: #fc5200;
    --route-casing: rgba(255,255,255,.55);
    /* Night-sky background: deep blue with a sky-blue glow at the top. */
    --ambient:
      linear-gradient(180deg, rgba(59,130,246,.26) 0%, rgba(135,206,235,.1) 34%, rgba(10,22,40,0) 62%),
      radial-gradient(55% 42% at 88% 0%, rgba(135,206,235,.16), transparent 70%),
      radial-gradient(48% 38% at 4% 100%, rgba(59,130,246,.14), transparent 70%);
    }}
  }}
  :root[data-theme="dark"] {{
    color-scheme: dark;
    --page: #0A1628;
    --surface-1: #1c1c1e;
    --surface-2: #2c2c2e;
    --fill: rgba(118,118,128,.24);
    --fill-strong: rgba(118,118,128,.34);
    --seg-active: #636366;
    --text-primary: #ffffff;
    --text-secondary: rgba(235,235,245,.64);
    --text-muted: rgba(235,235,245,.42);
    --grid: rgba(84,84,88,.6);
    --axis: rgba(235,235,245,.22);
    --border: rgba(255,255,255,.08);
    --accent: #ff9f0a;
    --accent-2: #5e5ce6;
    --ring: rgba(255,159,10,.16);
    --sidebar-bg: rgba(28,28,30,.78);
    --card-shadow: none;
    --glass-fill: rgba(40,40,46,.5);
    --glass-sheen: linear-gradient(160deg, rgba(255,255,255,.1) 0%, rgba(255,255,255,.025) 32%, rgba(255,255,255,0) 58%);
    --glass-rim: inset 0 1px 0 rgba(255,255,255,.16), inset 0 0 0 1px rgba(255,255,255,.07);
    --glass-shadow: 0 18px 40px -18px rgba(0,0,0,.8);
    --chrome-fill: rgba(44,44,50,.46);
    --chrome-rim: inset 1px 1px 0 rgba(255,255,255,.2), inset -1px -1px 0 rgba(255,255,255,.06), inset 0 0 0 1px rgba(255,255,255,.08);
    --chrome-shadow: 0 12px 36px -8px rgba(0,0,0,.6);
    --inset-fill: rgba(255,255,255,.055);
    --lens-fill: rgba(255,255,255,.14);
    --map-land: #5b7a72;
    --map-wood: #587f6f;
    --map-urban: #6c7779;
    --map-water: #4f7590;
    --map-road: rgba(255,255,255,.78);
    --map-road-casing: rgba(30,45,50,.22);
    --map-road-minor: rgba(255,255,255,.4);
    --map-label: #ffffff;
    --map-label-halo: rgba(30,48,54,.6);
    --map-relief-opacity: .55;
    --route: #fc5200;
    --route-casing: rgba(255,255,255,.55);
    /* Night-sky background: deep blue with a sky-blue glow at the top. */
    --ambient:
      linear-gradient(180deg, rgba(59,130,246,.26) 0%, rgba(135,206,235,.1) 34%, rgba(10,22,40,0) 62%),
      radial-gradient(55% 42% at 88% 0%, rgba(135,206,235,.16), transparent 70%),
      radial-gradient(48% 38% at 4% 100%, rgba(59,130,246,.14), transparent 70%);
  }}
  :root[data-theme="light"] {{
    color-scheme: light;
    --page: #F0F9FF;
    --surface-1: #ffffff;
    --surface-2: #f2f2f7;
    --fill: rgba(118,118,128,.12);
    --fill-strong: rgba(118,118,128,.2);
    --seg-active: #ffffff;
    --text-primary: #000000;
    --text-secondary: rgba(60,60,67,.64);
    --text-muted: rgba(60,60,67,.46);
    --grid: rgba(60,60,67,.12);
    --axis: rgba(60,60,67,.24);
    --border: rgba(60,60,67,.12);
    --accent: #f28a00;
    --accent-2: #5856d6;
    --ring: rgba(242,138,0,.14);
    --sidebar-bg: rgba(255,255,255,.72);
    --card-shadow: 0 1px 1px rgba(0,0,0,.02), 0 4px 18px rgba(0,0,0,.045);
    /* Liquid Glass materials. Content cards are translucent with a specular
       rim (no backdrop blur — the ambient light behind them is already soft,
       so blur would cost frames for nothing); floating chrome gets real blur. */
    --glass-fill: rgba(255,255,255,.58);
    --glass-sheen: linear-gradient(160deg, rgba(255,255,255,.6) 0%, rgba(255,255,255,.14) 32%, rgba(255,255,255,0) 58%);
    --glass-rim: inset 0 1px 0 rgba(255,255,255,.95), inset 0 0 0 1px rgba(255,255,255,.55);
    --glass-shadow: 0 1px 2px rgba(20,20,50,.04), 0 14px 34px -14px rgba(30,30,80,.2);
    --chrome-fill: rgba(255,255,255,.52);
    --chrome-rim: inset 1px 1px 0 rgba(255,255,255,.9), inset -1px -1px 0 rgba(255,255,255,.4), inset 0 0 0 1px rgba(255,255,255,.35);
    --chrome-shadow: 0 10px 34px -8px rgba(20,20,60,.22), 0 2px 6px rgba(0,0,0,.04);
    --inset-fill: rgba(118,118,128,.08);
    --lens-fill: rgba(118,118,128,.16);
    --map-land: #e7ecdf;
    --map-wood: #cfe2c1;
    --map-urban: #e4e2dd;
    --map-water: #a7cde6;
    --map-road: #ffffff;
    --map-road-casing: #cdc8bd;
    --map-road-minor: #fbfaf6;
    --map-label: #3f4549;
    --map-label-halo: rgba(255,255,255,.85);
    --map-relief-opacity: .7;
    --route: #fc5200;
    --route-casing: #ffffff;
    /* Sky background: a soft sky-blue wash at the top settling into very light blue. */
    --ambient:
      linear-gradient(180deg, rgba(135,206,235,.42) 0%, rgba(186,226,246,.22) 34%, rgba(240,249,255,0) 62%),
      radial-gradient(55% 42% at 88% 0%, rgba(59,130,246,.16), transparent 70%),
      radial-gradient(48% 38% at 4% 100%, rgba(135,206,235,.22), transparent 70%);
  }}

  * {{ box-sizing: border-box; }}
  [hidden] {{ display: none !important; }}
  html {{ -webkit-text-size-adjust: 100%; }}
  body {{
    margin: 0;
    background: var(--page);
    color: var(--text-primary);
    font-family: var(--font-body);
    font-size: 15px; line-height: 1.42;
    -webkit-font-smoothing: antialiased; -moz-osx-font-smoothing: grayscale;
    -webkit-tap-highlight-color: transparent;
  }}
  /* Soft coloured light for the glass to sit on: painted once on a fixed
     layer, so scrolling never repaints it. */
  body::before {{
    content: ""; position: fixed; inset: 0; z-index: -1; pointer-events: none;
    background: var(--ambient);
  }}
  button, summary, .nav-item, .cal-cell, .food-chip, .chip-btn, .bar-col, .season-bar {{
    -webkit-tap-highlight-color: transparent; touch-action: manipulation;
  }}
  main {{ max-width: 760px; margin: 0 auto; padding: 40px 28px 96px; }}
  h1 {{
    font-family: var(--font-display); font-weight: 700; font-size: 34px; line-height: 1.12;
    letter-spacing: -0.026em; margin: 0 0 6px; text-wrap: balance;
  }}
  .subtitle {{ color: var(--text-secondary); font-size: 13px; line-height: 1.5; font-variant-numeric: tabular-nums; }}
  .head-row {{ display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; margin-bottom: 26px; }}
  .toc {{
    position: sticky; top: 0; z-index: 10; display: flex; align-items: center; gap: 6px;
    overflow-x: auto; background: var(--page); padding: 10px 0; margin-bottom: 8px;
    border-bottom: 1px solid var(--grid);
  }}
  .toc-label {{ font-weight: 700; font-size: 13px; color: var(--accent); flex: none; margin-right: 6px; }}
  .toc a {{
    flex: none; font-size: 13px; font-weight: 600; color: var(--text-primary); text-decoration: none;
    padding: 7px 14px; border-radius: 999px; background: var(--fill); white-space: nowrap;
  }}
  .settings-btn {{
    flex: none; margin-left: auto; width: 34px; height: 34px; border-radius: 50%;
    border: 0; background: var(--fill); color: var(--text-primary);
    font-size: 15px; cursor: pointer; display: flex; align-items: center; justify-content: center;
  }}
  .settings-panel {{
    position: fixed; inset: 0; z-index: 45; background: rgba(0,0,0,.22);
    display: flex; align-items: flex-start; justify-content: center; padding: 16vh 20px 20px;
  }}
  .settings-card {{
    width: 100%; max-width: 380px; background: var(--glass-sheen), var(--chrome-fill); border: 0;
    -webkit-backdrop-filter: blur(30px) saturate(190%); backdrop-filter: blur(30px) saturate(190%);
    border-radius: var(--r-xl); padding: 22px 22px 20px; box-shadow: var(--chrome-rim), 0 24px 70px rgba(0,0,0,.28);
  }}
  .settings-head {{ display: flex; align-items: center; justify-content: space-between; margin-bottom: 18px; }}
  .settings-head h3 {{ font-family: var(--font-display); font-weight: 700; font-size: 20px; letter-spacing: -0.02em; margin: 0; }}
  .settings-x {{
    width: 30px; height: 30px; border-radius: 50%; border: 0;
    background: var(--fill); color: var(--text-secondary); cursor: pointer; font-size: 12px; font-weight: 700;
  }}
  .settings-label {{ font-size: 12.5px; font-weight: 600; text-transform: uppercase;
                    letter-spacing: 0.03em; color: var(--text-secondary); margin: 0 0 10px 4px; }}
  .settings-langs {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 16px; }}
  .lang-btn {{
    font: inherit; font-size: 15px; font-weight: 500; padding: 12px; border-radius: var(--r-tile); border: 0;
    background: var(--fill); color: var(--text-primary); cursor: pointer; text-align: center;
    transition: background-color .2s ease, box-shadow .2s ease;
  }}
  .lang-btn.active {{ background: color-mix(in srgb, var(--accent) 14%, transparent); box-shadow: inset 0 0 0 1.5px var(--accent); color: var(--accent); font-weight: 600; }}
  .settings-note {{ font-size: 13px; color: var(--text-secondary); line-height: 1.5; margin: 0; }}

  h2 {{
    font-family: var(--font-display); font-weight: 700; font-size: 22px; line-height: 1.2;
    letter-spacing: -0.022em; color: var(--text-primary); margin: 44px 0 14px 2px; scroll-margin-top: 54px;
    display: flex; align-items: center; gap: 8px;
  }}
  .page > h2:first-child {{ margin-top: 30px; }}
  .ride-type {{
    font-size: 11.5px; font-weight: 600; color: var(--text-secondary);
    background: var(--fill); border-radius: 999px; padding: 2px 9px; margin-left: 6px;
    letter-spacing: 0;
  }}
  .gut-badge {{
    font-size: 12.5px; font-weight: 600; color: var(--accent); font-variant-numeric: tabular-nums;
    background: color-mix(in srgb, var(--accent) 14%, transparent);
    border-radius: 999px; padding: 2px 10px; margin-left: 8px; letter-spacing: 0;
  }}
  .gut-list {{ list-style: none; padding: 0; margin: 14px 0 0; display: flex; flex-direction: column; gap: 14px; }}
  .gut-item label {{ display: flex; align-items: center; gap: 12px; cursor: pointer; font-size: 15px; line-height: 1.35; }}
  .gut-item input {{ width: 22px; height: 22px; flex: none; accent-color: var(--accent); cursor: pointer; }}
  .gut-item.checked span {{ color: var(--text-muted); text-decoration: line-through; text-decoration-color: var(--text-muted); }}
  .race-checklist-group-label {{
    font-size: 12.5px; font-weight: 600; color: var(--text-secondary); text-transform: uppercase;
    letter-spacing: 0.03em; margin: 22px 0 0;
  }}
  .race-checklist-group-label:first-of-type {{ margin-top: 0; }}

  /* The food log always sits inside a .card, so it stays flat. */
  .food-log {{ background: transparent; border: 0; padding: 0; margin-bottom: 18px; }}
  .food-log-head {{ display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 14px; }}
  .food-log-head h3 {{ font-family: var(--font-display); font-weight: 700; font-size: 19px; letter-spacing: -0.02em; margin: 0; }}
  /* Secondary button: iOS grey capsule. */
  .food-log-reset {{
    font: inherit; font-size: 13.5px; font-weight: 600; color: var(--accent); background: var(--fill);
    border: 0; border-radius: 999px; padding: 7px 14px; cursor: pointer;
    transition: background-color .2s ease, transform .25s var(--ease-ios);
  }}
  .food-log-reset:hover {{ background: var(--fill-strong); }}
  .food-log-daterow {{ display: flex; align-items: center; gap: 10px; margin-bottom: 16px; }}
  .food-log-daterow label {{ font-size: 13.5px; color: var(--text-secondary); }}
  .food-log-date {{
    font: inherit; font-size: 15px; font-weight: 600; padding: 7px 12px; border-radius: var(--r-inner);
    border: 0; background: var(--fill); color: var(--text-primary); cursor: pointer;
  }}
  .food-log-date:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 1px; }}
  .pill-select-row {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 18px; }}
  .pill-select-btn {{
    font: inherit; font-size: 14px; font-weight: 500; padding: 8px 15px; border-radius: 999px;
    border: 0; background: var(--fill); color: var(--text-primary); cursor: pointer;
    transition: background-color .2s ease, color .2s ease, transform .25s var(--ease-ios);
  }}
  .pill-select-btn:hover {{ background: var(--fill-strong); }}
  .pill-select-btn:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 1px; }}
  .pill-select-btn.active {{ background: var(--accent); color: var(--on-accent); font-weight: 600; }}
  .scale-row {{ display: flex; gap: 8px; }}
  .scale-btn {{
    font: inherit; font-size: 15px; font-weight: 600; width: 42px; height: 42px; flex-shrink: 0;
    border-radius: 50%; border: 0; background: var(--fill); font-variant-numeric: tabular-nums;
    color: var(--text-primary); cursor: pointer; transition: background-color .2s ease, transform .25s var(--ease-ios);
  }}
  .scale-btn:hover {{ background: var(--fill-strong); }}
  .scale-btn:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 1px; }}
  .scale-btn.active {{ background: var(--accent); color: var(--on-accent); }}
  .scale-note {{ font-size: 13px; color: var(--text-secondary); margin: 8px 0 18px; }}
  .food-chips {{ display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 12px; }}
  .food-more-toggle {{
    font: inherit; font-size: 14px; font-weight: 600; color: var(--accent); background: none;
    border: none; padding: 4px 0; cursor: pointer; margin-bottom: 12px;
  }}
  .food-chips-more {{ background: var(--inset-fill); border: 0; border-radius: var(--r-tile); padding: 12px; margin-bottom: 6px; }}
  .food-chips-more[hidden] {{ display: none; }}
  .food-chip {{
    font: inherit; display: flex; flex-direction: column; align-items: flex-start; gap: 2px;
    padding: 10px 14px; border-radius: var(--r-tile); border: 0; background: var(--fill);
    color: var(--text-primary); cursor: pointer; text-align: left;
    transition: background-color .2s ease, transform .25s var(--ease-ios);
  }}
  .food-chip:hover {{ background: var(--fill-strong); }}
  .food-chip:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 1px; }}
  .food-chip span:first-child {{ font-size: 14px; font-weight: 600; }}
  .recent-added {{ margin: 2px 0 12px; min-width: 0; }}
  .recent-added[hidden] {{ display: none; }}
  .recent-added-head {{ display: flex; align-items: baseline; justify-content: space-between; gap: 8px; margin: 0 2px 6px; }}
  .recent-added-title {{ font-size: 13px; font-weight: 650; margin: 0; }}
  .recent-added-note {{ font-size: 11px; color: var(--text-secondary); }}
  .recent-added-list {{ display: flex; gap: 8px; overflow-x: auto; padding: 2px 0 6px; scroll-snap-type: x proximity; -webkit-overflow-scrolling: touch; scrollbar-width: none; }}
  .recent-added-list::-webkit-scrollbar {{ display: none; }}
  .ra-search {{ width: 100%; box-sizing: border-box; font: inherit; font-size: 14px; color: var(--text-primary); background: var(--fill);
    border: 1px solid transparent; border-radius: var(--r-inner); padding: 8px 12px; margin: 0 0 8px; }}
  .ra-search:focus {{ outline: none; border-color: var(--accent); }}
  .ra-nomatch {{ font-size: 12.5px; color: var(--text-secondary); margin: 2px 2px 8px; }}
  .ra-nomatch[hidden] {{ display: none; }}
  #food-photo-compose[hidden] {{ display: none; }}
  .snap-thumbs {{ display: flex; gap: 10px; flex-wrap: wrap; margin: 2px 0 6px; }}
  .snap-thumb {{ position: relative; width: 56px; height: 56px; }}
  .snap-thumb img {{ width: 100%; height: 100%; object-fit: cover; border-radius: var(--r-inner); cursor: pointer; display: block; }}
  .snap-thumb-x {{ position: absolute; top: -7px; right: -7px; width: 22px; height: 22px; border-radius: 50%; border: 0; padding: 0;
    background: var(--accent); color: var(--on-accent); font-size: 14px; line-height: 22px; cursor: pointer; }}
  .snap-count {{ font-size: 12px; color: var(--text-secondary); margin: 0 0 8px; }}
  .snap-count:empty {{ display: none; }}
  .snap-desc-label {{ display: block; font-size: 12.5px; font-weight: 650; color: var(--text-secondary); margin-bottom: 4px; }}
  .snap-desc {{ width: 100%; box-sizing: border-box; font: inherit; font-size: 14px; color: var(--text-primary); background: var(--fill);
    border: 1px solid transparent; border-radius: var(--r-inner); padding: 8px 11px; resize: vertical; }}
  .snap-desc:focus {{ outline: none; border-color: var(--accent); }}
  .snap-more {{ font-size: 13.5px; font-weight: 650; color: var(--accent); cursor: pointer; }}
  .snap-more[hidden] {{ display: none; }}
  .hero.hero-pending {{ display: block; text-align: center; }}
  .hero-pending-ring {{ width: 132px; height: 132px; margin: 12px auto 10px; border-radius: 50%; border: 10px solid var(--fill);
    display: flex; align-items: center; justify-content: center; font-family: var(--font-num); font-size: 44px; font-weight: 700; color: var(--text-muted); box-sizing: border-box; }}
  .hero-pending .hero-hint {{ max-width: 34em; margin-left: auto; margin-right: auto; line-height: 1.45; }}
  .hero-prev {{ margin-top: 10px; font-size: 13px; color: var(--text-secondary); }}
  .home-acts {{ padding-top: 4px; padding-bottom: 12px; }}
  .home-act {{ display: flex; align-items: flex-start; gap: 10px; padding: 11px 0; border-bottom: 1px solid var(--grid); }}
  .home-act .dot {{ margin-top: 6px; flex: none; }}
  .home-act .grow {{ flex: 1; min-width: 0; }}
  .home-act-name {{ font-size: 14.5px; font-weight: 650; overflow-wrap: anywhere; }}
  .home-act-meta {{ font-size: 12.5px; color: var(--text-secondary); margin-top: 2px; }}
  .home-act-load {{ flex: none; font-size: 11.5px; font-weight: 700; padding: 3px 9px; border-radius: 999px; background: var(--fill);
    color: var(--text-secondary); font-variant-numeric: tabular-nums; white-space: nowrap; }}
  .home-acts-all {{ font: inherit; font-size: 13px; font-weight: 650; border: 0; background: none; color: var(--accent); cursor: pointer; padding: 10px 0 0; }}
  .food-chips-title {{ margin: 0 2px 6px; }}
  .food-chips-title[hidden] {{ display: none; }}
  .recent-added-list.expanded {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); overflow: visible; scroll-snap-type: none; }}
  .recent-added-list.expanded .ra-item {{ width: auto; }}
  .ra-item {{ flex: none; width: 148px; text-align: left; font: inherit; border: 0; border-radius: var(--r-tile); padding: 10px 12px; background: var(--fill); color: var(--text-primary); cursor: pointer; display: flex; flex-direction: column; gap: 4px; position: relative; scroll-snap-align: start; transition: background .2s; }}
  .ra-name {{ font-size: 13px; font-weight: 600; line-height: 1.3; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; padding-right: 16px; min-height: 2.6em; }}
  .ra-macro {{ font-size: 11.5px; color: var(--text-secondary); font-variant-numeric: tabular-nums; }}
  .ra-plus {{ position: absolute; top: 8px; right: 10px; font-weight: 700; color: var(--accent); }}
  .ra-item.done {{ background: color-mix(in srgb, var(--accent) 18%, var(--fill)); }}
  .food-chip-macro {{ font-size: 12px; color: var(--text-secondary); font-variant-numeric: tabular-nums; }}
  .water-btn {{ flex-direction: row; font-size: 14px; font-weight: 600; }}
  .food-progress {{ display: flex; flex-direction: column; gap: 14px; margin-bottom: 12px; }}
  .food-progress-row {{ display: flex; justify-content: space-between; font-size: 14px; color: var(--text-secondary); font-variant-numeric: tabular-nums; }}
  .progress-track {{ height: 8px; border-radius: 999px; background: var(--fill); overflow: hidden; margin-top: 8px; }}
  .food-progress .progress-track {{ margin-top: -6px; }}
  .progress-fill {{ height: 100%; border-radius: 999px; transition: width .5s var(--ease-out); }}
  .food-log-list {{ display: flex; flex-direction: column; gap: 6px; }}
  .food-log-row {{ display: flex; align-items: center; gap: 8px; }}
  .food-log-item {{
    font: inherit; font-size: 13.5px; padding: 6px 12px; border-radius: 999px; border: 0;
    background: var(--fill); color: var(--text-primary); min-width: 0; overflow-wrap: anywhere;
  }}
  /* Remove = its own small button, apart from the label (undo bar below). */
  .tag-with-del {{ display: inline-flex; align-items: center; gap: 4px; }}
  .tag-del {{
    font: inherit; font-size: 15px; line-height: 1; width: 28px; height: 28px; border-radius: 50%; flex: none;
    border: 0; background: var(--fill); color: var(--text-secondary); cursor: pointer;
    display: flex; align-items: center; justify-content: center; padding: 0;
  }}
  .tag-del:hover {{ color: #ff453a; background: color-mix(in srgb, #ff453a 14%, transparent); }}
  .undo-bar {{
    position: fixed; z-index: 60; left: 50%; bottom: calc(24px + env(safe-area-inset-bottom));
    transform: translate(-50%, 14px); max-width: calc(100% - 32px);
    display: flex; align-items: center; gap: 14px; padding: 8px 8px 8px 16px; border-radius: 999px;
    font-size: 14px; background: var(--text-primary); color: var(--page); box-shadow: 0 10px 30px rgba(0,0,0,.28);
    opacity: 0; pointer-events: none; transition: opacity .2s ease, transform .3s var(--ease-ios);
  }}
  .undo-bar.is-shown {{ opacity: 1; transform: translate(-50%, 0); pointer-events: auto; }}
  /* Loading placeholders: grey bars in the shape of what is coming, so
     nothing below jumps when it arrives. */
  .skel-line {{
    display: block; height: 12px; margin: 9px 0; border-radius: var(--r-sm);
    background: linear-gradient(90deg, var(--fill) 0%, var(--fill-strong) 50%, var(--fill) 100%);
    background-size: 200% 100%; animation: ed-skel 1.4s ease-in-out infinite;
  }}
  @keyframes ed-skel {{ from {{ background-position: 100% 0; }} to {{ background-position: -100% 0; }} }}
  @media (prefers-reduced-motion: reduce) {{ .skel-line {{ animation: none; }} }}
  .sr-only {{ position: absolute; width: 1px; height: 1px; margin: -1px; padding: 0; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; border: 0; }}
  .undo-msg {{ min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
  .undo-btn[hidden] {{ display: none; }}
  .undo-bar:has(.undo-btn[hidden]) {{ padding: 10px 18px; border-radius: var(--r-card); }}
  .undo-bar:has(.undo-btn[hidden]) .undo-msg {{ white-space: normal; }}
  .undo-btn {{
    flex: none; font: inherit; font-weight: 700; border: 0; border-radius: 999px; padding: 7px 14px;
    background: var(--accent); color: var(--on-accent); cursor: pointer;
  }}
  .undo-btn:active {{ transform: scale(.96); }}
  @media (max-width: 640px) {{ .undo-bar {{ bottom: calc(86px + env(safe-area-inset-bottom)); }} }}
  @media (prefers-reduced-motion: reduce) {{ .undo-bar {{ transition: opacity .2s ease; transform: translate(-50%, 0); }} }}
  .food-suggest {{
    display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 14px;
    padding: 12px 14px; border-radius: var(--r-tile); border: 0;
    background: color-mix(in srgb, var(--accent) 13%, var(--glass-fill)); box-shadow: var(--glass-rim);
  }}
  .food-suggest-label {{ font-size: 14px; font-weight: 700; color: var(--accent); flex: none; }}
  .food-suggest-chips {{ display: flex; flex-wrap: wrap; gap: 8px; }}
  .food-note-btn {{
    font: inherit; font-size: 12px; width: 28px; height: 28px; border-radius: 50%; flex: none;
    border: 0; background: var(--fill); color: var(--text-secondary); cursor: pointer;
    display: flex; align-items: center; justify-content: center;
  }}
  .food-note-btn:hover, .food-note-btn.has-note {{ color: var(--accent); background: color-mix(in srgb, var(--accent) 14%, transparent); }}
  .food-note-input {{
    font: inherit; font-size: 15px; padding: 10px 12px; border-radius: var(--r-inner); border: 0;
    background: var(--fill); color: var(--text-primary); width: 100%; margin: 4px 0;
  }}
  .food-note-display {{ font-size: 13px; color: var(--text-secondary); font-style: italic; margin: -2px 0 4px 36px; }}

  .cal-header {{ display: flex; align-items: center; gap: 10px; margin-bottom: 16px; flex-wrap: wrap; }}
  .cal-label {{ font-family: var(--font-display); font-weight: 700; font-size: 20px; letter-spacing: -0.02em; flex: 1; min-width: 120px; }}
  .cal-weekdays {{ display: grid; grid-template-columns: repeat(7, 1fr); gap: 6px; margin-bottom: 6px; }}
  .cal-weekdays span {{ text-align: center; font-size: 11.5px; font-weight: 600; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.03em; }}
  .cal-grid {{ display: grid; grid-template-columns: repeat(7, 1fr); gap: 6px; }}
  .cal-cell {{
    aspect-ratio: 1 / 1; border-radius: var(--r-inner); border: 0; background: var(--fill);
    cursor: pointer; display: flex; flex-direction: column; align-items: center; justify-content: center;
    gap: 3px; padding: 2px; font: inherit; color: var(--text-primary); min-width: 0;
    transition: background-color .2s ease, transform .25s var(--ease-ios);
  }}
  .cal-cell:hover {{ background: var(--fill-strong); }}
  .cal-cell:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 1px; }}
  .cal-cell.other-month {{ opacity: 0.35; }}
  .cal-cell.today {{ box-shadow: inset 0 0 0 2px var(--accent); }}
  .cal-cell.selected {{ background: color-mix(in srgb, var(--accent) 18%, transparent); }}
  .cal-daynum {{ font-size: 14px; font-weight: 600; font-variant-numeric: tabular-nums; }}
  .cal-pill {{
    font-size: 8.5px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.02em;
    padding: 1px 5px; border-radius: 999px; max-width: 100%; overflow: hidden; text-overflow: ellipsis;
    white-space: nowrap; color: #fff;
  }}
  .cal-detail {{ margin-top: 18px; padding-top: 18px; border-top: 1px solid var(--grid); }}

  /* ---- cards & tiles ---- */
  .card {{
    position: relative; background: var(--glass-sheen), var(--glass-fill); border: 0;
    border-radius: var(--radius-card); padding: 24px 26px; box-shadow: var(--glass-rim), var(--glass-shadow);
  }}
  .page > * + .card, .page > * + .stat-grid, .page > .card + :not(h2) {{ margin-top: 14px; }}
  .page > h2 + .card, .page > h2 + .stat-grid {{ margin-top: 0; }}
  .stat-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 12px; }}
  /* Tiles nested in a card become grey inset tiles, not floating white ones. */
  .stat-tile {{
    position: relative; background: var(--glass-sheen), var(--glass-fill); border: 0;
    border-radius: var(--radius-tile); padding: 18px 20px; box-shadow: var(--glass-rim), var(--glass-shadow);
  }}
  .card .stat-tile {{ background: var(--inset-fill); box-shadow: inset 0 1px 0 rgba(255,255,255,.06); }}
  details.stat-tile, details.insight, details.activity-card {{ padding: 0; }}
  details > summary {{ position: relative; cursor: pointer; list-style: none; }}
  details.stat-tile summary {{ padding: 18px 40px 18px 20px; }}
  details.activity-card summary {{ padding: 16px 46px 16px 0; }}
  .insight summary {{ padding: 18px 46px 18px 0; }}
  summary::-webkit-details-marker {{ display: none; }}
  /* Disclosure chevron: grey on a disc that appears on hover (iOS-style). */
  summary::after {{
    content: ""; position: absolute; right: 8px; top: 50%; width: 30px; height: 30px; margin-top: -15px;
    border-radius: 50%; background-color: transparent;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%238e8e93' stroke-width='2.6' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M9.5 6l6 6-6 6'/%3E%3C/svg%3E");
    background-repeat: no-repeat; background-position: center; background-size: 15px 15px;
    transform: rotate(90deg);
    transition: transform .5s var(--ease-ios), background-color .2s ease;
  }}
  .insight summary::after {{ right: 0; }}
  details.stat-tile summary::after {{ right: 10px; }}
  details[open] > summary::after {{ transform: rotate(-90deg); }}
  details[open].ed-closing > summary::after {{ transform: rotate(90deg); }}
  summary:hover::after {{ background-color: var(--fill); }}
  .stat-detail {{ padding: 14px 20px 18px; border-top: 1px solid var(--grid); margin-top: 0; }}
  .insight .stat-detail, .activity-card .stat-detail {{ padding: 2px 0 20px; border-top: 0; }}
  .stat-detail p {{ font-size: 14.5px; color: var(--text-secondary); margin: 0 0 10px; line-height: 1.55; }}
  .trend-list, .citation-list {{ list-style: none; margin: 0; padding: 0; font-size: 14px; }}
  .trend-list li, .citation-list li {{
    display: flex; justify-content: space-between; gap: 14px; padding: 10px 0;
    border-bottom: 1px solid var(--grid); color: var(--text-secondary);
  }}
  .trend-list li:last-child, .citation-list li:last-child {{ border-bottom: none; }}
  .trend-list li span:last-child {{ color: var(--text-primary); font-size: 14px; font-weight: 500; font-variant-numeric: tabular-nums; }}
  .citation-list li {{ flex-direction: column; gap: 3px; }}
  .stat-label {{
    font-size: 13.5px; font-weight: 600; color: var(--text-secondary); letter-spacing: -0.005em;
    display: flex; align-items: center; gap: 7px; margin-bottom: 8px;
  }}
  .stat-value {{
    font-family: var(--font-num); font-size: 30px; font-weight: 700; line-height: 1.08;
    letter-spacing: -0.02em; font-variant-numeric: tabular-nums; white-space: nowrap;
  }}
  .stat-sub {{ font-size: 13px; color: var(--text-secondary); margin-top: 4px; }}
  .stat-delta {{ display: block; font-size: 12.5px; color: var(--text-muted); margin-top: 6px; font-variant-numeric: tabular-nums; }}
  .dot {{ width: 9px; height: 9px; border-radius: 50%; display: inline-block; flex: none; }}

  /* ---- charts ---- */
  .axis {{ stroke: var(--axis); stroke-width: 1; }}
  .bar-value {{ font-size: 11px; font-weight: 600; fill: var(--text-primary); font-variant-numeric: tabular-nums; }}
  .bar-label {{ font-size: 10px; fill: var(--text-muted); font-variant-numeric: tabular-nums; }}
  .bar-col {{ cursor: pointer; }}
  .bar-fill {{ transition: opacity .2s ease; }}
  .bar-col:hover .bar-fill, .bar-col:focus .bar-fill {{ opacity: .78; }}
  .bar-col:focus {{ outline: none; }}
  .bar-col:focus-visible .bar-hit {{ outline: 2px solid var(--accent); outline-offset: -2px; }}
  .chart-tooltip {{
    position: fixed; z-index: 20; background: rgba(36,36,40,.72); color: #fff;
    -webkit-backdrop-filter: blur(20px) saturate(180%); backdrop-filter: blur(20px) saturate(180%);
    font-size: 12.5px; line-height: 1.45; padding: 8px 12px; border-radius: var(--r-inner);
    max-width: 280px; pointer-events: none; opacity: 0; transition: opacity .15s ease;
    box-shadow: 0 8px 24px rgba(0,0,0,.22); font-variant-numeric: tabular-nums;
  }}
  .chart-tooltip.visible {{ opacity: 1; }}
  .legend {{ display: flex; gap: 18px; margin-top: 12px; flex-wrap: wrap; }}
  .legend-chip {{ font-size: 13px; color: var(--text-secondary); display: flex; align-items: center; gap: 7px; }}
  .legend-chip i {{ width: 10px; height: 10px; border-radius: 3px; display: inline-block; }}
  .chart-block {{ margin-bottom: 28px; }}
  .chart-block:last-child {{ margin-bottom: 0; }}
  .chart-title {{ font-family: var(--font-display); font-weight: 600; font-size: 16px; letter-spacing: -0.015em;
                 color: var(--text-primary); margin-bottom: 12px; }}
  .stat-sparkline {{ margin: 6px 0 10px; }}

  /* ---- lists ---- */
  .activity-list {{ padding: 0; }}
  .card.activity-list {{ padding: 4px 26px; }}
  .activity-name .dot {{ margin-right: 9px; vertical-align: 2px; }}
  .activity-card {{ border-bottom: 1px solid var(--grid); }}
  .activity-card:last-child {{ border-bottom: none; }}
  .activity-row {{ display: flex; flex-direction: column; gap: 4px; }}
  .activity-name {{ font-family: var(--font-display); font-size: 16px; font-weight: 600; letter-spacing: -0.012em; }}
  .activity-meta {{ font-size: 13.5px; color: var(--text-secondary); font-variant-numeric: tabular-nums; }}
  .insight {{ padding: 0; border-bottom: 1px solid var(--grid); position: relative; }}
  .insight:last-child {{ border-bottom: none; }}
  div.insight {{ padding: 18px 0; }}
  .insight h3 {{ font-family: var(--font-display); font-weight: 600; font-size: 16.5px; letter-spacing: -0.015em; margin: 0 0 6px; line-height: 1.3; }}
  .insight p {{ font-size: 14.5px; color: var(--text-secondary); margin: 0; line-height: 1.55; }}
  .muted {{ color: var(--text-secondary); font-size: 13.5px; }}
  footer {{ margin-top: 48px; font-size: 12.5px; color: var(--text-muted); line-height: 1.5; }}

  /* ---- readiness hero ---- */
  .hero {{
    position: relative; overflow: hidden; border-radius: var(--r-xl); padding: 28px 24px 24px;
    background: var(--glass-sheen), var(--glass-fill); border: 0; box-shadow: var(--glass-rim), var(--glass-shadow);
    display: flex; flex-direction: column; align-items: center; text-align: center; gap: 2px;
    isolation: isolate;
  }}
  .hero::before {{
    content: ""; position: absolute; inset: 0; z-index: -2; pointer-events: none;
    background: radial-gradient(130% 75% at 50% 0%, color-mix(in srgb, var(--hero-color, var(--accent)) 15%, transparent), transparent 72%);
  }}
  .hero-glow {{ display: none; }}
  .hero-ecg {{ position: absolute; inset: 0; width: 100%; height: 100%; z-index: -1; pointer-events: none; }}
  /* Vitals tiles: a live pixel-trace strip along the bottom of the tile. */
  .stat-tile.has-trace {{ isolation: isolate; }}
  details.stat-tile.has-trace > summary, div.stat-tile.has-trace {{ padding-bottom: 58px; }}
  /* Closed, the strip pins to the tile's own bottom so every tile in a row
     lines up even when the grid stretches a shorter one; open, it stays
     under the summary. */
  details.stat-tile.has-trace:not([open]) > summary {{ position: static; }}
  .tile-trace {{
    position: absolute; left: 20px; bottom: 14px; width: calc(100% - 40px); height: 34px;
    z-index: -1; pointer-events: none;
  }}
  /* AI "thinking" states: a one-beat pixel ECG with a sweeping head. */
  .ed-thinking::before {{
    content: ""; display: inline-block; width: 36px; height: 18px; margin-right: 9px; vertical-align: -4px;
    -webkit-mask: {pixel_ecg_mask()} center / 100% 100% no-repeat;
    mask: {pixel_ecg_mask()} center / 100% 100% no-repeat;
    background: linear-gradient(90deg,
      color-mix(in srgb, var(--accent) 45%, transparent) 0 38%, var(--accent) 49.5%,
      color-mix(in srgb, var(--accent) 45%, transparent) 50% 100%) 100% 0 / 300% 100% no-repeat;
    animation: ed-think-sweep 1.5s linear infinite;
  }}
  @keyframes ed-think-sweep {{ from {{ background-position: 100% 0; }} to {{ background-position: 0 0; }} }}
  .hero-eyebrow {{ position: relative; font-size: 12.5px; font-weight: 600; letter-spacing: 0.04em;
                  text-transform: uppercase; color: var(--text-secondary); }}
  .hero-ring {{ position: relative; margin: 12px 0 4px; }}
  .hero-number {{ font-family: var(--font-num); font-weight: 700; font-size: 46px; letter-spacing: -0.02em;
                 fill: var(--text-primary); font-variant-numeric: tabular-nums; }}
  .hero-max {{ font-size: 13px; fill: var(--text-secondary); }}
  .hero-status {{ position: relative; font-family: var(--font-display); font-weight: 700; font-size: 19px;
                 letter-spacing: -0.015em; color: var(--hero-color, var(--accent)); }}
  details.hero summary {{ cursor: pointer; list-style: none; position: static; }}
  details.hero summary::-webkit-details-marker {{ display: none; }}
  details.hero summary::after {{ display: none; }}
  .hero-hint {{ position: relative; font-size: 13px; color: var(--text-secondary); margin-top: 10px; }}
  details.hero[open] .hero-hint {{ display: none; }}
  .hero-detail {{ position: relative; width: 100%; text-align: left; margin-top: 18px;
                 padding-top: 16px; border-top: 1px solid var(--grid); }}

  .narrative-insights {{ display: flex; flex-direction: column; gap: 10px; margin: 14px 0 4px; }}
  .narrative-insight {{
    position: relative; padding: 15px 18px 15px 24px; border-radius: var(--r-card); border: 0;
    background: var(--glass-sheen), color-mix(in srgb, var(--insight-color, var(--accent)) 13%, var(--glass-fill));
    box-shadow: var(--glass-rim), var(--glass-shadow);
  }}
  .narrative-insight::before {{
    content: ""; position: absolute; left: 10px; top: 15px; bottom: 15px; width: 4px; border-radius: 2px;
    background: var(--insight-color, var(--accent));
  }}
  /* Two-language blocks (bi() in Python): show the one matching <html lang>. */
  .bi-zh {{ display: none; }}
  html[lang="zh-Hant"] .bi-en {{ display: none; }}
  html[lang="zh-Hant"] .bi-zh {{ display: revert; }}
  .narrative-insight-lead {{ font-family: var(--font-display); font-weight: 600; font-size: 15.5px;
                            letter-spacing: -0.012em; color: var(--text-primary); margin-bottom: 3px; line-height: 1.35; }}
  .narrative-insight-body {{ font-size: 14px; color: var(--text-secondary); line-height: 1.55; }}

  /* ---- coach ---- */
  .coach-messages {{ display: flex; flex-direction: column; gap: 8px; max-height: 420px; overflow-y: auto; margin-bottom: 14px; }}
  .bubble {{ padding: 10px 14px; border-radius: var(--r-card); font-size: 15px; line-height: 1.45; max-width: 86%; white-space: pre-wrap; }}
  .bubble.user {{ align-self: flex-end; background: var(--accent); color: var(--on-accent); border-bottom-right-radius: 6px; }}
  .bubble.assistant {{ align-self: flex-start; background: var(--fill); border: 0; border-bottom-left-radius: 6px; }}
  .chips {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 14px; }}
  .chip-btn {{
    font: inherit; font-size: 13.5px; font-weight: 500; padding: 8px 14px; border-radius: 999px;
    border: 0; background: var(--fill); color: var(--text-primary); cursor: pointer;
    transition: background-color .2s ease, transform .25s var(--ease-ios);
  }}
  .chip-btn:hover {{ background: var(--fill-strong); }}

  /* ---- strips & grouped lists ---- */
  .season-strip {{ display: flex; align-items: flex-end; gap: 4px; height: 96px; margin-bottom: 8px; }}
  .season-bar {{ flex: 1; min-width: 5px; border-radius: 5px 5px 2px 2px; background: {SERIES_AQUA}; position: relative; transition: opacity .15s; cursor: pointer; }}
  .season-bar:hover {{ opacity: 0.75; }}
  .season-bar:focus-visible {{ opacity: 0.75; outline: 2px solid var(--accent); outline-offset: 1px; }}
  .season-bar.phase {{ height: 100% !important; border-radius: var(--r-sm); opacity: 0.85; }}
  .season-bar.today {{ box-shadow: inset 2px 0 0 var(--text-primary); }}
  .season-labels {{ display: flex; gap: 4px; font-size: 10px; color: var(--text-muted); font-variant-numeric: tabular-nums; }}
  .season-labels span {{ flex: 1; min-width: 5px; text-align: center; overflow: hidden; white-space: nowrap; }}
  label.nutrition-history-label {{ display: block; }}
  .nutrition-history-label {{
    font-size: 12.5px; font-weight: 600; color: var(--text-secondary); text-transform: uppercase;
    letter-spacing: 0.03em; margin: 0 0 10px 2px;
  }}
  .meal-timing-grid {{ display: flex; justify-content: space-between; gap: 4px; }}
  .meal-timing-day {{ display: flex; flex-direction: column; align-items: center; gap: 4px; flex: 1; cursor: pointer; }}
  .meal-timing-dot {{ width: 9px; height: 9px; border-radius: 50%; background: var(--fill-strong); }}
  .meal-timing-dot.logged {{ background: var(--accent); }}
  .meal-timing-day-label {{ font-size: 10px; color: var(--text-muted); margin-top: 3px; font-variant-numeric: tabular-nums; }}
  .nutrition-history-list, .injury-list {{
    display: flex; flex-direction: column; gap: 0; border-radius: var(--r-tile); overflow: hidden; background: var(--surface-2);
  }}
  .injury-list {{ margin-top: 12px; }}
  .nutrition-history-row, .injury-row, .plan-day-row {{ position: relative; }}
  .nutrition-history-row + .nutrition-history-row::before, .injury-row + .injury-row::before,
  .plan-day-row + .plan-day-row::before {{
    content: ""; position: absolute; left: 16px; right: 0; top: 0; height: 1px; background: var(--grid);
  }}
  .nutrition-history-row {{
    display: flex; align-items: center; gap: 12px; padding: 13px 16px; background: transparent;
    border: none; width: 100%; text-align: left; font: inherit; color: var(--text-primary); cursor: pointer;
    transition: background-color .15s ease;
  }}
  .nutrition-history-row:hover, .nutrition-history-row:focus-visible {{ background: var(--fill); outline: none; }}
  .nutrition-history-dot {{ width: 9px; height: 9px; border-radius: 50%; flex-shrink: 0; background: var(--fill-strong); }}
  .nutrition-history-date {{ font-size: 14.5px; font-weight: 600; width: 92px; flex-shrink: 0; white-space: nowrap; }}
  .nutrition-history-macros {{ font-size: 13.5px; color: var(--text-secondary); flex: 1; font-variant-numeric: tabular-nums; }}
  .nutrition-history-empty {{ font-size: 13px; color: var(--text-muted); font-style: italic; }}
  .injury-row {{ display: flex; align-items: center; gap: 12px; padding: 13px 16px; background: transparent; }}
  .injury-row.resolved {{ opacity: 0.55; }}
  .injury-row.resolved .injury-part {{ text-decoration: line-through; text-decoration-color: var(--text-muted); }}
  .injury-dot {{ width: 9px; height: 9px; border-radius: 50%; flex-shrink: 0; }}
  .injury-part {{ font-size: 14.5px; font-weight: 600; flex-shrink: 0; }}
  .injury-meta {{ font-size: 13px; color: var(--text-secondary); flex: 1; font-variant-numeric: tabular-nums; }}
  .injury-resolve-btn {{
    font: inherit; font-size: 12.5px; font-weight: 600; color: var(--accent); background: var(--fill);
    border: 0; border-radius: 999px; padding: 5px 11px; cursor: pointer; flex-shrink: 0;
  }}
  .injury-resolve-btn:hover {{ background: var(--fill-strong); }}
  .injury-resolve-btn.is-resolved {{ color: var(--text-secondary); }}
  .plan-day-row {{ display: flex; align-items: center; gap: 12px; padding: 13px 16px; background: transparent; }}
  .plan-day-row.plan-rest {{ opacity: 0.7; }}
  .plan-day-row.plan-done .plan-day-desc {{ color: var(--text-muted); text-decoration: line-through; text-decoration-color: var(--text-muted); }}
  .plan-day-check {{ width: 20px; height: 20px; flex: none; accent-color: var(--accent); cursor: pointer; }}
  .plan-auto-dot {{ width: 9px; height: 9px; border-radius: 50%; flex-shrink: 0; }}
  .plan-day-date {{ font-size: 12.5px; color: var(--text-secondary); width: 64px; flex-shrink: 0; font-variant-numeric: tabular-nums; }}
  .plan-type-badge {{
    font-size: 11px; font-weight: 700; padding: 3px 9px; border-radius: 999px;
    border: 1px solid; text-transform: uppercase; letter-spacing: 0.02em; flex-shrink: 0;
  }}
  .plan-day-desc {{ font-size: 14.5px; color: var(--text-primary); flex: 1; line-height: 1.4; }}
  .plan-day-duration {{ font-size: 12.5px; color: var(--text-secondary); flex-shrink: 0; font-variant-numeric: tabular-nums; }}
  .plan-week-header {{
    font-size: 12.5px; font-weight: 600; color: var(--text-secondary); text-transform: uppercase;
    letter-spacing: 0.03em; margin: 22px 0 10px 2px;
  }}
  .plan-week-header:first-child {{ margin-top: 0; }}

  /* ---- buttons ----
     Primary: filled capsule inside a soft "glass" ring; lifts 1px on hover
     with a deeper shadow, dips on press. Every classless button inside the
     app (generate / save / add / send) is a primary action. */
  main button:not([class]), .coach-form button, #plan-generate-btn {{
    font: inherit; font-size: 15px; font-weight: 600; letter-spacing: -0.01em;
    padding: 12px 22px; border-radius: 999px; border: 0; cursor: pointer;
    background: linear-gradient(180deg, rgba(255,255,255,.26), rgba(255,255,255,0) 55%), var(--accent); color: var(--on-accent);
    box-shadow: inset 0 1px 0 rgba(255,255,255,.45), inset 0 -1px 0 rgba(0,0,0,.06),
                0 0 0 5px var(--ring), 0 6px 16px -6px color-mix(in srgb, var(--accent) 75%, transparent);
    transition: transform .3s var(--ease-ios), box-shadow .3s ease, opacity .2s ease;
  }}
  main button:not([class]):hover, .coach-form button:hover, #plan-generate-btn:hover {{
    transform: translateY(-1px);
    box-shadow: inset 0 1px 0 rgba(255,255,255,.45), inset 0 -1px 0 rgba(0,0,0,.06),
                0 0 0 5px var(--ring), 0 12px 26px -8px color-mix(in srgb, var(--accent) 85%, transparent);
  }}
  main button:not([class]):disabled, .coach-form button:disabled, #plan-generate-btn:disabled, #plan-regenerate-btn:disabled {{
    opacity: .45; cursor: default; transform: none;
  }}
  main button:not([class]):focus-visible, .coach-form button:focus-visible {{ outline: 2px solid var(--accent); outline-offset: 4px; }}

  /* Segmented control (range / period / metric toggles). */
  .stat-grid + .range-toggle {{ margin-top: 18px; }}
  .range-toggle {{
    display: inline-flex; gap: 2px; padding: 3px; border-radius: var(--r-inner); background: var(--fill);
    margin-bottom: 18px; max-width: 100%; overflow-x: auto; scrollbar-width: none;
  }}
  .range-toggle::-webkit-scrollbar {{ display: none; }}
  .range-toggle .chip-btn, .range-toggle button {{
    background: transparent; border: 0; border-radius: var(--r-sm); padding: 6px 16px;
    font-size: 13.5px; font-weight: 600; color: var(--text-primary); white-space: nowrap;
    transition: background-color .3s var(--ease-ios), box-shadow .3s var(--ease-ios);
  }}
  .range-toggle .chip-btn:not(.active):hover {{ background: color-mix(in srgb, var(--seg-active) 40%, transparent); }}
  .range-btn.active, .fitness-range-btn.active, .totals-period-btn.active, .totals-metric-btn.active,
  .range-toggle .active {{
    background: var(--seg-active); color: var(--text-primary);
    box-shadow: 0 1px 3px rgba(0,0,0,.12), 0 1px 1px rgba(0,0,0,.04);
  }}
  .totals-vol-panel, .totals-intensity-panel {{ margin-top: 4px; }}

  .coach-form {{ display: flex; gap: 10px; align-items: center; }}
  .coach-form input {{
    flex: 1; min-width: 0; font: inherit; font-size: 15px; padding: 12px 16px;
    border-radius: var(--r-tile); border: 0; background: var(--fill); color: var(--text-primary);
    transition: box-shadow .2s ease;
  }}
  .coach-form input::placeholder, .food-note-input::placeholder {{ color: var(--text-muted); }}
  .coach-form input:focus {{ outline: none; box-shadow: 0 0 0 2px var(--accent); }}
  @media (max-width: 600px) {{
    /* 16px stops iOS Safari zooming the page when a field is focused. */
    .coach-form input, .food-note-input, .food-log-date, select, textarea {{ font-size: 16px; }}
  }}

  /* Press feedback everywhere: instant, so taps feel responsive. */
  main button:not(:disabled):active, .food-chip:active, .chip-btn:active, .pill-select-btn:active,
  .scale-btn:active, .cal-cell:active, .food-log-reset:active, .lang-btn:active {{
    transform: scale(.96); transition-duration: .08s;
  }}
  details.stat-tile, .hero {{ transition: transform .35s var(--ease-ios); }}
  details.stat-tile > summary:active, .hero > summary:active {{ opacity: .82; }}

  /* ---- Strava-style activity detail ---- */
  details.activity-card > summary.has-thumb {{ padding-right: 122px; }}
  .act-thumb {{
    position: absolute; right: 48px; top: 50%; width: 64px; height: 40px; margin-top: -20px;
    color: var(--accent); opacity: .92; pointer-events: none;
  }}
  .act-type-note {{ margin-bottom: 16px !important; }}
  .act-rich .ride-type {{ white-space: nowrap; }}
  .act-detail {{ display: flex; flex-direction: column; gap: 18px; }}
  .act-map {{
    position: relative; width: 100%; border-radius: var(--r-card); overflow: hidden; isolation: isolate;
    background: var(--inset-fill); box-shadow: var(--glass-rim), 0 10px 28px -16px rgba(0,0,0,.35);
  }}
  .act-map.no-tiles {{
    background:
      linear-gradient(var(--grid) 1px, transparent 1px) 0 0 / 40px 40px,
      linear-gradient(90deg, var(--grid) 1px, transparent 1px) 0 0 / 40px 40px,
      var(--inset-fill);
  }}
  /* Minimal basemap: land, water and main roads only, in theme colours. */
  .act-basemap {{ position: absolute; inset: 0; width: 100%; height: 100%; display: block; }}
  .act-basemap .land {{ fill: var(--map-land); }}
  .act-basemap path {{ fill: none; stroke-linecap: round; stroke-linejoin: round; vector-effect: non-scaling-stroke; }}
  .act-basemap .water {{ fill: var(--map-water); stroke: var(--map-water); stroke-width: .8; }}
  .act-basemap .wood {{ fill: var(--map-wood); }}
  .act-basemap .urban {{ fill: var(--map-urban); }}
  .act-basemap .relief {{ mix-blend-mode: soft-light; opacity: var(--map-relief-opacity); }}
  .act-place {{
    position: absolute; z-index: 1; transform: translate(-50%, -50%); pointer-events: none; white-space: nowrap;
    font-size: 11px; font-weight: 600; letter-spacing: .01em; color: var(--map-label);
    text-shadow: 0 0 3px var(--map-label-halo), 0 0 6px var(--map-label-halo);
  }}
  .act-place.big {{ font-size: 13px; font-weight: 700; }}
  .act-locator {{
    position: absolute; left: 10px; bottom: 10px; z-index: 2; width: 74px; height: 74px; border-radius: var(--r-tile);
    overflow: hidden; box-shadow: 0 0 0 2px rgba(255,255,255,.85), 0 4px 14px rgba(0,0,0,.3);
  }}
  .act-locator svg {{ display: block; width: 100%; height: 100%; }}
  .act-locator .land {{ fill: var(--map-land); }}
  .act-locator .water {{ fill: var(--map-water); }}
  .act-locator .halo {{ fill: color-mix(in srgb, var(--route) 30%, transparent); }}
  .act-locator .dot {{ fill: var(--route); stroke: #fff; stroke-width: 2.5; }}
  .act-basemap .r-major-c {{ stroke: var(--map-road-casing); stroke-width: 4.4; }}
  .act-basemap .r-major {{ stroke: var(--map-road); stroke-width: 2.6; }}
  .act-basemap .r-mid-c {{ stroke: var(--map-road-casing); stroke-width: 3.2; }}
  .act-basemap .r-mid {{ stroke: var(--map-road); stroke-width: 1.8; }}
  .act-basemap .r-minor-c {{ stroke: var(--map-road-casing); stroke-width: 2; opacity: .7; }}
  .act-basemap .r-minor {{ stroke: var(--map-road-minor); stroke-width: 1; }}
  .act-route {{ position: absolute; inset: 0; width: 100%; height: 100%; }}
  .act-pin {{
    position: absolute; z-index: 2; width: 14px; height: 14px; margin: -7px 0 0 -7px; border-radius: 50%;
    border: 2.5px solid #fff; box-shadow: 0 1px 5px rgba(0,0,0,.35); pointer-events: none;
  }}
  .act-pin.start {{ background: #5fbf3f; }}
  .act-pin.end {{ background: #ff3b30; }}
  .act-pin.marker {{
    z-index: 3; width: 18px; height: 18px; margin: -9px 0 0 -9px; background: var(--route);
    box-shadow: 0 0 0 7px color-mix(in srgb, var(--route) 28%, transparent), 0 2px 8px rgba(0,0,0,.3);
  }}
  .act-map-attr {{
    position: absolute; right: 8px; bottom: 6px; z-index: 2; font-size: 9.5px; line-height: 1.5;
    color: rgba(0,0,0,.6); background: rgba(255,255,255,.62); padding: 0 6px; border-radius: var(--r-sm);
  }}
  .act-map-attr:empty {{ display: none; }}
  .act-map-note, .act-hint {{ margin: -10px 2px 0; font-size: 11.5px; color: var(--text-muted); }}
  .act-hero {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(118px, 1fr)); gap: 14px 12px; }}
  .act-hero-stat span {{ display: block; font-size: 12.5px; font-weight: 600; color: var(--text-secondary); margin-bottom: 2px; }}
  .act-hero-stat b {{
    font-family: var(--font-num); font-size: 25px; font-weight: 700; letter-spacing: -.02em;
    font-variant-numeric: tabular-nums; white-space: nowrap;
  }}
  .act-stats {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 0 22px; margin-top: -4px; }}
  .act-stat {{
    display: flex; justify-content: space-between; gap: 10px; padding: 9px 0;
    border-bottom: 1px solid var(--grid); font-size: 13.5px;
  }}
  .act-stat span {{ color: var(--text-secondary); }}
  .act-stat b {{ font-weight: 600; font-variant-numeric: tabular-nums; white-space: nowrap; }}
  .act-charts {{ position: relative; touch-action: pan-y; cursor: crosshair; user-select: none; -webkit-user-select: none; }}
  .act-chart {{ margin-bottom: 12px; }}
  .act-chart-head {{ display: flex; justify-content: space-between; gap: 10px; font-size: 12.5px; margin-bottom: 4px; }}
  .act-chart-head span:first-child {{ font-weight: 650; color: var(--c); }}
  .act-chart-head span:last-child {{ color: var(--text-secondary); font-variant-numeric: tabular-nums; }}
  .act-plot {{ position: relative; }}
  .act-chart-svg {{ display: block; width: 100%; height: 68px; overflow: visible; }}
  .act-dot {{
    position: absolute; z-index: 2; width: 10px; height: 10px; margin: -5px 0 0 -5px; border-radius: 50%;
    background: var(--c); box-shadow: 0 0 0 2.5px var(--page); pointer-events: none;
  }}
  .act-cursor {{
    position: absolute; top: 0; bottom: 20px; width: 1.5px; margin-left: -.75px; z-index: 1;
    background: var(--text-primary); opacity: .3; pointer-events: none;
  }}
  .act-readout {{
    position: absolute; top: -36px; z-index: 4; transform: translateX(-50%); white-space: nowrap;
    font-size: 12px; font-weight: 600; padding: 5px 11px; border-radius: 999px; color: #fff;
    background: rgba(36,36,40,.8); -webkit-backdrop-filter: blur(16px) saturate(180%); backdrop-filter: blur(16px) saturate(180%);
    box-shadow: 0 6px 18px rgba(0,0,0,.2); font-variant-numeric: tabular-nums; pointer-events: none;
  }}
  .act-axis {{ display: flex; justify-content: space-between; font-size: 10.5px; color: var(--text-muted); font-variant-numeric: tabular-nums; }}
  .act-section-head {{
    display: flex; justify-content: space-between; align-items: baseline; gap: 10px;
    font-family: var(--font-display); font-weight: 700; font-size: 15.5px; letter-spacing: -.01em; margin-bottom: 8px;
  }}
  .act-section-head small {{ font-family: var(--font-body); font-weight: 500; font-size: 11.5px; color: var(--text-muted); }}
  .act-split {{
    display: grid; grid-template-columns: 30px minmax(0, 1fr) 36px 52px; gap: 10px; align-items: center;
    padding: 3px 0; font-size: 13px; font-variant-numeric: tabular-nums;
  }}
  .act-split .km {{ color: var(--text-secondary); font-weight: 600; }}
  .act-split .bar {{ position: relative; height: 26px; display: flex; align-items: center; }}
  .act-split .bar i {{
    position: absolute; left: 0; top: 0; bottom: 0; border-radius: var(--r-sm); transform-origin: left;
    background: linear-gradient(90deg, color-mix(in srgb, var(--accent) 30%, transparent), color-mix(in srgb, var(--accent) 16%, transparent));
  }}
  .act-split .bar b {{ position: relative; padding-left: 10px; font-weight: 600; white-space: nowrap; }}
  .act-split .hr {{ color: #ff2d55; text-align: right; font-weight: 600; }}
  .act-split .el {{ color: var(--text-secondary); text-align: right; }}
  .act-zone {{
    display: grid; grid-template-columns: 26px 62px minmax(0, 1fr) 58px 34px; gap: 10px; align-items: center;
    padding: 5px 0; font-size: 13px; font-variant-numeric: tabular-nums;
  }}
  .act-zone .z {{ font-weight: 700; color: var(--zc); }}
  .act-zone .lo {{ color: var(--text-muted); font-size: 12px; }}
  .act-zone .bar {{ height: 10px; border-radius: var(--r-sm); background: var(--inset-fill); overflow: hidden; }}
  .act-zone .bar i {{ display: block; height: 100%; border-radius: var(--r-sm); transform-origin: left; }}
  .act-zone .tm {{ text-align: right; }}
  .act-zone .pc {{ text-align: right; color: var(--text-secondary); }}
  /* Route flyby: the line draws itself from start to finish behind a
     glowing head, with a live readout; ▶ replays / pauses. */
  .act-basemap, .act-route {{ transform: translateZ(0); }}  /* separate layers: redrawing the route never repaints the map */
  .act-pin.marker.is-flying {{ left: 0 !important; top: 0 !important; will-change: transform; }}
  .act-pin.start, .act-pin.end {{ transition: transform .45s var(--ease-out), opacity .3s ease; }}
  .act-pin.marker {{ transition: none; }}  /* the moving dot must sit exactly on the line's tip, every frame */
  .act-pin.is-hidden {{ transform: scale(0); opacity: 0; }}
  .act-fromto, .act-live {{
    position: absolute; z-index: 3; display: inline-flex; align-items: center; gap: 6px; white-space: nowrap;
    font-size: 12.5px; font-weight: 650; color: #fff; padding: 6px 12px; border-radius: 999px;
    background: rgba(28,30,34,.78); box-shadow: inset 0 1px 0 rgba(255,255,255,.16), 0 3px 10px rgba(0,0,0,.16);
    pointer-events: none;
    font-variant-numeric: tabular-nums;
  }}
  .act-fromto {{ left: 10px; top: 10px; max-width: calc(100% - 20px); overflow: hidden; }}
  .act-fromto i {{ width: 8px; height: 8px; border-radius: 50%; flex: none; box-shadow: 0 0 0 2px rgba(255,255,255,.85); }}
  .act-fromto i.s {{ background: #5fbf3f; }}
  .act-fromto i.e {{ background: #ff3b30; }}
  .act-fromto .arrow {{ opacity: .7; margin: 0 2px; }}
  .act-fromto-inline {{
    display: none; align-items: center; gap: 6px; margin-bottom: 4px;
    font-size: 13px; font-weight: 650; color: var(--text-primary);
  }}
  .act-fromto-inline i {{ width: 8px; height: 8px; border-radius: 50%; flex: none; }}
  .act-fromto-inline i.s {{ background: #5fbf3f; }}
  .act-fromto-inline i.e {{ background: #ff3b30; }}
  .act-fromto-inline .arrow {{ color: var(--text-muted); margin: 0 2px; }}
  .act-live {{ right: 10px; top: 10px; }}
  .act-play {{
    position: absolute; z-index: 3; right: 10px; bottom: 30px; width: 42px; height: 42px; border-radius: 50%;
    border: 0; padding: 0; cursor: pointer; display: grid; place-items: center; color: #fff;
    background: rgba(28,30,34,.8); box-shadow: inset 0 1px 0 rgba(255,255,255,.18), 0 4px 12px rgba(0,0,0,.22);
    transition: transform .3s var(--ease-ios), background-color .2s ease;
  }}
  .act-play:hover {{ background: rgba(28,30,34,.8); transform: scale(1.05); }}
  .act-play:active {{ transform: scale(.92); }}
  .act-play svg {{ width: 18px; height: 18px; fill: currentColor; display: none; }}
  .act-play[data-state="idle"] .i-play, .act-play[data-state="paused"] .i-play,
  .act-play[data-state="playing"] .i-pause, .act-play[data-state="done"] .i-replay {{ display: block; }}
  .act-play[data-state="idle"] .i-play, .act-play[data-state="paused"] .i-play {{ margin-left: 2px; }}
  .act-route.is-playing ~ .act-pin.marker {{ box-shadow: 0 0 0 8px color-mix(in srgb, var(--route) 32%, transparent), 0 2px 8px rgba(0,0,0,.3); }}
  @media (max-width: 600px) {{
    .act-fromto {{ display: none; }}
    .act-fromto-inline {{ display: flex; }}
    .act-live {{ font-size: 10.5px; padding: 4px 10px; top: auto; right: auto; bottom: 28px; left: 50%; transform: translateX(-50%); }}
    .act-play {{ width: 36px; height: 36px; right: 8px; bottom: 26px; }}
    .act-play svg {{ width: 15px; height: 15px; }}
  }}
  @media (max-width: 600px) {{
    details.activity-card > summary.has-thumb {{ padding-right: 100px; }}
    .act-thumb {{ right: 40px; width: 52px; height: 34px; margin-top: -17px; }}
    .act-map-attr {{ font-size: 8px; right: 6px; bottom: 5px; padding: 0 5px; }}
    .act-place {{ font-size: 9.5px; }}
    .act-place.big {{ font-size: 11.5px; }}
    .act-basemap .r-major-c {{ stroke-width: 2.8; }}
    .act-basemap .r-major {{ stroke-width: 1.6; }}
    .act-basemap .r-mid-c {{ stroke-width: 2; }}
    .act-basemap .r-mid {{ stroke-width: 1; }}
    .act-place.tb {{ display: none; }}
    .act-locator {{ width: 54px; height: 54px; left: 8px; bottom: 8px; border-radius: var(--r-inner); }}
    .act-hero {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
    .act-hero-stat b {{ font-size: 22px; }}
    .act-map {{ border-radius: var(--r-tile); }}
    .act-zone {{ grid-template-columns: 24px 54px minmax(0, 1fr) 52px 30px; gap: 8px; }}
  }}
  @media (prefers-reduced-motion: reduce) {{

  }}

  /* Food & sleep */
  .fs-tip {{ display: flex; align-items: center; gap: 16px; padding: 14px 16px; border-radius: var(--r-card); background: var(--inset-fill); margin-bottom: 14px; }}
  .fs-tip-big {{ font-family: var(--font-num); font-size: 30px; font-weight: 700; letter-spacing: -.02em; font-variant-numeric: tabular-nums; color: var(--accent); }}
  .fs-tip-text {{ display: flex; flex-direction: column; gap: 2px; font-size: 13px; color: var(--text-secondary); line-height: 1.4; }}
  .fs-tip-text b {{ color: var(--text-primary); font-size: 14.5px; font-weight: 650; }}
  .fs-strip {{ display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 6px; margin: 6px 0 4px; }}
  .fs-night {{ display: flex; flex-direction: column; align-items: center; gap: 4px; min-width: 0; }}
  .fs-night-score {{ font-size: 12.5px; font-weight: 650; font-variant-numeric: tabular-nums; }}
  .fs-night-bar {{ width: 100%; max-width: 34px; height: 64px; border-radius: var(--r-inner); background: var(--fill); display: flex; align-items: flex-end; overflow: hidden; }}
  .fs-night-bar span {{ display: block; width: 100%; border-radius: var(--r-inner); }}
  .fs-night-bar .good {{ background: #30d158; }}
  .fs-night-bar .fair {{ background: #ffcc00; }}
  .fs-night-bar .poor {{ background: #ff453a; }}
  .fs-night-tags {{ min-height: 20px; display: flex; flex-wrap: wrap; justify-content: center; gap: 2px; }}
  .fs-tag {{ font-size: 10.5px; font-weight: 650; line-height: 18px; padding: 0 6px; border-radius: 999px; background: var(--fill); color: var(--text-secondary); }}
  .fs-tag.late {{ background: color-mix(in srgb, #ff9500 22%, transparent); color: #ff9500; }}
  .fs-tag.ok {{ color: var(--accent); }}
  .fs-night-day {{ font-size: 11.5px; color: var(--text-secondary); }}
  .fs-night-bed {{ font-size: 10.5px; color: var(--text-secondary); font-variant-numeric: tabular-nums; opacity: .8; }}
  .fs-legend {{ font-size: 10.5px; margin: 6px 0 12px; }}
  .fs-patterns {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 10px; }}
  .fs-pattern {{ padding: 12px 14px; border-radius: var(--r-card); background: var(--inset-fill); }}
  .fs-pattern-title {{ font-size: 14px; font-weight: 650; margin-bottom: 6px; }}
  .fs-pattern-body {{ font-size: 12.5px; line-height: 1.45; margin: 8px 0 0; }}
  .fs-bars {{ display: flex; flex-direction: column; gap: 6px; }}
  .fs-bar-row {{ display: grid; grid-template-columns: 72px minmax(0, 1fr) 28px; align-items: center; gap: 8px; font-size: 12px; color: var(--text-secondary); }}
  .fs-bar-track {{ height: 8px; border-radius: 99px; background: var(--fill); overflow: hidden; }}
  .fs-bar-fill {{ display: block; height: 100%; border-radius: 99px; background: color-mix(in srgb, var(--text-secondary) 70%, transparent); }}
  .fs-bar-fill.yes {{ background: var(--accent); }}
  .fs-bar-val {{ text-align: right; color: var(--text-primary); font-variant-numeric: tabular-nums; }}
  /* Calorie budget dial */
  .kb {{ display: flex; align-items: center; gap: 20px; padding: 14px 16px; margin: 0 0 6px; border-radius: var(--r-card); background: var(--inset-fill); }}
  .kb-dial {{ position: relative; width: 116px; height: 116px; flex: none; }}
  .kb-dial svg {{ width: 100%; height: 100%; display: block; }}
  .kb-track {{ fill: none; stroke: var(--fill); stroke-width: 10; }}
  .kb-fill {{ fill: none; stroke: var(--accent); stroke-width: 10; stroke-linecap: round; transition: stroke-dasharray .6s var(--ease-ios); }}
  .kb.is-over .kb-fill {{ stroke: #ff9500; }}
  .kb-center {{ position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; }}
  .kb-center b {{ font-family: var(--font-num); font-size: 25px; font-weight: 700; letter-spacing: -.02em; line-height: 1.05; font-variant-numeric: tabular-nums; }}
  .kb-center span {{ font-size: 11.5px; color: var(--text-secondary); max-width: 84px; line-height: 1.2; }}
  .kb.is-over .kb-center span {{ color: #ff9500; }}
  .kb-side {{ flex: 1; min-width: 0; }}
  .kb-row span {{ white-space: nowrap; }}
  .kb-row {{ display: flex; justify-content: space-between; gap: 10px; font-size: 14px; color: var(--text-secondary); padding: 5px 0; border-bottom: 1px solid var(--grid); font-variant-numeric: tabular-nums; }}
  .kb-row b {{ color: var(--text-primary); font-weight: 650; white-space: nowrap; }}
  .kb-src {{ font-size: 11.5px; line-height: 1.45; color: var(--text-secondary); margin: 8px 0 0; }}
  .kb-note {{ font-size: 10.5px; line-height: 1.5; margin: 6px 2px 14px; }}
  @media (prefers-reduced-motion: reduce) {{ .kb-fill {{ transition: none; }} }}
  /* Snap your meal: photo -> calories */
  .snap {{ display: flex; flex-direction: column; align-items: flex-start; gap: 6px; margin: 4px 0 16px; }}
  .snap[hidden] {{ display: none; }}
  .snap-btn {{
    display: inline-flex; align-items: center; gap: 10px; cursor: pointer; user-select: none;
    font-size: 16px; font-weight: 650; color: var(--on-accent); padding: 13px 22px; border-radius: 999px;
    background: linear-gradient(180deg, rgba(255,255,255,.24), rgba(255,255,255,0) 55%), var(--accent);
    box-shadow: inset 0 1px 0 rgba(255,255,255,.4), 0 0 0 5px var(--ring), 0 8px 20px -8px color-mix(in srgb, var(--accent) 80%, transparent);
    transition: transform .3s var(--ease-ios);
  }}
  .snap-btn:active {{ transform: scale(.96); }}
  .snap-btn svg {{ width: 22px; height: 22px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linejoin: round; }}
  .snap-sub {{ font-size: 12.5px; color: var(--text-secondary); margin-left: 4px; }}
  .snap-card {{
    display: grid; grid-template-columns: 132px minmax(0, 1fr); gap: 16px; align-items: start;
    padding: 12px; margin: 0 0 6px; border-radius: var(--r-card); background: var(--inset-fill);
    box-shadow: inset 0 1px 0 rgba(255,255,255,.08);
  }}
  .snap-card[hidden] {{ display: none; }}
  .snap-photo {{ position: relative; width: 132px; aspect-ratio: 1; border-radius: var(--r-tile); overflow: hidden; background: var(--fill); }}
  .snap-photo img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
  .snap-scan {{ position: absolute; inset: 0; pointer-events: none; opacity: 0; }}
  .snap-card.is-scanning .snap-scan {{
    opacity: 1;
    background: linear-gradient(180deg, transparent 0%, color-mix(in srgb, var(--accent) 45%, transparent) 48%, rgba(255,255,255,.75) 50%, transparent 52%) 0 0 / 100% 220% no-repeat;
    animation: snap-scan 1.6s cubic-bezier(.45,0,.55,1) infinite;
  }}
  @keyframes snap-scan {{ from {{ background-position: 0 100%; }} to {{ background-position: 0 -20%; }} }}
  .snap-body {{ min-width: 0; padding-top: 2px; }}
  .snap-body #food-photo-status {{ font-size: 13px; margin: 8px 0 0; }}
  .snap-total {{ display: flex; align-items: baseline; gap: 6px; }}
  .snap-total b {{ font-family: var(--font-num); font-size: 34px; font-weight: 700; letter-spacing: -.02em; line-height: 1; }}
  .snap-total span {{ font-size: 14px; font-weight: 600; color: var(--text-secondary); }}
  .snap-macros {{ display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0 8px; }}
  .snap-macros span {{ font-size: 12.5px; color: var(--text-secondary); padding: 4px 10px; border-radius: 999px; background: var(--fill); }}
  .snap-macros b {{ color: var(--text-primary); font-weight: 650; }}
  .snap-items {{ list-style: none; margin: 0; padding: 0; font-size: 13.5px; }}
  .snap-items li {{ display: flex; justify-content: space-between; gap: 10px; padding: 7px 0; border-bottom: 1px solid var(--grid); }}
  .snap-items li.snap-item {{ display: block; padding: 8px 0 10px; }}
  .snap-item-top {{ display: flex; align-items: center; gap: 8px; }}
  .snap-name {{ flex: 1; min-width: 0; font: inherit; font-size: 14px; font-weight: 600; color: var(--text-primary); background: transparent; border: 0; border-bottom: 1px dashed transparent; border-radius: 0; padding: 3px 0; }}
  .snap-name:hover {{ border-bottom-color: var(--grid); }}
  .snap-name:focus {{ outline: none; border-bottom-color: var(--accent); }}
  .snap-del {{ flex: none; width: 26px; height: 26px; border-radius: 50%; border: 0; background: var(--fill); color: var(--text-secondary); font-size: 16px; line-height: 1; cursor: pointer; }}
  .snap-portions {{ display: flex; gap: 6px; margin-top: 6px; }}
  .snap-portions button {{ font: inherit; font-size: 12.5px; font-weight: 600; padding: 4px 11px; border-radius: 999px; border: 0; background: var(--fill); color: var(--text-secondary); cursor: pointer; }}
  .snap-portions button.active {{ background: var(--accent); color: var(--on-accent); }}
  .snap-hint {{ font-size: 11.5px; color: var(--text-secondary); margin: 0 0 4px; }}
  .snap-items li:last-child {{ border-bottom: none; }}
  .snap-items .kcal {{ color: var(--text-secondary); font-variant-numeric: tabular-nums; white-space: nowrap; }}
  .snap-conf {{ font-size: 12px; color: #ff9500; margin: 6px 0 0; }}
  .snap-actions {{ display: flex; gap: 10px; align-items: center; margin-top: 12px; flex-wrap: wrap; }}
  @media (max-width: 600px) {{
    .snap-card {{ grid-template-columns: 1fr; }}
    .snap-photo {{ width: 100%; aspect-ratio: 16 / 10; }}
    .snap-btn {{ width: 100%; justify-content: center; }}
  }}
  @media (prefers-reduced-motion: reduce) {{ .snap-card.is-scanning .snap-scan {{ animation: none; opacity: .6; }} }}
  /* ---- sidebar app shell ---- */
  /* The tab bar's "More" replaces the old menu button on iPhone/iPad. */
  .sidebar-toggle {{ display: none !important; }}
  .sidebar-toggle {{
    position: fixed; top: 14px; left: 14px; z-index: 32;
    width: 42px; height: 42px; border-radius: 50%; border: 0;
    background: var(--sidebar-bg); -webkit-backdrop-filter: saturate(180%) blur(20px); backdrop-filter: saturate(180%) blur(20px);
    color: var(--text-primary); font-size: 18px; cursor: pointer; box-shadow: 0 2px 12px rgba(0,0,0,.12);
    display: flex; align-items: center; justify-content: center;
    transition: transform .3s var(--ease-ios);
  }}
  .sidebar-toggle:active {{ transform: scale(.92); }}
  .sidebar-overlay {{ position: fixed; inset: 0; background: rgba(0,0,0,.2); z-index: 35; }}
  /* Sidebar: a floating Liquid Glass panel inset from the window edges. */
  .sidebar {{
    position: fixed; top: 12px; left: 12px; bottom: 12px; width: 260px;
    background: var(--glass-sheen), var(--chrome-fill);
    -webkit-backdrop-filter: blur(30px) saturate(190%); backdrop-filter: blur(30px) saturate(190%);
    border-radius: var(--r-xl); box-shadow: var(--chrome-rim), var(--chrome-shadow);
    padding: 22px 12px 16px; display: flex; flex-direction: column;
    gap: 2px; overflow-y: auto; transform: translateX(calc(-100% - 24px)); transition: transform .55s var(--ease-ios);
    z-index: 40; scrollbar-width: none;
  }}
  .sidebar::-webkit-scrollbar {{ display: none; }}
  .sidebar.open {{ transform: translateX(0); }}

  /* Tab bar: a Liquid Glass capsule with a lens that glides to the
     selected tab. iPhone: floating at the bottom. iPad: at the top. */
  .tabbar {{
    position: fixed; z-index: 33; left: 0; right: 0; margin-inline: auto; width: max-content;
    display: flex; padding: 5px; gap: 2px;
    /* Denser than the other glass: it floats over text, so legibility first. */
    border-radius: 999px; background: var(--glass-sheen), color-mix(in srgb, var(--chrome-fill) 50%, var(--page));
    -webkit-backdrop-filter: blur(26px) saturate(190%); backdrop-filter: blur(26px) saturate(190%);
    box-shadow: var(--chrome-rim), var(--chrome-shadow);
  }}
  .tabbar-lens {{
    position: absolute; top: 5px; bottom: 5px; left: 0; width: 0; border-radius: 999px;
    background: var(--lens-fill); box-shadow: inset 0 1px 0 rgba(255,255,255,.35), inset 0 0 0 1px rgba(255,255,255,.12);
    transition: transform .55s var(--ease-ios), width .55s var(--ease-ios); pointer-events: none;
  }}
  .tab {{
    position: relative; display: flex; align-items: center; justify-content: center; gap: 7px;
    font: inherit; font-weight: 600; color: var(--text-primary); background: none; border: 0;
    border-radius: 999px; cursor: pointer; transition: color .25s ease, transform .25s var(--ease-ios);
  }}
  .tab svg {{ flex: none; transition: transform .45s var(--ease-ios); }}
  .tab.active {{ color: var(--accent); }}
  .tab.active svg {{ transform: scale(1.06); }}
  .tab:active {{ transform: scale(.94); }}
  .tab:focus-visible {{ outline: 2px solid var(--accent); outline-offset: -2px; }}
  .tab svg path[pathLength] {{ stroke-dasharray: 1; }}
  .tab.active svg path[pathLength] {{ animation: ed-pulse-draw 1.1s var(--ease-out); }}
  .sidebar-brand {{
    font-family: var(--font-display); font-weight: 800; font-size: 26px; letter-spacing: -0.035em;
    padding: 6px 12px 20px;
  }}
  .nav-item {{
    display: flex; align-items: center; gap: 12px; font: inherit; font-size: 15px; font-weight: 500;
    color: var(--text-primary); background: none; border: none; border-radius: var(--r-inner);
    padding: 9px 12px; cursor: pointer; text-align: left; width: 100%;
    transition: background-color .2s ease, color .2s ease, transform .25s var(--ease-ios);
  }}
  .nav-item svg {{ width: 21px; height: 21px; flex: none; stroke: currentColor; color: var(--accent); transition: color .2s ease; }}
  .nav-item svg path[pathLength] {{ stroke-dasharray: 1; }}
  .nav-item:hover svg path[pathLength], .nav-item.active svg path[pathLength] {{ animation: ed-pulse-draw 1.1s var(--ease-out); }}
  @keyframes ed-pulse-draw {{ from {{ stroke-dashoffset: 1; }} to {{ stroke-dashoffset: 0; }} }}
  .nav-dot {{ width: 8px; height: 8px; border-radius: 50%; background: #ff3b30; margin-left: auto; flex: none; display: none; }}
  .nav-item.has-unread .nav-dot {{ display: block; }}
  .nav-item:hover {{ background: var(--fill); }}
  .nav-item:focus-visible {{ outline: 2px solid var(--accent); outline-offset: -2px; }}
  .nav-item:active {{ transform: scale(.98); }}
  .nav-item.active {{
    background: linear-gradient(180deg, rgba(255,255,255,.24), rgba(255,255,255,0) 60%), var(--accent);
    color: var(--on-accent); font-weight: 600;
    box-shadow: inset 0 1px 0 rgba(255,255,255,.4), 0 6px 16px -8px color-mix(in srgb, var(--accent) 80%, transparent);
  }}
  .nav-item.active svg {{ color: var(--on-accent); }}
  .nav-item.active .nav-dot {{ background: var(--on-accent); }}
  .sidebar-spacer {{ flex: 1; }}
  .sidebar-divider {{ height: 1px; background: var(--grid); margin: 10px 10px; flex: none; }}
  /* ---- Mac (and iPad landscape): inset glass sidebar + wide canvas ---- */
  @media (min-width: 1100px) {{
    .tabbar {{ display: none; }}
    .sidebar-overlay {{ display: none !important; }}
    /* Nothing scrolls behind the docked sidebar — only the static ambient
       light — so live blur would cost frames for no visible difference. */
    .sidebar {{ position: sticky; transform: none; top: 12px; height: calc(100vh - 24px); margin: 12px 0 12px 12px; flex: none;
               -webkit-backdrop-filter: none; backdrop-filter: none; }}
    .app-shell {{ display: flex; align-items: flex-start; }}
    .app-shell main {{ flex: 1; min-width: 0; max-width: 1020px; padding: 48px 44px 96px; }}
    h1 {{ font-size: 40px; }}
    .stat-grid {{ grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 14px; }}
  }}
  /* ---- iPad: floating tab bar at the top, roomy single canvas ---- */
  @media (min-width: 641px) and (max-width: 1099px) {{
    main {{ max-width: 860px; padding: 104px 36px 96px; }}
    .tabbar {{ top: 18px; }}
    .tab {{ padding: 10px 18px; font-size: 14.5px; }}
    .tab svg {{ width: 19px; height: 19px; }}
    .stat-grid {{ grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }}
  }}
  /* ---- iPhone: floating tab bar at the bottom ---- */
  @media (max-width: 640px) {{
    .tabbar {{
      bottom: calc(12px + env(safe-area-inset-bottom));
      width: min(440px, calc(100% - 24px)); padding: 5px;
    }}
    .tab {{ flex: 1; flex-direction: column; gap: 2px; padding: 7px 0 6px; font-size: 10.5px; letter-spacing: .01em; min-width: 0; }}
    .tab span {{ max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
    .tab svg {{ width: 23px; height: 23px; }}
    main {{ padding-bottom: 128px; }}
    .sidebar {{ top: auto; left: 10px; right: 10px; bottom: calc(10px + env(safe-area-inset-bottom)); width: auto;
               max-height: 78vh; transform: translateY(calc(100% + 24px)); border-radius: var(--r-xl);
               background: var(--glass-sheen), color-mix(in srgb, var(--chrome-fill) 35%, var(--page)); }}
    .sidebar.open {{ transform: none; }}
  }}
  @media (max-width: 600px) {{
    main {{ padding: 30px 16px 128px; }}
    h1 {{ font-size: 30px; }}
    h2 {{ font-size: 21px; margin-top: 38px; }}
    .card {{ padding: 20px 18px; border-radius: var(--r-card); }}
    .card.activity-list {{ padding: 2px 18px; }}
    .stat-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }}
    /* Exactly three short numbers in a card (fitness/fatigue/form): one row. */
    .card .stat-grid:has(> :nth-child(3):last-child) {{ grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }}
    .card .stat-grid:has(> :nth-child(3):last-child) .stat-tile {{ padding: 14px 12px; }}
    .stat-tile {{ padding: 16px; }}
    details.stat-tile summary {{ padding: 16px 38px 16px 16px; }}
    details.stat-tile summary::after {{ right: 4px; }}
    .stat-value {{ font-size: 24px; }}
    .card .stat-value {{ white-space: normal; }}
    .stat-detail {{ padding: 12px 16px 16px; }}
    .hero {{ padding: 24px 18px 20px; border-radius: var(--r-xl); }}
  }}
  .page[hidden] {{ display: none !important; }}

  /* --- page transitions + staggered content reveals ---------------------
     Opacity + transform only, fill "backwards": once a reveal ends nothing
     is left transformed, so sticky/fixed descendants behave normally. */
  @keyframes ed-page-rise {{
    from {{ opacity: 0; transform: translateY(16px); }}
    to   {{ opacity: 1; transform: none; }}
  }}
  /* Headline wipe: the text rises out of a fixed mask. The clip is in the
     element's own coordinates, so it shrinks exactly as fast as the text
     climbs — equivalent to an overflow:hidden wrapper, without one. */
  @keyframes ed-wipe {{
    from {{ transform: translateY(100%); clip-path: inset(0 0 100% 0); }}
    to   {{ transform: none; clip-path: inset(0 0 0 0); }}
  }}
  .page.is-entering > * {{
    animation: ed-page-rise .45s var(--ease-out) backwards;
    animation-delay: calc(var(--reveal-i, 0) * 35ms + var(--enter-base, 0ms));
  }}
  .page.is-entering > h2 {{
    animation: ed-wipe .5s cubic-bezier(.16,1,.3,1) backwards;
    animation-delay: calc(var(--reveal-i, 0) * 35ms + var(--enter-base, 0ms));
  }}
  .page.is-entering .stat-grid > * {{
    animation: ed-page-rise .4s var(--ease-out) backwards;
    animation-delay: calc(var(--reveal-i, 0) * 30ms + 60ms + var(--enter-base, 0ms));
  }}

  /* --- first-load entrance (driven by the Web Animations timeline in JS);
     "entry-pending" is set in <head> so nothing flashes before the script
     runs, and this failsafe reveals everything even if the script never does. */
  @keyframes ed-entry-failsafe {{ to {{ opacity: 1; }} }}
  .entry-pending .sidebar-brand, .entry-pending .nav-item, .entry-pending .sidebar-divider,
  .entry-pending main h1, .entry-pending .subtitle, .entry-pending .sidebar-toggle, .entry-pending .tabbar {{
    opacity: 0; animation: ed-entry-failsafe .01s 2.5s forwards;
  }}

  /* --- numbers + charts: animate when scrolled into view ---------------
     wait = held at the start pose until on screen; in = playing;
     done = at rest (so a live re-render never replays the animation). */
  .stat-value, .hero-number, .podium-value, summary .activity-meta {{ transition: opacity .35s ease; }}
  .ed-num-wait {{ opacity: 0; }}
  .ed-chart .bar-fill {{ transform-box: view-box; transform-origin: 0 var(--base, 100%); }}
  .season-strip .season-bar {{ transform-origin: 50% 100%; }}
  .ed-pop {{ transform-box: fill-box; transform-origin: center; }}
  .ed-chart-wait .bar-fill, .ed-chart-wait .season-bar {{ transform: scaleY(0); }}
  .ed-chart-wait .bar-value, .ed-chart-wait .ed-area, .ed-chart-wait .ed-pop,
  .ed-chart-wait .bar-label, .ed-chart-wait .axis {{ opacity: 0; }}
  .ed-chart-wait .ed-draw {{ stroke-dasharray: 1 1; stroke-dashoffset: 1; }}
  .ed-chart-in .axis, .ed-chart-in .bar-label {{ animation: ed-fade .6s ease backwards; }}
  .ed-chart-in .bar-fill, .ed-chart-in .season-bar {{
    animation: ed-bar-grow .95s var(--ease-out) backwards;
    animation-delay: calc(var(--bd, 0) * 1ms + 60ms);
  }}
  .ed-chart-in .bar-value {{
    animation: ed-fade-up .5s var(--ease-out) backwards;
    animation-delay: calc(var(--bd, 0) * 1ms + 580ms);
  }}
  .ed-chart-in .ed-draw {{ animation: ed-draw 1.3s cubic-bezier(.45,0,.2,1) .15s backwards; }}
  .ed-chart-in .ed-area {{ animation: ed-fade 1s ease .45s backwards; }}
  .ed-chart-in .ed-pop {{ animation: ed-pop .5s cubic-bezier(.34,1.56,.64,1) 1.25s backwards; }}
  @keyframes ed-bar-grow {{ from {{ transform: scaleY(0); }} to {{ transform: scaleY(1); }} }}
  @keyframes ed-fade-up {{ from {{ opacity: 0; transform: translateY(5px); }} to {{ opacity: 1; transform: none; }} }}
  @keyframes ed-draw {{ from {{ stroke-dasharray: 1 1; stroke-dashoffset: 1; }} to {{ stroke-dasharray: 1 1; stroke-dashoffset: 0; }} }}
  @keyframes ed-fade {{ from {{ opacity: 0; }} }}
  @keyframes ed-pop {{ from {{ opacity: 0; transform: scale(.3); }} to {{ opacity: 1; transform: none; }} }}

  /* --- custom cursor (fine-pointer devices only; enabled from JS) ------- */
  html.has-ed-cursor, html.has-ed-cursor * {{ cursor: none !important; }}
  html.has-ed-cursor input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=file]),
  html.has-ed-cursor textarea {{ cursor: text !important; }}
  html.has-ed-cursor select, html.has-ed-cursor input[type=file] {{ cursor: auto !important; }}
  .ed-cursor {{ position: fixed; left: 0; top: 0; z-index: 1000; pointer-events: none;
               opacity: 0; transition: opacity .2s ease; mix-blend-mode: difference; }}
  .ed-cursor.is-visible {{ opacity: 1; }}
  .ed-cursor.is-text {{ opacity: 0; }}
  .ed-cursor-dot, .ed-cursor-ring {{ position: absolute; left: 0; top: 0; border-radius: 50%; }}
  .ed-cursor-dot {{ width: 8px; height: 8px; margin: -4px 0 0 -4px; background: #fff; }}
  .ed-cursor-ring {{ width: 34px; height: 34px; margin: -17px 0 0 -17px; border: 1.5px solid #fff;
                    transition: scale .3s var(--ease-out), background-color .2s ease; }}
  .ed-cursor.is-hover .ed-cursor-ring {{ scale: 1.45; background-color: rgba(255,255,255,.18); }}
  .ed-cursor.is-down .ed-cursor-ring {{ scale: .8; }}

  @media (prefers-reduced-motion: reduce) {{
    .page.is-entering > *, .page.is-entering > h2, .page.is-entering .stat-grid > *, .ed-chart-in * {{ animation: none !important; }}
    .entry-pending .sidebar-brand, .entry-pending .nav-item, .entry-pending .sidebar-divider,
    .entry-pending main h1, .entry-pending .subtitle, .entry-pending .sidebar-toggle, .entry-pending .tabbar {{ opacity: 1; animation: none; }}
    .ed-cursor {{ display: none; }}
    .ed-thinking::before {{ animation: none; background: var(--accent); }}
    .nav-item svg path[pathLength] {{ animation: none !important; }}
    * {{ transition-duration: .01ms !important; }}
  }}

  /* ---- misc components ---- */
  .effort-table {{ display: flex; flex-direction: column; }}
  .effort-head, .effort-row {{
    display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; padding: 11px 0;
    border-bottom: 1px solid var(--grid); font-size: 14.5px;
  }}
  .effort-row:last-child {{ border-bottom: none; }}
  .effort-head {{ font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.03em; color: var(--text-secondary); padding-top: 0; }}
  .effort-row span:first-child {{ color: var(--text-secondary); }}
  .effort-row span:nth-child(2) {{ font-weight: 700; color: var(--text-primary); font-variant-numeric: tabular-nums; }}
  .effort-row span:nth-child(3) {{ color: var(--text-muted); font-variant-numeric: tabular-nums; }}
  .subsection-head {{
    font-family: var(--font-display); font-weight: 700; font-size: 19px; color: var(--text-primary);
    letter-spacing: -0.02em; line-height: 1.3;
    margin: 28px 0 14px; padding-top: 24px; border-top: 1px solid var(--grid);
  }}
  .subsection-head .stat-sub {{ font-family: var(--font-body); font-size: 13.5px; font-weight: 500; letter-spacing: 0; margin-left: 4px; }}
  .subsection-head.first {{ margin-top: 0; padding-top: 0; border-top: none; }}
  .podium-row {{ display: flex; align-items: flex-end; gap: 26px; margin-bottom: 16px; flex-wrap: wrap; }}
  .podium-item {{ display: flex; flex-direction: column; align-items: flex-start; gap: 5px; }}
  .medal-badge {{
    display: inline-flex; align-items: center; justify-content: center;
    min-width: 28px; height: 24px; padding: 0 6px; border-radius: var(--r-sm);
    font-weight: 800; font-size: 10.5px; color: #1c1c1e;
    clip-path: polygon(8% 0%, 92% 0%, 100% 70%, 50% 100%, 0% 70%);
  }}
  .medal-badge.gold {{ background: #e3b341; }}
  .medal-badge.silver {{ background: #aeb4ba; }}
  .medal-badge.bronze {{ background: #c9874a; }}
  .podium-value {{ font-family: var(--font-num); font-variant-numeric: tabular-nums; letter-spacing: -0.02em; }}
  .podium-lg .podium-value {{ font-weight: 700; font-size: 30px; }}
  .podium-sm .podium-value {{ font-weight: 600; font-size: 17px; color: var(--text-secondary); }}
  .podium-date {{ font-size: 12px; color: var(--text-secondary); font-variant-numeric: tabular-nums; }}
  .podium-sm .podium-date {{ display: none; }}
  .year-head {{
    font-size: 12.5px; font-weight: 600; color: var(--text-secondary);
    text-transform: uppercase; letter-spacing: 0.03em; margin: 18px 0 6px 2px;
  }}
  .year-head:first-child {{ margin-top: 0; }}
  .fitness-numbers {{ margin-bottom: 18px; }}
  .fitness-chart-wrap {{ margin-top: 6px; }}
{project_css}
{school_css}
{power_css}
{rollstretch_css}
</style>
</head>
<body>
<div class="app-shell">
  <button id="sidebar-toggle" class="sidebar-toggle" aria-label="Menu" aria-expanded="false" aria-controls="sidebar">&#9776;</button>
  <div id="sidebar-overlay" class="sidebar-overlay" hidden></div>
  {tabbar_html}
  <nav id="sidebar" class="sidebar" aria-label="Menu">
    <div class="sidebar-brand">Endural</div>
    {nav_items_html}
    <div class="sidebar-spacer"></div>
    <div class="sidebar-divider"></div>
    <button type="button" id="settings-btn" class="nav-item" aria-haspopup="dialog">{nav_icon('settings')}<span>{t("settings_title", "Settings")}</span></button>
  </nav>

<main>
  <div class="head-row">
    <div>
      <h1>{t("page_title", "Training & Recovery")}</h1>
      <div class="subtitle">Synced from Garmin Connect · {esc(span_txt)} · read-only · generated {esc(generated)}</div>
    </div>
  </div>

  <div id="settings-panel" class="settings-panel" hidden role="dialog" aria-label="Settings">
    <div class="settings-card">
      <div class="settings-head">
        <h3>{t("settings_title", "Settings")}</h3>
        <button id="settings-close" class="settings-x" aria-label="Close">&#10005;</button>
      </div>
      <div class="settings-label">{t("settings_language", "Language")}</div>
      <div class="settings-langs" id="settings-langs">
        <button class="lang-btn" data-lang="en">English</button>
        <button class="lang-btn" data-lang="zh-Hant">繁體中文</button>
        <button class="lang-btn" data-lang="ja">日本語</button>
        <button class="lang-btn" data-lang="es">Español</button>
      </div>
      <p class="settings-note">{t("settings_note", "Translates labels, headers and fixed status words. Your synced notes and the coach's written explanations stay in English — but you can just ask the coach a question in your language and it'll reply in kind.")}</p>
    </div>
  </div>

  {api_alert_html}
  <section class="page" id="page-home">
  <div id="snapshot">{hero_html}</div>
  {home_summary_section}
  {school_home_html}
  {home_recent_activity}

  <h2>{t("h2_snapshot", "Snapshot")}{f" — {esc(latest_date)}" if latest_date else ""}</h2>
  <div class="stat-grid">{''.join(tiles) or '<p class="muted">No data synced yet.</p>'}</div>

  <h2 id="weekly">{t("h2_weekly", "Weekly review")}</h2>
  <div class="card">
    <p class="muted">{esc(weekly["week_start"])} – {esc(weekly["week_end"])} ({t("weekly_range", "Mon–Sun")})</p>
    <p>{tz(weekly["headline"], weekly["headline_zh"])}</p>
    <div class="stat-grid">
      {weekly_rides_tile}
      {weekly_readiness_tile}
      {weekly_nutrition_tile}
      {weekly_race_tile}
    </div>
    <p class="muted" id="weekly-meal-notes" style="margin-top:12px"></p>
  </div>
  </section>

  <section class="page" id="page-fitness" hidden>
  <h2>{t("h2_fitness", "Fitness, fatigue & form")}</h2>
  <div class="card">
    {fitness_numbers_html}
    <div class="range-toggle" role="group" aria-label="Chart range">{fitness_range_btns}</div>
    <div class="fitness-chart-wrap">{fitness_range_blocks}</div>
    {fitness_zone_legend if load_series else ''}
    <p class="muted" style="margin-top:12px;font-size:11.5px;line-height:1.5">{t("fitness_note", "Fitness/Fatigue/Form is a training-load model (the same one intervals.icu and TrainingPeaks use), estimated from heart rate — there's no power meter here, so each ride's load comes from how far its average HR sat into your own observed heart-rate reserve, not an invented max HR. Fitness is a slow (42-day) rolling average of daily load, Fatigue a fast (7-day) one, and Form is Fitness minus Fatigue: positive and rising means you're recovered and ready to race; deeply negative for a stretch is the overtraining-risk zone.")}</p>
  </div>
  {power_html}
  {strength_log_section}
  {strength_routine_section}
  {gear_tracker_section}
  </section>

  <section class="page" id="page-calendar" hidden>
  <h2>{t("h2_calendar", "Training calendar")}</h2>
  <div class="card">
    <div class="cal-header">
      <button type="button" id="cal-prev" class="chip-btn" aria-label="Previous month">&#8249;</button>
      <div id="cal-label" class="cal-label"></div>
      <button type="button" id="cal-next" class="chip-btn" aria-label="Next month">&#8250;</button>
      <button type="button" id="cal-today" class="chip-btn">{t("cal_today_btn", "Today")}</button>
    </div>
    <div id="cal-weekdays" class="cal-weekdays"></div>
    <div id="cal-grid" class="cal-grid"></div>
    <p class="muted" style="font-size:11.5px;margin-top:10px" data-i18n="cal_note">{t("cal_note", "Past days show what you actually did. Future days show a general phase based on your nearest upcoming race — tell the coach chat below about a race to add it.")}</p>
    <div id="cal-detail" class="cal-detail muted" data-i18n="cal_detail_placeholder">{t("cal_detail_placeholder", "Tap a day to see details.")}</div>
  </div>
  {ask_calendar_html}
  {race_manager_section}
  {race_checklist_section}
  </section>

  <section class="page" id="page-season" hidden>
  <h2>{t("h2_season", "Season")}</h2>
  <div class="card">
    <div id="season-strip" class="season-strip"></div>
    <div id="season-labels" class="season-labels"></div>
    <div class="legend" id="season-legend"></div>
    <p class="muted" id="season-note" style="margin-top:10px" data-i18n="season_note">Left of today: actual weekly hours ridden. Right of today: planned phase leading into your next race.</p>
  </div>
  {season_goal_section}
  {training_plan_section}
  {race_playbook_section}
  {carb_load_section}
  {race_debrief_section}
  {race_history_section}
  </section>

  <section class="page" id="page-metrics" hidden>
  <h2>{t("h2_numbers", "Metrics")}</h2>
  <div class="card">
    <div class="range-toggle" role="group" aria-label="Chart range">
      <button type="button" class="chip-btn range-btn active" data-range="14">{t("range_14d", "14 days")}</button>
      <button type="button" class="chip-btn range-btn" data-range="30">{t("range_30d", "30 days")}</button>
    </div>
    <div id="numbers-14">
      <div class="chart-block">
        <div class="chart-title">{t("chart_readiness", "Training readiness")}</div>
        {tr_chart or '<p class="muted">No readiness data yet.</p>'}
        {tr_legend if tr_points else ''}
      </div>
      <div class="chart-block" style="margin-bottom:0">
        <div class="chart-title">{t("chart_volume", "Training volume (hours ridden per day)")}</div>
        {vol_chart or '<p class="muted">No activities yet.</p>'}
      </div>
    </div>
    <div id="numbers-30" hidden>
      <div class="chart-block">
        <div class="chart-title">{t("chart_readiness", "Training readiness")}</div>
        {tr_chart_30 or '<p class="muted">No readiness data yet.</p>'}
        {tr_legend if tr_points_30 else ''}
      </div>
      <div class="chart-block" style="margin-bottom:0">
        <div class="chart-title">{t("chart_volume", "Training volume (hours ridden per day)")}</div>
        {vol_chart_30 or '<p class="muted">No activities yet.</p>'}
      </div>
    </div>
  </div>
  </section>

  <section class="page" id="page-totals" hidden>
  <h2>{t("h2_totals", "Totals")}</h2>
  <div class="card">
    <div class="range-toggle" role="group" aria-label="Period">
      <button type="button" class="chip-btn totals-period-btn active" data-period="week">{t("totals_weekly", "Weekly")}</button>
      <button type="button" class="chip-btn totals-period-btn" data-period="month">{t("totals_monthly", "Monthly")}</button>
    </div>
    <div class="range-toggle" role="group" aria-label="Metric">
      <button type="button" class="chip-btn totals-metric-btn active" data-metric="distance">{t("totals_distance", "Distance")}</button>
      <button type="button" class="chip-btn totals-metric-btn" data-metric="time">{t("totals_time", "Time")}</button>
      <button type="button" class="chip-btn totals-metric-btn" data-metric="elevation">{t("totals_elevation", "Elevation")}</button>
    </div>
    {totals_sport_legend}
    <div class="chart-block" style="margin-top:10px">{totals_vol_panels_html}</div>
    <div class="subsection-head">{t("totals_intensity", "Time in intensity")}</div>
    {intensity_legend}
    <div class="chart-block" style="margin-top:10px">{totals_intensity_panels_html}</div>
    <p class="muted" style="font-size:11px;line-height:1.5;margin-top:4px">{t("totals_intensity_note", "Moderate vs vigorous minutes, from Garmin's own intensity split per activity — the only “zone” breakdown this sync has. There's no HR or power stream to build real 5-zone buckets from, so this is coarser than intervals.icu's zone charts on purpose, not by oversight.")}</p>
  </div>
  </section>

  <section class="page" id="page-activities" hidden>
  <h2>{t("h2_activities", "Latest activities")}</h2>
  <div id="manual-act-tools"></div>
  <div class="card activity-list" id="activity-list">{activity_cards or '<p class="muted" id="no-acts">No activities synced yet.</p>'}</div>
  </section>

  <section class="page" id="page-records" hidden>
  <h2>{t("h2_records", "Personal records")}</h2>
  <div class="card">{records_html}</div>
  </section>

  <section class="page" id="page-insights" hidden>
  <h2>{t("h2_insights", "What your data shows")}</h2>
  <div class="card">{insight_html}</div>
  </section>

  <section class="page" id="page-fuel" hidden>
  <h2>{t("h2_nutrition", "Fuel for today")}</h2>
  <div class="card">{nutrition_section}</div>
  <p class="muted" style="margin:16px 4px 0">{tz(f"Reference ranges from an adolescent-triathlete nutrition literature review, scaled to a {weight_kg or '?'}kg athlete — not individualized medical advice. Recomputed every sync, so this updates as today's training logs.", f"參考區間出自青少年鐵人三項營養文獻回顧，依 {weight_kg or '?'} 公斤的體重換算 — 不是個人化的醫療建議。每次同步都會重新計算，所以會隨今天的訓練紀錄更新。")}</p>
  {f'''<p style="margin-top:12px">
    <a href="{esc(FUEL_SLIDES_URL)}" target="_blank" rel="noopener"
       class="food-log-reset" style="display:inline-block; text-decoration:none">
      {t("fuel_slides_link", "View the nutrition slide deck")} &#8599;
    </a>
  </p>''' if FUEL_SLIDES_URL else ""}
  </section>

  <section class="page" id="page-recovery" hidden>
  <h2>{t("h2_recovery", "Recovery")}</h2>
  {recovery_section}
  <p class="muted" style="margin:16px 4px 0">{tz("Not medical advice — persistent or worsening pain is worth a real check-up. Saved only on this device.", "這不是醫療建議 — 疼痛持續或惡化時，請實際就醫檢查。紀錄只存在這台裝置上。")}</p>
  </section>

  <section class="page" id="page-coach" hidden>
  <h2>{t("h2_coach", "Ask your coach")}</h2>
  {weekly_digest_section}
  <div class="card coach-root">
    <div class="food-log-head">
      <p id="coach-empty" class="muted coach-skel" style="margin:0" role="status"><span class="sr-only">{t("coach_loading", "Loading…")}</span><span class="skel-line" style="width:78%"></span><span class="skel-line" style="width:54%"></span><span class="skel-line" style="width:34%"></span></p>
      <button type="button" id="coach-clear" class="food-log-reset" hidden>{t("coach_clear", "Clear chat")}</button>
    </div>
    <div id="coach-messages" class="coach-messages" hidden></div>
    <div id="coach-chips" class="chips" hidden>
      <button class="chip-btn" data-i18n="coach_chip_1" data-q="Should I train today or take a rest day?">Should I train today?</button>
      <button class="chip-btn" data-i18n="coach_chip_2" data-q="What's driving my low training readiness?">What's driving my readiness?</button>
      <button class="chip-btn" data-i18n="coach_chip_3" data-q="How has my sleep looked this week?">How's my sleep been?</button>
      <button class="chip-btn" data-i18n="coach_chip_4" data-q="Summarize my week in a couple sentences.">Summarize my week</button>
      <button class="chip-btn" data-i18n="coach_chip_5" data-q="What's my plan for my next race? If I haven't told you about one yet, ask me for the name and date.">What's my plan for my next race?</button>
    </div>
    <form id="coach-form" class="coach-form" hidden>
      <input id="coach-input" type="text" data-i18n-placeholder="coach_placeholder" placeholder="Ask about your training or recovery…" autocomplete="off" />
      <button type="submit" id="coach-send">{t("coach_send", "Send")}</button>
    </form>
    <p class="muted" style="font-size:11px;margin:10px 0 0" data-i18n="coach_history_note">Chat history is saved on this device only, up to your last ~20 exchanges.</p>
  </div>
  </section>

  <section class="page" id="page-connections" hidden>
  <h2>{t("h2_connections", "Connections")}</h2>
  <div class="card">
    <div class="stat-label">
      <span class="dot" style="background:{STATUS['good']};--dot-color:{STATUS['good']}"></span>{t("conn_garmin", "Garmin Connect")}
    </div>
    <div class="stat-value" style="font-size:17px;margin-top:2px">{t("conn_status_connected", "Connected")}</div>
    <ul class="trend-list" style="margin-top:12px">
      <li><span>{t("conn_last_synced", "Last synced")}</span><span>{esc(generated)}</span></li>
      <li><span>{t("conn_history_span", "History synced")}</span><span>{esc(span_txt)}</span></li>
      <li><span>{t("conn_activities_count", "Activities synced")}</span><span>{len(activities)}</span></li>
      <li><span>{t("conn_wellness_days", "Wellness days synced")}</span><span>{len(ordered_dates)}</span></li>
      <li><span>{t("conn_official_api", "Official Garmin API key")}</span><span>{esc(api_status_txt["official"])}</span></li>
      <li><span>{t("conn_password_login", "Password login (backup)")}</span><span>{esc(api_status_txt["login"])}</span></li>
    </ul>
    {api_status_html}
    <p class="muted" style="font-size:12px;line-height:1.5;margin-top:14px">{t("conn_garmin_note", "Runs automatically every hour, pulling wellness (sleep, HRV, readiness, body battery, stress, steps) and activities read-only from your Garmin account. Nothing is ever written back to Garmin.")}</p>
    <p class="muted" style="font-size:12px;line-height:1.5;margin-top:8px">{t("conn_garmin_gap_note", "A Garmin Edge bike computer doesn't auto-upload the way a watch does — if a ride uploads to Garmin Connect a day or two late, the hourly sync (which only checks “today”) can miss it, but it'll pick it up automatically on the next pass.")}</p>
  </div>
  <div class="card" style="margin-top:14px">
    <div class="stat-label">{t("conn_strava", "Strava")}</div>
    <div class="stat-value" style="font-size:17px;margin-top:2px">{t("conn_strava_role", "Cross-check only")}</div>
    <p class="muted" style="font-size:12px;line-height:1.5;margin-top:12px">{t("conn_strava_note", "Not a data source for this dashboard — Strava is only used to spot-check for activities Garmin's sync missed (like an Edge ride that uploaded late). There's no toggle here because there's nothing to configure: it's a manual cross-reference, not an automated feed.")}</p>
  </div>
  </section>

  <section class="page" id="page-compare" hidden>
  <h2>{t("h2_compare", "How this compares")}</h2>
  {compare_section}
  </section>

{rollstretch_html}
{project_html}
{school_html}
  <footer>{t("footer_text", "Built from your own Garmin data. Nothing here is written back to Garmin. The coach chat above only works when this page is open as a Claude artifact — it's inert on a plain web copy.")}</footer>
</main>
</div>
<div id="chart-tooltip" class="chart-tooltip" role="status"></div>
<script>
(function () {{
  // Sidebar navigation: one <section class="page"> per nav item, shown/hidden
  // via [hidden] — no client router, no page reload, just toggling which
  // section is visible. Last-viewed page persists per-viewer in localStorage
  // (best effort; falls back to "home" if storage is unavailable/empty).
  const navBtns = document.querySelectorAll('.nav-item[data-page]');
  const pages = document.querySelectorAll('.page');
  const sidebar = document.getElementById('sidebar');
  const overlay = document.getElementById('sidebar-overlay');
  const toggleBtn = document.getElementById('sidebar-toggle');
  const PAGE_KEY = 'dawnpatrol-page';

  function openSidebar() {{
    if (sidebar) sidebar.classList.add('open');
    if (overlay) overlay.hidden = false;
    if (toggleBtn) toggleBtn.setAttribute('aria-expanded', 'true');
  }}
  function closeSidebar() {{
    if (sidebar) sidebar.classList.remove('open');
    if (overlay) overlay.hidden = true;
    if (toggleBtn) toggleBtn.setAttribute('aria-expanded', 'false');
  }}
  if (toggleBtn) {{
    toggleBtn.addEventListener('click', function () {{
      if (sidebar && sidebar.classList.contains('open')) closeSidebar(); else openSidebar();
    }});
  }}
  if (overlay) overlay.addEventListener('click', closeSidebar);
  document.addEventListener('keydown', function (e) {{
    if (e.key === 'Escape' && sidebar && sidebar.classList.contains('open')) closeSidebar();
  }});

  // Tab bar (iPhone/iPad): four main sections plus "More", which opens the
  // full section list. The glass lens glides to whichever tab owns the page.
  const tabbar = document.getElementById('tabbar');
  const tabs = tabbar ? tabbar.querySelectorAll('.tab') : [];
  const lens = tabbar && tabbar.querySelector('.tabbar-lens');
  let currentTab = null;
  function placeLens(animate) {{
    if (!lens || !currentTab || !currentTab.offsetWidth) return;
    if (!animate) lens.style.transition = 'none';
    lens.style.width = currentTab.offsetWidth + 'px';
    lens.style.transform = 'translateX(' + currentTab.offsetLeft + 'px)';
    if (!animate) {{ void lens.offsetWidth; lens.style.transition = ''; }}
  }}
  function syncTabbar(id) {{
    if (!tabbar) return;
    let match = tabbar.querySelector('.tab[data-tab="' + id + '"]') || tabbar.querySelector('.tab[data-tab="more"]');
    tabs.forEach(function (t) {{
      t.classList.toggle('active', t === match);
      if (t === match) t.setAttribute('aria-current', 'page'); else t.removeAttribute('aria-current');
    }});
    const first = !currentTab;
    currentTab = match;
    placeLens(!first);
  }}
  tabs.forEach(function (t) {{
    t.addEventListener('click', function () {{
      const id = t.getAttribute('data-tab');
      if (id === 'more') {{ openSidebar(); return; }}
      showPage(id);
      closeSidebar();
    }});
  }});
  if (tabbar && 'ResizeObserver' in window) new ResizeObserver(function () {{ placeLens(false); }}).observe(tabbar);

  const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const enterTimers = new WeakMap();
  const easeOut = function (t) {{ return 1 - Math.pow(1 - t, 4); }};

  // One shared animation loop for every count-up and ring sweep (a page
  // like Records starts ~30 at once) instead of a loop per element.
  // Starting a tween on an element that already has one replaces it.
  const tweens = new Map();
  let ticking = false;
  function tick(now) {{
    tweens.forEach(function (tw, key) {{
      const t = Math.min(1, (now - tw.start) / tw.duration);
      if (tw.step(easeOut(t)) === false || t >= 1) {{
        tweens.delete(key);
        if (tw.done) tw.done();
      }}
    }});
    if (tweens.size) requestAnimationFrame(tick); else ticking = false;
  }}
  function tween(key, duration, step, done) {{
    tweens.set(key, {{ start: performance.now(), duration: duration, step: step, done: done }});
    if (!ticking) {{ ticking = true; requestAnimationFrame(tick); }}
  }}

  // Number count-ups: only for elements whose whole text is a single number
  // with an optional non-numeric prefix/suffix ("62", "7.4 km", "1,240 m");
  // anything else ("7h 12m", "22–83") just fades in. The true final text is
  // remembered while a count is in flight, so re-entering a page mid-count
  // (any number of times) still lands on the real value; if some other
  // script rewrites the text mid-count, the count-up yields to it.
  const NUMBER_RE = /^(\\D*?)(-?\\d[\\d,]*(?:\\.\\d+)?)(\\D*)$/;
  const finalTexts = new WeakMap();
  window.__enduralFinalText = function (el) {{ return finalTexts.get(el); }};
  function countUp(el) {{
    if (el.children.length) return;
    const finalText = finalTexts.has(el) ? finalTexts.get(el) : el.textContent.trim();
    const m = finalText.match(NUMBER_RE);
    if (!m) return;
    const target = parseFloat(m[2].replace(/,/g, ''));
    if (!isFinite(target) || Math.abs(target) < 1) return;
    const decimals = (m[2].split('.')[1] || '').length;
    const grouped = m[2].indexOf(',') !== -1;
    const fmt = function (v) {{
      return m[1] + (grouped
        ? v.toLocaleString('en-US', {{ minimumFractionDigits: decimals, maximumFractionDigits: decimals }})
        : v.toFixed(decimals)) + m[3];
    }};
    finalTexts.set(el, finalText);
    let written = fmt(0);
    el.textContent = written;
    tween(el, 1000, function (p) {{
      if (el.textContent !== written) {{ finalTexts.delete(el); return false; }}
      written = p >= 1 ? finalText : fmt(target * p);
      el.textContent = written;
    }}, function () {{
      if (el.textContent === finalText) finalTexts.delete(el);
    }});
  }}

  // The readiness ring's arc sweeps in alongside its number.
  function ringParts(circle) {{
    const parts = (circle.dataset.edDash || circle.getAttribute('stroke-dasharray') || '').split(/\\s+/).map(Number);
    if (parts.length !== 2 || !isFinite(parts[0])) return null;
    circle.dataset.edDash = parts.join(' ');
    return parts;
  }}
  function setRing(circle, parts, v) {{
    circle.setAttribute('stroke-dasharray', v.toFixed(1) + ' ' + (parts[0] + parts[1] - v).toFixed(1));
  }}
  function sweepRing(circle) {{
    const parts = ringParts(circle);
    if (!parts) return;
    tween(circle, 1000, function (p) {{ setRing(circle, parts, parts[0] * p); }});
  }}

  // Charts: tag every chart once (and any rendered since) so CSS can hold
  // it at its start pose — bars at zero height, lines undrawn — until it
  // scrolls into view, then grow/draw it in.
  function prepareCharts(root) {{
    root.querySelectorAll('svg[role="img"]').forEach(function (svg) {{
      if (svg.closest('.act-detail')) return;  // activity charts appear as-is; the flyby is the show
      if (svg.classList.contains('ed-chart')) return;
      svg.classList.add('ed-chart');
      svg.querySelectorAll('polyline, path').forEach(function (el) {{
        const fill = el.getAttribute('fill');
        const dash = el.getAttribute('stroke-dasharray');
        if (fill === 'none' && el.getAttribute('stroke') && (!dash || dash === '0')) {{
          el.setAttribute('pathLength', '1');
          el.classList.add('ed-draw');
        }} else if (el.tagName.toLowerCase() === 'path' && fill && fill !== 'none') {{
          el.classList.add('ed-area');
        }}
      }});
      if (svg.getAttribute('aria-label') === 'trend') {{
        const dots = svg.querySelectorAll('circle');
        if (dots.length) dots[dots.length - 1].classList.add('ed-pop');
      }}
    }});
    root.querySelectorAll('.season-strip').forEach(function (s) {{ s.classList.add('ed-chart'); }});
  }}

  const NUM_SEL = '.stat-value, .hero-number, .podium-value, summary .activity-meta';
  const doneTimers = new WeakMap();
  function revealTarget(el) {{
    if (el.classList.contains('ed-chart')) {{
      // Bars rise left to right in one gentle wave: the whole sweep fits in
      // ~0.5s however many bars there are, so long charts never drag.
      const items = el.querySelectorAll('.bar-col, .season-bar');
      const n = items.length;
      const spread = Math.min(520, n * 45);
      items.forEach(function (it, i) {{ it.style.setProperty('--bd', n > 1 ? Math.round(spread * i / (n - 1)) : 0); }});
      const totals = el.querySelectorAll(':scope > .bar-value');
      const k = totals.length;
      totals.forEach(function (v, i) {{ v.style.setProperty('--bd', k > 1 ? Math.round(spread * i / (k - 1)) : 0); }});
      el.classList.remove('ed-chart-wait', 'ed-chart-done');
      el.classList.add('ed-chart-in');
      clearTimeout(doneTimers.get(el));
      doneTimers.set(el, setTimeout(function () {{
        el.classList.remove('ed-chart-in');
        el.classList.add('ed-chart-done');
      }}, 2200));
      return;
    }}
    el.classList.remove('ed-num-wait');
    countUp(el);
    if (el.classList.contains('hero-number')) {{
      const svg = el.closest('svg');
      const ring = svg && svg.querySelector('circle[stroke-linecap]');
      if (ring) sweepRing(ring);
    }}
  }}

  let observer = null;
  let revealAfter = 0;  // during the first-load entrance, hold reveals until the content is in
  function watchPage(page) {{
    if (observer) observer.disconnect();
    prepareCharts(page);
    if (!('IntersectionObserver' in window)) {{
      page.querySelectorAll(NUM_SEL).forEach(countUp);
      return;
    }}
    observer = new IntersectionObserver(function (entries) {{
      entries.forEach(function (e) {{
        if (!e.isIntersecting) return;
        observer.unobserve(e.target);
        const wait = revealAfter - performance.now();
        if (wait > 0) setTimeout(function () {{ revealTarget(e.target); }}, wait);
        else revealTarget(e.target);
      }});
    }}, {{ threshold: 0.2, rootMargin: '0px 0px -6% 0px' }});
    page.querySelectorAll(NUM_SEL).forEach(function (el) {{
      el.classList.add('ed-num-wait');
      observer.observe(el);
    }});
    page.querySelectorAll('.hero-ring-svg circle[stroke-linecap]').forEach(function (c) {{
      const parts = ringParts(c);
      if (parts) {{ tweens.delete(c); setRing(c, parts, 0); }}
    }});
    page.querySelectorAll('.ed-chart').forEach(function (el) {{
      clearTimeout(doneTimers.get(el));
      el.classList.remove('ed-chart-in', 'ed-chart-done');
      el.classList.add('ed-chart-wait');
      observer.observe(el);
    }});
  }}

  function animatePageIn(page) {{
    if (reduceMotion || !page) return;
    Array.prototype.forEach.call(page.children, function (child, i) {{
      child.style.setProperty('--reveal-i', Math.min(i, 8));
    }});
    page.querySelectorAll('.stat-grid').forEach(function (grid) {{
      Array.prototype.forEach.call(grid.children, function (tile, i) {{
        tile.style.setProperty('--reveal-i', Math.min(i, 10));
      }});
    }});
    page.classList.remove('is-entering');
    void page.offsetWidth;
    page.classList.add('is-entering');
    clearTimeout(enterTimers.get(page));
    enterTimers.set(page, setTimeout(function () {{ page.classList.remove('is-entering'); }}, 1100));
    watchPage(page);
  }}

  // Each page remembers where you were scrolled, and its entrance plays only
  // the first time it is opened in a visit; coming back is instant. Tapping
  // the page you are already on scrolls it back to the top.
  const scrollMem = {{}};
  const seenPages = {{}};
  let shownPageId = null;
  function showPage(id) {{
    const same = id === shownPageId;
    if (shownPageId) scrollMem[shownPageId] = window.scrollY;
    pages.forEach(function (p) {{ p.hidden = (p.id !== 'page-' + id); }});
    navBtns.forEach(function (b) {{ b.classList.toggle('active', b.getAttribute('data-page') === id); }});
    syncTabbar(id);
    if (!seenPages[id]) {{
      seenPages[id] = true;
      animatePageIn(document.getElementById('page-' + id));
    }}
    window.scrollTo(0, same ? 0 : (scrollMem[id] || 0));
    shownPageId = id;
    try {{ localStorage.setItem(PAGE_KEY, id); }} catch (e) {{ /* best effort only */ }}
    if (typeof window.__dawnPatrolMarkPageSeen === 'function') window.__dawnPatrolMarkPageSeen(id);
  }}

  navBtns.forEach(function (btn) {{
    btn.addEventListener('click', function () {{
      showPage(btn.getAttribute('data-page'));
      closeSidebar();
    }});
  }});
  // In-page links to another page (e.g. Home's "See all activities").
  document.querySelectorAll('[data-goto]').forEach(function (b) {{
    b.addEventListener('click', function () {{ showPage(b.getAttribute('data-goto')); }});
  }});

  let initial = 'home';
  try {{
    const saved = localStorage.getItem(PAGE_KEY);
    if (saved && document.getElementById('page-' + saved)) initial = saved;
  }} catch (e) {{ /* default to home */ }}

  // First-load entrance: the shell assembles itself — brand, then the nav
  // items rising in a 55ms cascade, the headline wiping up out of its mask,
  // the subline — and the first page's content follows right behind.
  // "entry-pending" (set in <head>) holds everything hidden until here.
  function runEntrance() {{
    const root = document.documentElement;
    if (!root.classList.contains('entry-pending')) return 0;
    if (reduceMotion || !Element.prototype.animate) {{ root.classList.remove('entry-pending'); return 0; }}
    const EASE = 'cubic-bezier(.16,1,.3,1)';
    const rise = function (px) {{ return [{{ opacity: 0, transform: 'translateY(' + px + 'px)' }}, {{ opacity: 1, transform: 'none' }}]; }};
    const play = function (el, frames, delay, duration) {{
      if (el) el.animate(frames, {{ duration: duration, delay: delay, easing: EASE, fill: 'backwards' }});
    }};
    play(document.querySelector('.sidebar-brand'), rise(12), 0, 800);
    const items = document.querySelectorAll('.sidebar .nav-item');
    items.forEach(function (el, i) {{ play(el, rise(10), 80 + i * 55, 700); }});
    play(document.querySelector('.sidebar-divider'), [{{ opacity: 0 }}, {{ opacity: 1 }}], 80 + items.length * 50, 600);
    play(toggleBtn, rise(8), 0, 700);
    play(tabbar, rise(18), 160, 900);
    play(document.querySelector('main h1'),
         [{{ transform: 'translateY(100%)', clipPath: 'inset(0 0 100% 0)' }}, {{ transform: 'none', clipPath: 'inset(0 0 0 0)' }}],
         120, 900);
    play(document.querySelector('main .subtitle'), rise(10), 300, 800);
    root.classList.remove('entry-pending');
    return 380;
  }}
  const enterBase = runEntrance();
  const firstPage = document.getElementById('page-' + initial);
  if (enterBase && firstPage) {{
    firstPage.style.setProperty('--enter-base', enterBase + 'ms');
    revealAfter = performance.now() + enterBase + 120;
    setTimeout(function () {{ firstPage.style.removeProperty('--enter-base'); }}, 2400);
  }}
  showPage(initial);
}})();
(function () {{
  // Custom cursor: a dot that tracks the pointer exactly plus a ring that
  // eases after it, growing over anything clickable. Only on real mouse/
  // trackpad devices and never under reduced motion — touch keeps the
  // native behavior, and text fields keep the native I-beam.
  const fine = window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches;
  const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (!fine || reduce) return;

  const cursor = document.createElement('div');
  cursor.className = 'ed-cursor';
  cursor.setAttribute('aria-hidden', 'true');
  cursor.innerHTML = '<span class="ed-cursor-ring"></span><span class="ed-cursor-dot"></span>';
  document.body.appendChild(cursor);
  const ring = cursor.firstChild;
  const dot = cursor.lastChild;
  document.documentElement.classList.add('has-ed-cursor');

  const INTERACTIVE = 'a, button, summary, select, label, [role="button"], .bar-col, .season-bar, .cal-cell, .food-chip, input[type=checkbox], input[type=radio]';
  const TEXT = 'input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=file]), textarea';
  let x = -100, y = -100, rx = -100, ry = -100;

  window.addEventListener('pointermove', function (e) {{
    if (e.pointerType && e.pointerType !== 'mouse') return;
    x = e.clientX; y = e.clientY;
    dot.style.translate = x + 'px ' + y + 'px';
    cursor.classList.add('is-visible');
  }}, {{ passive: true }});
  document.addEventListener('pointerover', function (e) {{
    const t = e.target instanceof Element ? e.target : null;
    cursor.classList.toggle('is-hover', !!(t && t.closest(INTERACTIVE)));
    cursor.classList.toggle('is-text', !!(t && t.closest(TEXT)));
  }});
  document.addEventListener('pointerdown', function () {{ cursor.classList.add('is-down'); }});
  document.addEventListener('pointerup', function () {{ cursor.classList.remove('is-down'); }});
  document.documentElement.addEventListener('mouseleave', function () {{ cursor.classList.remove('is-visible'); }});

  (function loop() {{
    rx += (x - rx) * 0.2;
    ry += (y - ry) * 0.2;
    // `translate` (not `transform`): the individual property applies outside
    // `scale`, so the hover grow happens in place instead of scaling the
    // ring's screen position along with it.
    ring.style.translate = rx + 'px ' + ry + 'px';
    requestAnimationFrame(loop);
  }})();
}})();
(function () {{
  // Smooth disclosure: every <details> opens and closes with a height glide
  // (iOS sheet easing) instead of the native instant snap. The content
  // fades/settles in on open and fades out on close. A click mid-animation
  // reverses from wherever it is — measured from the live height, so it
  // never jumps. Reduced motion keeps the native toggle.
  const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reduce || !Element.prototype.animate) return;
  const EASE = 'cubic-bezier(.32,.72,0,1)';
  const running = new WeakMap();

  function content(d) {{
    return Array.prototype.filter.call(d.children, function (c) {{ return c.tagName !== 'SUMMARY'; }});
  }}
  function clear(d) {{
    d.style.overflow = '';
    d.style.boxSizing = '';
    d.classList.remove('ed-closing');
  }}
  function glide(d, open) {{
    const prev = running.get(d);
    const startH = d.getBoundingClientRect().height;
    if (prev) prev.anims.forEach(function (a) {{ a.cancel(); }});
    d.open = open;
    const endH = d.getBoundingClientRect().height;
    if (!open) d.open = true;  // keep the content painted while it collapses
    d.style.overflow = 'hidden';
    d.style.boxSizing = 'border-box';
    d.classList.toggle('ed-closing', !open);
    const dist = Math.abs(endH - startH);
    const dur = Math.max(280, Math.min(560, 280 + dist * 0.35));
    const anims = [d.animate({{ height: [startH + 'px', endH + 'px'] }}, {{ duration: dur, easing: EASE }})];
    content(d).forEach(function (c) {{
      anims.push(open
        ? c.animate([{{ opacity: 0, transform: 'translateY(-6px)' }}, {{ opacity: 1, transform: 'none' }}],
                    {{ duration: dur * 0.9, delay: 40, easing: EASE, fill: 'backwards' }})
        : c.animate([{{ opacity: 1 }}, {{ opacity: 0 }}], {{ duration: dur * 0.55, easing: 'ease', fill: 'forwards' }}));
    }});
    const entry = {{ open: open, anims: anims }};
    running.set(d, entry);
    anims[0].onfinish = function () {{
      if (running.get(d) !== entry) return;
      running.delete(d);
      if (!open) d.open = false;
      anims.forEach(function (a) {{ a.cancel(); }});
      clear(d);
    }};
  }}

  document.addEventListener('click', function (e) {{
    const t = e.target instanceof Element ? e.target : null;
    const summary = t && t.closest('summary');
    if (!summary || e.defaultPrevented) return;
    const d = summary.parentElement;
    if (!d || d.tagName !== 'DETAILS' || d.firstElementChild !== summary) return;
    if (t !== summary && t.closest('a, button, input, select, textarea, label') &&
        summary.contains(t.closest('a, button, input, select, textarea, label'))) return;
    // Activities open instantly: the route flyby is their animation, and
    // gliding a panel this big (map, charts, splits) would only fight it.
    if (d.classList.contains('act-rich')) return;
    e.preventDefault();
    const prev = running.get(d);
    glide(d, prev ? !prev.open : !d.open);
  }});
}})();
(function () {{
  // Pixel traces — the heartbeat language shared by the readiness hero and
  // the vitals tiles: square "pixels" on a grid, joined by vertical
  // staircases, with a bright head sweeping left to right and the pixels
  // settling back to 58% behind it. One shared loop drives every trace and
  // only on-screen traces draw; reduced motion draws them still.
  //   hero   — four full beats around the readiness ring, 3.2s sweep
  //   ecg    — steady beats; the head crosses one R spike per real resting beat
  //   hrv    — the same beats unevenly spaced: beat-to-beat variability
  //   breath — a slow sine at a sleeping breath rate
  const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const canvases = document.querySelectorAll('.hero-ecg, .tile-trace');
  if (!canvases.length || !canvases[0].getContext) return;
  const REST = 0.58, TAIL = 0.10;
  // Column offset from the beat centre → height in cells (up is +).
  const BEAT = [[-7, 0], [-6, 1], [-5, 2], [-4, 1], [-3, 0], [-2, 0], [-1, -1], [0, 10], [1, -7],
                [2, -3], [3, 0], [4, 0], [5, 1], [6, 2], [7, 2], [8, 1], [9, 0]];
  const MINI = [[-5, 0], [-4, 1], [-3, 1], [-2, 0], [-1, -1], [0, 4], [1, -3], [2, -1], [3, 0],
                [4, 1], [5, 1], [6, 1], [7, 0]];

  function place(heights, pattern, centre, amp) {{
    pattern.forEach(function (p) {{ heights.set(centre + p[0], Math.round(p[1] * amp)); }});
  }}
  function edgeFade(W, frac) {{
    return function (xm) {{ return Math.max(0, Math.min(1, Math.min(xm, W - xm) / (W * frac))); }};
  }}
  // Per-column heights → pixels. Flat baseline thins to sparse dots where it fades.
  function pixelate(heights, o) {{
    const out = [];
    let prev = 0;
    for (let c = 0; c < o.cols; c++) {{
      const x = c * o.pitch + (o.pitch - o.size) / 2, xm = x + o.size / 2;
      if (o.skip && o.skip(xm)) {{ prev = 0; continue; }}
      const h = heights.get(c) || 0;
      const fade = o.fade ? o.fade(xm) : 1;
      if (h === 0 && prev === 0 && fade < 1 && (c % (fade < 0.45 ? 3 : 2))) continue;
      const from = prev === h ? h : prev + Math.sign(h - prev);
      for (let k = Math.min(h, from); k <= Math.max(h, from); k++) {{
        out.push({{ x: x, y: Math.round(o.baseY - k * o.pitch - o.size / 2), s: o.size, t: xm / o.W, a: fade }});
      }}
      prev = h;
    }}
    return out;
  }}

  const LAYOUTS = {{
    hero: function (tr, W) {{
      const ring = tr.host.querySelector('.hero-ring-svg');
      if (!ring) return null;
      const hr = tr.host.getBoundingClientRect(), rr = ring.getBoundingClientRect();
      if (!rr.width) return null;
      const mobile = W < 520;
      const pitch = mobile ? 5 : 6, size = mobile ? 3.4 : 4, amp = mobile ? 0.62 : 1;
      const cx = rr.left - hr.left + rr.width / 2;
      const gap = rr.width / 2 + 14;
      const cols = Math.floor(W / pitch);
      const heights = new Map();
      // Beats sit on both sides of the ring, evenly spaced in each side's span.
      [[0, cx - gap], [cx + gap, W]].forEach(function (side) {{
        const span = side[1] - side[0];
        if (span < 60) return;
        const n = span >= 120 ? 2 : 1;
        for (let b = 0; b < n; b++) place(heights, BEAT, Math.round((side[0] + span * (b + 0.5) / n) / pitch), amp);
      }});
      return {{
        period: 3200, alpha: 0.8,
        pixels: pixelate(heights, {{
          cols: cols, pitch: pitch, size: size, W: W, baseY: rr.top - hr.top + rr.height / 2 + 8,
          fade: edgeFade(W, 0.25), skip: function (xm) {{ return Math.abs(xm - cx) < gap; }},
        }}),
      }};
    }},
    ecg: function (tr, W, H) {{ return beats(tr, W, H, false); }},
    hrv: function (tr, W, H) {{ return beats(tr, W, H, true); }},
    breath: function (tr, W, H) {{
      const pitch = 4, cols = Math.floor(W / pitch), cycles = W >= 260 ? 3 : 2;
      const heights = new Map();
      for (let c = 0; c < cols; c++) heights.set(c, Math.round(2 * Math.sin(2 * Math.PI * cycles * c / cols)));
      // ~13 breaths a minute — a calm sleeping rate.
      return {{ period: cycles * 4600, alpha: 0.9,
                pixels: pixelate(heights, {{ cols: cols, pitch: pitch, size: 3, W: W, baseY: Math.round(H / 2) + 2, fade: edgeFade(W, 0.2) }}) }};
    }},
  }};
  function beats(tr, W, H, uneven) {{
    const bpm = Math.max(30, Math.min(120, +tr.canvas.dataset.bpm || 60));
    const pitch = 4, cols = Math.floor(W / pitch);
    const n = W >= 260 ? 4 : 3;
    // Uneven: real R-R intervals wander a little from beat to beat.
    const spots = uneven ? (n === 4 ? [0.11, 0.37, 0.56, 0.85] : [0.15, 0.47, 0.81]) : null;
    const heights = new Map();
    for (let b = 0; b < n; b++) place(heights, MINI, Math.round(cols * (spots ? spots[b] : (b + 0.5) / n)), 1);
    return {{ period: n * 60000 / bpm, alpha: 0.9,
              pixels: pixelate(heights, {{ cols: cols, pitch: pitch, size: 3, W: W, baseY: 18, fade: edgeFade(W, 0.16) }}) }};
  }}

  const traces = [];
  canvases.forEach(function (canvas) {{
    const kind = canvas.dataset.trace || 'hero';
    if (!LAYOUTS[kind]) return;
    traces.push({{ canvas: canvas, ctx: canvas.getContext('2d'), kind: kind,
                   host: kind === 'hero' ? canvas.closest('.hero') : canvas,
                   pixels: [], period: 3200, alpha: 1, color: '#ff2d55', W: 0, H: 0, dpr: 1, visible: false }});
  }});

  function layout(tr) {{
    const r = tr.host.getBoundingClientRect();
    if (!r.width || !r.height) return false;
    const res = LAYOUTS[tr.kind](tr, r.width, r.height);
    if (!res) return false;
    tr.dpr = Math.min(2, window.devicePixelRatio || 1);
    tr.W = r.width; tr.H = r.height;
    tr.canvas.width = Math.round(tr.W * tr.dpr); tr.canvas.height = Math.round(tr.H * tr.dpr);
    const cs = getComputedStyle(tr.canvas);
    tr.color = (cs.getPropertyValue('--trace-color') || cs.getPropertyValue('--hero-color')).trim() || tr.color;
    tr.pixels = res.pixels; tr.period = res.period; tr.alpha = res.alpha;
    return true;
  }}
  function draw(tr, now) {{
    const ctx = tr.ctx;
    ctx.setTransform(tr.dpr, 0, 0, tr.dpr, 0, 0);
    ctx.clearRect(0, 0, tr.W, tr.H);
    ctx.fillStyle = tr.color;
    const head = reduce ? -1 : (now % tr.period) / tr.period;
    for (let i = 0; i < tr.pixels.length; i++) {{
      const p = tr.pixels[i];
      let o = REST;
      if (head >= 0) o = REST + (1 - REST) * Math.max(0, 1 - ((head - p.t + 1) % 1) / TAIL);
      ctx.globalAlpha = o * p.a * tr.alpha;
      ctx.fillRect(p.x, p.y, p.s, p.s);
    }}
    ctx.globalAlpha = 1;
  }}

  let raf = 0;
  function loop(now) {{
    raf = 0;
    if (document.visibilityState !== 'visible') return;
    let any = false;
    traces.forEach(function (tr) {{ if (tr.visible) {{ draw(tr, now); any = true; }} }});
    if (any) raf = requestAnimationFrame(loop);
  }}
  function kick() {{ if (!reduce && !raf) raf = requestAnimationFrame(loop); }}
  function refresh(tr) {{ if (layout(tr)) {{ if (reduce) draw(tr, 0); else kick(); }} }}

  const io = 'IntersectionObserver' in window ? new IntersectionObserver(function (entries) {{
    entries.forEach(function (e) {{
      const tr = traces.find(function (x) {{ return x.canvas === e.target; }});
      if (!tr) return;
      tr.visible = e.isIntersecting;
      if (tr.visible) refresh(tr);
    }});
  }}) : null;
  const ro = 'ResizeObserver' in window ? new ResizeObserver(function (entries) {{
    entries.forEach(function (e) {{
      traces.forEach(function (tr) {{ if (tr.host === e.target && tr.visible) refresh(tr); }});
    }});
  }}) : null;
  traces.forEach(function (tr) {{
    if (ro) ro.observe(tr.host);
    if (io) io.observe(tr.canvas); else {{ tr.visible = true; refresh(tr); }}
  }});
  document.addEventListener('visibilitychange', kick);
}})();
(function () {{
  // Activity detail scrubber: hover or drag across the stacked charts and a
  // cursor, a dot on every chart, a readout and a marker on the map all
  // follow the same moment of the activity. Wired up the first time each
  // activity opens.
  function pace(mps, per) {{
    if (!mps || mps <= 0) return '–';
    const sec = per / mps;
    return Math.floor(sec / 60) + ':' + String(Math.floor(sec % 60)).padStart(2, '0') + (per === 1000 ? ' /km' : ' /100m');
  }}
  function setup(detail) {{
    if (detail.__actReady) return;
    detail.__actReady = true;
    const tag = detail.querySelector('.act-data');
    const charts = detail.querySelector('.act-charts');
    if (!tag || !charts) return;
    let data;
    try {{ data = JSON.parse(tag.textContent); }} catch (e) {{ return; }}
    const cursor = charts.querySelector('.act-cursor');
    const readout = charts.querySelector('.act-readout');
    const marker = detail.querySelector('.act-pin.marker');
    const blocks = Array.prototype.slice.call(charts.querySelectorAll('.act-chart'));
    const xs = data.x, x0 = xs[0], x1 = xs[xs.length - 1] || 1;
    const fmt = {{
      alt: function (v) {{ return Math.round(v) + ' m'; }},
      hr: function (v) {{ return Math.round(v) + ' bpm'; }},
      pwr: function (v) {{ return Math.round(v) + ' W'; }},
      spd: function (v) {{ return data.sport === 'run' ? pace(v, 1000) : v.toFixed(1) + ' km/h'; }},
    }};
    function nearest(xv) {{
      let lo = 0, hi = xs.length - 1;
      while (hi - lo > 1) {{ const mid = (lo + hi) >> 1; if (xs[mid] < xv) lo = mid; else hi = mid; }}
      return (xv - xs[lo] < xs[hi] - xv) ? lo : hi;
    }}
    let frame = 0, pendingX = 0;
    function show() {{
      frame = 0;
      const rect = charts.getBoundingClientRect();
      const f = Math.max(0, Math.min(1, (pendingX - rect.left) / rect.width));
      showIndex(nearest(x0 + f * (x1 - x0)), rect);
    }}
    function showIndex(i, rect) {{
      rect = rect || charts.getBoundingClientRect();
      const fx = (xs[i] - x0) / ((x1 - x0) || 1);
      cursor.hidden = false;
      cursor.style.left = (fx * 100) + '%';
      const parts = [data.xu === 'km' ? xs[i].toFixed(xs[i] < 10 ? 2 : 1) + ' km' : Math.round(xs[i]) + ' min'];
      blocks.forEach(function (b) {{
        const k = b.getAttribute('data-key'), v = data.s[k] ? data.s[k][i] : null, r = data.r[k];
        const dot = b.querySelector('.act-dot');
        if (v === null || v === undefined || !r) {{ dot.hidden = true; return; }}
        dot.hidden = false;
        dot.style.left = (fx * 100) + '%';
        dot.style.top = ((1 - (v - r[0]) / ((r[1] - r[0]) || 1)) * 100) + '%';
        parts.push(fmt[k] ? fmt[k](v) : String(v));
      }});
      readout.hidden = false;
      readout.textContent = parts.join(' · ');
      const half = readout.offsetWidth / 2;
      readout.style.left = Math.max(half, Math.min(rect.width - half, fx * rect.width)) + 'px';
      placeMarker(i);
    }}
    function placeMarker(i) {{
      if (!marker) return;
      const mx = data.mx[i], my = data.my[i];
      if (mx === null || mx === undefined) marker.hidden = true;
      else {{ marker.hidden = false; marker.style.left = mx + '%'; marker.style.top = my + '%'; }}
    }}
    function move(e) {{
      if (player.playing) player.stop();
      pendingX = e.clientX;
      if (!frame) frame = requestAnimationFrame(show);
    }}
    function hide() {{
      if (frame) cancelAnimationFrame(frame);
      frame = 0;
      cursor.hidden = true; readout.hidden = true;
      blocks.forEach(function (b) {{ b.querySelector('.act-dot').hidden = true; }});
      if (marker) marker.hidden = true;
    }}
    charts.addEventListener('pointermove', move);
    charts.addEventListener('pointerdown', move);
    charts.addEventListener('pointerleave', function () {{ if (!player.playing) hide(); }});
    charts.addEventListener('pointercancel', function () {{ if (!player.playing) hide(); }});

    // --- route flyby ------------------------------------------------------
    // The line draws from start to finish behind the marker, the charts'
    // cursor sweeps along with it, and a live chip counts distance, ride
    // time and speed. Plays on open; ▶ pauses, resumes and replays.
    const map = detail.querySelector('.act-map');
    const btn = map && map.querySelector('.act-play');
    const live = map && map.querySelector('.act-live');
    const routeSvg = map && map.querySelector('.act-route');
    const paths = map ? Array.prototype.slice.call(map.querySelectorAll('.act-route path')) : [];
    const endPin = map && map.querySelector('.act-pin.end');
    // Pace the dot by how much route it covers on screen (~280px a second),
    // so a six-lap track session doesn't whizz round and a long ride doesn't crawl.
    let dur = 6500;
    function paceFlyby() {{
      const p = paths[paths.length - 1];
      let L = 0;
      try {{ L = p ? p.getTotalLength() : 0; }} catch (e) {{ L = 0; }}
      const w = map ? map.clientWidth : 0;
      if (L && w) dur = Math.max(5000, Math.min(14000, L * (w / vbW) / 280 * 1000));
    }}
    const ease = function (t) {{ return t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; }};
    function clock(sec) {{
      sec = Math.max(0, Math.round(sec || 0));
      const h = Math.floor(sec / 3600), m = Math.floor(sec % 3600 / 60), s = sec % 60;
      return (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + String(s).padStart(2, '0');
    }}
    // Keep the route a constant on-screen width at any map size.
    const vbW = routeSvg && routeSvg.viewBox && routeSvg.viewBox.baseVal ? routeSvg.viewBox.baseVal.width : 1000;
    function sizeStrokes() {{
      const w = map ? map.clientWidth : 0;
      if (!w) return;
      const k = vbW / w;
      paths.forEach(function (p) {{ p.setAttribute('stroke-width', ((p.classList.contains('rc') ? 6.5 : 3.4) * k).toFixed(2)); }});
    }}
    sizeStrokes();
    if (map && 'ResizeObserver' in window) new ResizeObserver(sizeStrokes).observe(map);
    function setState(st) {{
      if (!btn) return;
      btn.setAttribute('data-state', st);
      btn.setAttribute('aria-label', st === 'playing' ? 'Pause' : st === 'done' ? 'Replay the route' : 'Play the route');
    }}
    const player = {{ playing: false, t: 0, raf: 0, last: 0 }};
    let mapW = 0, mapH = 0, lastText = 0;
    if (map && 'ResizeObserver' in window) new ResizeObserver(function () {{ mapW = map.clientWidth; mapH = map.clientHeight; }}).observe(map);
    // The drawn line is rebuilt from the route's own points up to the dot
    // each frame (no dash tricks, which Safari draws in broken pieces), and
    // the dot sits exactly at its tip.
    const fullD = paths.length ? paths[0].getAttribute('d') : '';
    const rpts = fullD ? fullD.slice(1).split(' L').map(function (q) {{ return q.split(',').map(Number); }}) : [];
    const vbH = routeSvg && routeSvg.viewBox && routeSvg.viewBox.baseVal ? routeSvg.viewBox.baseVal.height : 566;
    let prefixK = -1, prefix = '';
    function setD(d) {{ paths.forEach(function (p) {{ p.setAttribute('d', d); }}); }}
    function drawTo(xv) {{
      const rd = data.rd;
      if (!rd || rpts.length < 2) return null;
      if (xv >= rd[rd.length - 1]) {{ setD(fullD); return rpts[rpts.length - 1]; }}
      if (xv < rd[0]) {{ setD(''); return null; }}
      let a = 0, b = rd.length - 1;
      while (b - a > 1) {{ const mid = (a + b) >> 1; if (rd[mid] <= xv) a = mid; else b = mid; }}
      const span = rd[b] - rd[a], f = span > 0 ? Math.max(0, Math.min(1, (xv - rd[a]) / span)) : 0;
      const hx = rpts[a][0] + (rpts[b][0] - rpts[a][0]) * f, hy = rpts[a][1] + (rpts[b][1] - rpts[a][1]) * f;
      if (a < prefixK || prefixK < 0) {{ prefixK = 0; prefix = 'M' + rpts[0][0] + ',' + rpts[0][1]; }}
      for (let k = prefixK + 1; k <= a; k++) prefix += 'L' + rpts[k][0] + ',' + rpts[k][1];
      prefixK = Math.max(prefixK, a);
      setD(prefix + 'L' + hx.toFixed(1) + ',' + hy.toFixed(1));
      return [hx, hy];
    }}
    function flyHead(head) {{
      if (!marker) return;
      if (!head) {{ marker.hidden = true; return; }}
      if (!mapW) {{ mapW = map.clientWidth; mapH = map.clientHeight; }}
      marker.hidden = false;
      marker.style.transform = 'translate3d(' + (head[0] / vbW * mapW).toFixed(1) + 'px,' + (head[1] / vbH * mapH).toFixed(1) + 'px,0)';
    }}
    function render(t) {{
      const e = ease(t);
      const xv = x0 + e * (x1 - x0);
      const i = nearest(xv);
      flyHead(drawTo(xv));
      const now = performance.now();
      if (live && now - lastText > 90) {{
        lastText = now;
        const spd = data.s.spd ? data.s.spd[i] : null;
        const bits = [data.xu === 'km' ? xs[i].toFixed(1) + ' km' : Math.round(xs[i]) + ' min'];
        if (data.tt && data.tt[i] !== null && data.tt[i] !== undefined) bits.push(clock(data.tt[i]));
        if (spd !== null && spd !== undefined) bits.push(fmt.spd(spd));
        live.textContent = bits.join(' · ');
        live.hidden = false;
      }}
    }}
    function flying(on) {{
      if (!marker) return;
      marker.classList.toggle('is-flying', on);
      if (!on) marker.style.transform = '';
    }}
    function step(now) {{
      player.raf = 0;
      if (!player.playing) return;
      player.t = Math.min(1, player.t + (now - player.last) / dur);
      player.last = now;
      render(player.t);
      if (player.t >= 1) {{ player.finish(); return; }}
      player.raf = requestAnimationFrame(step);
    }}
    player.play = function () {{
      if (!paths.length) return;
      if (player.t >= 1) player.t = 0;
      if (player.t === 0) {{
        paceFlyby();
        prefixK = -1;
        setD('');
        if (endPin) endPin.classList.add('is-hidden');
      }}
      player.playing = true;
      flying(true);
      player.last = performance.now();
      if (routeSvg) routeSvg.classList.add('is-playing');
      setState('playing');
      if (!player.raf) player.raf = requestAnimationFrame(step);
    }};
    player.pause = function () {{
      player.playing = false;
      setState('paused');
    }};
    player.finish = function () {{
      player.playing = false;
      flying(false);
      player.t = 1;
      setD(fullD);
      hide();
      if (live) live.hidden = true;
      if (endPin) endPin.classList.remove('is-hidden');
      if (routeSvg) routeSvg.classList.remove('is-playing');
      setState('done');
    }};
    player.stop = player.finish;  // scrubbing or closing: show the whole route
    player.auto = function () {{
      if (!paths.length || !data.rd) return;
      player.t = 0;
      setD('');
      if (endPin) endPin.classList.add('is-hidden');
      setTimeout(function () {{ if (detail.open && !player.playing && player.t === 0) player.play(); }}, 180);
    }};
    if (btn) btn.addEventListener('click', function (e) {{
      e.stopPropagation();
      if (player.playing) player.pause(); else player.play();
    }});
    detail.__actPlayer = player;
  }}
  const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  // Route basemaps arrive as inert text; build each one the first time its
  // activity opens (registered before the player below, which may measure it).
  function buildBasemaps(root) {{
    root.querySelectorAll('script.act-basemap-src').forEach(function (s) {{
      s.insertAdjacentHTML('beforebegin', s.textContent);
      s.remove();
    }});
  }}
  document.addEventListener('toggle', function (e) {{
    const d = e.target;
    if (d && d.open && d.querySelectorAll) buildBasemaps(d);
  }}, true);
  document.querySelectorAll('details[open]').forEach(buildBasemaps);
  document.addEventListener('toggle', function (e) {{
    const d = e.target;
    if (!d || !d.classList || !d.classList.contains('act-rich')) return;
    if (d.open) {{
      setup(d);
      if (d.__actPlayer && !reduceMotion) d.__actPlayer.auto();
    }} else if (d.__actPlayer && d.__actPlayer.playing) {{
      d.__actPlayer.stop();
    }}
  }}, true);

}})();
(function () {{
  // Totals page: period (week/month) x metric (distance/time/elevation) —
  // both pre-rendered server-side for every combination (6 volume panels +
  // 2 intensity panels), this just tracks the two independent selections
  // and shows whichever panel matches both.
  const periodBtns = document.querySelectorAll('.totals-period-btn');
  const metricBtns = document.querySelectorAll('.totals-metric-btn');
  if (periodBtns.length) {{
    let period = 'week';
    let metric = 'distance';
    function refreshTotals() {{
      document.querySelectorAll('.totals-vol-panel').forEach(function (p) {{
        p.hidden = (p.id !== 'totals-vol-' + period + '-' + metric);
      }});
      document.querySelectorAll('.totals-intensity-panel').forEach(function (p) {{
        p.hidden = (p.id !== 'totals-intensity-' + period);
      }});
    }}
    periodBtns.forEach(function (btn) {{
      btn.addEventListener('click', function () {{
        period = btn.getAttribute('data-period');
        periodBtns.forEach(function (b) {{ b.classList.toggle('active', b === btn); }});
        refreshTotals();
      }});
    }});
    metricBtns.forEach(function (btn) {{
      btn.addEventListener('click', function () {{
        metric = btn.getAttribute('data-metric');
        metricBtns.forEach(function (b) {{ b.classList.toggle('active', b === btn); }});
        refreshTotals();
      }});
    }});
  }}
}})();
(function () {{
  // Fitness page 14D/42D/90D range toggle — same pre-rendered-both-ranges,
  // show/hide pattern as the Metrics page's 14d/30d toggle, just a separate
  // button group (see the div.range-toggle) so the two don't cross-wire.
  const btns = document.querySelectorAll('.fitness-range-btn');
  if (!btns.length) return;
  const panels = {{}};
  btns.forEach(function (btn) {{
    const range = btn.getAttribute('data-range');
    panels[range] = document.getElementById('fitness-' + range);
  }});
  btns.forEach(function (btn) {{
    btn.addEventListener('click', function () {{
      const range = btn.getAttribute('data-range');
      btns.forEach(function (b) {{ b.classList.toggle('active', b === btn); }});
      Object.keys(panels).forEach(function (k) {{ if (panels[k]) panels[k].hidden = (k !== range); }});
    }});
  }});
}})();
(function () {{
  // Settings panel + language switcher. Translates static UI chrome only
  // (see settings_note below) via [data-i18n] text content and
  // [data-i18n-placeholder] input placeholders. Preference is per-viewer,
  // stored in localStorage — never assume it persisted (private window,
  // cleared storage), so always fall back to English cleanly.
  const I18N = {i18n_json};
  window.__I18N = I18N;
  const LANGS = {json.dumps(LANGUAGES)};
  const STORAGE_KEY = 'dawnpatrol-lang';

  function getLang() {{
    try {{
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved && LANGS.indexOf(saved) !== -1) return saved;
    }} catch (e) {{ /* storage unavailable — default to English */ }}
    return 'en';
  }}

  function applyLang(lang) {{
    document.querySelectorAll('[data-i18n]').forEach(function (el) {{
      const dict = I18N[el.getAttribute('data-i18n')];
      if (dict && dict[lang]) el.textContent = dict[lang];
    }});
    document.querySelectorAll('[data-i18n-placeholder]').forEach(function (el) {{
      const dict = I18N[el.getAttribute('data-i18n-placeholder')];
      if (dict && dict[lang]) el.setAttribute('placeholder', dict[lang]);
    }});
    // Generated sentences (numbers baked in at build time) carry their
    // Chinese version in data-zh; other languages fall back to English.
    document.querySelectorAll('[data-zh]').forEach(function (el) {{
      if (!el.hasAttribute('data-en')) el.setAttribute('data-en', el.textContent);
      el.textContent = lang === 'zh-Hant' ? el.getAttribute('data-zh') : el.getAttribute('data-en');
    }});
    document.documentElement.setAttribute('lang', lang === 'zh-Hant' ? 'zh-Hant' : lang);
    document.querySelectorAll('.lang-btn').forEach(function (btn) {{
      btn.classList.toggle('active', btn.getAttribute('data-lang') === lang);
    }});
  }}

  const panel = document.getElementById('settings-panel');
  const openBtn = document.getElementById('settings-btn');
  const closeBtn = document.getElementById('settings-close');
  if (openBtn && panel) {{
    openBtn.addEventListener('click', function () {{ panel.hidden = false; }});
  }}
  if (closeBtn && panel) {{
    closeBtn.addEventListener('click', function () {{ panel.hidden = true; }});
  }}
  if (panel) {{
    panel.addEventListener('click', function (e) {{ if (e.target === panel) panel.hidden = true; }});
  }}
  function setLang(lang) {{
    if (LANGS.indexOf(lang) === -1) return;
    applyLang(lang);
    try {{ localStorage.setItem(STORAGE_KEY, lang); }} catch (e) {{ /* best effort only */ }}
    // Parts drawn by script read the saved language when they draw, so
    // redraw them (only the ones that just re-read local data).
    ['Calendar', 'FoodChips', 'FoodLog', 'WeeklyNutrition', 'WeeklyRace', 'FoodSleep', 'NutritionTrend',
     'NutritionHistory', 'Season', 'HomeSummary', 'RaceChecklist', 'StrengthRoutine'].forEach(function (name) {{
      const fn = window['__dawnPatrolRender' + name];
      if (typeof fn === 'function') {{ try {{ fn(); }} catch (e) {{ /* keep the rest going */ }} }}
    }});
    // Pages with their own language state (Roll & Stretch) follow along.
    window.dispatchEvent(new CustomEvent('endural:lang', {{ detail: {{ lang: lang }} }}));
  }}
  window.__enduralSetLang = setLang;
  document.querySelectorAll('.lang-btn').forEach(function (btn) {{
    btn.addEventListener('click', function () {{ setLang(btn.getAttribute('data-lang')); }});
  }});

  applyLang(getLang());
}})();
(function () {{
  // Gut-training checklist (nutrition section): a per-viewer to-do list, not
  // training data, so plain localStorage is the right store — no reason to
  // round-trip it through Garmin or an artifact database.
  const KEY = 'dawnpatrol-gut-checklist';
  const list = document.getElementById('gut-checklist');
  if (!list) return;
  const badge = document.getElementById('gut-badge');
  const boxes = list.querySelectorAll('.gut-check');
  const total = boxes.length;

  function load() {{
    try {{
      const raw = localStorage.getItem(KEY);
      return raw ? JSON.parse(raw) : {{}};
    }} catch (e) {{ return {{}}; }}
  }}
  function save(state) {{
    try {{ localStorage.setItem(KEY, JSON.stringify(state)); }} catch (e) {{ /* best effort only */ }}
  }}
  function refreshBadge(state) {{
    const done = boxes.length ? Array.prototype.filter.call(boxes, function (b) {{ return state[b.getAttribute('data-key')]; }}).length : 0;
    if (badge) badge.textContent = done + '/' + total;
  }}

  const state = load();
  boxes.forEach(function (box) {{
    const key = box.getAttribute('data-key');
    const item = box.closest('.gut-item');
    box.checked = !!state[key];
    if (item) item.classList.toggle('checked', box.checked);
    box.addEventListener('change', function () {{
      state[key] = box.checked;
      if (item) item.classList.toggle('checked', box.checked);
      save(state);
      refreshBadge(state);
    }});
  }});
  refreshBadge(state);
}})();
(function () {{
  // Race day checklist (calendar page): the checklist text is fixed at
  // build time, but which race it's for — and so its localStorage key —
  // only exists client-side (races live in the artifact db, added via the
  // coach chat). window.__dawnPatrolRenderRaceChecklist gets called again
  // whenever races change, same hook the weekly-race tile and season
  // timeline already use.
  const card = document.getElementById('race-checklist-card');
  if (!card) return;
  const headerEl = document.getElementById('race-checklist-header');
  const badgeEl = document.getElementById('race-checklist-badge');
  const boxes = card.querySelectorAll('.race-check');
  const total = boxes.length;
  let storageKey = null;

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}

  function load() {{
    if (!storageKey) return {{}};
    try {{
      const raw = localStorage.getItem(storageKey);
      return raw ? JSON.parse(raw) : {{}};
    }} catch (e) {{ return {{}}; }}
  }}
  function save(state) {{
    if (!storageKey) return;
    try {{ localStorage.setItem(storageKey, JSON.stringify(state)); }} catch (e) {{ /* best effort only */ }}
  }}
  function refreshBadge(state) {{
    const done = Array.prototype.filter.call(boxes, function (b) {{ return state[b.getAttribute('data-key')]; }}).length;
    if (badgeEl) badgeEl.textContent = done + '/' + total;
  }}
  function applyState() {{
    const state = load();
    boxes.forEach(function (box) {{
      const key = box.getAttribute('data-key');
      const item = box.closest('.race-check-item');
      box.checked = !!state[key];
      if (item) item.classList.toggle('checked', box.checked);
    }});
    refreshBadge(state);
  }}

  boxes.forEach(function (box) {{
    box.addEventListener('change', function () {{
      const state = load();
      state[box.getAttribute('data-key')] = box.checked;
      const item = box.closest('.race-check-item');
      if (item) item.classList.toggle('checked', box.checked);
      save(state);
      refreshBadge(state);
    }});
  }});

  function render() {{
    const races = window.__dawnPatrolRaces ? window.__dawnPatrolRaces.list() : [];
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const upcoming = races.filter(function (r) {{ return new Date(r.date + 'T00:00:00') >= today; }})
      .sort(function (a, b) {{ return a.date < b.date ? -1 : (a.date > b.date ? 1 : 0); }});
    if (!upcoming.length) {{
      card.hidden = true;
      storageKey = null;
      return;
    }}
    const next = upcoming[0];
    card.hidden = false;
    storageKey = 'dawnpatrol-race-checklist-' + (next.id || (next.name + next.date));
    const days = Math.round((new Date(next.date + 'T00:00:00') - today) / 86400000);
    const nextLabel = next.name + (next.distance ? ' (' + next.distance + ')' : '');
    headerEl.textContent = days <= 0
      ? i18nText('cal_phase_race', 'Race day') + ' — ' + nextLabel
      : (days === 1 ? '1 day' : days + ' days') + ' to ' + nextLabel + ' (' + next.date + ')';
    applyState();
  }}

  window.__dawnPatrolRenderRaceChecklist = render;
  render();
}})();
(function () {{
  // Training plan: AI-generated (via the "sample" capability) week-by-week
  // schedule leading into the nearest upcoming race, grounded in the same
  // athlete briefing the coach chat below uses — not a generic template.
  // Stored in the artifact's db keyed by race id (same durable-store
  // pattern as the other logs), with localStorage as the instant cache.
  const card = document.getElementById('training-plan-card');
  if (!card) return;
  const raceLabelEl = document.getElementById('plan-race-label');
  const emptyEl = document.getElementById('plan-empty');
  const contentEl = document.getElementById('plan-content');
  const generateBtn = document.getElementById('plan-generate-btn');
  const regenerateBtn = document.getElementById('plan-regenerate-btn');
  const statusEl = document.getElementById('plan-status');
  const status2El = document.getElementById('plan-status-2');
  const weekListEl = document.getElementById('plan-week-list');
  const fullListEl = document.getElementById('plan-full-list');
  const weekAdherenceEl = document.getElementById('plan-week-adherence');
  const ATHLETE_CONTEXT = {athlete_context_js};
  const PLAN_SESSION_TYPES = {plan_session_types_json};
  const SESSION_COLORS = {plan_session_colors_json};
  const PLAN_ACTUALS = {plan_actuals_json};
  const STATUS_COLORS = {status_colors_json};
  const TODAY_READINESS = {today_readiness_json};

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}
  // Read the same localStorage the injury log writes, so a generated plan
  // never prescribes hard running the week after a logged ankle tweak. Each
  // IIFE re-derives this itself (same convention as the rest of the app —
  // no shared globals between features).
  function unresolvedInjurySummary() {{
    try {{
      const raw = localStorage.getItem('dawnpatrol-injury-log');
      const entries = raw ? JSON.parse(raw) : [];
      const open = (Array.isArray(entries) ? entries : []).filter(function (e) {{ return e && !e.resolved; }});
      if (!open.length) return '';
      return open.map(function (e) {{
        return e.part + ' (severity ' + e.severity + '/5' + (e.note ? ', ' + e.note : '') + ', logged ' + e.date + ')';
      }}).join('; ');
    }} catch (e) {{ return ''; }}
  }}
  function typeLabel(type) {{
    const table = {{
      bike: ['sport_bike', 'Cycling'], run: ['sport_run', 'Running'], swim: ['sport_swim', 'Swimming'],
      brick: ['plan_type_brick', 'Brick'], strength: ['plan_type_strength', 'Strength'], rest: ['plan_type_rest', 'Rest'],
    }}[type] || [null, type];
    return i18nText(table[0], table[1]);
  }}
  function phaseWord(key) {{
    const fallback = {{ race: 'Race day', taper: 'Taper', build: 'Build', base: 'Base' }}[key];
    return i18nText('cal_phase_' + key, fallback);
  }}
  function racePhaseFromDaysOut(daysOut) {{
    if (daysOut <= 0) return 'race';
    if (daysOut <= 6) return 'taper';
    if (daysOut <= 21) return 'build';
    return 'base';
  }}

  function isoDate(d) {{
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }}
  function todayIso() {{ return isoDate(new Date()); }}
  function addDays(iso, n) {{
    const d = new Date(iso + 'T00:00:00');
    d.setDate(d.getDate() + n);
    return isoDate(d);
  }}
  function mondayOf(iso) {{
    const d = new Date(iso + 'T00:00:00');
    const day = d.getDay();
    d.setDate(d.getDate() + (day === 0 ? -6 : 1 - day));
    return isoDate(d);
  }}
  function dateRangeLabel(wStart) {{
    const fmt = function (iso) {{ return new Date(iso + 'T00:00:00').toLocaleDateString(undefined, {{ month: 'short', day: 'numeric' }}); }};
    return fmt(wStart) + ' – ' + fmt(addDays(wStart, 6));
  }}

  // Plan vs. actual: a planned day counts as matched when a synced
  // activity of the right sport landed on that date (both legs of a
  // brick), or — for a strength day, which Garmin never syncs — when
  // that date has a strength-log entry. Rest days carry no signal (there
  // is nothing to match), and a day that hasn't happened yet is simply
  // not due, not "missed".
  function actualSportsForDate(iso) {{
    const sports = PLAN_ACTUALS[iso] || [];
    let hasStrength = false;
    try {{
      const raw = localStorage.getItem('dawnpatrol-strength-' + iso);
      const entries = raw ? JSON.parse(raw) : [];
      hasStrength = Array.isArray(entries) && entries.length > 0;
    }} catch (e) {{ /* ignore */ }}
    return {{ sports: sports, strength: hasStrength }};
  }}
  function matchesPlan(day) {{
    if (day.type === 'rest') return null;
    const actual = actualSportsForDate(day.date);
    if (day.type === 'strength') return actual.strength;
    if (day.type === 'brick') return actual.sports.indexOf('bike') !== -1 && actual.sports.indexOf('run') !== -1;
    return actual.sports.indexOf(day.type) !== -1;
  }}
  // null = no signal to show (rest day, or not due yet); true/false = matched/missed.
  function autoStatus(day) {{
    if (day.date > todayIso()) return null;
    return matchesPlan(day);
  }}

  function planKeyFor(race) {{ return race.id || (race.name + race.date); }}
  function localKey(raceId) {{ return 'dawnpatrol-plan-' + raceId; }}
  function loadLocal(raceId) {{
    try {{
      const raw = localStorage.getItem(localKey(raceId));
      return raw ? JSON.parse(raw) : null;
    }} catch (e) {{ return null; }}
  }}
  function saveLocal(raceId, data) {{
    try {{ localStorage.setItem(localKey(raceId), JSON.stringify(data)); }} catch (e) {{ /* best effort only */ }}
  }}

  let sample = null;
  let db = null;
  let currentRace = null;
  let planData = null;

  function persistPlan() {{
    if (!planData) return;
    saveLocal(planData.raceId, planData);
    if (db) db.doc('plans/' + planData.raceId).set(planData).catch(function () {{ /* best effort only */ }});
  }}

  function makeDayRow(day) {{
    const row = document.createElement('div');
    row.className = 'plan-day-row' + (day.type === 'rest' ? ' plan-rest' : '') + (day.completed ? ' plan-done' : '');

    const check = document.createElement('input');
    check.type = 'checkbox';
    check.className = 'plan-day-check';
    check.checked = !!day.completed;
    check.addEventListener('change', function () {{
      day.completed = check.checked;
      row.classList.toggle('plan-done', day.completed);
      persistPlan();
    }});

    const dateEl = document.createElement('span');
    dateEl.className = 'plan-day-date';
    dateEl.textContent = new Date(day.date + 'T00:00:00').toLocaleDateString(undefined, {{ weekday: 'short', month: 'short', day: 'numeric' }});

    const badge = document.createElement('span');
    badge.className = 'plan-type-badge';
    const color = SESSION_COLORS[day.type] || SESSION_COLORS.rest;
    badge.style.color = color;
    badge.style.borderColor = color;
    badge.textContent = typeLabel(day.type);

    const desc = document.createElement('span');
    desc.className = 'plan-day-desc';
    desc.textContent = day.description;

    const dur = document.createElement('span');
    dur.className = 'plan-day-duration';
    dur.textContent = day.durationMin ? day.durationMin + 'min' : '';

    row.appendChild(check);
    row.appendChild(dateEl);
    row.appendChild(badge);
    row.appendChild(desc);
    row.appendChild(dur);

    const status = autoStatus(day);
    if (status !== null) {{
      const dot = document.createElement('span');
      dot.className = 'plan-auto-dot';
      dot.style.background = status ? STATUS_COLORS.good : STATUS_COLORS.serious;
      const tip = status
        ? i18nText('plan_auto_matched', 'Matches a synced activity')
        : i18nText('plan_auto_missed', 'No matching activity synced yet');
      dot.setAttribute('data-tip', tip);
      dot.setAttribute('aria-label', tip);
      dot.tabIndex = 0;
      row.appendChild(dot);
    }}
    return row;
  }}

  function renderPlan() {{
    if (!planData || !planData.days || !planData.days.length) {{
      emptyEl.hidden = false;
      contentEl.hidden = true;
      return;
    }}
    emptyEl.hidden = true;
    contentEl.hidden = false;

    const weekStart = mondayOf(todayIso());
    const weekEnd = addDays(weekStart, 6);
    const thisWeekDays = planData.days.filter(function (d) {{ return d.date >= weekStart && d.date <= weekEnd; }});
    weekListEl.innerHTML = '';
    thisWeekDays.forEach(function (d) {{ weekListEl.appendChild(makeDayRow(d)); }});

    if (weekAdherenceEl) {{
      const today = todayIso();
      const due = thisWeekDays.filter(function (d) {{ return d.type !== 'rest' && d.date <= today; }});
      if (due.length) {{
        const done = due.filter(function (d) {{ return d.completed || matchesPlan(d) === true; }}).length;
        weekAdherenceEl.textContent = done + '/' + due.length;
        weekAdherenceEl.hidden = false;
      }} else {{
        weekAdherenceEl.hidden = true;
      }}
    }}

    fullListEl.innerHTML = '';
    let lastWeek = null;
    planData.days.forEach(function (d) {{
      const wStart = mondayOf(d.date);
      if (wStart !== lastWeek) {{
        lastWeek = wStart;
        const daysOut = Math.max(0, Math.round((new Date(planData.raceDate + 'T00:00:00') - new Date(wStart + 'T00:00:00')) / 86400000));
        const header = document.createElement('div');
        header.className = 'plan-week-header';
        header.textContent = dateRangeLabel(wStart) + ' · ' + phaseWord(racePhaseFromDaysOut(daysOut));
        fullListEl.appendChild(header);
      }}
      fullListEl.appendChild(makeDayRow(d));
    }});

    updateReadinessWarning();
  }}

  // Low readiness + a hard session already planned for today is worth a
  // heads-up right where the plan lives, not just a red dot after the fact
  // once the day's already gone by uncompleted.
  function updateReadinessWarning() {{
    const warnEl = document.getElementById('plan-readiness-warning');
    if (!warnEl) return;
    const today = todayIso();
    const todayDay = planData && planData.days ? planData.days.find(function (d) {{ return d.date === today; }}) : null;
    const lowReadiness = TODAY_READINESS && TODAY_READINESS.date === today &&
      (TODAY_READINESS.tr_level === 'LOW' || TODAY_READINESS.tr_level === 'POOR');
    const hardTypes = ['bike', 'run', 'brick'];
    if (lowReadiness && todayDay && hardTypes.indexOf(todayDay.type) !== -1 && !todayDay.completed) {{
      warnEl.hidden = false;
      warnEl.textContent = i18nText('plan_readiness_warning',
        "Your readiness is low today and a hard session is planned — consider swapping to something easier (spin, easy swim, or rest) instead.");
    }} else {{
      warnEl.hidden = true;
    }}
  }}

  function buildDateWindow(raceDateIso) {{
    // This week's Monday through the race, capped at 8 weeks, so the AI
    // never has to invent dates and weeks always start Monday to match
    // the weekly review elsewhere in the app.
    const startIso = mondayOf(todayIso());
    const maxEndIso = addDays(startIso, 8 * 7 - 1);
    const endIso = raceDateIso < maxEndIso ? raceDateIso : maxEndIso;
    const dates = [];
    let cur = startIso;
    while (cur <= endIso) {{
      dates.push(cur);
      cur = addDays(cur, 1);
    }}
    return dates;
  }}

  async function generatePlan(race) {{
    if (!sample) return;
    generateBtn.disabled = true;
    regenerateBtn.disabled = true;
    const statusTarget = contentEl.hidden ? statusEl : status2El;
    statusTarget.hidden = false;
    statusTarget.textContent = i18nText('plan_generating', 'Building your plan…');
    const dates = buildDateWindow(race.date);
    const today = todayIso();
    const daysOut = Math.round((new Date(race.date + 'T00:00:00') - new Date(today + 'T00:00:00')) / 86400000);
    const raceDistanceTxt = race.distance ? (' (' + race.distance + ')') : '';
    const injuries = unresolvedInjurySummary();
    const prompt = ATHLETE_CONTEXT + '\\n\\n' +
      'UPCOMING RACE: ' + race.name + raceDistanceTxt + ' on ' + race.date + ' (' + daysOut + ' days from today).\\n\\n' +
      (race.distance ? 'Scale the plan’s volume and intensity to a ' + race.distance + ' distance specifically — ' +
        'do not default to a generic template if the distance implies something shorter or longer.\\n\\n' : '') +
      (injuries ? 'CURRENT UNRESOLVED INJURIES/PAIN (self-logged, not diagnosed): ' + injuries + '. Do not ' +
        'prescribe sessions that would aggravate these — swap in lower-impact alternatives for the affected ' +
        'sport (e.g. swim or bike instead of running for a leg issue) and say so briefly in the day\\'s ' +
        'description whenever you do.\\n\\n' : '') +
      'Build a day-by-day training plan for exactly these ' + dates.length + ' dates, one entry per date, in the same order:\\n' +
      dates.join(', ') + '\\n\\n' +
      'For each date assign exactly one session type: bike, run, swim, brick, strength, or rest. ' +
      'Ground the plan in the athlete’s ACTUAL recent training and readiness above — do not prescribe ' +
      'a volume disconnected from what they have actually been doing recently. Standard periodization: ' +
      'build volume gradually, include at least one full rest day every week, brick sessions (bike then ' +
      'run) become more frequent in the final weeks before the race, keep total weekly hours realistic ' +
      'for a youth endurance athlete. If the race is within 10 days, taper (cut volume, keep a little ' +
      'sharpness, nothing new).\\n\\n' +
      'Respond with ONLY a JSON object in exactly this shape, no other text: ' +
      '{{"days": [{{"date": "YYYY-MM-DD", "type": "bike|run|swim|brick|strength|rest", ' +
      '"description": "short specific session, e.g. 45min Z2 spin, or Rest", "durationMin": number}}, ...]}}. ' +
      '"days" must have exactly ' + dates.length + ' entries, one per date listed above, in the same order.';
    try {{
      const result = await sample.json(prompt, {{ modelTier: 'default' }});
      const days = (result && Array.isArray(result.days)) ? result.days : null;
      if (!days || !days.length) throw new Error('bad shape');
      const cleanDays = dates.map(function (d, i) {{
        const raw = days[i] || {{}};
        const type = PLAN_SESSION_TYPES.indexOf(raw.type) !== -1 ? raw.type : 'rest';
        return {{
          date: d,
          type: type,
          description: (raw.description && String(raw.description).slice(0, 140)) || (type === 'rest' ? 'Rest' : type),
          durationMin: Math.max(0, Math.round(Number(raw.durationMin) || 0)),
          completed: false,
        }};
      }});
      planData = {{
        raceId: planKeyFor(race), raceName: race.name, raceDate: race.date,
        generatedAt: new Date().toISOString(), days: cleanDays,
      }};
      persistPlan();
      statusTarget.hidden = true;
      renderPlan();
    }} catch (e) {{
      const code = e && e.code;
      const copy = {{
        not_granted: "You'd need to allow this artifact to use Claude to generate a plan.",
        rate_limited: 'Too many requests at once — try again in a bit.',
      }};
      statusTarget.textContent = (e && e.text) || copy[code] || i18nText('plan_error', "Couldn't generate a plan — try again.");
    }} finally {{
      generateBtn.disabled = false;
      regenerateBtn.disabled = false;
    }}
  }}

  function findUpcomingRace() {{
    const races = window.__dawnPatrolRaces ? window.__dawnPatrolRaces.list() : [];
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const upcoming = races.filter(function (r) {{ return new Date(r.date + 'T00:00:00') >= today; }})
      .sort(function (a, b) {{ return a.date < b.date ? -1 : (a.date > b.date ? 1 : 0); }});
    return upcoming[0] || null;
  }}

  async function refreshForRace() {{
    const race = findUpcomingRace();
    if (!race) {{
      card.hidden = true;
      currentRace = null;
      planData = null;
      return;
    }}
    card.hidden = false;
    currentRace = race;
    raceLabelEl.textContent = race.name + (race.distance ? ' (' + race.distance + ')' : '') + ' · ' + race.date;
    const raceId = planKeyFor(race);

    let loaded = null;
    if (db) {{
      try {{
        const snap = await db.doc('plans/' + raceId).get();
        if (snap.exists) loaded = snap.data();
      }} catch (e) {{ /* fall through to local cache */ }}
    }}
    if (!loaded) loaded = loadLocal(raceId);

    if (loaded && loaded.raceId === raceId) {{
      planData = loaded;
      saveLocal(raceId, loaded);
    }} else {{
      planData = null;
    }}
    renderPlan();
  }}

  if (generateBtn) {{
    generateBtn.addEventListener('click', function () {{ if (currentRace) generatePlan(currentRace); }});
  }}
  if (regenerateBtn) {{
    regenerateBtn.addEventListener('click', function () {{
      if (!currentRace) return;
      const msg = i18nText('plan_regenerate_confirm', 'Regenerate the plan? This replaces the current one, including any days already checked off.');
      if (!window.confirm(msg)) return;
      generatePlan(currentRace);
    }});
  }}

  window.__dawnPatrolRenderTrainingPlan = refreshForRace;

  (async function () {{
    try {{
      sample = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('sample') : null;
    }} catch (e) {{ sample = null; }}
    try {{
      db = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('db') : null;
    }} catch (e) {{ db = null; }}
    refreshForRace();
  }})();
}})();
(function () {{
  // Race day playbook: AI-generated (via "sample") per-leg pacing targets
  // and a minute-by-minute fueling timeline for the nearest upcoming race,
  // grounded in the same athlete briefing the training plan and coach chat
  // use — real recent paces/HR and the cited nutrition targets, not a
  // generic race-day script. Stored in the artifact's db keyed by race id,
  // same durable-store pattern as the plan and debrief above.
  const card = document.getElementById('race-playbook-card');
  if (!card) return;
  const raceLabelEl = document.getElementById('playbook-race-label');
  const emptyEl = document.getElementById('playbook-empty');
  const contentEl = document.getElementById('playbook-content');
  const generateBtn = document.getElementById('playbook-generate-btn');
  const regenerateBtn = document.getElementById('playbook-regenerate-btn');
  const statusEl = document.getElementById('playbook-status');
  const status2El = document.getElementById('playbook-status-2');
  const legsListEl = document.getElementById('playbook-legs-list');
  const fuelingListEl = document.getElementById('playbook-fueling-list');
  const morningEl = document.getElementById('playbook-morning');
  const reminderEl = document.getElementById('playbook-key-reminder');
  const ATHLETE_CONTEXT = {athlete_context_js};
  const SESSION_COLORS = {plan_session_colors_json};
  const LEG_SPORTS = ['swim', 'bike', 'run', 'transition', 'other'];

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}
  function unresolvedInjurySummary() {{
    try {{
      const raw = localStorage.getItem('dawnpatrol-injury-log');
      const entries = raw ? JSON.parse(raw) : [];
      const open = (Array.isArray(entries) ? entries : []).filter(function (e) {{ return e && !e.resolved; }});
      if (!open.length) return '';
      return open.map(function (e) {{
        return e.part + ' (severity ' + e.severity + '/5' + (e.note ? ', ' + e.note : '') + ', logged ' + e.date + ')';
      }}).join('; ');
    }} catch (e) {{ return ''; }}
  }}

  let sample = null;
  let db = null;
  let currentRace = null;
  let playbookData = null;

  function raceKeyFor(race) {{ return race.id || (race.name + race.date); }}
  function localKey(raceId) {{ return 'dawnpatrol-playbook-' + raceId; }}
  function loadLocal(raceId) {{
    try {{
      const raw = localStorage.getItem(localKey(raceId));
      return raw ? JSON.parse(raw) : null;
    }} catch (e) {{ return null; }}
  }}
  function saveLocal(raceId, data) {{
    try {{ localStorage.setItem(localKey(raceId), JSON.stringify(data)); }} catch (e) {{ /* best effort only */ }}
  }}
  function persist() {{
    if (!playbookData) return;
    saveLocal(playbookData.raceId, playbookData);
    if (db) db.doc('playbooks/' + playbookData.raceId).set(playbookData).catch(function () {{ /* best effort only */ }});
  }}

  function makeRow(labelText, badgeText, badgeColor, descText) {{
    const row = document.createElement('div');
    row.className = 'plan-day-row';
    if (labelText) {{
      const labelEl = document.createElement('span');
      labelEl.className = 'plan-day-date';
      labelEl.style.width = 'auto';
      labelEl.style.minWidth = '52px';
      labelEl.textContent = labelText;
      row.appendChild(labelEl);
    }}
    if (badgeText) {{
      const badge = document.createElement('span');
      badge.className = 'plan-type-badge';
      const color = badgeColor || 'var(--text-muted)';
      badge.style.color = color;
      badge.style.borderColor = color;
      badge.textContent = badgeText;
      row.appendChild(badge);
    }}
    const desc = document.createElement('span');
    desc.className = 'plan-day-desc';
    desc.textContent = descText || '';
    row.appendChild(desc);
    return row;
  }}

  function renderPlaybook() {{
    if (!playbookData || !playbookData.legs || !playbookData.legs.length) {{
      emptyEl.hidden = false;
      contentEl.hidden = true;
      return;
    }}
    emptyEl.hidden = true;
    contentEl.hidden = false;

    legsListEl.innerHTML = '';
    playbookData.legs.forEach(function (leg) {{
      const color = SESSION_COLORS[leg.sport] || SESSION_COLORS.rest;
      const descText = [leg.pace, leg.cue].filter(Boolean).join(' — ');
      legsListEl.appendChild(makeRow(leg.name, leg.targetTime, color, descText));
    }});

    fuelingListEl.innerHTML = '';
    (playbookData.fueling || []).forEach(function (f) {{
      fuelingListEl.appendChild(makeRow(null, f.when, 'var(--text-muted)', f.what));
    }});

    morningEl.innerHTML = '';
    if (playbookData.raceMorning) {{
      const label = document.createElement('p');
      label.className = 'nutrition-history-label';
      label.textContent = i18nText('playbook_morning_label', 'Race morning');
      const text = document.createElement('p');
      text.style.cssText = 'font-size:12.5px;line-height:1.6;color:var(--text-primary);margin-top:4px';
      text.textContent = playbookData.raceMorning;
      morningEl.appendChild(label);
      morningEl.appendChild(text);
    }}

    reminderEl.innerHTML = '';
    if (playbookData.keyReminder) {{
      const text = document.createElement('p');
      text.style.cssText = 'font-size:12px;line-height:1.5;color:var(--accent);font-weight:600';
      text.textContent = i18nText('playbook_key_reminder_prefix', 'Don\\'t forget:') + ' ' + playbookData.keyReminder;
      reminderEl.appendChild(text);
    }}
  }}

  async function generatePlaybook(race) {{
    if (!sample) return;
    generateBtn.disabled = true;
    regenerateBtn.disabled = true;
    const statusTarget = contentEl.hidden ? statusEl : status2El;
    statusTarget.hidden = false;
    statusTarget.textContent = i18nText('playbook_generating', 'Building your playbook…');
    const raceDistanceTxt = race.distance ? (' (' + race.distance + ')') : '';
    const injuries = unresolvedInjurySummary();
    const prompt = ATHLETE_CONTEXT + '\\n\\n' +
      'UPCOMING RACE: ' + race.name + raceDistanceTxt + ' on ' + race.date + '.\\n\\n' +
      (injuries ? 'CURRENT UNRESOLVED INJURIES/PAIN (self-logged, not diagnosed): ' + injuries + '. Factor ' +
        'this into the pacing cues — flag where it changes the plan (e.g. easing off a leg that loads an ' +
        'injured area) rather than ignoring it.\\n\\n' : '') +
      'Build this athlete a specific race-day playbook for THIS race, grounded in their actual recent ' +
      'paces, power/HR, and the nutrition targets above — not a generic script. Work out the legs of ' +
      'this specific race from its name and distance (e.g. a triathlon needs Swim, T1, Bike, T2, Run; a ' +
      'running-only race like a 5K just needs Run). For each leg give a realistic target time and pace ' +
      'estimated from their actual recent training — not a fantasy number — plus a short, specific cue ' +
      'for how to execute it (pacing strategy, effort, what to save for the next leg).\\n\\n' +
      'Also build a fueling timeline with concrete timing (e.g. "3-4h before", "30min before", "20min ' +
      'into the bike", "every 15min on the run", "at the finish"), using the athlete\\'s own carb/hydration ' +
      'targets and pre-race meal timing guidance above — not generic sports-nutrition advice.\\n\\n' +
      'Respond with ONLY a JSON object in exactly this shape, no other text: ' +
      '{{"legs": [{{"name": "short leg name, e.g. Swim, T1, Bike, T2, Run", ' +
      '"sport": "swim|bike|run|transition|other", "targetTime": "e.g. 10:30", ' +
      '"pace": "e.g. 1:45/100m, or 28 km/h, or 5:00/km — empty string for transitions", ' +
      '"cue": "one specific, short sentence of pacing/effort advice"}}, ...], ' +
      '"fueling": [{{"when": "e.g. 3-4h before, or 20min into the bike", "what": "specific food/drink and amount"}}, ...], ' +
      '"raceMorning": "2-3 sentences on wake time, warm-up, and logistics for this specific race", ' +
      '"keyReminder": "one crucial, specific thing for this athlete not to forget on race day"}}.';
    try {{
      const result = await sample.json(prompt, {{ modelTier: 'default' }});
      const rawLegs = (result && Array.isArray(result.legs)) ? result.legs : null;
      if (!rawLegs || !rawLegs.length) throw new Error('bad shape');
      const cleanLegs = rawLegs.slice(0, 8).map(function (l) {{
        return {{
          name: (l && l.name && String(l.name).slice(0, 30)) || 'Leg',
          sport: (l && LEG_SPORTS.indexOf(l.sport) !== -1) ? l.sport : 'other',
          targetTime: (l && l.targetTime && String(l.targetTime).slice(0, 20)) || '',
          pace: (l && l.pace && String(l.pace).slice(0, 30)) || '',
          cue: (l && l.cue && String(l.cue).slice(0, 200)) || '',
        }};
      }});
      const rawFueling = (result && Array.isArray(result.fueling)) ? result.fueling : [];
      const cleanFueling = rawFueling.slice(0, 10).map(function (f) {{
        return {{
          when: (f && f.when && String(f.when).slice(0, 40)) || '',
          what: (f && f.what && String(f.what).slice(0, 200)) || '',
        }};
      }});
      playbookData = {{
        raceId: raceKeyFor(race), raceName: race.name, raceDate: race.date,
        legs: cleanLegs, fueling: cleanFueling,
        raceMorning: (result.raceMorning && String(result.raceMorning).slice(0, 500)) || '',
        keyReminder: (result.keyReminder && String(result.keyReminder).slice(0, 300)) || '',
        generatedAt: new Date().toISOString(),
      }};
      persist();
      statusTarget.hidden = true;
      renderPlaybook();
    }} catch (e) {{
      const code = e && e.code;
      const copy = {{
        not_granted: "You'd need to allow this artifact to use Claude to build a playbook.",
        rate_limited: 'Too many requests at once — try again in a bit.',
      }};
      statusTarget.textContent = (e && e.text) || copy[code] || i18nText('playbook_error', "Couldn't build a playbook — try again.");
    }} finally {{
      generateBtn.disabled = false;
      regenerateBtn.disabled = false;
    }}
  }}

  function findUpcomingRace() {{
    const races = window.__dawnPatrolRaces ? window.__dawnPatrolRaces.list() : [];
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const upcoming = races.filter(function (r) {{ return new Date(r.date + 'T00:00:00') >= today; }})
      .sort(function (a, b) {{ return a.date < b.date ? -1 : (a.date > b.date ? 1 : 0); }});
    return upcoming[0] || null;
  }}

  async function refreshForRace() {{
    const race = findUpcomingRace();
    if (!race) {{
      card.hidden = true;
      currentRace = null;
      playbookData = null;
      return;
    }}
    card.hidden = false;
    currentRace = race;
    raceLabelEl.textContent = race.name + (race.distance ? ' (' + race.distance + ')' : '') + ' · ' + race.date;
    const raceId = raceKeyFor(race);

    let loaded = null;
    if (db) {{
      try {{
        const snap = await db.doc('playbooks/' + raceId).get();
        if (snap.exists) loaded = snap.data();
      }} catch (e) {{ /* fall through to local cache */ }}
    }}
    if (!loaded) loaded = loadLocal(raceId);

    if (loaded && loaded.raceId === raceId) {{
      playbookData = loaded;
      saveLocal(raceId, loaded);
    }} else {{
      playbookData = null;
    }}
    renderPlaybook();
  }}

  if (generateBtn) {{
    generateBtn.addEventListener('click', function () {{ if (currentRace) generatePlaybook(currentRace); }});
  }}
  if (regenerateBtn) {{
    regenerateBtn.addEventListener('click', function () {{
      if (!currentRace) return;
      const msg = i18nText('playbook_regenerate_confirm', 'Regenerate the playbook? This replaces the current pacing and fueling plan.');
      if (!window.confirm(msg)) return;
      generatePlaybook(currentRace);
    }});
  }}

  window.__dawnPatrolRenderRacePlaybook = refreshForRace;

  (async function () {{
    try {{
      sample = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('sample') : null;
    }} catch (e) {{ sample = null; }}
    try {{
      db = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('db') : null;
    }} catch (e) {{ db = null; }}
    refreshForRace();
  }})();
}})();
(function () {{
  // Carb-load plan: AI-generated (via "sample") day-by-day glycogen-loading
  // targets for the 3 days before the nearest upcoming race, discipline-aware
  // (a marathon and a triathlon/cycling race carb-load differently — earlier
  // vs. later dinner, smaller vs. larger race-morning portion), grounded in
  // the same athlete briefing the playbook above uses. Deliberately its own
  // card/section rather than more paragraphs on the Fuel page, since this is
  // actionable per-race guidance, not general nutrition reference. Stored in
  // the artifact's db keyed by race id, same pattern as the playbook.
  const card = document.getElementById('carb-load-card');
  if (!card) return;
  const raceLabelEl = document.getElementById('carbload-race-label');
  const emptyEl = document.getElementById('carbload-empty');
  const contentEl = document.getElementById('carbload-content');
  const generateBtn = document.getElementById('carbload-generate-btn');
  const regenerateBtn = document.getElementById('carbload-regenerate-btn');
  const statusEl = document.getElementById('carbload-status');
  const status2El = document.getElementById('carbload-status-2');
  const daysListEl = document.getElementById('carbload-days-list');
  const disciplineEl = document.getElementById('carbload-discipline');
  const hydrationEl = document.getElementById('carbload-hydration');
  const reminderEl = document.getElementById('carbload-key-reminder');
  const ATHLETE_CONTEXT = {athlete_context_js};

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}

  let sample = null;
  let db = null;
  let currentRace = null;
  let carbLoadData = null;

  function raceKeyFor(race) {{ return race.id || (race.name + race.date); }}
  function localKey(raceId) {{ return 'dawnpatrol-carbload-' + raceId; }}
  function loadLocal(raceId) {{
    try {{
      const raw = localStorage.getItem(localKey(raceId));
      return raw ? JSON.parse(raw) : null;
    }} catch (e) {{ return null; }}
  }}
  function saveLocal(raceId, data) {{
    try {{ localStorage.setItem(localKey(raceId), JSON.stringify(data)); }} catch (e) {{ /* best effort only */ }}
  }}
  function persist() {{
    if (!carbLoadData) return;
    saveLocal(carbLoadData.raceId, carbLoadData);
    if (db) db.doc('carbloads/' + carbLoadData.raceId).set(carbLoadData).catch(function () {{ /* best effort only */ }});
  }}

  function makeRow(labelText, badgeText, descText) {{
    const row = document.createElement('div');
    row.className = 'plan-day-row';
    if (labelText) {{
      const labelEl = document.createElement('span');
      labelEl.className = 'plan-day-date';
      labelEl.style.width = 'auto';
      labelEl.style.minWidth = '82px';
      labelEl.textContent = labelText;
      row.appendChild(labelEl);
    }}
    if (badgeText) {{
      const badge = document.createElement('span');
      badge.className = 'plan-type-badge';
      badge.style.color = 'var(--accent)';
      badge.style.borderColor = 'var(--accent)';
      badge.textContent = badgeText;
      row.appendChild(badge);
    }}
    const desc = document.createElement('span');
    desc.className = 'plan-day-desc';
    desc.textContent = descText || '';
    row.appendChild(desc);
    return row;
  }}

  function textBlock(container, labelKey, labelFallback, text) {{
    container.innerHTML = '';
    if (!text) return;
    const label = document.createElement('p');
    label.className = 'nutrition-history-label';
    label.textContent = i18nText(labelKey, labelFallback);
    const body = document.createElement('p');
    body.style.cssText = 'font-size:12.5px;line-height:1.6;color:var(--text-primary);margin-top:4px';
    body.textContent = text;
    container.appendChild(label);
    container.appendChild(body);
  }}

  function renderCarbLoad() {{
    if (!carbLoadData || !carbLoadData.days || !carbLoadData.days.length) {{
      emptyEl.hidden = false;
      contentEl.hidden = true;
      return;
    }}
    emptyEl.hidden = true;
    contentEl.hidden = false;

    daysListEl.innerHTML = '';
    carbLoadData.days.forEach(function (d) {{
      daysListEl.appendChild(makeRow(d.label, d.target, d.notes));
    }});

    textBlock(disciplineEl, 'carbload_discipline_label', 'This race', carbLoadData.disciplineNote);
    textBlock(hydrationEl, 'carbload_hydration_label', 'Hydration', carbLoadData.hydrationNote);

    reminderEl.innerHTML = '';
    if (carbLoadData.keyReminder) {{
      const text = document.createElement('p');
      text.style.cssText = 'font-size:12px;line-height:1.5;color:var(--accent);font-weight:600';
      text.textContent = i18nText('carbload_key_reminder_prefix', 'Don\\'t forget:') + ' ' + carbLoadData.keyReminder;
      reminderEl.appendChild(text);
    }}
  }}

  async function generateCarbLoad(race) {{
    if (!sample) return;
    generateBtn.disabled = true;
    regenerateBtn.disabled = true;
    const statusTarget = contentEl.hidden ? statusEl : status2El;
    statusTarget.hidden = false;
    statusTarget.textContent = i18nText('carbload_generating', 'Building your carb-load plan…');
    const raceDistanceTxt = race.distance ? (' (' + race.distance + ')') : '';
    const prompt = ATHLETE_CONTEXT + '\\n\\n' +
      'UPCOMING RACE: ' + race.name + raceDistanceTxt + ' on ' + race.date + '.\\n\\n' +
      'Build this athlete a specific pre-race glycogen-loading (carb-load) plan for THIS race, covering ' +
      'the 3 days leading into it: 3 days before, 2 days before, 1 day before, and race morning. Use a ' +
      'realistic escalation (e.g. roughly 70% of calories from carbs on the earlier days, stepping up to ' +
      '75-80% the day before, almost full rest, refined/low-fiber carbs only that last day) and scale the ' +
      'specifics to this athlete\\'s own carb targets above rather than inventing unrelated numbers.\\n\\n' +
      'Work out from this race\\'s name and distance whether it is a running-only race (marathon, 5K, etc.) ' +
      'or a triathlon/cycling-heavy race, and write a short discipline note explaining how that changes the ' +
      'plan: running\\'s GI jostling calls for an earlier, lighter dinner and a smaller race-morning carb ' +
      'portion, while cycling/triathlon tolerates a heavier carb dinner and leans more on fueling during ' +
      'the event itself.\\n\\n' +
      'Also write a short hydration note: each gram of stored glycogen binds roughly 3-4g of water, so the ' +
      'carb-up needs extra fluid alongside the extra food, not just more food \\u2014 make this concrete for ' +
      'this athlete\\'s own hydration numbers above.\\n\\n' +
      'Respond with ONLY a JSON object in exactly this shape, no other text: ' +
      '{{"days": [{{"label": "e.g. 3 days before, or Race morning", ' +
      '"target": "short badge text, e.g. ~70% of calories from carbs", ' +
      '"notes": "one specific, short sentence for this day"}}, ...], ' +
      '"disciplineNote": "2-3 sentences on how this race\\'s discipline changes the plan", ' +
      '"hydrationNote": "1-2 sentences on the extra fluid this carb-up needs, with a concrete number for this athlete", ' +
      '"keyReminder": "one crucial, specific thing for this athlete not to forget during the carb-load window"}}.';
    try {{
      const result = await sample.json(prompt, {{ modelTier: 'default' }});
      const rawDays = (result && Array.isArray(result.days)) ? result.days : null;
      if (!rawDays || !rawDays.length) throw new Error('bad shape');
      const cleanDays = rawDays.slice(0, 6).map(function (d) {{
        return {{
          label: (d && d.label && String(d.label).slice(0, 30)) || '',
          target: (d && d.target && String(d.target).slice(0, 40)) || '',
          notes: (d && d.notes && String(d.notes).slice(0, 200)) || '',
        }};
      }});
      carbLoadData = {{
        raceId: raceKeyFor(race), raceName: race.name, raceDate: race.date,
        days: cleanDays,
        disciplineNote: (result.disciplineNote && String(result.disciplineNote).slice(0, 400)) || '',
        hydrationNote: (result.hydrationNote && String(result.hydrationNote).slice(0, 300)) || '',
        keyReminder: (result.keyReminder && String(result.keyReminder).slice(0, 300)) || '',
        generatedAt: new Date().toISOString(),
      }};
      persist();
      statusTarget.hidden = true;
      renderCarbLoad();
    }} catch (e) {{
      const code = e && e.code;
      const copy = {{
        not_granted: "You'd need to allow this artifact to use Claude to build a carb-load plan.",
        rate_limited: 'Too many requests at once — try again in a bit.',
      }};
      statusTarget.textContent = (e && e.text) || copy[code] || i18nText('carbload_error', "Couldn't build a carb-load plan — try again.");
    }} finally {{
      generateBtn.disabled = false;
      regenerateBtn.disabled = false;
    }}
  }}

  function findUpcomingRace() {{
    const races = window.__dawnPatrolRaces ? window.__dawnPatrolRaces.list() : [];
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const upcoming = races.filter(function (r) {{ return new Date(r.date + 'T00:00:00') >= today; }})
      .sort(function (a, b) {{ return a.date < b.date ? -1 : (a.date > b.date ? 1 : 0); }});
    return upcoming[0] || null;
  }}

  async function refreshForRace() {{
    const race = findUpcomingRace();
    if (!race) {{
      card.hidden = true;
      currentRace = null;
      carbLoadData = null;
      return;
    }}
    card.hidden = false;
    currentRace = race;
    raceLabelEl.textContent = race.name + (race.distance ? ' (' + race.distance + ')' : '') + ' · ' + race.date;
    const raceId = raceKeyFor(race);

    let loaded = null;
    if (db) {{
      try {{
        const snap = await db.doc('carbloads/' + raceId).get();
        if (snap.exists) loaded = snap.data();
      }} catch (e) {{ /* fall through to local cache */ }}
    }}
    if (!loaded) loaded = loadLocal(raceId);

    if (loaded && loaded.raceId === raceId) {{
      carbLoadData = loaded;
      saveLocal(raceId, loaded);
    }} else {{
      carbLoadData = null;
    }}
    renderCarbLoad();
  }}

  if (generateBtn) {{
    generateBtn.addEventListener('click', function () {{ if (currentRace) generateCarbLoad(currentRace); }});
  }}
  if (regenerateBtn) {{
    regenerateBtn.addEventListener('click', function () {{
      if (!currentRace) return;
      const msg = i18nText('carbload_regenerate_confirm', 'Regenerate the carb-load plan? This replaces the current day-by-day targets.');
      if (!window.confirm(msg)) return;
      generateCarbLoad(currentRace);
    }});
  }}

  window.__dawnPatrolRenderCarbLoad = refreshForRace;

  (async function () {{
    try {{
      sample = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('sample') : null;
    }} catch (e) {{ sample = null; }}
    try {{
      db = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('db') : null;
    }} catch (e) {{ db = null; }}
    refreshForRace();
  }})();
}})();
(function () {{
  // Race debrief: once a race has passed, a quick self-report plus an AI
  // debrief grounded in the same athlete briefing the coach chat and
  // training plan already use. Surfaces for the single most recent past
  // race, same one-at-a-time pattern as the checklist and plan above —
  // stays visible (editable) once logged, rather than disappearing.
  const card = document.getElementById('race-debrief-card');
  if (!card) return;
  const raceLabelEl = document.getElementById('debrief-race-label');
  const finishInput = document.getElementById('debrief-finish-time');
  const feelingRow = document.getElementById('debrief-feeling-row');
  const notesInput = document.getElementById('debrief-notes');
  const submitBtn = document.getElementById('debrief-submit-btn');
  const statusEl = document.getElementById('debrief-status');
  const resultEl = document.getElementById('debrief-result');
  const textEl = document.getElementById('debrief-text');
  const editBtn = document.getElementById('debrief-edit-btn');
  const ATHLETE_CONTEXT = {athlete_context_js};

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}

  let sample = null;
  let db = null;
  let currentRace = null;
  let selectedFeeling = null;
  let resultData = null;

  function applyScale(value) {{
    Array.prototype.forEach.call(feelingRow.querySelectorAll('.scale-btn'), function (b) {{
      b.classList.toggle('active', Number(b.getAttribute('data-value')) === value);
    }});
  }}
  Array.prototype.forEach.call(feelingRow.querySelectorAll('.scale-btn'), function (btn) {{
    btn.addEventListener('click', function () {{
      selectedFeeling = Number(btn.getAttribute('data-value'));
      applyScale(selectedFeeling);
    }});
  }});

  function raceKeyFor(race) {{ return race.id || (race.name + race.date); }}
  function localKey(raceId) {{ return 'dawnpatrol-raceresult-' + raceId; }}
  function loadLocal(raceId) {{
    try {{
      const raw = localStorage.getItem(localKey(raceId));
      return raw ? JSON.parse(raw) : null;
    }} catch (e) {{ return null; }}
  }}
  function saveLocal(raceId, data) {{
    try {{ localStorage.setItem(localKey(raceId), JSON.stringify(data)); }} catch (e) {{ /* best effort only */ }}
  }}
  function persist() {{
    if (!resultData) return;
    saveLocal(resultData.raceId, resultData);
    if (db) db.doc('race_results/' + resultData.raceId).set(resultData).catch(function () {{ /* best effort only */ }});
  }}

  function showForm() {{ resultEl.hidden = true; }}
  function showResult() {{
    resultEl.hidden = false;
    textEl.textContent = (resultData && resultData.debrief) || '';
  }}
  function applyToForm(data) {{
    finishInput.value = (data && data.finishTime) || '';
    selectedFeeling = (data && data.feeling) || null;
    applyScale(selectedFeeling);
    notesInput.value = (data && data.notes) || '';
  }}

  async function submit() {{
    if (!currentRace) return;
    submitBtn.disabled = true;
    const raceId = raceKeyFor(currentRace);
    const finishTime = finishInput.value.trim();
    const notes = notesInput.value.trim();
    resultData = {{
      raceId: raceId, raceName: currentRace.name, raceDate: currentRace.date,
      finishTime: finishTime, feeling: selectedFeeling, notes: notes,
      debrief: (resultData && resultData.debrief) || '',
      loggedAt: new Date().toISOString(),
    }};
    persist();

    if (!sample) {{
      resultData.debrief = i18nText('race_debrief_no_ai', "AI debrief needs this page open as a Claude artifact — your result is still saved.");
      persist();
      showResult();
      submitBtn.disabled = false;
      return;
    }}

    statusEl.hidden = false;
    statusEl.textContent = i18nText('race_debrief_generating', 'Writing your debrief…');
    const selfReport = [
      finishTime ? ('Finish time: ' + finishTime) : null,
      selectedFeeling ? ('How it felt: ' + selectedFeeling + '/5') : null,
      notes ? ('Notes: ' + notes) : null,
    ].filter(Boolean).join('. ') || 'No specific self-report details given.';
    const raceDistanceTxt = currentRace.distance ? (' (' + currentRace.distance + ')') : '';
    const prompt = 'You are this athlete’s coach. They just finished ' + currentRace.name + raceDistanceTxt +
      ' on ' + currentRace.date + '. Their self-report: ' + selfReport + '.\\n\\n' +
      'Using their actual recent training and readiness data below, write a short debrief ' +
      '(3-5 sentences, second person, like texting them after the race): what likely went well, ' +
      'what to watch for, and one concrete, specific suggestion for training between now and their ' +
      'next race. Ground it in the real data, not generic advice.\\n\\n' + ATHLETE_CONTEXT;
    try {{
      const result = await sample(prompt, {{ modelTier: 'default' }});
      resultData.debrief = (result && result.text) || '';
      persist();
      statusEl.hidden = true;
      showResult();
    }} catch (e) {{
      const code = e && e.code;
      const copy = {{
        not_granted: "You'd need to allow this artifact to use Claude to write a debrief.",
        rate_limited: 'Too many requests at once — try again in a bit.',
      }};
      statusEl.textContent = (e && e.text) || copy[code] || i18nText('race_debrief_error', "Couldn't write a debrief — your result is saved, try again for the write-up.");
    }} finally {{
      submitBtn.disabled = false;
    }}
  }}

  if (submitBtn) submitBtn.addEventListener('click', submit);
  if (editBtn) editBtn.addEventListener('click', showForm);

  function findMostRecentPastRace() {{
    const races = window.__dawnPatrolRaces ? window.__dawnPatrolRaces.list() : [];
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const past = races.filter(function (r) {{ return new Date(r.date + 'T00:00:00') < today; }})
      .sort(function (a, b) {{ return a.date < b.date ? 1 : (a.date > b.date ? -1 : 0); }});
    return past[0] || null;
  }}

  async function refresh() {{
    const race = findMostRecentPastRace();
    if (!race) {{
      card.hidden = true;
      currentRace = null;
      resultData = null;
      return;
    }}
    card.hidden = false;
    currentRace = race;
    raceLabelEl.textContent = race.name + (race.distance ? ' (' + race.distance + ')' : '') + ' · ' + race.date;
    const raceId = raceKeyFor(race);

    let loaded = null;
    if (db) {{
      try {{
        const snap = await db.doc('race_results/' + raceId).get();
        if (snap.exists) loaded = snap.data();
      }} catch (e) {{ /* fall through to local cache */ }}
    }}
    if (!loaded) loaded = loadLocal(raceId);

    if (loaded && loaded.raceId === raceId) {{
      resultData = loaded;
      saveLocal(raceId, loaded);
      applyToForm(loaded);
      if (loaded.debrief) showResult(); else showForm();
    }} else {{
      resultData = null;
      applyToForm(null);
      showForm();
    }}
  }}

  window.__dawnPatrolRenderRaceDebrief = refresh;

  (async function () {{
    try {{
      sample = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('sample') : null;
    }} catch (e) {{ sample = null; }}
    try {{
      db = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('db') : null;
    }} catch (e) {{ db = null; }}
    refresh();
  }})();
}})();
(function () {{
  // Season goal: one free-text goal the athlete sets for themselves, plus
  // an on-demand AI progress check grounded in the same athlete briefing
  // used everywhere else — a single db doc (same singleton pattern as the
  // injury log), not tied to any particular race.
  const card = document.getElementById('season-goal-card');
  if (!card) return;
  const emptyEl = document.getElementById('goal-empty');
  const contentEl = document.getElementById('goal-content');
  const inputEl = document.getElementById('goal-input');
  const saveBtn = document.getElementById('goal-save-btn');
  const textEl = document.getElementById('goal-text');
  const progressBtn = document.getElementById('goal-progress-btn');
  const editBtn = document.getElementById('goal-edit-btn');
  const statusEl = document.getElementById('goal-status');
  const resultEl = document.getElementById('goal-progress-result');
  const progressTextEl = document.getElementById('goal-progress-text');
  const ATHLETE_CONTEXT = {athlete_context_js};

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}

  const KEY = 'dawnpatrol-season-goal';
  let sample = null;
  let db = null;
  let goalDoc = null;
  let goalData = null;

  function load() {{
    try {{
      const raw = localStorage.getItem(KEY);
      return raw ? JSON.parse(raw) : null;
    }} catch (e) {{ return null; }}
  }}
  function save(data) {{
    try {{ localStorage.setItem(KEY, JSON.stringify(data)); }} catch (e) {{ /* best effort only */ }}
    if (goalDoc) goalDoc.set(data).catch(function () {{ /* best effort only */ }});
  }}

  function render() {{
    goalData = load();
    if (goalData && goalData.text) {{
      emptyEl.hidden = true;
      contentEl.hidden = false;
      textEl.textContent = goalData.text;
      if (goalData.progress) {{
        progressTextEl.textContent = goalData.progress;
        resultEl.hidden = false;
      }} else {{
        resultEl.hidden = true;
      }}
    }} else {{
      emptyEl.hidden = false;
      contentEl.hidden = true;
      inputEl.value = '';
    }}
  }}

  if (saveBtn) {{
    saveBtn.addEventListener('click', function () {{
      const text = inputEl.value.trim();
      if (!text) return;
      goalData = {{ text: text, progress: '', setAt: new Date().toISOString() }};
      save(goalData);
      render();
    }});
  }}
  if (editBtn) {{
    editBtn.addEventListener('click', function () {{
      emptyEl.hidden = false;
      contentEl.hidden = true;
      inputEl.value = (goalData && goalData.text) || '';
      inputEl.focus();
    }});
  }}
  if (progressBtn) {{
    progressBtn.addEventListener('click', async function () {{
      if (!goalData || !goalData.text) return;
      if (!sample) {{
        statusEl.hidden = false;
        statusEl.textContent = i18nText('goal_no_ai', 'AI progress checks need this page open as a Claude artifact.');
        return;
      }}
      progressBtn.disabled = true;
      statusEl.hidden = false;
      statusEl.textContent = i18nText('goal_generating', 'Checking your progress…');
      const prompt = 'You are this athlete\\'s coach. Their season goal, in their own words: "' + goalData.text + '".\\n\\n' +
        'Using their actual recent training and readiness data below, give an honest 3-5 sentence progress ' +
        'check: are they realistically on track, what real data supports that read, and one concrete thing ' +
        'to focus on next. Be direct — encouraging but not falsely reassuring if the data says otherwise.\\n\\n' +
        ATHLETE_CONTEXT;
      try {{
        const result = await sample(prompt, {{ modelTier: 'default' }});
        goalData.progress = (result && result.text) || '';
        goalData.progressAt = new Date().toISOString();
        save(goalData);
        statusEl.hidden = true;
        render();
      }} catch (e) {{
        const code = e && e.code;
        const copy = {{
          not_granted: "You'd need to allow this artifact to use Claude to check progress.",
          rate_limited: 'Too many requests at once — try again in a bit.',
        }};
        statusEl.textContent = (e && e.text) || copy[code] || i18nText('goal_error', "Couldn't check progress — try again.");
      }} finally {{
        progressBtn.disabled = false;
      }}
    }});
  }}

  (async function () {{
    try {{
      sample = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('sample') : null;
    }} catch (e) {{ sample = null; }}
    try {{
      db = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('db') : null;
    }} catch (e) {{ db = null; }}
    if (db) {{
      goalDoc = db.doc('goal/current');
      try {{
        const snap = await goalDoc.get();
        if (snap.exists) {{
          const data = snap.data();
          if (data) {{ try {{ localStorage.setItem(KEY, JSON.stringify(data)); }} catch (e) {{}} }}
        }}
      }} catch (e) {{ /* offline or unavailable — keep whatever localStorage already had */ }}
    }}
    render();
  }})();

  render();
}})();
(function () {{
  // Race history: every logged race result in one timeline, newest first —
  // reads the same race_results/<raceId> docs the race-debrief card writes,
  // just aggregated across every past race instead of only the latest one.
  const card = document.getElementById('race-history-card');
  if (!card) return;
  const listEl = document.getElementById('race-history-list');

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}

  let db = null;

  function loadLocalResult(raceId) {{
    try {{
      const raw = localStorage.getItem('dawnpatrol-raceresult-' + raceId);
      return raw ? JSON.parse(raw) : null;
    }} catch (e) {{ return null; }}
  }}

  async function refresh() {{
    const races = window.__dawnPatrolRaces ? window.__dawnPatrolRaces.list() : [];
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const past = races.filter(function (r) {{ return new Date(r.date + 'T00:00:00') < today; }})
      .sort(function (a, b) {{ return a.date < b.date ? 1 : (a.date > b.date ? -1 : 0); }});
    if (!past.length) {{
      card.hidden = true;
      return;
    }}
    card.hidden = false;

    let resultsById = {{}};
    if (db) {{
      try {{
        const snap = await db.collection('race_results').get();
        snap.docs.forEach(function (d) {{ resultsById[d.id] = d.data(); }});
      }} catch (e) {{ /* fall through to per-race local cache below */ }}
    }}

    listEl.innerHTML = '';
    past.forEach(function (race) {{
      const raceId = race.id || (race.name + race.date);
      const result = resultsById[raceId] || loadLocalResult(raceId);

      const row = document.createElement('div');
      row.className = 'injury-row' + (result && result.debrief ? ' resolved' : '');

      const dot = document.createElement('span');
      dot.className = 'injury-dot';
      dot.style.background = result && result.finishTime ? 'var(--accent)' : 'var(--text-muted)';

      const name = document.createElement('span');
      name.className = 'injury-part';
      name.textContent = race.name + (race.distance ? ' (' + race.distance + ')' : '');

      const meta = document.createElement('span');
      meta.className = 'injury-meta';
      const bits = [race.date];
      if (result && result.finishTime) bits.push(result.finishTime);
      if (result && result.feeling) bits.push(result.feeling + '/5');
      if (!result || (!result.finishTime && !result.feeling)) bits.push(i18nText('race_history_no_result', 'No result logged'));
      meta.textContent = bits.join(' · ');

      row.appendChild(dot);
      row.appendChild(name);
      row.appendChild(meta);
      listEl.appendChild(row);
    }});
  }}

  window.__dawnPatrolRenderRaceHistory = refresh;

  (async function () {{
    try {{
      db = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('db') : null;
    }} catch (e) {{ db = null; }}
    refresh();
  }})();
}})();
(function () {{
  // Home summary: a compact, computed-not-AI snapshot for anyone glancing
  // at Home — next race and taper status, this week's plan adherence if a
  // plan exists, and any unresolved injuries. Re-derives everything itself
  // (same convention as the rest of the app), rather than reading state
  // another feature's IIFE already computed.
  const card = document.getElementById('home-summary-card');
  if (!card) return;
  const listEl = document.getElementById('home-summary-list');

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}
  function isoDate(d) {{
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }}
  function todayIso() {{ return isoDate(new Date()); }}
  function mondayOf(iso) {{
    const d = new Date(iso + 'T00:00:00');
    const day = d.getDay();
    d.setDate(d.getDate() + (day === 0 ? -6 : 1 - day));
    return isoDate(d);
  }}
  function phaseWord(key) {{
    const fallback = {{ race: 'Race day', taper: 'Taper', build: 'Build', base: 'Base' }}[key];
    return i18nText('cal_phase_' + key, fallback);
  }}
  function racePhaseFromDaysOut(daysOut) {{
    if (daysOut <= 0) return 'race';
    if (daysOut <= 6) return 'taper';
    if (daysOut <= 21) return 'build';
    return 'base';
  }}

  function addRow(label, value) {{
    const li = document.createElement('li');
    const l = document.createElement('span');
    l.textContent = label;
    const v = document.createElement('span');
    v.textContent = value;
    li.appendChild(l);
    li.appendChild(v);
    listEl.appendChild(li);
  }}

  function loadPlanLocal(raceId) {{
    try {{
      const raw = localStorage.getItem('dawnpatrol-plan-' + raceId);
      return raw ? JSON.parse(raw) : null;
    }} catch (e) {{ return null; }}
  }}
  function unresolvedInjuryCount() {{
    try {{
      const raw = localStorage.getItem('dawnpatrol-injury-log');
      const entries = raw ? JSON.parse(raw) : [];
      return (Array.isArray(entries) ? entries : []).filter(function (e) {{ return e && !e.resolved; }}).length;
    }} catch (e) {{ return 0; }}
  }}

  function refresh() {{
    const races = window.__dawnPatrolRaces ? window.__dawnPatrolRaces.list() : [];
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const upcoming = races.filter(function (r) {{ return new Date(r.date + 'T00:00:00') >= today; }})
      .sort(function (a, b) {{ return a.date < b.date ? -1 : (a.date > b.date ? 1 : 0); }});
    const nextRace = upcoming[0] || null;

    listEl.innerHTML = '';
    let hasAnything = false;

    if (nextRace) {{
      hasAnything = true;
      const daysOut = Math.round((new Date(nextRace.date + 'T00:00:00') - today) / 86400000);
      const phase = racePhaseFromDaysOut(Math.max(0, daysOut));
      const raceTxt = nextRace.name + (nextRace.distance ? ' (' + nextRace.distance + ')' : '');
      const whenTxt = daysOut <= 0 ? i18nText('cal_phase_race', 'Race day') : (daysOut === 1 ? '1 day' : daysOut + ' days');
      addRow(raceTxt, whenTxt + (daysOut > 0 && phase === 'taper' ? ' · ' + phaseWord('taper') : ''));

      const raceId = nextRace.id || (nextRace.name + nextRace.date);
      const plan = loadPlanLocal(raceId);
      if (plan && plan.days) {{
        const weekStart = mondayOf(todayIso());
        const weekEnd = (function () {{ const d = new Date(weekStart + 'T00:00:00'); d.setDate(d.getDate() + 6); return isoDate(d); }})();
        const thisWeek = plan.days.filter(function (d) {{ return d.date >= weekStart && d.date <= weekEnd; }});
        const today2 = todayIso();
        const due = thisWeek.filter(function (d) {{ return d.type !== 'rest' && d.date <= today2; }});
        if (due.length) {{
          const done = due.filter(function (d) {{ return d.completed; }}).length;
          addRow(i18nText('home_summary_adherence', "This week's plan"), done + '/' + due.length);
        }}
      }}
    }}

    const injuries = unresolvedInjuryCount();
    if (injuries > 0) {{
      hasAnything = true;
      addRow(i18nText('home_summary_injuries', 'Unresolved injuries'), String(injuries));
    }}

    card.hidden = !hasAnything;
  }}

  window.__dawnPatrolRenderHomeSummary = refresh;
  refresh();
}})();
(function () {{
  // "Why am I tired": an on-demand AI explainer for today's readiness,
  // grounded in the same athlete briefing everything else here uses —
  // instead of reading four separate charts to piece it together.
  const card = document.getElementById('why-tired-card');
  if (!card) return;
  const emptyEl = document.getElementById('why-tired-empty');
  const contentEl = document.getElementById('why-tired-content');
  const askBtn = document.getElementById('why-tired-btn');
  const regenerateBtn = document.getElementById('why-tired-regenerate-btn');
  const statusEl = document.getElementById('why-tired-status');
  const textEl = document.getElementById('why-tired-text');
  const ATHLETE_CONTEXT = {athlete_context_js};

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}
  function isoDate(d) {{
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }}
  const todayIso = isoDate(new Date());
  function keyFor(iso) {{ return 'dawnpatrol-whytired-' + iso; }}

  let sample = null;
  let db = null;

  function loadLocal() {{
    try {{
      const raw = localStorage.getItem(keyFor(todayIso));
      return raw ? JSON.parse(raw) : null;
    }} catch (e) {{ return null; }}
  }}
  function saveLocal(text) {{
    try {{ localStorage.setItem(keyFor(todayIso), JSON.stringify({{ text: text, date: todayIso }})); }} catch (e) {{ /* best effort only */ }}
    if (db) db.doc('whytired/' + todayIso).set({{ text: text, date: todayIso }}).catch(function () {{ /* best effort only */ }});
  }}

  function showText(text) {{
    emptyEl.hidden = true;
    contentEl.hidden = false;
    textEl.textContent = text;
  }}

  async function ask() {{
    if (!sample) {{
      emptyEl.hidden = false;
      statusEl.hidden = false;
      statusEl.textContent = i18nText('why_tired_no_ai', 'This needs the page open as a Claude artifact.');
      return;
    }}
    askBtn.disabled = true;
    if (regenerateBtn) regenerateBtn.disabled = true;
    statusEl.hidden = false;
    statusEl.textContent = i18nText('why_tired_generating', 'Thinking it through…');
    statusEl.classList.add('ed-thinking');
    const prompt = 'You are this athlete\\'s coach. In 2-4 sentences, explain today\\'s training readiness/fatigue ' +
      'in plain language — what in the sleep, HRV, recent training load, and nutrition data below most likely ' +
      'explains how they feel today. Cite the specific real numbers that support your read. If the data doesn\\'t ' +
      'clearly point anywhere, say that honestly instead of guessing.\\n\\n' + ATHLETE_CONTEXT;
    try {{
      const result = await sample(prompt, {{ modelTier: 'default' }});
      const text = (result && result.text) || '';
      saveLocal(text);
      statusEl.hidden = true;
      showText(text);
    }} catch (e) {{
      const code = e && e.code;
      const copy = {{
        not_granted: "You'd need to allow this artifact to use Claude for this.",
        rate_limited: 'Too many requests at once — try again in a bit.',
      }};
      emptyEl.hidden = false;
      statusEl.textContent = (e && e.text) || copy[code] || i18nText('why_tired_error', "Couldn't get an answer — try again.");
    }} finally {{
      statusEl.classList.remove('ed-thinking');
      askBtn.disabled = false;
      if (regenerateBtn) regenerateBtn.disabled = false;
    }}
  }}

  if (askBtn) askBtn.addEventListener('click', ask);
  if (regenerateBtn) regenerateBtn.addEventListener('click', ask);

  (async function () {{
    try {{
      sample = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('sample') : null;
    }} catch (e) {{ sample = null; }}
    try {{
      db = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('db') : null;
    }} catch (e) {{ db = null; }}
    let loaded = null;
    if (db) {{
      try {{
        const snap = await db.doc('whytired/' + todayIso).get();
        if (snap.exists) loaded = snap.data();
      }} catch (e) {{ /* fall through to local cache */ }}
    }}
    if (!loaded) loaded = loadLocal();
    if (loaded && loaded.date === todayIso && loaded.text) {{
      saveLocal(loaded.text);
      showText(loaded.text);
    }}
  }})();
}})();
(function () {{
  // Recovery check-in: soreness/mood self-report, separate from Garmin's
  // objective readiness gauge on Home — the watch can't tell you your legs
  // feel heavy or motivation is low, only this can. One entry per day.
  const soreRow = document.getElementById('recovery-soreness-row');
  const moodRow = document.getElementById('recovery-mood-row');
  const noteInput = document.getElementById('recovery-note');
  const saveBtn = document.getElementById('recovery-save');
  const statusEl = document.getElementById('recovery-status');
  const soreStripEl = document.getElementById('recovery-soreness-trend-strip');
  const soreLabelsEl = document.getElementById('recovery-soreness-trend-labels');
  const moodStripEl = document.getElementById('recovery-mood-trend-strip');
  const moodLabelsEl = document.getElementById('recovery-mood-trend-labels');
  if (!soreRow && !soreStripEl) return;
  const STATUS_COLORS = {status_colors_json};

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}

  function isoDate(d) {{
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }}
  const todayIso = isoDate(new Date());
  function keyFor(iso) {{ return 'dawnpatrol-recovery-' + iso; }}
  // See the food log's identical comment: localStorage is the instant
  // local cache everything renders from, "db" (once it resolves) is the
  // durable store that survives this artifact being republished.
  let db = null;
  let recoveryCol = null;

  function load(iso) {{
    try {{
      const raw = localStorage.getItem(keyFor(iso));
      return raw ? JSON.parse(raw) : null;
    }} catch (e) {{ return null; }}
  }}
  function save(entry) {{
    try {{ localStorage.setItem(keyFor(todayIso), JSON.stringify(entry)); }} catch (e) {{ /* best effort only */ }}
    if (recoveryCol) {{
      recoveryCol.doc(todayIso).set(entry).catch(function () {{ /* best effort only */ }});
    }}
  }}

  let soreness = null;
  let mood = null;

  function applyScale(row, value) {{
    if (!row) return;
    Array.prototype.forEach.call(row.querySelectorAll('.scale-btn'), function (b) {{
      b.classList.toggle('active', Number(b.getAttribute('data-value')) === value);
    }});
  }}
  function wireScale(row, onSelect) {{
    if (!row) return;
    Array.prototype.forEach.call(row.querySelectorAll('.scale-btn'), function (btn) {{
      btn.addEventListener('click', function () {{ onSelect(Number(btn.getAttribute('data-value'))); }});
    }});
  }}
  wireScale(soreRow, function (v) {{ soreness = v; applyScale(soreRow, v); }});
  wireScale(moodRow, function (v) {{ mood = v; applyScale(moodRow, v); }});

  const existing = load(todayIso);
  if (existing) {{
    soreness = existing.soreness || null;
    mood = existing.mood || null;
    applyScale(soreRow, soreness);
    applyScale(moodRow, mood);
    if (noteInput) noteInput.value = existing.note || '';
  }}

  function renderTrendStrip(stripEl, labelsEl, field, goodHigh) {{
    if (!stripEl) return;
    stripEl.innerHTML = '';
    labelsEl.innerHTML = '';
    for (let i = 6; i >= 0; i--) {{
      const d = new Date();
      d.setDate(d.getDate() - i);
      const iso = isoDate(d);
      const entry = load(iso);
      const value = entry ? entry[field] : null;
      const bar = document.createElement('div');
      bar.className = 'season-bar';
      bar.tabIndex = 0;
      if (!value) {{
        bar.style.height = '4%';
        bar.style.background = 'var(--border)';
        const tip = iso + ': ' + i18nText('recovery_not_logged', 'not logged');
        bar.setAttribute('data-tip', tip);
        bar.setAttribute('aria-label', tip);
      }} else {{
        bar.style.height = Math.max(4, Math.min(100, (value / 5) * 100)) + '%';
        const good = goodHigh ? value >= 4 : value <= 2;
        const bad = goodHigh ? value <= 2 : value >= 4;
        bar.style.background = good ? STATUS_COLORS.good : (bad ? STATUS_COLORS.serious : STATUS_COLORS.warning);
        const tip = iso + ': ' + value + '/5';
        bar.setAttribute('data-tip', tip);
        bar.setAttribute('aria-label', tip);
      }}
      stripEl.appendChild(bar);
      const lbl = document.createElement('span');
      lbl.textContent = iso.slice(5).replace('-', '/');
      labelsEl.appendChild(lbl);
    }}
  }}

  function renderTrends() {{
    renderTrendStrip(soreStripEl, soreLabelsEl, 'soreness', false);
    renderTrendStrip(moodStripEl, moodLabelsEl, 'mood', true);
  }}

  if (saveBtn) {{
    saveBtn.addEventListener('click', function () {{
      save({{ soreness: soreness, mood: mood, note: (noteInput && noteInput.value.trim()) || '' }});
      if (statusEl) {{
        statusEl.textContent = i18nText('recovery_saved', 'Saved for today.');
        statusEl.hidden = false;
      }}
      renderTrends();
    }});
  }}

  (async function () {{
    try {{
      db = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('db') : null;
    }} catch (e) {{
      db = null;
    }}
    if (!db) return;
    recoveryCol = db.collection('recovery');
    try {{
      const snap = await recoveryCol.limit(60).get();
      snap.docs.forEach(function (doc) {{
        const data = doc.data();
        if (!data) return;
        try {{ localStorage.setItem(keyFor(doc.id), JSON.stringify(data)); }} catch (e) {{ /* best effort only */ }}
      }});
    }} catch (e) {{ /* offline or unavailable — keep whatever localStorage already had */ }}
    const reloaded = load(todayIso);
    if (reloaded) {{
      soreness = reloaded.soreness || null;
      mood = reloaded.mood || null;
      applyScale(soreRow, soreness);
      applyScale(moodRow, mood);
      if (noteInput) noteInput.value = reloaded.note || '';
    }}
    renderTrends();
  }})();

  renderTrends();
}})();
(function () {{
  // Injury / pain log: an append-only list (not per-day, since most days
  // have nothing to log) — a flat reverse-chron list reads better than a
  // daily grid for something this sparse.
  const partRow = document.getElementById('injury-part-row');
  const severityRow = document.getElementById('injury-severity-row');
  const noteInput = document.getElementById('injury-note');
  const logBtn = document.getElementById('injury-log-btn');
  const listEl = document.getElementById('injury-list');
  if (!listEl) return;
  const STATUS_COLORS = {status_colors_json};
  const BODY_PARTS = {body_parts_json};
  const KEY = 'dawnpatrol-injury-log';

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}
  function partLabel(key) {{
    const item = BODY_PARTS.find(function (p) {{ return p.key === key; }});
    return item ? i18nText(item.i18nKey, item.en) : key;
  }}

  function todayIso() {{
    const d = new Date();
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }}
  // See the food log's identical comment: localStorage is the instant
  // local cache everything renders from, "db" (once it resolves) is the
  // durable store that survives this artifact being republished.
  let db = null;
  let injuryDoc = null;

  function load() {{
    try {{
      const raw = localStorage.getItem(KEY);
      return raw ? JSON.parse(raw) : [];
    }} catch (e) {{ return []; }}
  }}
  function save(entries) {{
    try {{ localStorage.setItem(KEY, JSON.stringify(entries)); }} catch (e) {{ /* best effort only */ }}
    if (injuryDoc) {{
      injuryDoc.set({{ entries: entries }}).catch(function () {{ /* best effort only */ }});
    }}
    // The Home summary counts unresolved injuries but re-derives from
    // localStorage on its own schedule (page load / race changes) — nudge
    // it so logging or resolving one is reflected right away, not just on
    // the next unrelated refresh.
    if (typeof window.__dawnPatrolRenderHomeSummary === 'function') window.__dawnPatrolRenderHomeSummary();
  }}

  let selectedPart = null;
  let selectedSeverity = null;

  if (partRow) {{
    Array.prototype.forEach.call(partRow.querySelectorAll('.pill-select-btn'), function (btn) {{
      btn.addEventListener('click', function () {{
        selectedPart = btn.getAttribute('data-part');
        Array.prototype.forEach.call(partRow.querySelectorAll('.pill-select-btn'), function (b) {{
          b.classList.toggle('active', b === btn);
        }});
      }});
    }});
  }}
  if (severityRow) {{
    Array.prototype.forEach.call(severityRow.querySelectorAll('.scale-btn'), function (btn) {{
      btn.addEventListener('click', function () {{
        selectedSeverity = Number(btn.getAttribute('data-value'));
        Array.prototype.forEach.call(severityRow.querySelectorAll('.scale-btn'), function (b) {{
          b.classList.toggle('active', b === btn);
        }});
      }});
    }});
  }}

  function render() {{
    const entries = load();
    listEl.innerHTML = '';
    if (!entries.length) {{
      const p = document.createElement('p');
      p.className = 'nutrition-history-empty';
      p.textContent = i18nText('injury_empty', 'Nothing logged — good news.');
      listEl.appendChild(p);
      return;
    }}
    entries.slice().reverse().forEach(function (entry) {{
      const row = document.createElement('div');
      row.className = 'injury-row' + (entry.resolved ? ' resolved' : '');

      const dot = document.createElement('span');
      dot.className = 'injury-dot';
      dot.style.background = entry.severity >= 4 ? STATUS_COLORS.critical
        : (entry.severity === 3 ? STATUS_COLORS.serious : STATUS_COLORS.warning);

      const part = document.createElement('span');
      part.className = 'injury-part';
      part.textContent = partLabel(entry.part);

      const meta = document.createElement('span');
      meta.className = 'injury-meta';
      meta.textContent = entry.date + ' · ' + entry.severity + '/5' + (entry.note ? ' · ' + entry.note : '');

      const resolveBtn = document.createElement('button');
      resolveBtn.type = 'button';
      resolveBtn.className = 'injury-resolve-btn' + (entry.resolved ? ' is-resolved' : '');
      resolveBtn.textContent = entry.resolved
        ? i18nText('injury_resolved_label', 'Resolved')
        : i18nText('injury_mark_resolved', 'Mark resolved');
      resolveBtn.addEventListener('click', function () {{
        entry.resolved = !entry.resolved;
        save(entries);
        render();
      }});

      row.appendChild(dot);
      row.appendChild(part);
      row.appendChild(meta);
      row.appendChild(resolveBtn);
      listEl.appendChild(row);
    }});
  }}

  if (logBtn) {{
    logBtn.addEventListener('click', function () {{
      if (!selectedPart || !selectedSeverity) return;
      const entries = load();
      entries.push({{
        part: selectedPart,
        severity: selectedSeverity,
        note: (noteInput && noteInput.value.trim()) || '',
        date: todayIso(),
        resolved: false,
      }});
      save(entries);
      if (noteInput) noteInput.value = '';
      render();
    }});
  }}

  (async function () {{
    try {{
      db = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('db') : null;
    }} catch (e) {{
      db = null;
    }}
    if (!db) return;
    injuryDoc = db.doc('injury/log');
    try {{
      const snap = await injuryDoc.get();
      if (snap.exists) {{
        const data = snap.data();
        try {{ localStorage.setItem(KEY, JSON.stringify((data && data.entries) || [])); }} catch (e) {{ /* best effort only */ }}
      }}
    }} catch (e) {{ /* offline or unavailable — keep whatever localStorage already had */ }}
    render();
  }})();

  render();
}})();
(function () {{
  // ===== Undo bar =====
  // One shared "Removed X · Undo" bar for anything removed from a log.
  // window.__enduralUndo(label, restoreFn) shows it for 6 seconds; Undo runs
  // restoreFn, which puts the item back (screen and saved data alike).
  function tr(key, fallback) {{
    let lang = 'en';
    try {{ lang = localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{}}
    const entry = (window.__I18N || {{}})[key];
    return (entry && entry[lang]) || fallback;
  }}
  let bar = null, msgEl = null, btnEl = null, timer = null, current = null;
  function hide() {{
    clearTimeout(timer);
    current = null;
    if (bar) bar.classList.remove('is-shown');
  }}
  function ensureBar() {{
    if (bar) return;
      bar = document.createElement('div');
      bar.className = 'undo-bar';
      bar.setAttribute('role', 'status');
      bar.setAttribute('aria-live', 'polite');
      msgEl = document.createElement('span');
      msgEl.className = 'undo-msg';
      btnEl = document.createElement('button');
      btnEl.type = 'button';
      btnEl.className = 'undo-btn';
      btnEl.addEventListener('click', function () {{
        const fn = current;
        hide();
        if (typeof fn === 'function') fn();
      }});
      bar.appendChild(msgEl);
      bar.appendChild(btnEl);
      document.body.appendChild(bar);
  }}
  function reveal(ms) {{
    clearTimeout(timer);
    void bar.offsetWidth;
    bar.classList.add('is-shown');
    timer = setTimeout(hide, ms);
  }}
  function show(label, restore) {{
    ensureBar();
    msgEl.textContent = tr('undo_removed', 'Removed {{x}}').replace('{{x}}', label);
    btnEl.textContent = tr('undo_btn', 'Undo');
    btnEl.hidden = false;
    current = restore;
    reveal(6000);
  }}
  // A quiet note when a save to the dashboard fails (the change is still kept
  // on this device). Shown at most once a minute.
  let lastFailAt = 0;
  window.__enduralSaveFailed = function () {{
    const now = Date.now();
    if (now - lastFailAt < 60000) return;
    lastFailAt = now;
    ensureBar();
    msgEl.textContent = tr('save_failed', "Couldn't save to your dashboard. It's kept on this device for now.");
    btnEl.hidden = true;
    current = null;
    reveal(5000);
  }};
  show.dismiss = hide;
  show.removeLabel = function (label) {{ return tr('remove_item_aria', 'Remove {{x}}').replace('{{x}}', label); }};
  window.__enduralUndo = show;
}})();
(function () {{
  // Strength training log (Fitness page): Garmin/Strava only sync
  // swim/bike/run here, so strength work is tracked the same lightweight
  // way as everything else self-reported in this app — tap, store locally.
  const typeRow = document.getElementById('strength-type-row');
  const noteInput = document.getElementById('strength-note');
  const logBtn = document.getElementById('strength-log-btn');
  const todayListEl = document.getElementById('strength-today-list');
  const trendGridEl = document.getElementById('strength-trend-grid');
  if (!typeRow && !trendGridEl) return;
  const STRENGTH_TYPES = {strength_types_json};

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}
  function typeLabel(key) {{
    const item = STRENGTH_TYPES.find(function (s) {{ return s.key === key; }});
    return item ? i18nText(item.i18nKey, item.en) : key;
  }}

  function isoDate(d) {{
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }}
  const todayIso = isoDate(new Date());
  function keyFor(iso) {{ return 'dawnpatrol-strength-' + iso; }}
  // See the food log's identical comment: localStorage is the instant
  // local cache everything renders from, "db" (once it resolves) is the
  // durable store that survives this artifact being republished.
  let db = null;
  let strengthCol = null;

  function loadDay(iso) {{
    try {{
      const raw = localStorage.getItem(keyFor(iso));
      return raw ? JSON.parse(raw) : [];
    }} catch (e) {{ return []; }}
  }}
  function saveDay(iso, entries) {{
    try {{ localStorage.setItem(keyFor(iso), JSON.stringify(entries)); }} catch (e) {{ /* best effort only */ }}
    if (strengthCol) {{
      strengthCol.doc(iso).set({{ entries: entries }}).catch(function () {{ /* best effort only */ }});
    }}
  }}

  let selectedType = null;
  if (typeRow) {{
    Array.prototype.forEach.call(typeRow.querySelectorAll('.pill-select-btn'), function (btn) {{
      btn.addEventListener('click', function () {{
        selectedType = btn.getAttribute('data-type');
        Array.prototype.forEach.call(typeRow.querySelectorAll('.pill-select-btn'), function (b) {{
          b.classList.toggle('active', b === btn);
        }});
      }});
    }});
  }}

  function renderTodayList() {{
    if (!todayListEl) return;
    todayListEl.innerHTML = '';
    const entries = loadDay(todayIso);
    entries.forEach(function (entry, i) {{
      // The label is just a label; removing is its own small × button, with
      // a few seconds to undo (window.__enduralUndo).
      const label = typeLabel(entry.type) + (entry.note ? ' · ' + entry.note : '');
      const wrap = document.createElement('span');
      wrap.className = 'tag-with-del';
      const pill = document.createElement('span');
      pill.className = 'pill-select-btn active';
      pill.textContent = label;
      const del = document.createElement('button');
      del.type = 'button';
      del.className = 'tag-del';
      del.textContent = '×';
      del.setAttribute('aria-label', window.__enduralUndo ? window.__enduralUndo.removeLabel(label) : 'Remove ' + label);
      del.addEventListener('click', function () {{
        const removed = entries.splice(i, 1)[0];
        saveDay(todayIso, entries);
        renderTodayList();
        renderTrend();
        if (window.__enduralUndo) window.__enduralUndo(label, function () {{
          const now = loadDay(todayIso);
          now.splice(Math.min(i, now.length), 0, removed);
          saveDay(todayIso, now);
          renderTodayList();
          renderTrend();
        }});
      }});
      wrap.appendChild(pill);
      wrap.appendChild(del);
      todayListEl.appendChild(wrap);
    }});
  }}

  function renderTrend() {{
    if (!trendGridEl) return;
    trendGridEl.innerHTML = '';
    for (let i = 6; i >= 0; i--) {{
      const d = new Date();
      d.setDate(d.getDate() - i);
      const iso = isoDate(d);
      const entries = loadDay(iso);
      const col = document.createElement('div');
      col.className = 'meal-timing-day';
      col.tabIndex = 0;
      const tip = iso + ': ' + (entries.length
        ? entries.map(function (e) {{ return typeLabel(e.type); }}).join(', ')
        : i18nText('nutrition_trend_not_logged', 'not logged'));
      col.setAttribute('data-tip', tip);
      col.setAttribute('aria-label', tip);
      const dot = document.createElement('span');
      dot.className = 'meal-timing-dot' + (entries.length ? ' logged' : '');
      col.appendChild(dot);
      const lbl = document.createElement('span');
      lbl.className = 'meal-timing-day-label';
      lbl.textContent = iso.slice(5).replace('-', '/');
      col.appendChild(lbl);
      trendGridEl.appendChild(col);
    }}
  }}

  if (logBtn) {{
    logBtn.addEventListener('click', function () {{
      if (!selectedType) return;
      const entries = loadDay(todayIso);
      entries.push({{ type: selectedType, note: (noteInput && noteInput.value.trim()) || '' }});
      saveDay(todayIso, entries);
      if (noteInput) noteInput.value = '';
      renderTodayList();
      renderTrend();
    }});
  }}

  (async function () {{
    try {{
      db = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('db') : null;
    }} catch (e) {{
      db = null;
    }}
    if (!db) return;
    strengthCol = db.collection('strength');
    try {{
      const snap = await strengthCol.limit(60).get();
      snap.docs.forEach(function (doc) {{
        const data = doc.data();
        if (!data) return;
        try {{ localStorage.setItem(keyFor(doc.id), JSON.stringify(data.entries || [])); }} catch (e) {{ /* best effort only */ }}
      }});
    }} catch (e) {{ /* offline or unavailable — keep whatever localStorage already had */ }}
    renderTodayList();
    renderTrend();
  }})();

  renderTodayList();
  renderTrend();
}})();
(function () {{
  // Strength program (Fitness page): AI-generated (via "sample") strength
  // work appropriate to the current race phase and any logged injuries.
  // The log above tracks THAT a session happened; this is the only place
  // that says WHAT to actually do in one. Not tied to a specific race, so
  // it lives as a single db doc, same singleton pattern as the injury log
  // and the season goal.
  const card = document.getElementById('strength-routine-card');
  if (!card) return;
  const phaseLabelEl = document.getElementById('strength-routine-phase-label');
  const emptyEl = document.getElementById('strength-routine-empty');
  const contentEl = document.getElementById('strength-routine-content');
  const generateBtn = document.getElementById('strength-routine-generate-btn');
  const regenerateBtn = document.getElementById('strength-routine-regenerate-btn');
  const statusEl = document.getElementById('strength-routine-status');
  const status2El = document.getElementById('strength-routine-status-2');
  const focusEl = document.getElementById('strength-routine-focus');
  const sessionsEl = document.getElementById('strength-routine-sessions');
  const listEl = document.getElementById('strength-routine-list');
  const tieNoteEl = document.getElementById('strength-routine-tie-note');
  const ATHLETE_CONTEXT = {athlete_context_js};
  const STRENGTH_TYPES = {strength_types_json};
  const CATEGORY_COLORS = {{ full_body: '#d0577a', upper: '#f0a336', lower: '#1baf7a', core: '#9b8ff0', other: '#6b6f8a' }};

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}
  function categoryLabel(key) {{
    const item = STRENGTH_TYPES.find(function (s) {{ return s.key === key; }});
    return item ? i18nText(item.i18nKey, item.en) : key;
  }}
  function phaseWord(key) {{
    const fallback = {{ race: 'Race day', taper: 'Taper', build: 'Build', base: 'Base' }}[key];
    return i18nText('cal_phase_' + key, fallback);
  }}
  function racePhaseFromDaysOut(daysOut) {{
    if (daysOut <= 0) return 'race';
    if (daysOut <= 6) return 'taper';
    if (daysOut <= 21) return 'build';
    return 'base';
  }}
  function unresolvedInjurySummary() {{
    try {{
      const raw = localStorage.getItem('dawnpatrol-injury-log');
      const entries = raw ? JSON.parse(raw) : [];
      const open = (Array.isArray(entries) ? entries : []).filter(function (e) {{ return e && !e.resolved; }});
      if (!open.length) return '';
      return open.map(function (e) {{
        return e.part + ' (severity ' + e.severity + '/5' + (e.note ? ', ' + e.note : '') + ', logged ' + e.date + ')';
      }}).join('; ');
    }} catch (e) {{ return ''; }}
  }}
  function findUpcomingRace() {{
    const races = window.__dawnPatrolRaces ? window.__dawnPatrolRaces.list() : [];
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const upcoming = races.filter(function (r) {{ return new Date(r.date + 'T00:00:00') >= today; }})
      .sort(function (a, b) {{ return a.date < b.date ? -1 : (a.date > b.date ? 1 : 0); }});
    return upcoming[0] || null;
  }}

  const KEY = 'dawnpatrol-strength-routine';
  let sample = null;
  let db = null;
  let routineData = null;

  function loadLocal() {{
    try {{
      const raw = localStorage.getItem(KEY);
      return raw ? JSON.parse(raw) : null;
    }} catch (e) {{ return null; }}
  }}
  function persist() {{
    if (!routineData) return;
    try {{ localStorage.setItem(KEY, JSON.stringify(routineData)); }} catch (e) {{ /* best effort only */ }}
    if (db) db.doc('strength/routine').set(routineData).catch(function () {{ /* best effort only */ }});
  }}

  function currentPhase() {{
    const race = findUpcomingRace();
    if (!race) return 'base';
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const daysOut = Math.round((new Date(race.date + 'T00:00:00') - today) / 86400000);
    return racePhaseFromDaysOut(Math.max(0, daysOut));
  }}

  function renderRoutine() {{
    const phase = currentPhase();
    phaseLabelEl.textContent = phaseWord(phase);
    if (!routineData || !routineData.exercises || !routineData.exercises.length) {{
      emptyEl.hidden = false;
      contentEl.hidden = true;
      return;
    }}
    emptyEl.hidden = true;
    contentEl.hidden = false;
    focusEl.textContent = routineData.focus || '';
    sessionsEl.textContent = routineData.sessionsPerWeek
      ? (routineData.sessionsPerWeek + 'x/wk')
      : '';
    sessionsEl.hidden = !routineData.sessionsPerWeek;

    listEl.innerHTML = '';
    routineData.exercises.forEach(function (ex) {{
      const row = document.createElement('div');
      row.className = 'injury-row';

      const dot = document.createElement('span');
      dot.className = 'injury-dot';
      dot.style.background = CATEGORY_COLORS[ex.category] || CATEGORY_COLORS.other;

      const name = document.createElement('span');
      name.className = 'injury-part';
      name.textContent = ex.name;

      const meta = document.createElement('span');
      meta.className = 'injury-meta';
      meta.textContent = [categoryLabel(ex.category), ex.sets, ex.notes].filter(Boolean).join(' · ');

      row.appendChild(dot);
      row.appendChild(name);
      row.appendChild(meta);
      listEl.appendChild(row);
    }});

    tieNoteEl.textContent = routineData.note || '';
  }}

  async function generateRoutine() {{
    if (!sample) return;
    generateBtn.disabled = true;
    if (regenerateBtn) regenerateBtn.disabled = true;
    const statusTarget = contentEl.hidden ? statusEl : status2El;
    statusTarget.hidden = false;
    statusTarget.textContent = i18nText('strength_routine_generating', 'Building your routine…');
    const phase = currentPhase();
    const race = findUpcomingRace();
    const raceInfo = race
      ? (race.name + (race.distance ? ' (' + race.distance + ')' : '') + ' on ' + race.date)
      : 'no race currently scheduled';
    const injuries = unresolvedInjurySummary();
    const prompt = ATHLETE_CONTEXT + '\\n\\n' +
      'CURRENT RACE PHASE: ' + phase + ' (' + raceInfo + ').\\n\\n' +
      (injuries ? 'CURRENT UNRESOLVED INJURIES/PAIN (self-logged, not diagnosed): ' + injuries + '. Avoid or ' +
        'modify any exercise that would load the affected area — substitute something safer and say so in that ' +
        'exercise\\'s notes.\\n\\n' : '') +
      'Build this athlete a strength routine appropriate for the ' + phase + ' phase of endurance training ' +
      '(base = general strength/hypertrophy foundation; build = power and sport-specific strength at moderate ' +
      'volume; taper = light maintenance only, low volume and fatigue). It should complement their actual ' +
      'swim/bike/run training load above, not compete with it or add unnecessary fatigue.\\n\\n' +
      'Respond with ONLY a JSON object in exactly this shape, no other text: ' +
      '{{"focus": "one short phrase naming this routine\\'s emphasis for the current phase", ' +
      '"sessionsPerWeek": number from 1 to 3, ' +
      '"exercises": [{{"name": "exercise name", "category": "full_body|upper|lower|core|other", ' +
      '"sets": "e.g. 3x10", "notes": "short cue, or an injury-avoidance note if relevant"}}, ...] (6 to 10 entries), ' +
      '"note": "one sentence tying this routine to the current race phase and/or any injuries"}}.';
    try {{
      const result = await sample.json(prompt, {{ modelTier: 'default' }});
      const rawExercises = (result && Array.isArray(result.exercises)) ? result.exercises : null;
      if (!rawExercises || !rawExercises.length) throw new Error('bad shape');
      const validCategories = ['full_body', 'upper', 'lower', 'core', 'other'];
      const cleanExercises = rawExercises.slice(0, 12).map(function (ex) {{
        return {{
          name: (ex && ex.name && String(ex.name).slice(0, 60)) || 'Exercise',
          category: (ex && validCategories.indexOf(ex.category) !== -1) ? ex.category : 'other',
          sets: (ex && ex.sets && String(ex.sets).slice(0, 30)) || '',
          notes: (ex && ex.notes && String(ex.notes).slice(0, 160)) || '',
        }};
      }});
      routineData = {{
        phase: phase,
        focus: (result.focus && String(result.focus).slice(0, 120)) || '',
        sessionsPerWeek: Math.max(0, Math.min(7, Math.round(Number(result.sessionsPerWeek) || 0))),
        exercises: cleanExercises,
        note: (result.note && String(result.note).slice(0, 300)) || '',
        generatedAt: new Date().toISOString(),
      }};
      persist();
      statusTarget.hidden = true;
      renderRoutine();
    }} catch (e) {{
      const code = e && e.code;
      const copy = {{
        not_granted: "You'd need to allow this artifact to use Claude to build a routine.",
        rate_limited: 'Too many requests at once — try again in a bit.',
      }};
      statusTarget.textContent = (e && e.text) || copy[code] || i18nText('strength_routine_error', "Couldn't build a routine — try again.");
    }} finally {{
      generateBtn.disabled = false;
      if (regenerateBtn) regenerateBtn.disabled = false;
    }}
  }}

  if (generateBtn) generateBtn.addEventListener('click', generateRoutine);
  if (regenerateBtn) {{
    regenerateBtn.addEventListener('click', function () {{
      const msg = i18nText('strength_routine_regenerate_confirm', 'Regenerate the strength routine? This replaces the current one.');
      if (!window.confirm(msg)) return;
      generateRoutine();
    }});
  }}

  window.__dawnPatrolRenderStrengthRoutine = renderRoutine;

  (async function () {{
    try {{
      sample = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('sample') : null;
    }} catch (e) {{ sample = null; }}
    try {{
      db = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('db') : null;
    }} catch (e) {{ db = null; }}
    let loaded = null;
    if (db) {{
      try {{
        const snap = await db.doc('strength/routine').get();
        if (snap.exists) loaded = snap.data();
      }} catch (e) {{ /* fall through to local cache */ }}
    }}
    if (!loaded) loaded = loadLocal();
    if (loaded) {{
      routineData = loaded;
      try {{ localStorage.setItem(KEY, JSON.stringify(loaded)); }} catch (e) {{}}
    }}
    renderRoutine();
  }})();
}})();
(function () {{
  // Gear tracker (Fitness page): cumulative km since a gear item was
  // registered, summed from real synced activity distance — nothing here
  // is self-reported except the item's name, type and start date. Items
  // live in a single db doc (same singleton pattern as the injury log).
  const card = document.getElementById('gear-tracker-card');
  if (!card) return;
  const typeRow = document.getElementById('gear-type-row');
  const nameInput = document.getElementById('gear-name');
  const startInput = document.getElementById('gear-start-date');
  const addBtn = document.getElementById('gear-add-btn');
  const addStatusEl = document.getElementById('gear-add-status');
  const listEl = document.getElementById('gear-list');
  const GEAR_TYPES = {gear_types_json};
  const GEAR_ACTIVITIES = {gear_activities_json};

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}
  function typeInfo(key) {{ return GEAR_TYPES.find(function (g) {{ return g.key === key; }}) || GEAR_TYPES[0]; }}
  function typeLabel(key) {{
    const t = typeInfo(key);
    return i18nText(t.i18nKey, t.en);
  }}
  function isoDate(d) {{
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }}
  function kmSince(sport, sinceIso) {{
    return GEAR_ACTIVITIES.reduce(function (sum, a) {{
      return (a.sport === sport && a.date >= sinceIso) ? sum + a.km : sum;
    }}, 0);
  }}

  const KEY = 'dawnpatrol-gear-items';
  let db = null;
  let selectedType = GEAR_TYPES[0] ? GEAR_TYPES[0].key : null;

  Array.prototype.forEach.call(typeRow ? typeRow.querySelectorAll('.pill-select-btn') : [], function (btn) {{
    btn.addEventListener('click', function () {{
      selectedType = btn.getAttribute('data-gear-type');
      Array.prototype.forEach.call(typeRow.querySelectorAll('.pill-select-btn'), function (b) {{
        b.classList.toggle('active', b === btn);
      }});
    }});
  }});
  if (typeRow) {{
    const first = typeRow.querySelector('.pill-select-btn');
    if (first) first.classList.add('active');
  }}

  function load() {{
    try {{
      const raw = localStorage.getItem(KEY);
      const items = raw ? JSON.parse(raw) : [];
      return Array.isArray(items) ? items : [];
    }} catch (e) {{ return []; }}
  }}
  function save(items) {{
    try {{ localStorage.setItem(KEY, JSON.stringify(items)); }} catch (e) {{ /* best effort only */ }}
    if (db) db.doc('gear/items').set({{ items: items }}).catch(function () {{ /* best effort only */ }});
  }}

  function render() {{
    const items = load();
    listEl.innerHTML = '';
    if (!items.length) {{
      const p = document.createElement('p');
      p.className = 'muted';
      p.style.fontSize = '12px';
      p.textContent = i18nText('gear_empty', 'No gear tracked yet.');
      listEl.appendChild(p);
      return;
    }}
    items.forEach(function (item, idx) {{
      const info = typeInfo(item.type);
      const km = Math.round(kmSince(info.sport, item.startDate) * 10) / 10;
      const status = km >= info.redKm ? 'critical' : (km >= info.yellowKm ? 'warning' : 'good');
      const colors = {{ good: '{STATUS["good"]}', warning: '{STATUS["warning"]}', critical: '{STATUS["critical"]}' }};

      const row = document.createElement('div');
      row.className = 'injury-row';

      const dot = document.createElement('span');
      dot.className = 'injury-dot';
      dot.style.background = colors[status];

      const name = document.createElement('span');
      name.className = 'injury-part';
      name.textContent = item.name || typeLabel(item.type);

      const meta = document.createElement('span');
      meta.className = 'injury-meta';
      const statusTxt = status === 'critical'
        ? i18nText('gear_replace_now', 'replace soon')
        : (status === 'warning' ? i18nText('gear_replace_watch', 'watch it') : '');
      meta.textContent = typeLabel(item.type) + ' · ' + km + i18nText('gear_km_suffix', 'km') + (statusTxt ? ' · ' + statusTxt : '');

      const removeBtn = document.createElement('button');
      removeBtn.type = 'button';
      removeBtn.className = 'injury-resolve-btn';
      removeBtn.textContent = i18nText('gear_remove', 'Remove');
      removeBtn.addEventListener('click', function () {{
        const items2 = load();
        items2.splice(idx, 1);
        save(items2);
        render();
      }});

      row.appendChild(dot);
      row.appendChild(name);
      row.appendChild(meta);
      row.appendChild(removeBtn);
      listEl.appendChild(row);
    }});
  }}

  if (addBtn) {{
    addBtn.addEventListener('click', function () {{
      const name = nameInput.value.trim();
      const startDate = startInput.value;
      if (!name || !/^\\d{{4}}-\\d{{2}}-\\d{{2}}$/.test(startDate || '')) {{
        addStatusEl.hidden = false;
        addStatusEl.textContent = i18nText('gear_add_error', 'Give it a name and a start date.');
        return;
      }}
      addStatusEl.hidden = true;
      const items = load();
      items.push({{ name: name.slice(0, 60), type: selectedType, startDate: startDate }});
      save(items);
      nameInput.value = '';
      startInput.value = '';
      render();
    }});
  }}

  (async function () {{
    try {{
      db = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('db') : null;
    }} catch (e) {{ db = null; }}
    if (!db) return;
    try {{
      const snap = await db.doc('gear/items').get();
      if (snap.exists) {{
        const data = snap.data();
        try {{ localStorage.setItem(KEY, JSON.stringify((data && data.items) || [])); }} catch (e) {{}}
      }}
    }} catch (e) {{ /* offline or unavailable — keep whatever localStorage already had */ }}
    render();
  }})();

  render();
}})();
(function () {{
  // Quick-add food log: tap a food, it adds rough carb/protein grams to a
  // running total for today. Keyed by date in localStorage so it resets on
  // its own each day — no explicit "new day" step, no cross-device sync.
  // The top row is whichever foods this athlete actually taps most recently
  // (a separate, longer-lived localStorage key, not the daily log) — foods
  // never tapped stay tucked in the "More foods" box below instead of
  // crowding the row everyone has to scan past.
  const root = document.getElementById('food-log');
  if (!root) return;
  const FOOD_ITEMS = {food_items_json};
  const NUTRITION_DAY_BUNDLES = {nutrition_day_bundles_json};
  const ENERGY = {energy_json};
  const MAX_RECENT = 6;
  const RECENT_KEY = 'dawnpatrol-recent-foods';
  const recentRow = document.getElementById('food-chips-recent');
  const moreRow = document.getElementById('food-chips-more');
  const moreToggle = document.getElementById('food-more-toggle');
  const listEl = document.getElementById('food-log-list');
  const carbsTotalEl = document.getElementById('food-carbs-total');
  const proteinTotalEl = document.getElementById('food-protein-total');
  const carbsFillEl = document.getElementById('food-carbs-fill');
  const proteinFillEl = document.getElementById('food-protein-fill');
  const calTotalEl = document.getElementById('food-cal-total');
  const kbEl = document.getElementById('kcal-budget');
  const kbLeftEl = document.getElementById('kb-left');
  const kbLeftLabelEl = document.getElementById('kb-left-label');
  const kbFillEl = document.getElementById('kb-fill');
  const kbBudgetEl = document.getElementById('kb-budget');
  const kbSrcEl = document.getElementById('kb-src');
  const fiberTotalEl = document.getElementById('food-fiber-total');
  const fiberFillEl = document.getElementById('food-fiber-fill');
  const calciumTotalEl = document.getElementById('food-calcium-total');
  const calciumFillEl = document.getElementById('food-calcium-fill');
  const ironTotalEl = document.getElementById('food-iron-total');
  const ironFillEl = document.getElementById('food-iron-fill');
  const vitdTotalEl = document.getElementById('food-vitd-total');
  const vitdFillEl = document.getElementById('food-vitd-fill');
  const resetBtn = document.getElementById('food-log-reset');
  const suggestEl = document.getElementById('food-suggest');
  const suggestChipsEl = document.getElementById('food-suggest-chips');
  const waterTotalEl = document.getElementById('water-total');
  const waterFillEl = document.getElementById('water-fill');
  const waterButtons = root.querySelectorAll('.water-btn');
  const dateSelect = document.getElementById('food-log-date');
  // Today's targets start from the server-rendered attributes (unchanged
  // from before this feature existed); switching to a past day below
  // swaps these out for that day's own real target bundle instead.
  const todayCarbTarget = Number(root.getAttribute('data-carb-target')) || null;
  const todayProteinTarget = Number(root.getAttribute('data-protein-target')) || null;
  const todayWaterTarget = Number(root.getAttribute('data-water-target')) || null;
  const todayBurnedKcal = Number(root.getAttribute('data-burned-kcal')) || null;
  // Flat adolescent RDA targets — same every day, not swapped per backfilled
  // date like the training-driven carb/protein/water targets above.
  const fiberTarget = Number(root.getAttribute('data-fiber-target')) || null;
  const calciumTarget = Number(root.getAttribute('data-calcium-target')) || null;
  const ironTarget = Number(root.getAttribute('data-iron-target')) || null;
  const vitdTarget = Number(root.getAttribute('data-vitd-target')) || null;
  let carbTarget = todayCarbTarget;
  let proteinTarget = todayProteinTarget;
  let waterTarget = todayWaterTarget;
  let burnedKcal = todayBurnedKcal;

  function isoDate(d) {{
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }}
  function isoToday() {{ return isoDate(new Date()); }}
  function isoDaysAgo(n) {{
    const d = new Date();
    d.setDate(d.getDate() - n);
    return isoDate(d);
  }}
  function keyFor(iso) {{ return 'dawnpatrol-foodlog-' + iso; }}
  function dateLabel(iso) {{
    if (iso === todayIso) return i18nText('date_today', 'Today');
    if (iso === isoDaysAgo(1)) return i18nText('date_yesterday', 'Yesterday');
    try {{
      return new Date(iso + 'T00:00:00').toLocaleDateString(undefined, {{ month: 'short', day: 'numeric' }});
    }} catch (e) {{ return iso; }}
  }}
  // Real per-day target bands for the last two synced weeks — lets a
  // backfilled entry compare against that day's own training-driven
  // targets instead of today's, same as the trend chart above.
  const dayTargetsByDate = {{}};
  NUTRITION_DAY_BUNDLES.forEach(function (b) {{
    dayTargetsByDate[b.date] = {{
      carbTarget: (typeof b.carb_hi === 'number') ? b.carb_hi : null,
      proteinTarget: (typeof b.protein_hi === 'number') ? b.protein_hi : null,
      waterTarget: (typeof b.water_target === 'number') ? b.water_target : null,
      burnedKcal: (typeof b.burned_kcal === 'number') ? b.burned_kcal : null,
    }};
  }});
  const todayIso = isoToday();
  let activeDate = todayIso;

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}

  // Meal slot from the clock is just the starting guess — the pill row
  // below lets a tap override it, which matters most when backfilling a
  // past day (the clock right now says nothing about when yesterday's
  // lunch happened).
  function mealSlot(d) {{
    const h = (d || new Date()).getHours();
    if (h < 10) return 'breakfast';
    if (h < 14) return 'lunch';
    if (h < 18) return 'snack';
    if (h < 21) return 'dinner';
    return 'late_night';
  }}
  function mealLabel(slot) {{
    const fallback = {{ breakfast: 'Breakfast', lunch: 'Lunch', snack: 'Snack', dinner: 'Dinner', late_night: 'Late night' }}[slot];
    return i18nText('meal_' + slot, fallback || slot);
  }}

  const mealRow = document.getElementById('food-meal-row');
  const mealButtons = mealRow ? Array.from(mealRow.querySelectorAll('.pill-select-btn')) : [];
  let selectedMeal = mealSlot();
  function renderMealButtons() {{
    mealButtons.forEach(function (btn) {{
      btn.classList.toggle('active', btn.getAttribute('data-meal') === selectedMeal);
    }});
  }}
  mealButtons.forEach(function (btn) {{
    btn.addEventListener('click', function () {{
      selectedMeal = btn.getAttribute('data-meal');
      renderMealButtons();
      if (typeof window.__dawnPatrolPhotoMealChanged === 'function') window.__dawnPatrolPhotoMealChanged();
    }});
  }});
  renderMealButtons();

  let STORAGE_KEY = keyFor(activeDate);
  // localStorage alone doesn't reliably survive this artifact being
  // republished (a viewer's whole point is to always be on the latest
  // version) — it stays as the instant local cache everything renders
  // from, but once the "db" capability resolves it becomes the durable
  // backing store: every save also writes through to it, and a one-time
  // hydration pass below pulls it back down into localStorage on load,
  // so a day logged before an update was pushed is still there after.
  let db = null;
  let nutritionCol = null;

  function load() {{
    try {{
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return {{ entries: [], water: 0 }};
      const parsed = JSON.parse(raw);
      // Array is the pre-water storage shape (a plain list of entries) —
      // read it as water: 0 rather than losing that day's log.
      if (Array.isArray(parsed)) return {{ entries: parsed, water: 0 }};
      return {{ entries: parsed.entries || [], water: parsed.water || 0 }};
    }} catch (e) {{ return {{ entries: [], water: 0 }}; }}
  }}
  // The Project page reads and writes these same per-day logs; tell it
  // whenever this page saves, and pick up its changes below.
  let justAdded = false;
  function announce(extra) {{
    window.dispatchEvent(new CustomEvent('endural:foodlog', {{ detail: Object.assign({{ date: activeDate, source: 'fuel' }}, extra || {{}}) }}));
  }}
  function save() {{
    try {{ localStorage.setItem(STORAGE_KEY, JSON.stringify({{ entries: entries, water: water }})); }} catch (e) {{ /* best effort only */ }}
    if (nutritionCol) {{
      nutritionCol.doc(activeDate).set({{ entries: entries, water: water }}).catch(function () {{
        if (window.__enduralSaveFailed) window.__enduralSaveFailed();
      }});
    }}
    announce({{ added: justAdded }});
    justAdded = false;
  }}
  window.addEventListener('endural:foodlog', function (ev) {{
    const d = ev.detail || {{}};
    if (d.source === 'fuel' || d.date !== activeDate) return;
    const reloaded = load();
    entries = reloaded.entries;
    water = reloaded.water;
    render();
  }});

  function loadRecent() {{
    try {{
      const raw = localStorage.getItem(RECENT_KEY);
      if (raw) {{
        const keys = JSON.parse(raw).filter(function (k) {{
          return String(k).indexOf('pj:') === 0 || FOOD_ITEMS.some(function (f) {{ return f.key === k; }});
        }});
        if (keys.length) return keys.slice(0, MAX_RECENT);
      }}
    }} catch (e) {{ /* fall through to the default row below */ }}
    return FOOD_ITEMS.slice(0, MAX_RECENT).map(function (f) {{ return f.key; }});
  }}
  function saveRecent(keys) {{
    try {{ localStorage.setItem(RECENT_KEY, JSON.stringify(keys)); }} catch (e) {{ /* best effort only */ }}
  }}

  const loaded = load();
  let entries = loaded.entries;
  let water = loaded.water;
  let recentKeys = loadRecent();

  function updateToggleText() {{
    const hidden = moreRow.hidden;
    moreToggle.textContent = hidden ? i18nText('food_more_show', 'More foods ▾') : i18nText('food_more_hide', 'Fewer foods ▴');
    moreToggle.setAttribute('aria-expanded', String(!hidden));
  }}

  function makeChip(item) {{
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'food-chip';
    btn.setAttribute('data-key', item.key);
    const label = document.createElement('span');
    label.textContent = item.project ? item.label : i18nText(item.i18nKey, item.en);
    const macro = document.createElement('span');
    macro.className = 'food-chip-macro';
    macro.textContent = Math.round(item.carbs) + 'c / ' + Math.round(item.protein) + 'p';
    btn.appendChild(label);
    btn.appendChild(macro);
    btn.addEventListener('click', function () {{ logFood(item); }});
    return btn;
  }}

  // The athlete's own Project food list (only foods with a 衛福部 database
  // or product-label source) replaces the generic quick-add foods: those
  // move into "More foods". Read from the Project page's local copy, so a
  // copy of this dashboard without the Project page keeps the generic list.
  const MAX_OWN_CHIPS = 12;
  function projectFoods() {{
    let list = null;
    try {{ list = JSON.parse(localStorage.getItem('endural-project-foods') || 'null'); }} catch (e) {{ list = null; }}
    return (Array.isArray(list) ? list : []).filter(function (f) {{
      return f && f.name && (f.source === 'mohw' || f.source === 'label');
    }}).map(function (f) {{
      return {{
        key: 'pj:' + f.id, project: true, foodId: f.id, name: String(f.name),
        label: String(f.name) + (f.serving ? ' (' + f.serving + ')' : ''),
        carbs: Number(f.carbs) || 0, protein: Number(f.protein) || 0, cal: Number(f.kcal) || 0,
        fiber: 0, calcium: 0, iron: 0, vitd: 0,
      }};
    }});
  }}
  const chipsTitle = document.getElementById('food-chips-title');
  function renderChips() {{
    const own = projectFoods();
    recentRow.innerHTML = '';
    moreRow.innerHTML = '';
    if (own.length) {{
      // most recently tapped first, then the order of the Project list
      const rank = function (it) {{ const i = recentKeys.indexOf(it.key); return i === -1 ? 999 : i; }};
      const sorted = own.map(function (it, i) {{ return {{ it: it, i: i }}; }})
        .sort(function (a, b) {{ return (rank(a.it) - rank(b.it)) || (a.i - b.i); }})
        .map(function (x) {{ return x.it; }});
      sorted.slice(0, MAX_OWN_CHIPS).forEach(function (item) {{ recentRow.appendChild(makeChip(item)); }});
      sorted.slice(MAX_OWN_CHIPS).concat(FOOD_ITEMS).forEach(function (item) {{ moreRow.appendChild(makeChip(item)); }});
    }} else {{
      recentKeys.forEach(function (key) {{
        const item = FOOD_ITEMS.find(function (f) {{ return f.key === key; }});
        if (item) recentRow.appendChild(makeChip(item));
      }});
      if (!recentRow.children.length) FOOD_ITEMS.slice(0, MAX_RECENT).forEach(function (item) {{ recentRow.appendChild(makeChip(item)); }});
      FOOD_ITEMS.filter(function (f) {{ return !recentRow.querySelector('[data-key="' + f.key + '"]'); }})
        .forEach(function (item) {{ moreRow.appendChild(makeChip(item)); }});
    }}
    if (chipsTitle) chipsTitle.hidden = !own.length;
    updateToggleText();
  }}
  window.__dawnPatrolRenderFoodChips = renderChips;
  window.__dawnPatrolRenderFoodLog = function () {{
    if (dateSelect) Array.from(dateSelect.options).forEach(function (o) {{ o.textContent = dateLabel(o.value); }});
    render();
  }};

  function bumpRecent(key) {{
    recentKeys = [key].concat(recentKeys.filter(function (k) {{ return k !== key; }})).slice(0, MAX_RECENT);
    saveRecent(recentKeys);
  }}

  // "Recently added": this athlete's own foods from the last two weeks of
  // logs (photo, typed, Project list or chip), newest first, plus foods just
  // added to the Project food list. One tap logs the same food again, with
  // the same numbers, into the selected day and meal.
  const recentAddedEl = document.getElementById('food-recent-added');
  const recentAddedList = document.getElementById('food-recent-added-list');
  const recentMoreBtn = document.getElementById('food-recent-more');
  const RECENT_ADDED_SHOWN = 8, RECENT_ADDED_MAX = 40, RECENT_ADDED_DAYS = 30;
  let recentExpanded = false, recentQuery = '';
  const recentSearch = document.getElementById('food-recent-search');
  const recentNoMatch = document.getElementById('food-recent-nomatch');
  function recentAddedItems(maxItems, days) {{
    maxItems = maxItems || RECENT_ADDED_MAX;
    days = days || RECENT_ADDED_DAYS;
    const pool = [];
    for (let i = 0; i < days; i++) {{
      const iso = isoDaysAgo(i);
      let log = null;
      try {{ const raw = localStorage.getItem(keyFor(iso)); if (raw) log = JSON.parse(raw); }} catch (e) {{ log = null; }}
      const list = Array.isArray(log) ? log : ((log && log.entries) || []);
      list.forEach(function (e, idx) {{
        if (!e || !e.label) return;
        // no clock time (backfilled): count it as the very start of that day
        const when = Number(e.t) || (new Date(iso + 'T00:00:00').getTime() + idx);
        pool.push({{ when: when, key: e.i18nKey || String(e.label).trim().toLowerCase(), e: e }});
      }});
    }}
    try {{
      const pf = JSON.parse(localStorage.getItem('endural-project-foods') || 'null');
      (Array.isArray(pf) ? pf : []).forEach(function (f) {{
        const ts = parseInt(String((f && f.id) || '').slice(0, -5), 36);
        if (!f || !f.name || !isFinite(ts) || ts < Date.now() - days * 864e5) return;
        const label = f.name + (f.serving ? ' (' + f.serving + ')' : '');
        pool.push({{ when: ts, key: label.trim().toLowerCase(), e: {{
          label: label, carbs: Number(f.carbs) || 0, protein: Number(f.protein) || 0, cal: Number(f.kcal) || 0,
          fiber: 0, calcium: 0, iron: 0, vitd: 0, source: 'project', foodId: f.id }} }});
      }});
    }} catch (e) {{ /* no project list here */ }}
    pool.sort(function (a, b) {{ return b.when - a.when; }});
    const seen = {{}}, out = [];
    for (let i = 0; i < pool.length && out.length < maxItems; i++) {{
      if (seen[pool[i].key]) continue;
      seen[pool[i].key] = true;
      out.push(Object.assign({{}}, pool[i].e, {{ _rk: pool[i].key }}));
    }}
    return out;
  }}
  function logAgain(src) {{
    const e = {{
      label: src.label, carbs: Number(src.carbs) || 0, protein: Number(src.protein) || 0, cal: Number(src.cal) || 0,
      fiber: Number(src.fiber) || 0, calcium: Number(src.calcium) || 0, iron: Number(src.iron) || 0, vitd: Number(src.vitd) || 0,
      meal: selectedMeal,
    }};
    ['i18nKey', 'source', 'foodId', 'portion', 'typed'].forEach(function (k) {{ if (src[k] !== undefined) e[k] = src[k]; }});
    entries.push(stamp(e));
    save();
    render();
    try {{ recentAddedList.scrollTo({{ left: 0, behavior: 'smooth' }}); }} catch (e) {{ recentAddedList.scrollLeft = 0; }}
    let again = null;
    Array.prototype.forEach.call(recentAddedList.querySelectorAll('.ra-item'), function (b) {{
      if (!again && b.getAttribute('data-rk') === src._rk) again = b;
    }});
    again = again || recentAddedList.querySelectorAll('.ra-item')[0];
    if (again) {{
      again.classList.add('done');
      const nm = again.querySelector('.ra-name');
      const was = nm.textContent;
      nm.textContent = i18nText('food_recent_done', 'Added ✓');
      setTimeout(function () {{ again.classList.remove('done'); nm.textContent = was; }}, 1100);
    }}
  }}
  function renderRecentAdded() {{
    if (!recentAddedEl || !recentAddedList) return;
    const q = recentQuery.trim().toLowerCase();
    let all, items, extra;
    if (q) {{
      // Search looks back further than the row (60 days of logs).
      all = recentAddedItems(500, 60).filter(function (it) {{
        const shown = it.i18nKey ? i18nText(it.i18nKey, it.label) : it.label;
        return String(shown).toLowerCase().indexOf(q) !== -1 || String(it.label).toLowerCase().indexOf(q) !== -1;
      }});
      items = all.slice(0, RECENT_ADDED_MAX);
      extra = 0;
    }} else {{
      all = recentAddedItems();
      extra = Math.max(0, all.length - RECENT_ADDED_SHOWN);
      if (!extra) recentExpanded = false;
      items = recentExpanded ? all : all.slice(0, RECENT_ADDED_SHOWN);
    }}
    if (recentNoMatch) {{
      recentNoMatch.hidden = !(q && !items.length);
      recentNoMatch.textContent = q && !items.length ? i18nText('food_recent_nomatch', 'No foods match “{{q}}”.').replace('{{q}}', recentQuery.trim()) : '';
    }}
    recentAddedList.innerHTML = '';
    recentAddedList.classList.toggle('expanded', recentExpanded || !!q);
    if (recentMoreBtn) {{
      recentMoreBtn.hidden = !extra;
      recentMoreBtn.textContent = recentExpanded ? i18nText('food_recent_less', 'Show fewer ▴')
        : i18nText('food_recent_more', 'Show more ({{n}}) ▾').replace('{{n}}', extra);
      recentMoreBtn.setAttribute('aria-expanded', String(recentExpanded));
    }}
    items.forEach(function (it) {{
      const label = it.i18nKey ? i18nText(it.i18nKey, it.label) : it.label;
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'ra-item';
      b.setAttribute('aria-label', i18nText('food_recent_aria', 'Log again') + ': ' + label);
      const nm = document.createElement('span'); nm.className = 'ra-name'; nm.textContent = label;
      const mc = document.createElement('span'); mc.className = 'ra-macro';
      mc.textContent = Math.round(Number(it.carbs) || 0) + 'c / ' + Math.round(Number(it.protein) || 0) + 'p · ' + Math.round(Number(it.cal) || 0) + ' kcal';
      const pl = document.createElement('span'); pl.className = 'ra-plus'; pl.setAttribute('aria-hidden', 'true'); pl.textContent = '+';
      b.appendChild(nm); b.appendChild(mc); b.appendChild(pl);
      b.setAttribute('data-rk', it._rk || '');
      b.addEventListener('click', function () {{ logAgain(it); }});
      recentAddedList.appendChild(b);
    }});
    recentAddedEl.hidden = !items.length && !q;
  }}
  if (recentSearch) recentSearch.addEventListener('input', function () {{ recentQuery = recentSearch.value; renderRecentAdded(); }});
  window.addEventListener('endural:projectfoods', function () {{ renderRecentAdded(); renderChips(); }});
  if (recentMoreBtn) recentMoreBtn.addEventListener('click', function () {{
    recentExpanded = !recentExpanded;
    renderRecentAdded();
    if (!recentExpanded) recentAddedEl.scrollIntoView({{ block: 'nearest', behavior: 'smooth' }});
  }});

  // Which macro is RELATIVELY more behind (remaining as a fraction of the
  // whole day's target), not which food covers the biggest raw fraction of
  // the remaining gap — that first version kept recommending pure-protein
  // items even when carbs was the far bigger gap, because no single food's
  // carb count is ever a large slice of a 200g+ daily carb target, while a
  // protein-heavy item can look like it covers a big chunk of a much
  // smaller protein target. Comparing against each macro's own target
  // fixes that: if both are still meaningfully short, suggest one
  // carb-forward and one protein-forward food (a real combo, like rice +
  // chicken); if only one is behind, suggest just that one.
  function suggestFoods(remCarbs, remProtein) {{
    if (remCarbs === null || remProtein === null || !carbTarget || !proteinTarget) return [];
    const carbRatio = Math.max(0, remCarbs) / carbTarget;
    const proteinRatio = Math.max(0, remProtein) / proteinTarget;
    if (carbRatio < 0.15 && proteinRatio < 0.15) return [];
    // Your own Project foods first; a generic food only when none of yours
    // is a real carb (15 g+) or protein (10 g+) source.
    const own = projectFoods();
    const ownCarb = own.slice().sort(function (a, b) {{ return b.carbs - a.carbs; }}).filter(function (f) {{ return f.carbs >= 15; }});
    const ownProt = own.slice().sort(function (a, b) {{ return b.protein - a.protein; }}).filter(function (f) {{ return f.protein >= 10; }});
    const byCarbs = ownCarb.concat(FOOD_ITEMS.slice().sort(function (a, b) {{ return b.carbs - a.carbs; }}));
    const byProtein = ownProt.concat(FOOD_ITEMS.slice().sort(function (a, b) {{ return b.protein - a.protein; }}));
    if (carbRatio >= 0.15 && proteinRatio >= 0.15) {{
      const carbPick = byCarbs[0];
      const proteinPick = byProtein.find(function (i) {{ return i.key !== carbPick.key; }}) || byProtein[0];
      return [carbPick, proteinPick];
    }}
    return carbRatio >= proteinRatio ? [byCarbs[0]] : [byProtein[0]];
  }}

  function renderSuggestion(remCarbs, remProtein) {{
    if (!suggestEl) return;
    if (activeDate !== todayIso) {{
      suggestEl.hidden = true;
      return;
    }}
    const picks = suggestFoods(remCarbs, remProtein);
    if (!picks.length) {{
      suggestEl.hidden = true;
      return;
    }}
    suggestChipsEl.innerHTML = '';
    picks.forEach(function (item) {{ suggestChipsEl.appendChild(makeChip(item)); }});
    suggestEl.hidden = false;
  }}

  // Calorie budget: what Garmin says the body burns that day. Today is
  // usually still in progress, so the sync projects it to a full day; a
  // day Garmin hasn't reported yet falls back to the usual day.
  function fmtTpl(key, fallback, vars) {{
    return i18nText(key, fallback).replace(/\{{(\w+)\}}/g, function (m, k) {{ return (k in vars) ? vars[k] : m; }});
  }}
  function renderBudget(cal) {{
    if (!kbEl) return;
    const day = ENERGY.days[activeDate];
    const typical = ENERGY.typical;
    const en = day || (activeDate === todayIso ? typical : null);
    const C = 2 * Math.PI * 52;
    if (!en || !en.burn) {{
      kbLeftEl.textContent = '–';
      kbLeftLabelEl.textContent = i18nText('food_kb_nodata', 'no Garmin data');
      kbBudgetEl.textContent = '–';
      kbSrcEl.textContent = '';
      kbFillEl.style.strokeDasharray = '0 ' + C;
      kbEl.classList.remove('is-over');
      return;
    }}
    const left = en.burn - cal;
    const over = left < 0;
    const past = activeDate !== todayIso;
    kbLeftEl.textContent = Math.abs(left).toLocaleString();
    kbLeftLabelEl.textContent = over ? i18nText('food_kb_over', 'kcal over')
      : (past ? i18nText('food_kb_under', 'kcal under') : i18nText('food_kb_left', 'kcal left'));
    kbBudgetEl.textContent = '~' + en.burn.toLocaleString() + ' kcal';
    const vars = {{ bmr: en.bmr.toLocaleString(), active: en.active.toLocaleString(), so_far: (en.so_far || 0).toLocaleString() }};
    kbSrcEl.textContent = !day
      ? fmtTpl('food_kb_src_typical', 'No Garmin data for today yet, so this is your usual day: {{bmr}} resting + {{active}} active.', vars)
      : en.partial
        ? fmtTpl('food_kb_src_partial', 'Garmin so far: {{so_far}} kcal. Rest of today estimated from your usual days ({{bmr}} resting + ~{{active}} active).', vars)
        : fmtTpl('food_kb_src', 'Garmin: {{bmr}} resting + {{active}} active.', vars);
    const frac = Math.max(0, Math.min(1, cal / en.burn));
    kbFillEl.style.strokeDasharray = (C * frac).toFixed(1) + ' ' + C.toFixed(1);
    kbFillEl.style.opacity = frac > 0 ? '1' : '0';
    kbEl.classList.toggle('is-over', cal > en.burn * 1.05);
  }}

  // Totals glide to their new value when food is added or removed (about a
  // third of a second, restarting from wherever they are if tapped again).
  // The first render, and reduced-motion, just set the number.
  const totalsReduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  function glideNum(el, v, fmt) {{
    if (!el) return;
    const show = function (x) {{ el.__shown = x; el.textContent = fmt(x); }};
    const from = el.__shown;
    if (el.__raf) cancelAnimationFrame(el.__raf);
    el.__raf = 0;
    if (from === undefined || from === v || totalsReduce || !window.requestAnimationFrame) {{ show(v); return; }}
    const start = performance.now();
    const step = function (t) {{
      const p = Math.min(1, (t - start) / 320);
      const k = 1 - Math.pow(1 - p, 3);
      if (p >= 1) {{ show(v); el.__raf = 0; return; }}
      el.__shown = from + (v - from) * k;
      el.textContent = fmt(Math.round(el.__shown));
      el.__raf = requestAnimationFrame(step);
    }};
    el.__raf = requestAnimationFrame(step);
  }}

  function render() {{
    renderRecentAdded();
    const carbs = entries.reduce(function (s, e) {{ return s + e.carbs; }}, 0);
    const protein = entries.reduce(function (s, e) {{ return s + e.protein; }}, 0);
    const cal = entries.reduce(function (s, e) {{ return s + (e.cal || 0); }}, 0);
    glideNum(carbsTotalEl, carbs, String);
    glideNum(proteinTotalEl, protein, String);
    carbsFillEl.style.width = Math.min(100, carbTarget ? (carbs / carbTarget) * 100 : 0) + '%';
    proteinFillEl.style.width = Math.min(100, proteinTarget ? (protein / proteinTarget) * 100 : 0) + '%';
    glideNum(calTotalEl, cal, function (x) {{ return x.toLocaleString(); }});
    renderBudget(cal);
    const fiber = entries.reduce(function (s, e) {{ return s + (e.fiber || 0); }}, 0);
    const calcium = entries.reduce(function (s, e) {{ return s + (e.calcium || 0); }}, 0);
    const iron = entries.reduce(function (s, e) {{ return s + (e.iron || 0); }}, 0);
    const vitd = entries.reduce(function (s, e) {{ return s + (e.vitd || 0); }}, 0);
    if (fiberTotalEl) fiberTotalEl.textContent = Math.round(fiber * 10) / 10;
    if (fiberFillEl) fiberFillEl.style.width = Math.min(100, fiberTarget ? (fiber / fiberTarget) * 100 : 0) + '%';
    if (calciumTotalEl) calciumTotalEl.textContent = Math.round(calcium);
    if (calciumFillEl) calciumFillEl.style.width = Math.min(100, calciumTarget ? (calcium / calciumTarget) * 100 : 0) + '%';
    if (ironTotalEl) ironTotalEl.textContent = Math.round(iron * 10) / 10;
    if (ironFillEl) ironFillEl.style.width = Math.min(100, ironTarget ? (iron / ironTarget) * 100 : 0) + '%';
    if (vitdTotalEl) vitdTotalEl.textContent = Math.round(vitd * 10) / 10;
    if (vitdFillEl) vitdFillEl.style.width = Math.min(100, vitdTarget ? (vitd / vitdTarget) * 100 : 0) + '%';
    waterTotalEl.textContent = water;
    waterFillEl.style.width = Math.min(100, waterTarget ? (water / waterTarget) * 100 : 0) + '%';
    if (typeof window.__dawnPatrolRenderWeeklyNutrition === 'function') window.__dawnPatrolRenderWeeklyNutrition();
    if (typeof window.__dawnPatrolRenderNutritionTrend === 'function') window.__dawnPatrolRenderNutritionTrend();
    if (typeof window.__dawnPatrolRenderNutritionHistory === 'function') window.__dawnPatrolRenderNutritionHistory();
    if (typeof window.__dawnPatrolRenderFoodSleep === 'function') window.__dawnPatrolRenderFoodSleep();
    renderSuggestion(carbTarget ? carbTarget - carbs : null, proteinTarget ? proteinTarget - protein : null);
    listEl.innerHTML = '';
    if (!entries.length) {{
      const p = document.createElement('p');
      p.className = 'muted';
      p.style.fontSize = '12px';
      p.textContent = (activeDate === todayIso)
        ? i18nText('food_log_empty', 'Nothing logged yet today — tap a food above.')
        : 'Nothing logged for ' + dateLabel(activeDate) + ' — tap a food above.';
      listEl.appendChild(p);
      return;
    }}
    entries.forEach(function (e, i) {{
      const row = document.createElement('div');
      row.className = 'food-log-row';

      // The food's name is a label, not a button: removing it is the separate
      // × at the end of the row, and it can be undone for a few seconds.
      const itemName = e.i18nKey ? i18nText(e.i18nKey, e.label) : e.label;
      const tag = document.createElement('span');
      tag.className = 'food-log-item';
      tag.textContent = itemName + (e.meal ? ' · ' + mealLabel(e.meal) : '');
      row.appendChild(tag);
      const delBtn = document.createElement('button');
      delBtn.type = 'button';
      delBtn.className = 'tag-del';
      delBtn.textContent = '×';
      delBtn.setAttribute('aria-label', window.__enduralUndo ? window.__enduralUndo.removeLabel(itemName) : 'Remove ' + itemName);
      delBtn.addEventListener('click', function () {{
        const day = activeDate;
        const removed = entries.splice(i, 1)[0];
        save();
        render();
        if (window.__enduralUndo) window.__enduralUndo(itemName, function () {{
          if (activeDate !== day) return;
          entries.splice(Math.min(i, entries.length), 0, removed);
          save();
          render();
        }});
      }});

      // Purely a personal note — never read by the weekly review or sent
      // anywhere; adding one is a deliberate second tap, never required.
      const noteBtn = document.createElement('button');
      noteBtn.type = 'button';
      noteBtn.className = 'food-note-btn' + (e.note ? ' has-note' : '');
      noteBtn.textContent = '✎';
      noteBtn.setAttribute('aria-label', 'Add a note (optional)');
      noteBtn.addEventListener('click', function () {{
        const existing = listEl.querySelector('.food-note-input');
        if (existing) existing.remove();
        const input = document.createElement('input');
        input.type = 'text';
        input.className = 'food-note-input';
        input.placeholder = i18nText('food_note_placeholder', 'Optional note, just for you…');
        input.value = e.note || '';
        input.maxLength = 140;
        row.insertAdjacentElement('afterend', input);
        input.focus();
        function commit() {{
          const v = input.value.trim();
          e.note = v || undefined;
          save();
          render();
        }}
        input.addEventListener('blur', commit);
        input.addEventListener('keydown', function (ev) {{
          if (ev.key === 'Enter') input.blur();
          if (ev.key === 'Escape') {{ input.value = e.note || ''; input.blur(); }}
        }});
      }});
      row.appendChild(noteBtn);
      row.appendChild(delBtn);

      listEl.appendChild(row);
      if (e.note) {{
        const display = document.createElement('div');
        display.className = 'food-note-display';
        display.textContent = '“' + e.note + '”';
        listEl.appendChild(display);
      }}
    }});
  }}

  // When an entry is logged for today, keep the clock time too: the food &
  // sleep card uses it to spot eating close to bedtime. Backfilled days
  // get no time, since the clock says nothing about when that food was eaten.
  function stamp(e) {{
    justAdded = true;
    if (activeDate === todayIso) e.t = Date.now();
    return e;
  }}

  function logFood(item) {{
    if (item.project) {{
      entries.push(stamp({{
        label: item.label, carbs: item.carbs, protein: item.protein, cal: item.cal,
        fiber: 0, calcium: 0, iron: 0, vitd: 0, meal: selectedMeal, source: 'project', foodId: item.foodId,
      }}));
      save();
      bumpRecent(item.key);
      renderChips();
      render();
      return;
    }}
    entries.push(stamp({{
      label: i18nText(item.i18nKey, item.en),
      i18nKey: item.i18nKey,
      carbs: item.carbs,
      protein: item.protein,
      cal: item.cal || 0,
      fiber: item.fiber || 0,
      calcium: item.calcium || 0,
      iron: item.iron || 0,
      vitd: item.vitd || 0,
      meal: selectedMeal,
    }}));
    save();
    bumpRecent(item.key);
    renderChips();
    render();
  }}

  waterButtons.forEach(function (btn) {{
    btn.addEventListener('click', function () {{
      water += Number(btn.getAttribute('data-ml')) || 0;
      save();
      render();
    }});
  }});

  // Free-text food entry: only works inside the Claude artifact runtime
  // (the "sample" capability asks Claude to estimate carbs/protein/kcal
  // from whatever the athlete typed) — hidden entirely on a plain web
  // copy rather than shown broken, same rule as Coach chat below.
  const typedForm = document.getElementById('food-typed-form');
  const typedInput = document.getElementById('food-typed-input');
  const typedSubmit = document.getElementById('food-typed-submit');
  const typedStatus = document.getElementById('food-typed-status');
  const typedNote = document.getElementById('food-typed-note');
  let sample = null;

  function setTypedStatus(text, busy) {{
    if (!typedStatus) return;
    typedStatus.classList.toggle('ed-thinking', !!busy);
    typedStatus.textContent = text || '';
    typedStatus.hidden = !text;
  }}

  async function addTypedFood(text) {{
    if (!sample || !text.trim()) return;
    typedSubmit.disabled = true;
    setTypedStatus(i18nText('food_typed_thinking', 'Estimating…'), true);
    const prompt = 'You are estimating rough nutrition facts for a food-logging app used by ' +
      'a {athlete_weight_phrase}teenage endurance athlete. ' +
      'They just typed what they ate: "' + text.replace(/"/g, "'") + '". ' +
      'Add up everything they described (it may be more than one item). Respond with ONLY a JSON ' +
      'object, no other text, in exactly this shape: {{"label": "short readable summary", ' +
      '"carbs_g": number, "protein_g": number, "cal": number, "fiber_g": number, "calcium_mg": number, ' +
      '"iron_mg": number, "vitd_mcg": number}}. Rough estimates are fine — this is for quick tracking, ' +
      'not a precise nutrition label. Make a reasonable best guess even if the description is vague; ' +
      'never return all zeros unless they described something with truly no calories (like black ' +
      'coffee or water).';
    try {{
      const result = await sample.json(prompt, {{ modelTier: 'quick' }});
      const carbs = Math.max(0, Math.round(Number(result && result.carbs_g) || 0));
      const protein = Math.max(0, Math.round(Number(result && result.protein_g) || 0));
      const cal = Math.max(0, Math.round(Number(result && result.cal) || 0));
      const fiber = Math.max(0, Number(result && result.fiber_g) || 0);
      const calcium = Math.max(0, Math.round(Number(result && result.calcium_mg) || 0));
      const iron = Math.max(0, Number(result && result.iron_mg) || 0);
      const vitd = Math.max(0, Number(result && result.vitd_mcg) || 0);
      const label = (result && result.label && String(result.label).trim()) || text.trim();
      entries.push(stamp({{
        label: label, carbs: carbs, protein: protein, cal: cal,
        fiber: fiber, calcium: calcium, iron: iron, vitd: vitd,
        meal: selectedMeal, typed: true,
      }}));
      save();
      render();
      typedInput.value = '';
      setTypedStatus('');
    }} catch (e) {{
      const code = e && e.code;
      const copy = {{
        not_granted: "You'd need to allow this artifact to use Claude to estimate typed food.",
        rate_limited: 'Too many requests at once — try again in a bit.',
      }};
      setTypedStatus((e && e.text) || copy[code] || i18nText('food_typed_error', "Couldn't estimate that — try rephrasing or tap a food chip instead."));
    }} finally {{
      typedSubmit.disabled = false;
    }}
  }}

  if (typedForm) {{
    typedForm.addEventListener('submit', function (e) {{
      e.preventDefault();
      addTypedFood(typedInput.value);
    }});
  }}

  // Photo food log: only works inside the Claude artifact runtime, and
  // only where this specific view can send images to "sample" (checked via
  // sample.limits() below, since text-only calls can still work even where
  // images can't) — hidden entirely otherwise, same rule as typed food and
  // Coach chat. Shows the AI's estimate for confirmation before it's added,
  // since a misread photo is easier to get wrong than typed text.
  const photoRow = document.getElementById('food-photo-row');
  const photoInput = document.getElementById('food-photo-input');
  const photoStatus = document.getElementById('food-photo-status');
  const photoNote = document.getElementById('food-photo-note');
  const photoConfirmEl = document.getElementById('food-photo-confirm');
  const photoSummaryEl = document.getElementById('food-photo-summary');
  const photoAddBtn = document.getElementById('food-photo-add-btn');
  const photoDiscardBtn = document.getElementById('food-photo-discard-btn');
  const photoCard = document.getElementById('food-photo-card');
  const photoPreview = document.getElementById('food-photo-preview');
  const photoMoreInput = document.getElementById('food-photo-more');
  const photoMoreLabel = document.getElementById('food-photo-more-label');
  const photoComposeEl = document.getElementById('food-photo-compose');
  const photoThumbsEl = document.getElementById('food-photo-thumbs');
  const photoCountEl = document.getElementById('food-photo-count');
  const photoDescEl = document.getElementById('food-photo-desc');
  const photoGoBtn = document.getElementById('food-photo-go');
  const photoCancelBtn = document.getElementById('food-photo-cancel');
  // Several photos of the same meal (different angles) plus an optional
  // description go to Claude together in one estimate.
  let photoTypes = null, photoFiles = [], photoUrls = [], photoMax = 4, photoDesc = '';
  function clearPhotos() {{
    photoUrls.forEach(function (u) {{ try {{ URL.revokeObjectURL(u); }} catch (e) {{ /* already gone */ }} }});
    photoFiles = []; photoUrls = [];
    if (photoDescEl) photoDescEl.value = '';
  }}
  function closePhotoCard() {{
    if (photoCard) {{ photoCard.hidden = true; photoCard.classList.remove('is-scanning'); }}
    if (photoComposeEl) photoComposeEl.hidden = true;
    clearPhotos();
  }}
  function showPreview(i) {{ if (photoPreview && photoUrls[i]) photoPreview.src = photoUrls[i]; }}
  function renderThumbs() {{
    if (!photoThumbsEl) return;
    photoThumbsEl.innerHTML = '';
    photoUrls.forEach(function (u, i) {{
      const w = document.createElement('div');
      w.className = 'snap-thumb';
      const im = document.createElement('img');
      im.src = u; im.alt = '';
      im.addEventListener('click', function () {{ showPreview(i); }});
      const x = document.createElement('button');
      x.type = 'button'; x.className = 'snap-thumb-x'; x.textContent = '×';
      x.setAttribute('aria-label', i18nText('food_photo_remove_photo', 'Remove this photo'));
      x.addEventListener('click', function () {{
        try {{ URL.revokeObjectURL(photoUrls[i]); }} catch (e) {{ /* already gone */ }}
        photoFiles.splice(i, 1); photoUrls.splice(i, 1);
        if (!photoFiles.length) {{ closePhotoCard(); return; }}
        renderThumbs(); showPreview(0);
      }});
      w.appendChild(im); w.appendChild(x);
      photoThumbsEl.appendChild(w);
    }});
    if (photoMoreLabel) photoMoreLabel.hidden = photoFiles.length >= photoMax;
    if (photoCountEl) photoCountEl.textContent = photoFiles.length > 1
      ? i18nText('food_photo_count', '{{n}} photos of the same meal').replace('{{n}}', photoFiles.length) : '';
  }}
  function addPhotos(fileList) {{
    const files = Array.prototype.slice.call(fileList || []);
    let skipped = 0;
    files.forEach(function (f) {{
      if (photoFiles.length >= photoMax) {{ skipped++; return; }}
      photoFiles.push(f); photoUrls.push(URL.createObjectURL(f));
    }});
    if (!photoFiles.length) return;
    pendingPhotoItems = null;
    photoConfirmEl.hidden = true;
    setPhotoStatus(skipped ? i18nText('food_photo_max', 'Up to {{n}} photos per meal.').replace('{{n}}', photoMax) : '');
    if (photoComposeEl) photoComposeEl.hidden = false;
    if (photoCard) {{
      photoCard.hidden = false;
      photoCard.scrollIntoView({{ block: 'nearest', behavior: 'smooth' }});
    }}
    showPreview(photoFiles.length - 1);
    renderThumbs();
  }}
  // Shrink big phone photos before sending: much faster to upload and
  // analyse, and plenty of detail to recognise food.
  async function shrinkPhoto(file) {{
    try {{
      if (photoTypes && photoTypes.indexOf('image/jpeg') === -1) return file;
      const url = URL.createObjectURL(file);
      const img = await new Promise(function (res, rej) {{ const im = new Image(); im.onload = function () {{ res(im); }}; im.onerror = rej; im.src = url; }});
      URL.revokeObjectURL(url);
      const k = Math.min(1, 1280 / Math.max(img.naturalWidth, img.naturalHeight));
      if (k >= 1 && file.size < 1500000) return file;
      const c = document.createElement('canvas');
      c.width = Math.round(img.naturalWidth * k); c.height = Math.round(img.naturalHeight * k);
      c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
      const blob = await new Promise(function (r) {{ c.toBlob(r, 'image/jpeg', 0.85); }});
      return blob ? new File([blob], 'meal.jpg', {{ type: 'image/jpeg' }}) : file;
    }} catch (e) {{
      return file;
    }}
  }}
  let pendingPhotoItems = null;

  function setPhotoStatus(text, busy) {{
    if (!photoStatus) return;
    photoStatus.classList.toggle('ed-thinking', !!busy);
    photoStatus.textContent = text || '';
    photoStatus.hidden = !text;
  }}

  // Itemized, not one combined estimate: each distinct food the AI spots in
  // the photo becomes its own line (and its own log entry once added), so a
  // single misidentified item can be edited/removed on its own later instead
  // of the whole photo's estimate being one opaque blob.
  // Each item can be fixed before it's logged: portion buttons scale its
  // numbers, the name is editable in place, and × drops a wrong guess.
  const PORTIONS = [[0.5, '½×'], [1, '1×'], [1.5, '1½×'], [2, '2×']];
  let photoConfidence = 'medium';
  function scaledItem(it) {{
    const m = it.mult || 1, b = it.base;
    const r1 = function (v) {{ return Math.round(v * m * 10) / 10; }};
    const out = {{
      label: it.label, carbs: Math.round(b.carbs * m), protein: Math.round(b.protein * m), cal: Math.round(b.cal * m),
      fiber: r1(b.fiber), calcium: Math.round(b.calcium * m), iron: r1(b.iron), vitd: r1(b.vitd),
      meal: selectedMeal, source: 'photo',
    }};
    if (m !== 1) out.portion = m;
    return out;
  }}
  function renderPhotoSummary() {{
    const items = pendingPhotoItems || [];
    photoSummaryEl.innerHTML = '';
    let totalCarbs = 0, totalProtein = 0, totalCal = 0, totalFiber = 0;
    items.forEach(function (it) {{ const v = scaledItem(it); totalCarbs += v.carbs; totalProtein += v.protein; totalCal += v.cal; totalFiber += v.fiber; }});
    function el(tag, cls, text) {{ const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; }}
    // big total, then macros, then each item with its own calories
    const total = el('div', 'snap-total');
    total.appendChild(el('b', '', '~' + totalCal));
    total.appendChild(el('span', '', 'kcal'));
    photoSummaryEl.appendChild(total);
    const macros = el('div', 'snap-macros');
    [[totalCarbs + 'g', 'carbs'], [totalProtein + 'g', 'protein'], [Math.round(totalFiber) + 'g', 'fibre']].forEach(function (m) {{
      const chip = el('span', '');
      chip.appendChild(el('b', '', m[0]));
      chip.appendChild(document.createTextNode(' ' + m[1]));
      macros.appendChild(chip);
    }});
    photoSummaryEl.appendChild(macros);
    if (items.length) photoSummaryEl.appendChild(el('p', 'snap-hint', i18nText('food_photo_edit_hint', 'Tap a name to fix it, pick the portion you actually ate, or × to remove.')));
    const list = el('ul', 'snap-items');
    items.forEach(function (it, i) {{
      const row = el('li', 'snap-item');
      const top = el('div', 'snap-item-top');
      const name = el('input', 'snap-name');
      name.type = 'text';
      name.value = it.label;
      name.maxLength = 60;
      name.setAttribute('aria-label', i18nText('food_photo_name_aria', 'Food name'));
      name.addEventListener('input', function () {{ it.label = name.value.trim() || it.label; }});
      name.addEventListener('keydown', function (ev) {{ if (ev.key === 'Enter') name.blur(); }});
      top.appendChild(name);
      top.appendChild(el('span', 'kcal', scaledItem(it).cal + ' kcal'));
      const del = el('button', 'snap-del', '×');
      del.type = 'button';
      del.setAttribute('aria-label', i18nText('food_photo_remove_aria', 'Remove this item'));
      del.addEventListener('click', function () {{ pendingPhotoItems.splice(i, 1); renderPhotoSummary(); }});
      top.appendChild(del);
      row.appendChild(top);
      const portions = el('div', 'snap-portions');
      PORTIONS.forEach(function (p) {{
        const b = el('button', 'snap-portion' + ((it.mult || 1) === p[0] ? ' active' : ''), p[1]);
        b.type = 'button';
        b.addEventListener('click', function () {{ it.mult = p[0]; renderPhotoSummary(); }});
        portions.appendChild(b);
      }});
      row.appendChild(portions);
      list.appendChild(row);
    }});
    photoSummaryEl.appendChild(list);
    if (!items.length) photoSummaryEl.appendChild(el('p', 'muted', i18nText('food_photo_all_removed', 'Everything removed. Discard, or snap another photo.')));
    if (photoConfidence === 'low') photoSummaryEl.appendChild(el('p', 'snap-conf', i18nText('food_photo_confidence_low', ' (uncertain — check before adding)').trim()));
    if (photoAddBtn) {{
      photoAddBtn.textContent = i18nText('food_photo_add_btn', 'Add to log') + ' · ' + mealLabel(selectedMeal);
      photoAddBtn.disabled = !items.length;
    }}
  }}

  async function analyzeFoodPhotos() {{
    if (!sample || !photoFiles.length) return;
    const desc = photoDescEl ? photoDescEl.value.trim().slice(0, 300) : '';
    photoDesc = desc;
    photoInput.disabled = true;
    if (photoGoBtn) photoGoBtn.disabled = true;
    if (photoComposeEl) photoComposeEl.hidden = true;
    photoConfirmEl.hidden = true;
    pendingPhotoItems = null;
    if (photoCard) photoCard.classList.add('is-scanning');
    setPhotoStatus(i18nText('food_photo_thinking', 'Looking at your photo…'), true);
    const imgs = [];
    for (let i = 0; i < photoFiles.length; i++) imgs.push(await shrinkPhoto(photoFiles[i]));
    const n = imgs.length;
    const prompt = 'You are estimating rough nutrition facts for a food-logging app used by a ' +
      '{athlete_weight_phrase}teenage endurance athlete, from ' +
      (n > 1 ? n + ' photos of the SAME meal taken from different angles. Use every angle to judge what is there ' +
        'and how much, but count each food only once. ' : 'a photo of their food. ') +
      (desc ? 'The athlete describes it like this: "' + desc.replace(/"/g, "'") + '". Trust the description for what ' +
        'the food is, the portion size, and anything left uneaten or not shown. ' : '') +
      'Identify each distinct food item SEPARATELY — do not combine them into one total, ' +
      'the app needs each item as its own entry. Estimate the portion actually shown for each item. ' +
      'Respond with ONLY a JSON object, no other text, in exactly this shape: {{"items": [{{"label": ' +
      '"short readable name of this one item", "carbs_g": number, "protein_g": number, "cal": number, ' +
      '"fiber_g": number, "calcium_mg": number, "iron_mg": number, "vitd_mcg": number}}, ...], ' +
      '"confidence": "high"|"medium"|"low"}}. Rough estimates are fine — this is for quick tracking, ' +
      'not a precise nutrition label. If the photo does not clearly show food, still make your best ' +
      'guess (as a single item) but set confidence to "low".';
    try {{
      const result = await sample.json(prompt, {{ modelTier: 'default', images: imgs }});
      const rawItems = (result && Array.isArray(result.items) && result.items.length) ? result.items
        : (result && result.label ? [result] : null);
      if (!rawItems || !rawItems.length) throw new Error('bad shape');
      const confidence = (result && ['high', 'medium', 'low'].indexOf(result.confidence) !== -1) ? result.confidence : 'medium';
      const items = rawItems.slice(0, 8).map(function (it) {{
        return {{
          label: (it && it.label && String(it.label).trim()) || i18nText('food_photo_item_fallback', 'Item'),
          mult: 1,
          base: {{
            carbs: Math.max(0, Number(it && it.carbs_g) || 0),
            protein: Math.max(0, Number(it && it.protein_g) || 0),
            cal: Math.max(0, Number(it && it.cal) || 0),
            fiber: Math.max(0, Number(it && it.fiber_g) || 0),
            calcium: Math.max(0, Number(it && it.calcium_mg) || 0),
            iron: Math.max(0, Number(it && it.iron_mg) || 0),
            vitd: Math.max(0, Number(it && it.vitd_mcg) || 0),
          }},
        }};
      }});
      pendingPhotoItems = items;
      photoConfidence = confidence;
      setPhotoStatus('');
      renderPhotoSummary();
      photoConfirmEl.hidden = false;
    }} catch (e) {{
      const code = e && e.code;
      const copy = {{
        not_granted: "You'd need to allow this artifact to use Claude to analyze a photo.",
        rate_limited: 'Too many requests at once — try again in a bit.',
        images_unavailable: i18nText('food_photo_unavailable', "Photo analysis isn't available in this view."),
        image_rejected: "Couldn't read that image — try a different photo.",
      }};
      setPhotoStatus((e && e.text) || copy[code] || i18nText('food_photo_error', "Couldn't analyze that photo — try again or type what you ate instead."));
      if (photoComposeEl) photoComposeEl.hidden = false;
    }} finally {{
      if (photoCard) photoCard.classList.remove('is-scanning');
      photoInput.disabled = false;
      photoInput.value = '';
      if (photoGoBtn) photoGoBtn.disabled = false;
    }}
  }}

  if (photoInput) {{
    photoInput.addEventListener('change', function () {{
      if (photoInput.files && photoInput.files.length) {{ clearPhotos(); addPhotos(photoInput.files); }}
      photoInput.value = '';
    }});
  }}
  if (photoMoreInput) {{
    photoMoreInput.addEventListener('change', function () {{
      if (photoMoreInput.files && photoMoreInput.files.length) addPhotos(photoMoreInput.files);
      photoMoreInput.value = '';
    }});
  }}
  if (photoGoBtn) photoGoBtn.addEventListener('click', analyzeFoodPhotos);
  if (photoCancelBtn) photoCancelBtn.addEventListener('click', function () {{
    pendingPhotoItems = null;
    photoConfirmEl.hidden = true;
    setPhotoStatus('');
    closePhotoCard();
  }});
  window.__dawnPatrolPhotoMealChanged = function () {{
    if (pendingPhotoItems && photoConfirmEl && !photoConfirmEl.hidden) renderPhotoSummary();
  }};
  if (photoAddBtn) {{
    photoAddBtn.addEventListener('click', function () {{
      if (!pendingPhotoItems || !pendingPhotoItems.length) return;
      // The description is kept as a note on the meal's first item.
      pendingPhotoItems.forEach(function (it, i) {{
        const e = scaledItem(it);
        if (i === 0 && photoDesc) e.note = photoDesc;
        entries.push(stamp(e));
      }});
      photoDesc = '';
      save();
      render();
      pendingPhotoItems = null;
      photoConfirmEl.hidden = true;
      closePhotoCard();
    }});
  }}
  if (photoDiscardBtn) {{
    photoDiscardBtn.addEventListener('click', function () {{
      pendingPhotoItems = null;
      photoConfirmEl.hidden = true;
      closePhotoCard();
    }});
  }}

  (async function () {{
    try {{
      sample = (window.claude && typeof window.claude.use === 'function')
        ? await window.claude.use('sample')
        : null;
    }} catch (err) {{
      sample = null;
    }}
    if (sample && typedForm) {{
      typedForm.hidden = false;
      if (typedNote) typedNote.hidden = false;
    }}
    // The button shows whenever Claude is reachable, so it never silently
    // vanishes; a view that can't send images explains why on tap instead.
    if (sample && photoRow) {{
      photoRow.hidden = false;
      if (photoNote) photoNote.hidden = false;
      let limits = null;
      try {{ limits = await sample.limits(); }} catch (e) {{ limits = null; }}
      if (limits && limits.images) {{
        if (photoInput && limits.images.mediaTypes && limits.images.mediaTypes.length) {{
          photoTypes = limits.images.mediaTypes;
          photoInput.setAttribute('accept', limits.images.mediaTypes.join(','));
          if (photoMoreInput) photoMoreInput.setAttribute('accept', limits.images.mediaTypes.join(','));
        }}
        photoMax = Math.max(1, Math.min(4, Number(limits.images.maxCount) || 4));
      }} else {{
        const label = document.getElementById('food-photo-label');
        if (label) label.addEventListener('click', function (ev) {{
          ev.preventDefault();
          if (photoNote) photoNote.textContent = i18nText('food_photo_unavailable', "Photo analysis isn't available in this view.");
        }});
      }}
    }}
  }})();

  if (moreToggle) {{
    moreToggle.removeAttribute('data-i18n');
    moreToggle.addEventListener('click', function () {{
      moreRow.hidden = !moreRow.hidden;
      updateToggleText();
    }});
  }}

  if (resetBtn) {{
    resetBtn.addEventListener('click', function () {{
      const label = activeDate === todayIso ? 'today' : dateLabel(activeDate);
      if ((entries.length || water) && !window.confirm('Clear everything logged for ' + label + '?')) return;
      entries = [];
      water = 0;
      save();
      render();
    }});
  }}

  function switchDate(iso) {{
    if (window.__enduralUndo) window.__enduralUndo.dismiss();
    activeDate = iso;
    STORAGE_KEY = keyFor(iso);
    const reloaded = load();
    entries = reloaded.entries;
    water = reloaded.water;
    if (iso === todayIso) {{
      carbTarget = todayCarbTarget;
      proteinTarget = todayProteinTarget;
      waterTarget = todayWaterTarget;
      burnedKcal = todayBurnedKcal;
    }} else {{
      const t = dayTargetsByDate[iso] || {{}};
      carbTarget = (typeof t.carbTarget === 'number') ? t.carbTarget : null;
      proteinTarget = (typeof t.proteinTarget === 'number') ? t.proteinTarget : null;
      waterTarget = (typeof t.waterTarget === 'number') ? t.waterTarget : null;
      burnedKcal = (typeof t.burnedKcal === 'number') ? t.burnedKcal : null;
    }}
    render();
  }}

  // The dropdown always offers today (even before it has synced any
  // wellness data of its own) plus every day in the last two synced
  // weeks, newest first, so a forgotten entry is never more than a
  // couple of taps away.
  if (dateSelect) {{
    const dates = NUTRITION_DAY_BUNDLES.map(function (b) {{ return b.date; }});
    if (dates.indexOf(todayIso) === -1) dates.push(todayIso);
    dates.sort().reverse();
    dateSelect.innerHTML = '';
    dates.forEach(function (iso) {{
      const opt = document.createElement('option');
      opt.value = iso;
      opt.textContent = dateLabel(iso);
      dateSelect.appendChild(opt);
    }});
    dateSelect.value = todayIso;
    dateSelect.addEventListener('change', function () {{ switchDate(this.value); }});
  }}

  // Lets the history list below (a separate IIFE) jump the food log to a
  // past day without duplicating its date/target-switching logic.
  window.__dawnPatrolSwitchFoodLogDate = function (iso) {{
    if (dateSelect) dateSelect.value = iso;
    switchDate(iso);
  }};

  (async function () {{
    try {{
      db = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('db') : null;
    }} catch (e) {{
      db = null;
    }}
    if (!db) return;
    nutritionCol = db.collection('nutrition');
    try {{
      const snap = await nutritionCol.limit(60).get();
      snap.docs.forEach(function (doc) {{
        const data = doc.data();
        if (!data) return;
        try {{
          localStorage.setItem(keyFor(doc.id), JSON.stringify({{ entries: data.entries || [], water: data.water || 0 }}));
        }} catch (e) {{ /* best effort only */ }}
      }});
    }} catch (e) {{ /* offline or unavailable — keep whatever localStorage already had */ }}
    // Re-read the active day now that localStorage reflects the durable
    // store, and refresh every view built from these keys.
    const reloaded = load();
    entries = reloaded.entries;
    water = reloaded.water;
    render();
    announce({{ source: 'fuel-sync' }});
  }})();

  renderChips();
  render();
}})();
(function () {{
  // Food & sleep: each night's Garmin sleep (start time + score) next to
  // what was logged that evening, read from the same per-day food log keys.
  const host = document.getElementById('food-sleep');
  if (!host) return;
  const NIGHTS = {sleep_nights_json};
  const MIN_NIGHTS = 5;
  const CAFFEINE = /coffee|espresso|latte|cappuccino|americano|macchiato|mocha|flat white|cold brew|\\btea\\b|matcha|chai|energy drink|red bull|monster|cola|coke|pepsi|咖啡|拿鐵|美式|奶茶|紅茶|綠茶|烏龍|抹茶|可樂|能量飲|コーヒー|ラテ|紅茶|緑茶|抹茶|コーラ|エナジー|café|té\\b|refresco de cola/i;
  const NO_CAFFEINE = /decaf|caffeine[- ]free|herbal|chamomile|rooibos|barley tea|麥茶|無咖啡因|花草茶|カフェインレス|デカフェ|麦茶|ハーブ|descafeinado|manzanilla/i;

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}
  function tpl(key, fallback, vars) {{
    return i18nText(key, fallback).replace(/\\{{(\\w+)\\}}/g, function (m, k) {{ return (k in vars) ? vars[k] : m; }});
  }}
  function loadDay(iso) {{
    try {{
      const raw = localStorage.getItem('dawnpatrol-foodlog-' + iso);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      const entries = Array.isArray(parsed) ? parsed : (parsed.entries || []);
      return entries.length ? entries : null;
    }} catch (e) {{ return null; }}
  }}
  function nextIso(iso) {{
    const d = new Date(iso + 'T12:00:00');
    d.setDate(d.getDate() + 1);
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }}
  // Minutes after midnight of the evening `iso` (so 00:30 next day = 1470).
  function minsFrom(iso, ts) {{
    return (ts - new Date(iso + 'T00:00:00').getTime()) / 60000;
  }}
  function clock(mins) {{
    const m = ((Math.round(mins) % 1440) + 1440) % 1440;
    return String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0');
  }}
  function median(a) {{
    const v = a.slice().sort(function (x, y) {{ return x - y; }});
    return v.length ? (v.length % 2 ? v[(v.length - 1) / 2] : (v[v.length / 2 - 1] + v[v.length / 2]) / 2) : null;
  }}
  function mean(a) {{ return a.reduce(function (s, v) {{ return s + v; }}, 0) / a.length; }}

  function analyse(n) {{
    const evening = loadDay(n.night);
    if (!evening) return null;
    // Food logged after midnight lands on the next day's log; only the
    // part before falling asleep belongs to this night.
    const after = (loadDay(nextIso(n.night)) || []).filter(function (e) {{ return e.t && minsFrom(n.night, e.t) < n.start; }});
    let late = false, caffeine = false;
    evening.concat(after).forEach(function (e) {{
      const m = e.t ? minsFrom(n.night, e.t) : null;
      if (e.meal === 'late_night') late = true;
      else if (m !== null && n.start - m >= 0 && n.start - m <= 120 && e.meal !== 'breakfast' && e.meal !== 'lunch') late = true;
      const label = String(e.label || '');
      if (CAFFEINE.test(label) && !NO_CAFFEINE.test(label)) {{
        if (m !== null ? m >= 14 * 60 : (e.meal === 'snack' || e.meal === 'dinner' || e.meal === 'late_night')) caffeine = true;
      }}
    }});
    return {{ late: late, caffeine: caffeine }};
  }}

  function el(tag, cls, text) {{ const x = document.createElement(tag); if (cls) x.className = cls; if (text !== undefined) x.textContent = text; return x; }}

  function compare(rows, key, labels) {{
    const yes = rows.filter(function (r) {{ return r.a[key]; }}).map(function (r) {{ return r.n.score; }});
    const no = rows.filter(function (r) {{ return !r.a[key]; }}).map(function (r) {{ return r.n.score; }});
    const box = el('div', 'fs-pattern');
    box.appendChild(el('div', 'fs-pattern-title', labels.title));
    if (rows.length < MIN_NIGHTS || yes.length < 2 || no.length < 2) {{
      const need = rows.length < MIN_NIGHTS
        ? tpl('food_sleep_need', 'Log food on {{n}} more evenings to see your pattern ({{have}}/{{min}}).', {{ n: MIN_NIGHTS - rows.length, have: rows.length, min: MIN_NIGHTS }})
        : tpl('food_sleep_need_both', 'Need at least 2 nights with and 2 without to compare (now {{yes}} with, {{no}} without).', {{ yes: yes.length, no: no.length }});
      box.appendChild(el('p', 'fs-pattern-body muted', need));
      return box;
    }}
    const a = Math.round(mean(yes)), b = Math.round(mean(no)), diff = b - a;
    const bars = el('div', 'fs-bars');
    [[labels.yes, a, 'yes'], [labels.no, b, 'no']].forEach(function (x) {{
      const row = el('div', 'fs-bar-row');
      row.appendChild(el('span', 'fs-bar-label', x[0]));
      const track = el('span', 'fs-bar-track');
      const fill = el('span', 'fs-bar-fill ' + x[2]);
      fill.style.width = Math.max(4, Math.min(100, x[1])) + '%';
      track.appendChild(fill);
      row.appendChild(track);
      row.appendChild(el('b', 'fs-bar-val', String(x[1])));
      bars.appendChild(row);
    }});
    box.appendChild(bars);
    const verdict = Math.abs(diff) < 3
      ? tpl('food_sleep_same', 'No clear difference so far ({{yes}} vs {{no}} nights).', {{ yes: yes.length, no: no.length }})
      : diff > 0
        ? tpl(labels.worseKey, labels.worse, {{ d: diff, yes: yes.length, no: no.length }})
        : tpl('food_sleep_better', 'Your score was actually {{d}} points higher on those nights ({{yes}} vs {{no}} nights).', {{ d: -diff, yes: yes.length, no: no.length }});
    box.appendChild(el('p', 'fs-pattern-body', verdict));
    return box;
  }}

  function render() {{
    host.innerHTML = '';
    if (!NIGHTS.length) {{
      host.appendChild(el('p', 'muted', i18nText('food_sleep_nodata', 'No Garmin sleep data yet. Wear your watch to bed and it will show up here.')));
      return;
    }}
    // Usual bedtime and a simple "finish eating by" from it.
    const recent = NIGHTS.slice(-14);
    const usual = median(recent.map(function (n) {{ return n.start; }}));
    const tip = el('div', 'fs-tip');
    tip.appendChild(el('div', 'fs-tip-big', clock(usual - 120)));
    const tipText = el('div', 'fs-tip-text');
    tipText.appendChild(el('b', '', i18nText('food_sleep_tip_title', 'Try to finish eating by')));
    tipText.appendChild(el('span', '', tpl('food_sleep_tip_body', 'You usually fall asleep around {{bed}} (last 2 weeks), so 2 hours before.', {{ bed: clock(usual) }})));
    tip.appendChild(tipText);
    host.appendChild(tip);

    const rows = [];
    NIGHTS.forEach(function (n) {{ const a = analyse(n); if (a) rows.push({{ n: n, a: a }}); }});

    // Last 7 nights strip.
    const strip = el('div', 'fs-strip');
    NIGHTS.slice(-7).forEach(function (n) {{
      const a = analyse(n);
      const col = el('div', 'fs-night');
      const bar = el('div', 'fs-night-bar');
      const fill = el('span', '');
      fill.style.height = Math.max(6, Math.min(100, n.score)) + '%';
      fill.className = n.score >= 80 ? 'good' : (n.score >= 60 ? 'fair' : 'poor');
      bar.appendChild(fill);
      col.appendChild(el('b', 'fs-night-score', String(n.score)));
      col.appendChild(bar);
      const tags = el('div', 'fs-night-tags');
      if (!a) tags.appendChild(el('span', 'fs-tag none', '–'));
      else {{
        if (a.late) tags.appendChild(el('span', 'fs-tag late', i18nText('food_sleep_tag_late', 'late')));
        if (a.caffeine) tags.appendChild(el('span', 'fs-tag caf', '☕'));
        if (!a.late && !a.caffeine) tags.appendChild(el('span', 'fs-tag ok', '✓'));
      }}
      col.appendChild(tags);
      let day = n.night;
      try {{ day = new Date(n.night + 'T12:00:00').toLocaleDateString(undefined, {{ weekday: 'short' }}); }} catch (e) {{}}
      col.appendChild(el('span', 'fs-night-day', day));
      col.appendChild(el('span', 'fs-night-bed', clock(n.start)));
      strip.appendChild(col);
    }});
    host.appendChild(el('p', 'nutrition-history-label', i18nText('food_sleep_week', 'Last 7 nights: sleep score, then what you ate')));
    host.appendChild(strip);
    const legend = el('p', 'fs-legend muted', i18nText('food_sleep_legend', 'late = food late in the evening · ☕ = caffeine after 2 pm · ✓ = neither · – = nothing logged that day'));
    host.appendChild(legend);

    const grid = el('div', 'fs-patterns');
    grid.appendChild(compare(rows, 'late', {{
      title: i18nText('food_sleep_late_title', 'Late food'),
      yes: i18nText('food_sleep_late_yes', 'Ate late'), no: i18nText('food_sleep_late_no', 'Didn’t'),
      worseKey: 'food_sleep_late_worse', worse: 'On nights you ate late, your sleep score was {{d}} points lower ({{yes}} vs {{no}} nights).',
    }}));
    grid.appendChild(compare(rows, 'caffeine', {{
      title: i18nText('food_sleep_caf_title', 'Caffeine after 2 pm'),
      yes: i18nText('food_sleep_caf_yes', 'Had some'), no: i18nText('food_sleep_caf_no', 'None'),
      worseKey: 'food_sleep_caf_worse', worse: 'After afternoon caffeine, your sleep score was {{d}} points lower ({{yes}} vs {{no}} nights).',
    }}));
    host.appendChild(grid);
  }}
  window.__dawnPatrolRenderFoodSleep = render;
  render();
}})();
(function () {{
  // Weekly review: nutrition/water adherence (from the daily food logs'
  // own localStorage keys — no separate history store needed, since each
  // day already writes its own dated key and nothing deletes old ones) and
  // next-race status (from window.__dawnPatrolRaces, exposed by the
  // calendar IIFE below) for the training/readiness stats already rendered
  // server-side above.
  const nutritionTile = document.getElementById('weekly-nutrition-tile');
  const raceTile = document.getElementById('weekly-race-tile');
  const mealNotesEl = document.getElementById('weekly-meal-notes');
  if (!nutritionTile && !raceTile) return;
  const WEEK_DATES = {weekly_dates_json};
  const EARLY_RIDE_DATES = {early_ride_dates_json};

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}

  function isZh() {{
    try {{ return localStorage.getItem('dawnpatrol-lang') === 'zh-Hant'; }} catch (e) {{ return false; }}
  }}

  function renderWeeklyNutrition() {{
    const foodLog = document.getElementById('food-log');
    const carbTarget = foodLog ? Number(foodLog.getAttribute('data-carb-target')) || null : null;
    const proteinTarget = foodLog ? Number(foodLog.getAttribute('data-protein-target')) || null : null;
    const waterTarget = foodLog ? Number(foodLog.getAttribute('data-water-target')) || null : null;

    let daysLogged = 0;
    let carbSum = 0, proteinSum = 0, waterSum = 0;
    let missedBreakfast = 0, lateNightDays = 0;
    WEEK_DATES.forEach(function (d) {{
      let raw;
      try {{ raw = localStorage.getItem('dawnpatrol-foodlog-' + d); }} catch (e) {{ raw = null; }}
      const dayEntries = (function () {{
        if (!raw) return [];
        try {{
          const parsed = JSON.parse(raw);
          return Array.isArray(parsed) ? parsed : (parsed.entries || []);
        }} catch (e) {{ return []; }}
      }})();
      const dayWater = (function () {{
        if (!raw) return 0;
        try {{
          const parsed = JSON.parse(raw);
          return Array.isArray(parsed) ? 0 : (parsed.water || 0);
        }} catch (e) {{ return 0; }}
      }})();
      const meals = dayEntries.map(function (e) {{ return e.meal; }});
      if (EARLY_RIDE_DATES.indexOf(d) !== -1 && meals.indexOf('breakfast') === -1) missedBreakfast++;
      if (meals.indexOf('late_night') !== -1) lateNightDays++;
      if (!dayEntries.length && !dayWater) return;
      daysLogged++;
      carbSum += dayEntries.reduce(function (s, e) {{ return s + (e.carbs || 0); }}, 0);
      proteinSum += dayEntries.reduce(function (s, e) {{ return s + (e.protein || 0); }}, 0);
      waterSum += dayWater;
    }});

    if (nutritionTile) {{
      const valueEl = nutritionTile.querySelector('.stat-value');
      if (!daysLogged) {{
        valueEl.textContent = i18nText('weekly_no_data', 'No data yet');
      }} else {{
        valueEl.textContent = daysLogged + '/7';
        let sub = nutritionTile.querySelector('.stat-sub');
        if (!sub) {{
          sub = document.createElement('div');
          sub.className = 'stat-sub';
          nutritionTile.appendChild(sub);
        }}
        const avgCarb = Math.round(carbSum / daysLogged);
        const avgProtein = Math.round(proteinSum / daysLogged);
        const zh = isZh();
        let detail = i18nText('weekly_days_logged', 'days logged') + (zh ? ' · 平均碳水 ' : ' · avg ') + avgCarb + (zh ? 'g' : 'g carbs');
        if (carbTarget) detail += '/' + carbTarget + 'g';
        detail += zh ? '，蛋白質 ' + avgProtein + 'g' : ', ' + avgProtein + 'g protein';
        if (proteinTarget) detail += '/' + proteinTarget + 'g';
        if (waterSum) {{
          const avgWater = Math.round(waterSum / daysLogged);
          detail += zh ? '，水 ' + avgWater + 'ml' : ', ' + avgWater + 'ml water';
          if (waterTarget) detail += '/' + waterTarget + 'ml';
        }}
        sub.textContent = detail;
      }}
    }}

    if (mealNotesEl) {{
      const notes = [];
      if (missedBreakfast > 0) {{
        notes.push(isZh()
          ? '本週有 ' + missedBreakfast + ' 次清晨訓練前沒有記錄早餐。'
          : 'No breakfast logged before ' + missedBreakfast + ' early ride' + (missedBreakfast !== 1 ? 's' : '') +
            ' this week.'
        );
      }}
      if (lateNightDays > 0) {{
        notes.push(isZh()
          ? '7 天中有 ' + lateNightDays + ' 天記錄了宵夜。'
          : 'Late-night eating logged on ' + lateNightDays + ' of 7 days.');
      }}
      mealNotesEl.textContent = notes.join(' ');
    }}
  }}

  function racePhaseFromDaysOut(daysOut) {{
    if (daysOut <= 0) return 'race';
    if (daysOut <= 6) return 'taper';
    if (daysOut <= 21) return 'build';
    return 'base';
  }}
  function racePhaseWord(key) {{
    const fallback = {{ race: 'Race day', taper: 'Taper', build: 'Build', base: 'Base' }}[key];
    return i18nText('cal_phase_' + key, fallback);
  }}
  function renderWeeklyRace() {{
    if (!raceTile) return;
    const races = window.__dawnPatrolRaces ? window.__dawnPatrolRaces.list() : [];
    const valueEl = raceTile.querySelector('.stat-value');
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const upcoming = races.filter(function (r) {{ return new Date(r.date + 'T00:00:00') >= today; }})
      .sort(function (a, b) {{ return a.date < b.date ? -1 : (a.date > b.date ? 1 : 0); }});
    if (!upcoming.length) {{
      valueEl.textContent = i18nText('weekly_no_race', 'None scheduled');
      valueEl.style.fontSize = '15px';
      return;
    }}
    const next = upcoming[0];
    const days = Math.round((new Date(next.date + 'T00:00:00') - today) / 86400000);
    const weeks = days / 7;
    valueEl.textContent = days <= 0 ? racePhaseWord('race')
      : isZh() ? '距離 ' + next.name + ' 還有 ' + (weeks >= 1.5 ? weeks.toFixed(1) + ' 週' : days + ' 天')
      : (weeks >= 1.5 ? weeks.toFixed(1) + 'w to ' + next.name : days + 'd to ' + next.name);
    valueEl.style.fontSize = '15px';
    let sub = raceTile.querySelector('.stat-sub');
    if (!sub) {{
      sub = document.createElement('div');
      sub.className = 'stat-sub';
      raceTile.appendChild(sub);
    }}
    sub.textContent = [next.date, next.distance || null, days > 0 ? racePhaseWord(racePhaseFromDaysOut(days)) : null]
      .filter(Boolean).join(' · ');
  }}

  window.__dawnPatrolRenderWeeklyNutrition = renderWeeklyNutrition;
  window.__dawnPatrolRenderWeeklyRace = renderWeeklyRace;
  renderWeeklyNutrition();
  renderWeeklyRace();
}})();
(function () {{
  // Fuel page: last 7 days of real target bands (embedded at build time,
  // same band logic as "today"'s target) against carbs actually logged —
  // the food log itself only lives in this browser's localStorage, so this
  // reads it back out per day rather than tracking it server-side. A day
  // with no localStorage entry renders as a short grey tick (not logged),
  // never as a zero — those are different facts.
  const stripEl = document.getElementById('nutrition-trend-strip');
  const labelsEl = document.getElementById('nutrition-trend-labels');
  if (!stripEl) return;
  const NUTRITION_TREND_DAYS = {nutrition_trend_targets_json};
  const STATUS_COLORS = {status_colors_json};

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}

  function renderNutritionTrend() {{
    stripEl.innerHTML = '';
    labelsEl.innerHTML = '';
    const maxCarb = Math.max(1, ...NUTRITION_TREND_DAYS.map(function (d) {{ return d.carb_hi || 0; }}));
    NUTRITION_TREND_DAYS.forEach(function (d) {{
      let raw;
      try {{ raw = localStorage.getItem('dawnpatrol-foodlog-' + d.date); }} catch (e) {{ raw = null; }}
      const entries = (function () {{
        if (!raw) return [];
        try {{
          const parsed = JSON.parse(raw);
          return Array.isArray(parsed) ? parsed : (parsed.entries || []);
        }} catch (e) {{ return []; }}
      }})();
      const bar = document.createElement('div');
      bar.className = 'season-bar';
      bar.tabIndex = 0;
      if (!entries.length) {{
        bar.style.height = '4%';
        bar.style.background = 'var(--border)';
        const tip = d.date + ': ' + i18nText('nutrition_trend_not_logged', 'not logged');
        bar.setAttribute('data-tip', tip);
        bar.setAttribute('aria-label', tip);
      }} else {{
        const carbSum = entries.reduce(function (s, e) {{ return s + (e.carbs || 0); }}, 0);
        bar.style.height = Math.max(4, Math.min(100, (carbSum / maxCarb) * 100)) + '%';
        const metTarget = d.carb_lo != null && carbSum >= d.carb_lo;
        bar.style.background = d.carb_lo == null ? 'var(--accent)' : (metTarget ? STATUS_COLORS.good : STATUS_COLORS.warning);
        const bandTxt = d.carb_lo != null ? ' (target ' + d.carb_lo + '-' + d.carb_hi + 'g)' : '';
        const tip = d.date + ': ' + carbSum + 'g carbs' + bandTxt;
        bar.setAttribute('data-tip', tip);
        bar.setAttribute('aria-label', tip);
      }}
      stripEl.appendChild(bar);
      const lbl = document.createElement('span');
      lbl.textContent = d.date.slice(5).replace('-', '/');
      labelsEl.appendChild(lbl);
    }});
  }}

  window.__dawnPatrolRenderNutritionTrend = renderNutritionTrend;
  renderNutritionTrend();
}})();
(function () {{
  // Nutrition history: hydration over the same 7 days as the carb trend
  // above, which meals actually got logged each day, and a scannable
  // day-by-day list over the fuller 14-day backfill window — three
  // read-only views over the same per-day localStorage food logs the
  // quick-add log already reads, nothing new stored.
  const hydStripEl = document.getElementById('hydration-trend-strip');
  const hydLabelsEl = document.getElementById('hydration-trend-labels');
  const mealGridEl = document.getElementById('meal-timing-grid');
  const historyListEl = document.getElementById('nutrition-history-list');
  if (!hydStripEl && !mealGridEl && !historyListEl) return;
  const NUTRITION_TREND_DAYS = {nutrition_trend_targets_json};
  const NUTRITION_DAY_BUNDLES = {nutrition_day_bundles_json};
  const STATUS_COLORS = {status_colors_json};

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}

  function isoParts(d) {{
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }}
  const todayIso = isoParts(new Date());
  const yesterdayD = new Date();
  yesterdayD.setDate(yesterdayD.getDate() - 1);
  const yesterdayIso = isoParts(yesterdayD);
  function dateLabel(iso) {{
    if (iso === todayIso) return i18nText('date_today', 'Today');
    if (iso === yesterdayIso) return i18nText('date_yesterday', 'Yesterday');
    try {{
      return new Date(iso + 'T00:00:00').toLocaleDateString(undefined, {{ month: 'short', day: 'numeric' }});
    }} catch (e) {{ return iso; }}
  }}

  function dayLog(iso) {{
    let raw;
    try {{ raw = localStorage.getItem('dawnpatrol-foodlog-' + iso); }} catch (e) {{ raw = null; }}
    if (!raw) return null;
    try {{
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? {{ entries: parsed, water: 0 }} : {{ entries: parsed.entries || [], water: parsed.water || 0 }};
    }} catch (e) {{ return null; }}
  }}

  function jumpToDate(iso) {{
    if (typeof window.__dawnPatrolSwitchFoodLogDate === 'function') window.__dawnPatrolSwitchFoodLogDate(iso);
    const foodLog = document.getElementById('food-log');
    if (foodLog) foodLog.scrollIntoView({{ behavior: 'smooth', block: 'start' }});
  }}

  function renderHydrationTrend() {{
    if (!hydStripEl) return;
    hydStripEl.innerHTML = '';
    hydLabelsEl.innerHTML = '';
    const maxWater = Math.max(1, ...NUTRITION_TREND_DAYS.map(function (d) {{ return d.water_target || 0; }}));
    NUTRITION_TREND_DAYS.forEach(function (d) {{
      const log = dayLog(d.date);
      const bar = document.createElement('div');
      bar.className = 'season-bar';
      bar.tabIndex = 0;
      if (!log) {{
        bar.style.height = '4%';
        bar.style.background = 'var(--border)';
        const tip = d.date + ': ' + i18nText('nutrition_trend_not_logged', 'not logged');
        bar.setAttribute('data-tip', tip);
        bar.setAttribute('aria-label', tip);
      }} else {{
        bar.style.height = Math.max(4, Math.min(100, (log.water / maxWater) * 100)) + '%';
        const metTarget = d.water_target != null && log.water >= d.water_target;
        bar.style.background = d.water_target == null ? 'var(--accent)' : (metTarget ? STATUS_COLORS.good : STATUS_COLORS.warning);
        const targetTxt = d.water_target != null ? ' (target ' + d.water_target + 'ml)' : '';
        const tip = d.date + ': ' + log.water + 'ml' + targetTxt;
        bar.setAttribute('data-tip', tip);
        bar.setAttribute('aria-label', tip);
      }}
      bar.addEventListener('click', function () {{ jumpToDate(d.date); }});
      hydStripEl.appendChild(bar);
      const lbl = document.createElement('span');
      lbl.textContent = d.date.slice(5).replace('-', '/');
      hydLabelsEl.appendChild(lbl);
    }});
  }}

  const MEAL_SLOTS = ['breakfast', 'lunch', 'dinner'];
  function mealLabel(slot) {{
    const fallback = {{ breakfast: 'Breakfast', lunch: 'Lunch', dinner: 'Dinner' }}[slot];
    return i18nText('meal_' + slot, fallback || slot);
  }}

  function renderMealTiming() {{
    if (!mealGridEl) return;
    mealGridEl.innerHTML = '';
    NUTRITION_TREND_DAYS.forEach(function (d) {{
      const log = dayLog(d.date);
      const loggedMeals = log ? log.entries.map(function (e) {{ return e.meal; }}) : [];
      const col = document.createElement('div');
      col.className = 'meal-timing-day';
      col.tabIndex = 0;
      const summary = MEAL_SLOTS.filter(function (slot) {{ return loggedMeals.indexOf(slot) !== -1; }})
        .map(mealLabel).join(', ') || i18nText('nutrition_history_not_logged', 'Not logged');
      const tip = d.date + ': ' + summary;
      col.setAttribute('data-tip', tip);
      col.setAttribute('aria-label', tip);
      MEAL_SLOTS.forEach(function (slot) {{
        const dot = document.createElement('span');
        dot.className = 'meal-timing-dot' + (loggedMeals.indexOf(slot) !== -1 ? ' logged' : '');
        col.appendChild(dot);
      }});
      const lbl = document.createElement('span');
      lbl.className = 'meal-timing-day-label';
      lbl.textContent = d.date.slice(5).replace('-', '/');
      col.appendChild(lbl);
      col.addEventListener('click', function () {{ jumpToDate(d.date); }});
      mealGridEl.appendChild(col);
    }});
  }}

  function renderHistoryList() {{
    if (!historyListEl) return;
    historyListEl.innerHTML = '';
    NUTRITION_DAY_BUNDLES.slice().reverse().forEach(function (b) {{
      const log = dayLog(b.date);
      const row = document.createElement('button');
      row.type = 'button';
      row.className = 'nutrition-history-row';

      const dot = document.createElement('span');
      dot.className = 'nutrition-history-dot';
      const dateEl = document.createElement('span');
      dateEl.className = 'nutrition-history-date';
      dateEl.textContent = dateLabel(b.date);
      const macroEl = document.createElement('span');

      if (!log || !log.entries.length) {{
        macroEl.className = 'nutrition-history-empty';
        macroEl.textContent = i18nText('nutrition_history_not_logged', 'Not logged');
      }} else {{
        macroEl.className = 'nutrition-history-macros';
        const carbs = log.entries.reduce(function (s, e) {{ return s + (e.carbs || 0); }}, 0);
        const protein = log.entries.reduce(function (s, e) {{ return s + (e.protein || 0); }}, 0);
        macroEl.textContent = carbs + 'g / ' + protein + 'g / ' + log.water + 'ml';
        const metTarget = b.carb_lo != null && carbs >= b.carb_lo;
        dot.style.background = b.carb_lo == null ? 'var(--accent)' : (metTarget ? STATUS_COLORS.good : STATUS_COLORS.warning);
      }}

      row.appendChild(dot);
      row.appendChild(dateEl);
      row.appendChild(macroEl);
      row.addEventListener('click', function () {{ jumpToDate(b.date); }});
      historyListEl.appendChild(row);
    }});
  }}

  renderHydrationTrend();
  renderMealTiming();
  renderHistoryList();
  window.__dawnPatrolRenderNutritionHistory = function () {{
    renderHydrationTrend();
    renderMealTiming();
    renderHistoryList();
  }};
}})();
(function () {{
  // Season timeline: real weekly volume (embedded at build time, left of
  // today) next to planned base/build/taper phase per week (computed
  // client-side from the nearest saved race, right of today) — the "zoomed
  // out" view none of the other sections give.
  const stripEl = document.getElementById('season-strip');
  const labelsEl = document.getElementById('season-labels');
  const legendEl = document.getElementById('season-legend');
  const noteEl = document.getElementById('season-note');
  if (!stripEl) return;
  const SEASON_WEEKS = {season_weeks_json};
  const STATUS_COLORS = {status_colors_json};

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}
  function phaseWord(key) {{
    const fallback = {{ race: 'Race day', taper: 'Taper', build: 'Build', base: 'Base' }}[key];
    return i18nText('cal_phase_' + key, fallback);
  }}
  function phaseColor(phase) {{
    if (phase === 'race') return 'var(--accent)';
    if (phase === 'taper') return STATUS_COLORS.warning;
    if (phase === 'build') return STATUS_COLORS.good;
    return STATUS_COLORS.unknown;
  }}
  function mondayOf(d) {{
    const day = new Date(d);
    const diff = (day.getDay() + 6) % 7;
    day.setDate(day.getDate() - diff);
    day.setHours(0, 0, 0, 0);
    return day;
  }}
  function shortLabel(iso) {{
    return iso.slice(5).replace('-', '/');
  }}

  function render() {{
    stripEl.innerHTML = '';
    labelsEl.innerHTML = '';
    legendEl.innerHTML = '';

    const maxHours = Math.max(1, ...SEASON_WEEKS.map(function (w) {{ return w.hours; }}));
    SEASON_WEEKS.forEach(function (w, i) {{
      const bar = document.createElement('div');
      bar.className = 'season-bar';
      bar.tabIndex = 0;
      bar.style.height = Math.max(4, (w.hours / maxHours) * 100) + '%';
      const tip = w.week_start + ': ' + w.hours + 'h';
      bar.setAttribute('data-tip', tip);
      bar.setAttribute('aria-label', tip);
      stripEl.appendChild(bar);
      const lbl = document.createElement('span');
      if (i === 0 || i === SEASON_WEEKS.length - 1) lbl.textContent = shortLabel(w.week_start);
      labelsEl.appendChild(lbl);
    }});

    const races = window.__dawnPatrolRaces ? window.__dawnPatrolRaces.list() : [];
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const upcoming = races.filter(function (r) {{ return new Date(r.date + 'T00:00:00') >= today; }})
      .sort(function (a, b) {{ return a.date < b.date ? -1 : (a.date > b.date ? 1 : 0); }});
    const nextRace = upcoming[0];

    let firstFuture = true;
    if (nextRace) {{
      const raceDate = new Date(nextRace.date + 'T00:00:00');
      let cursor = mondayOf(today);
      let guard = 0;
      while (cursor <= raceDate && guard < 60) {{
        guard++;
        const daysOut = Math.round((raceDate - cursor) / 86400000);
        let phase;
        if (daysOut <= 0) phase = 'race';
        else if (daysOut <= 6) phase = 'taper';
        else if (daysOut <= 21) phase = 'build';
        else phase = 'base';
        const seg = document.createElement('div');
        seg.className = 'season-bar phase' + (firstFuture ? ' today' : '');
        seg.tabIndex = 0;
        seg.style.background = phaseColor(phase);
        const tip = phaseWord(phase) + (phase === 'race' ? ' — ' + nextRace.name : '');
        seg.setAttribute('data-tip', tip);
        seg.setAttribute('aria-label', tip);
        stripEl.appendChild(seg);
        const lbl = document.createElement('span');
        if (firstFuture || phase === 'race') lbl.textContent = shortLabel(cursor.toISOString().slice(0, 10));
        labelsEl.appendChild(lbl);
        firstFuture = false;
        cursor = new Date(cursor);
        cursor.setDate(cursor.getDate() + 7);
      }}
      noteEl.removeAttribute('data-i18n');
      noteEl.textContent = i18nText('season_note', 'Left of today: actual weekly hours ridden. Right of today: planned phase leading into your next race.');
    }} else {{
      noteEl.removeAttribute('data-i18n');
      noteEl.textContent = i18nText('cal_no_race', "No race scheduled yet — tell the coach chat below about an upcoming race and it'll add it here.");
    }}

    [['season_actual', 'Actual', {SERIES_AQUA!r}], ['cal_phase_base', 'Base', STATUS_COLORS.unknown],
     ['cal_phase_build', 'Build', STATUS_COLORS.good], ['cal_phase_taper', 'Taper', STATUS_COLORS.warning],
     ['cal_phase_race', 'Race day', 'var(--accent)']].forEach(function (row) {{
      const chip = document.createElement('span');
      chip.className = 'legend-chip';
      const i = document.createElement('i');
      i.style.background = row[2];
      chip.appendChild(i);
      chip.appendChild(document.createTextNode(i18nText(row[0], row[1])));
      legendEl.appendChild(chip);
    }});
  }}

  window.__dawnPatrolRenderSeason = render;
  render();
}})();
(function () {{
  // Training calendar. Past/today cells render from CALENDAR_DAYS, embedded
  // at build time from real synced Garmin data. Future cells render a
  // periodization phase computed client-side from race dates kept in the
  // artifact's shared `db` store — races are added/removed either here or,
  // more usually, by the coach chat below (see window.__dawnPatrolRaces,
  // which the coach's tool calls use).
  const CALENDAR_DAYS = {calendar_days_json};
  const RIDE_STATUS = {ride_type_status_json};
  const STATUS_COLORS = {status_colors_json};
  const LOCALE_MAP = {{ en: 'en-US', 'zh-Hant': 'zh-Hant', ja: 'ja-JP', es: 'es-ES' }};
  const LANG_KEY = 'dawnpatrol-lang';

  const labelEl = document.getElementById('cal-label');
  const weekdaysEl = document.getElementById('cal-weekdays');
  const gridEl = document.getElementById('cal-grid');
  const detailEl = document.getElementById('cal-detail');
  const prevBtn = document.getElementById('cal-prev');
  const nextBtn = document.getElementById('cal-next');
  const todayBtn = document.getElementById('cal-today');
  if (!gridEl) return;

  let viewDate = new Date();
  viewDate.setDate(1);
  let selectedKey = null;
  let races = [];
  let racesCol = null;

  function getLang() {{
    try {{
      const saved = localStorage.getItem(LANG_KEY);
      if (saved && LOCALE_MAP[saved]) return saved;
    }} catch (e) {{ /* storage unavailable */ }}
    return 'en';
  }}
  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const entry = table[key];
    const lang = getLang();
    return (entry && entry[lang]) || fallback;
  }}
  function phaseWord(key) {{
    const fallback = {{ race: 'Race day', taper: 'Taper', build: 'Build', base: 'Base', rest: 'Rest' }}[key];
    return i18nText('cal_phase_' + key, fallback);
  }}
  function rideWord(label) {{
    const slug = String(label).toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '');
    return i18nText('ride_' + slug, label);
  }}
  function escapeHtml(s) {{
    const div = document.createElement('div');
    div.textContent = String(s == null ? '' : s);
    return div.innerHTML;
  }}
  function isoDate(d) {{
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }}
  function todayKey() {{ return isoDate(new Date()); }}

  function nextRaceFor(key) {{
    const upcoming = races.filter(function (r) {{ return r.date >= key; }})
      .sort(function (a, b) {{ return a.date < b.date ? -1 : (a.date > b.date ? 1 : 0); }});
    return upcoming[0] || null;
  }}
  function phaseForFuture(key) {{
    const race = nextRaceFor(key);
    if (!race) return {{ phase: null, race: null, daysOut: null }};
    const daysOut = Math.round((new Date(race.date + 'T00:00:00') - new Date(key + 'T00:00:00')) / 86400000);
    let phase;
    if (daysOut === 0) phase = 'race';
    else if (daysOut <= 6) phase = 'taper';
    else if (daysOut <= 21) phase = 'build';
    else phase = 'base';
    return {{ phase: phase, race: race, daysOut: daysOut }};
  }}
  function phaseColor(phase) {{
    if (phase === 'race') return 'var(--accent)';
    if (phase === 'taper') return STATUS_COLORS.warning;
    if (phase === 'build') return STATUS_COLORS.good;
    return STATUS_COLORS.unknown;
  }}

  function renderCalendar() {{
    const year = viewDate.getFullYear();
    const month = viewDate.getMonth();
    const locale = LOCALE_MAP[getLang()] || 'en-US';
    labelEl.textContent = new Intl.DateTimeFormat(locale, {{ month: 'long', year: 'numeric' }}).format(viewDate);

    weekdaysEl.innerHTML = '';
    const ref = new Date(2023, 0, 1); // a Sunday
    const wf = new Intl.DateTimeFormat(locale, {{ weekday: 'short' }});
    for (let i = 0; i < 7; i++) {{
      const d = new Date(ref);
      d.setDate(ref.getDate() + i);
      const span = document.createElement('span');
      span.textContent = wf.format(d);
      weekdaysEl.appendChild(span);
    }}

    gridEl.innerHTML = '';
    const firstOfMonth = new Date(year, month, 1);
    const gridStart = new Date(year, month, 1 - firstOfMonth.getDay());
    const today = todayKey();

    for (let i = 0; i < 42; i++) {{
      const cellDate = new Date(gridStart);
      cellDate.setDate(gridStart.getDate() + i);
      const key = isoDate(cellDate);
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'cal-cell';
      if (cellDate.getMonth() !== month) btn.classList.add('other-month');
      if (key === today) btn.classList.add('today');
      if (key === selectedKey) btn.classList.add('selected');

      const num = document.createElement('span');
      num.className = 'cal-daynum';
      num.textContent = String(cellDate.getDate());
      btn.appendChild(num);

      const day = CALENDAR_DAYS[key];
      const pill = document.createElement('span');
      pill.className = 'cal-pill';
      if (day) {{
        pill.textContent = day.ride ? rideWord(day.ride) : phaseWord('rest');
        pill.style.background = (day.ride && STATUS_COLORS[RIDE_STATUS[day.ride]]) || STATUS_COLORS.unknown;
        btn.appendChild(pill);
      }} else if (key >= today) {{
        const info = phaseForFuture(key);
        if (info.phase) {{
          pill.textContent = phaseWord(info.phase);
          pill.style.background = phaseColor(info.phase);
          btn.appendChild(pill);
        }}
      }}

      btn.addEventListener('click', function () {{ selectDay(key); }});
      gridEl.appendChild(btn);
    }}
  }}

  function selectDay(key) {{
    selectedKey = key;
    renderCalendar();
    detailEl.removeAttribute('data-i18n');
    const locale = LOCALE_MAP[getLang()] || 'en-US';
    const dateLabel = new Intl.DateTimeFormat(locale, {{ weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' }})
      .format(new Date(key + 'T00:00:00'));
    const lines = ['<p><b>' + escapeHtml(dateLabel) + '</b></p>'];
    const day = CALENDAR_DAYS[key];
    const today = todayKey();
    if (day) {{
      const bits = [];
      if (day.score != null) bits.push('Readiness ' + day.score + (day.level ? ' (' + escapeHtml(day.level) + ')' : ''));
      bits.push(day.ride ? escapeHtml(rideWord(day.ride)) : phaseWord('rest'));
      lines.push('<p>' + bits.join(' · ') + '</p>');
    }} else if (key < today) {{
      lines.push('<p class="muted">' + i18nText('cal_no_data', 'No data synced for this day yet.') + '</p>');
    }} else {{
      const info = phaseForFuture(key);
      if (info.phase) {{
        const daysTxt = info.daysOut + ' ' + i18nText('cal_days_away', 'days away');
        const raceLabel = info.race.name + (info.race.distance ? ' (' + info.race.distance + ')' : '');
        lines.push('<p><b>' + phaseWord(info.phase) + '</b> — ' + escapeHtml(raceLabel) + ' (' + daysTxt + ')</p>');
        lines.push('<p class="muted">' + i18nText('cal_phase_detail_' + info.phase, '') + '</p>');
      }} else {{
        lines.push('<p class="muted">' + i18nText('cal_no_race', 'No race scheduled yet.') + '</p>');
      }}
    }}
    detailEl.innerHTML = lines.join('');
  }}

  prevBtn.addEventListener('click', function () {{ viewDate.setMonth(viewDate.getMonth() - 1); renderCalendar(); }});
  nextBtn.addEventListener('click', function () {{ viewDate.setMonth(viewDate.getMonth() + 1); renderCalendar(); }});
  todayBtn.addEventListener('click', function () {{
    viewDate = new Date(); viewDate.setDate(1);
    selectDay(todayKey());
  }});
  window.__dawnPatrolRenderCalendar = renderCalendar;

  function slugify(s) {{
    return String(s).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60) || 'race';
  }}

  async function loadRaces() {{
    if (!racesCol) return;
    try {{
      const snap = await racesCol.orderBy('date', 'asc').get();
      races = snap.docs.map(function (d) {{ return Object.assign({{ id: d.id }}, d.data()); }});
    }} catch (e) {{ /* keep whatever we already had */ }}
    renderCalendar();
    renderRaceManagerList();
    if (selectedKey) selectDay(selectedKey);
    if (typeof window.__dawnPatrolRenderWeeklyRace === 'function') window.__dawnPatrolRenderWeeklyRace();
    if (typeof window.__dawnPatrolRenderSeason === 'function') window.__dawnPatrolRenderSeason();
    if (typeof window.__dawnPatrolRenderRaceChecklist === 'function') window.__dawnPatrolRenderRaceChecklist();
    if (typeof window.__dawnPatrolRenderTrainingPlan === 'function') window.__dawnPatrolRenderTrainingPlan();
    if (typeof window.__dawnPatrolRenderRacePlaybook === 'function') window.__dawnPatrolRenderRacePlaybook();
    if (typeof window.__dawnPatrolRenderCarbLoad === 'function') window.__dawnPatrolRenderCarbLoad();
    if (typeof window.__dawnPatrolRenderRaceDebrief === 'function') window.__dawnPatrolRenderRaceDebrief();
    if (typeof window.__dawnPatrolRenderRaceHistory === 'function') window.__dawnPatrolRenderRaceHistory();
    if (typeof window.__dawnPatrolRenderHomeSummary === 'function') window.__dawnPatrolRenderHomeSummary();
    if (typeof window.__dawnPatrolRenderStrengthRoutine === 'function') window.__dawnPatrolRenderStrengthRoutine();
  }}

  async function addRace(race) {{
    if (!racesCol) throw new Error('Calendar storage is unavailable in this view.');
    if (!race || !race.name || !/^\\d{{4}}-\\d{{2}}-\\d{{2}}$/.test(race.date || '')) {{
      throw new Error('A race needs a name and a date in YYYY-MM-DD format.');
    }}
    const id = slugify(race.name) + '-' + race.date;
    await racesCol.doc(id).set({{
      name: String(race.name).slice(0, 200),
      date: race.date,
      distance: race.distance ? String(race.distance).slice(0, 60) : '',
      location: race.location ? String(race.location).slice(0, 200) : '',
      addedAt: new Date().toISOString(),
    }});
    await loadRaces();
    return {{ id: id, name: race.name, date: race.date, distance: race.distance || '' }};
  }}

  async function removeRace(name) {{
    if (!racesCol) throw new Error('Calendar storage is unavailable in this view.');
    const needle = String(name || '').toLowerCase();
    const match = races.find(function (r) {{ return r.name && r.name.toLowerCase().indexOf(needle) !== -1; }});
    if (!match) throw new Error('No race found matching "' + name + '".');
    await racesCol.doc(match.id).delete();
    await loadRaces();
    return {{ removed: match.name }};
  }}

  window.__dawnPatrolRaces = {{
    list: function () {{ return races.slice(); }},
    add: addRace,
    remove: removeRace,
  }};

  // Manual add/remove form — a direct alternative to asking the coach chat
  // to add a race, for typing the date and distance in exactly rather than
  // hoping the AI parsed them correctly out of a sentence.
  const addNameInput = document.getElementById('race-add-name');
  const addDateInput = document.getElementById('race-add-date');
  const addDistanceInput = document.getElementById('race-add-distance');
  const addLocationInput = document.getElementById('race-add-location');
  const addBtn = document.getElementById('race-add-btn');
  const addStatusEl = document.getElementById('race-add-status');
  const managerListEl = document.getElementById('race-manager-list');

  function renderRaceManagerList() {{
    if (!managerListEl) return;
    managerListEl.innerHTML = '';
    if (!races.length) {{
      const p = document.createElement('p');
      p.className = 'nutrition-history-empty';
      p.textContent = i18nText('race_manager_empty', 'No races saved yet.');
      managerListEl.appendChild(p);
      return;
    }}
    const today = todayKey();
    const sorted = races.slice().sort(function (a, b) {{ return a.date < b.date ? -1 : (a.date > b.date ? 1 : 0); }});
    sorted.forEach(function (r) {{
      const row = document.createElement('div');
      row.className = 'injury-row' + (r.date < today ? ' resolved' : '');

      const dot = document.createElement('span');
      dot.className = 'injury-dot';
      dot.style.background = r.date < today ? 'var(--border)' : 'var(--accent)';

      const name = document.createElement('span');
      name.className = 'injury-part';
      name.textContent = r.name;

      const meta = document.createElement('span');
      meta.className = 'injury-meta';
      meta.textContent = [r.date, r.distance || null, r.location || null].filter(Boolean).join(' · ');

      const removeBtn = document.createElement('button');
      removeBtn.type = 'button';
      removeBtn.className = 'injury-resolve-btn';
      removeBtn.textContent = i18nText('race_manager_remove', 'Remove');
      removeBtn.addEventListener('click', async function () {{
        removeBtn.disabled = true;
        try {{ await removeRace(r.name); }} catch (e) {{ /* best effort only */ }}
      }});

      row.appendChild(dot);
      row.appendChild(name);
      row.appendChild(meta);
      row.appendChild(removeBtn);
      managerListEl.appendChild(row);
    }});
  }}

  if (addBtn) {{
    addBtn.addEventListener('click', async function () {{
      const name = addNameInput.value.trim();
      const date = addDateInput.value;
      if (!name || !/^\\d{{4}}-\\d{{2}}-\\d{{2}}$/.test(date || '')) {{
        addStatusEl.hidden = false;
        addStatusEl.textContent = i18nText('race_manager_error', 'Needs a race name and a valid date.');
        return;
      }}
      addBtn.disabled = true;
      try {{
        await addRace({{
          name: name,
          date: date,
          distance: addDistanceInput.value.trim(),
          location: addLocationInput.value.trim(),
        }});
        addNameInput.value = '';
        addDateInput.value = '';
        addDistanceInput.value = '';
        addLocationInput.value = '';
        addStatusEl.hidden = true;
      }} catch (e) {{
        addStatusEl.hidden = false;
        addStatusEl.textContent = (e && e.message) || i18nText('race_manager_error', 'Needs a race name and a valid date.');
      }} finally {{
        addBtn.disabled = false;
      }}
    }});
  }}

  renderCalendar();
  (async function () {{
    let db = null;
    try {{
      db = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('db') : null;
    }} catch (e) {{ db = null; }}
    if (db) {{
      racesCol = db.collection('races');
      await loadRaces();
    }}
  }})();
}})();
(function () {{
  // 14d/30d chart-range toggle: both ranges are pre-rendered server-side
  // (two full sets of SVG bars), this just shows/hides one set — no
  // re-render, no client-side chart library.
  const btns = document.querySelectorAll('.range-btn');
  const panels = {{ '14': document.getElementById('numbers-14'), '30': document.getElementById('numbers-30') }};
  if (!btns.length) return;
  btns.forEach(function (btn) {{
    btn.addEventListener('click', function () {{
      const range = btn.getAttribute('data-range');
      btns.forEach(function (b) {{ b.classList.toggle('active', b === btn); }});
      Object.keys(panels).forEach(function (k) {{ if (panels[k]) panels[k].hidden = (k !== range); }});
    }});
  }});
}})();
(function () {{
  // Hover/focus tooltips for the two bar charts, delegated at the document
  // level so it works for every ".bar-col" regardless of which chart it's in.
  const tip = document.getElementById('chart-tooltip');
  function showTip(target, x, y) {{
    const text = target.getAttribute('data-tip');
    if (!text) return;
    tip.textContent = text;
    tip.classList.add('visible');
    const pad = 12;
    let left = x + pad;
    let top = y + pad;
    const rect = tip.getBoundingClientRect();
    if (left + rect.width > window.innerWidth - 8) left = x - rect.width - pad;
    if (top + rect.height > window.innerHeight - 8) top = y - rect.height - pad;
    tip.style.left = Math.max(8, left) + 'px';
    tip.style.top = Math.max(8, top) + 'px';
  }}
  function hideTip() {{ tip.classList.remove('visible'); }}

  const TIP_SELECTOR = '.bar-col, .season-bar, .meal-timing-day, .plan-auto-dot';
  document.addEventListener('pointermove', function (e) {{
    const col = e.target.closest && e.target.closest(TIP_SELECTOR);
    if (col) showTip(col, e.clientX, e.clientY); else hideTip();
  }});
  document.addEventListener('pointerleave', hideTip, true);
  document.addEventListener('focusin', function (e) {{
    const col = e.target.closest && e.target.closest(TIP_SELECTOR);
    if (col) {{
      const rect = col.getBoundingClientRect();
      showTip(col, rect.left + rect.width / 2, rect.top);
    }}
  }});
  document.addEventListener('focusout', function (e) {{
    if (e.target.closest && e.target.closest(TIP_SELECTOR)) hideTip();
  }});
}})();
(function () {{
  // Weekly digest (Coach page): one AI paragraph tying together plan
  // adherence, recovery trend and nutrition for the current week, so it
  // doesn't take visiting four separate cards to get "how did this week
  // actually go". Stored per week (keyed by that week's Monday) in the
  // artifact's db.
  const card = document.getElementById('weekly-digest-card');
  if (!card) return;
  const emptyEl = document.getElementById('digest-empty');
  const contentEl = document.getElementById('digest-content');
  const generateBtn = document.getElementById('digest-generate-btn');
  const regenerateBtn = document.getElementById('digest-regenerate-btn');
  const statusEl = document.getElementById('digest-status');
  const status2El = document.getElementById('digest-status-2');
  const textEl = document.getElementById('digest-text');
  const ATHLETE_CONTEXT = {athlete_context_js};

  function i18nText(key, fallback) {{
    const table = window.__I18N || {{}};
    const lang = (function () {{
      try {{ return localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ return 'en'; }}
    }})();
    const entry = table[key];
    return (entry && entry[lang]) || fallback;
  }}
  function isoDate(d) {{
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }}
  function addDays(iso, n) {{
    const d = new Date(iso + 'T00:00:00');
    d.setDate(d.getDate() + n);
    return isoDate(d);
  }}
  function mondayOf(iso) {{
    const d = new Date(iso + 'T00:00:00');
    const day = d.getDay();
    d.setDate(d.getDate() + (day === 0 ? -6 : 1 - day));
    return isoDate(d);
  }}
  const todayIso = isoDate(new Date());
  const weekStart = mondayOf(todayIso);
  function keyFor(ws) {{ return 'dawnpatrol-digest-' + ws; }}

  let sample = null;
  let db = null;
  let digestData = null;

  function loadLocal() {{
    try {{
      const raw = localStorage.getItem(keyFor(weekStart));
      return raw ? JSON.parse(raw) : null;
    }} catch (e) {{ return null; }}
  }}
  function persist() {{
    if (!digestData) return;
    try {{ localStorage.setItem(keyFor(weekStart), JSON.stringify(digestData)); }} catch (e) {{ /* best effort only */ }}
    if (db) db.doc('digests/' + weekStart).set(digestData).catch(function () {{ /* best effort only */ }});
  }}
  function weekPlanAdherence() {{
    try {{
      const races = window.__dawnPatrolRaces ? window.__dawnPatrolRaces.list() : [];
      const today = new Date();
      today.setHours(0, 0, 0, 0);
      const upcoming = races.filter(function (r) {{ return new Date(r.date + 'T00:00:00') >= today; }})
        .sort(function (a, b) {{ return a.date < b.date ? -1 : (a.date > b.date ? 1 : 0); }});
      const race = upcoming[0];
      if (!race) return '';
      const raceId = race.id || (race.name + race.date);
      const raw = localStorage.getItem('dawnpatrol-plan-' + raceId);
      const plan = raw ? JSON.parse(raw) : null;
      if (!plan || !plan.days) return '';
      const weekEnd = addDays(weekStart, 6);
      const thisWeek = plan.days.filter(function (d) {{ return d.date >= weekStart && d.date <= weekEnd; }});
      const due = thisWeek.filter(function (d) {{ return d.type !== 'rest' && d.date <= todayIso; }});
      if (!due.length) return '';
      const done = due.filter(function (d) {{ return d.completed; }}).length;
      return 'Training plan this week: ' + done + '/' + due.length + ' planned sessions checked off so far.';
    }} catch (e) {{ return ''; }}
  }}
  function weekRecoveryTrend() {{
    const lines = [];
    let cur = weekStart;
    while (cur <= todayIso) {{
      try {{
        const raw = localStorage.getItem('dawnpatrol-recovery-' + cur);
        const entry = raw ? JSON.parse(raw) : null;
        if (entry) lines.push(cur + ': soreness ' + entry.soreness + '/5, mood ' + entry.mood + '/5' + (entry.note ? ' (' + entry.note + ')' : ''));
      }} catch (e) {{ /* skip */ }}
      cur = addDays(cur, 1);
    }}
    return lines.length ? 'Self-reported recovery check-ins this week:\\n' + lines.join('\\n') : '';
  }}

  function showText(text) {{
    emptyEl.hidden = true;
    contentEl.hidden = false;
    textEl.textContent = text;
  }}

  async function generate() {{
    if (!sample) return;
    generateBtn.disabled = true;
    if (regenerateBtn) regenerateBtn.disabled = true;
    const statusTarget = contentEl.hidden ? statusEl : status2El;
    statusTarget.hidden = false;
    statusTarget.textContent = i18nText('digest_generating', 'Putting your week together…');
    const extra = [weekPlanAdherence(), weekRecoveryTrend()].filter(Boolean).join('\\n\\n');
    const prompt = 'You are this athlete\\'s coach, writing a short end-of-week note. Today is ' + todayIso +
      ' (week starting ' + weekStart + ').\\n\\n' + (extra ? extra + '\\n\\n' : '') +
      'Using the real synced training, readiness and nutrition data below, write a 3-5 sentence "how this ' +
      'week actually went" summary — plan adherence, recovery trend, and anything nutrition-related worth ' +
      'flagging, woven into one short note, not a bullet list. Be specific and cite real numbers, and be ' +
      'honest if the week was rough, not just encouraging.\\n\\n' + ATHLETE_CONTEXT;
    try {{
      const result = await sample(prompt, {{ modelTier: 'default' }});
      digestData = {{ weekStart: weekStart, text: (result && result.text) || '', generatedAt: new Date().toISOString() }};
      persist();
      statusTarget.hidden = true;
      showText(digestData.text);
    }} catch (e) {{
      const code = e && e.code;
      const copy = {{
        not_granted: "You'd need to allow this artifact to use Claude for this.",
        rate_limited: 'Too many requests at once — try again in a bit.',
      }};
      statusTarget.textContent = (e && e.text) || copy[code] || i18nText('digest_error', "Couldn't put your week together — try again.");
    }} finally {{
      generateBtn.disabled = false;
      if (regenerateBtn) regenerateBtn.disabled = false;
    }}
  }}

  if (generateBtn) generateBtn.addEventListener('click', generate);
  if (regenerateBtn) regenerateBtn.addEventListener('click', generate);

  (async function () {{
    try {{
      sample = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('sample') : null;
    }} catch (e) {{ sample = null; }}
    try {{
      db = (window.claude && typeof window.claude.use === 'function') ? await window.claude.use('db') : null;
    }} catch (e) {{ db = null; }}
    let loaded = null;
    if (db) {{
      try {{
        const snap = await db.doc('digests/' + weekStart).get();
        if (snap.exists) loaded = snap.data();
      }} catch (e) {{ /* fall through to local cache */ }}
    }}
    if (!loaded) loaded = loadLocal();
    if (loaded && loaded.weekStart === weekStart && loaded.text) {{
      digestData = loaded;
      persist();
      showText(loaded.text);
    }}
  }})();
}})();
(function () {{
  const ATHLETE_CONTEXT = {athlete_context_js};
  const emptyEl = document.getElementById('coach-empty');
  const messagesEl = document.getElementById('coach-messages');
  const chipsEl = document.getElementById('coach-chips');
  const formEl = document.getElementById('coach-form');
  const inputEl = document.getElementById('coach-input');
  const sendBtn = document.getElementById('coach-send');
  const clearBtn = document.getElementById('coach-clear');
  let sample = null;
  let busy = false;

  // Chat history persists on this device only (sample() itself has no
  // memory between calls — this is what makes the conversation feel
  // continuous across reloads). Capped in pairs so the prompt sent to
  // sample() never approaches its 64KB limit as the history grows.
  const HISTORY_KEY = 'dawnpatrol-coach-history';
  const MAX_TURNS = 40;

  function loadHistory() {{
    try {{
      const raw = localStorage.getItem(HISTORY_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed : [];
    }} catch (e) {{ return []; }}
  }}
  function saveHistory() {{
    try {{ localStorage.setItem(HISTORY_KEY, JSON.stringify(turns)); }} catch (e) {{ /* best effort only */ }}
  }}

  let turns = loadHistory();

  // Lets the coach read/write the training calendar built above (see
  // window.__dawnPatrolRaces). It never has live internet access, so it's
  // told explicitly to ask the athlete to confirm any race date rather than
  // guess one — add_race only ever runs on an explicit human-confirmed date.
  const RACE_TOOLS = [
    {{
      name: 'add_race',
      description: "Save a race to the athlete's training calendar. Only call this after the athlete has explicitly confirmed the exact date themselves — you have no live internet access, so never guess a real-world race's date on your own. Returns the saved race.",
      inputSchema: {{
        type: 'object',
        properties: {{
          name: {{ type: 'string', description: 'Race name' }},
          date: {{ type: 'string', description: 'ISO date, YYYY-MM-DD, confirmed by the athlete' }},
          distance: {{ type: 'string', description: "Optional race distance/category as the athlete describes it, e.g. 'Sprint', 'Olympic', '70.3', '5K' — ask if they haven't said" }},
          location: {{ type: 'string', description: 'Optional location' }},
        }},
        required: ['name', 'date'],
      }},
      execute: async function (input) {{
        const saved = await window.__dawnPatrolRaces.add({{
          name: String(input.name || ''),
          date: String(input.date || ''),
          distance: input.distance ? String(input.distance) : '',
          location: input.location ? String(input.location) : '',
        }});
        return {{ ok: true, saved: saved }};
      }},
    }},
    {{
      name: 'remove_race',
      description: "Remove a race from the training calendar — e.g. the athlete says it's cancelled or was added by mistake. Matches by (partial) name.",
      inputSchema: {{
        type: 'object',
        properties: {{ name: {{ type: 'string' }} }},
        required: ['name'],
      }},
      execute: async function (input) {{
        const result = await window.__dawnPatrolRaces.remove(String(input.name || ''));
        return {{ ok: true, removed: result.removed }};
      }},
    }},
  ];

  function racesBlock() {{
    const races = window.__dawnPatrolRaces ? window.__dawnPatrolRaces.list() : [];
    if (!races.length) return '  (none saved yet)';
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    return races.map(function (r) {{
      const days = Math.round((new Date(r.date + 'T00:00:00') - today) / 86400000);
      const tags = [r.distance || null, r.location || null].filter(Boolean).join(', ');
      return '  ' + r.date + ' — ' + r.name + (tags ? ' (' + tags + ')' : '') + ' — ' + days + ' days away';
    }}).join('\\n');
  }}

  function buildContext() {{
    return ATHLETE_CONTEXT +
      '\\n\\nRACE CALENDAR (from the athlete\\'s own training calendar):\\n' + racesBlock() +
      '\\n\\nYou can maintain this calendar with the add_race and remove_race tools. ' +
      'You have no live internet access: if the athlete names a real race, answer from your ' +
      'own knowledge only if you are genuinely confident, and otherwise say plainly that you ' +
      "are not sure of the exact date and ask them to confirm or correct it. Never call " +
      'add_race on an unconfirmed guess — only once the athlete has stated or confirmed the ' +
      'date themselves. When a race is saved, you can reason about training phase from how ' +
      'many days away it is (roughly: race day itself, 1-6 days out is taper, 7-21 days out ' +
      'is build, further out is base/normal training) — the calendar above the chat shows the ' +
      'same phases visually.';
  }}

  function addBubble(role, text) {{
    const div = document.createElement('div');
    div.className = 'bubble ' + role;
    div.textContent = text;
    messagesEl.appendChild(div);
    messagesEl.scrollTop = messagesEl.scrollHeight;
    return div;
  }}

  async function ask(question) {{
    if (!sample || busy || !question.trim()) return;
    busy = true;
    sendBtn.disabled = true;
    addBubble('user', question);
    turns.push({{ role: 'user', content: question }});
    const replyEl = addBubble('assistant', 'Thinking…');
    replyEl.classList.add('ed-thinking');
    try {{
      const {{ text }} = await sample(
        [{{ role: 'user', content: buildContext() }}, ...turns],
        {{
          cache: false,
          modelTier: 'default',
          tools: (window.__dawnPatrolRaces ? RACE_TOOLS : undefined),
          onText: function (u) {{ replyEl.classList.remove('ed-thinking'); replyEl.textContent = u.text; messagesEl.scrollTop = messagesEl.scrollHeight; }},
        }}
      );
      turns.push({{ role: 'assistant', content: text }});
      while (turns.length > MAX_TURNS) turns.splice(0, 2);
      saveHistory();
      if (clearBtn) clearBtn.hidden = false;
    }} catch (e) {{
      const code = e && e.code;
      const copy = {{
        not_granted: "You'd need to allow this artifact to use Claude to chat here.",
        rate_limited: 'Too many questions at once — try again in a bit.',
        session_expired: 'Your session expired — reload the page to keep chatting.',
        refused: "Claude didn't answer that one — try rephrasing.",
        tools_unavailable: "This view can't update the calendar right now — try asking without adding a race.",
      }};
      replyEl.classList.remove('ed-thinking');
      replyEl.textContent = (e && e.text) || copy[code] || "Couldn't get an answer just now — try again.";
      if (turns.length && turns[turns.length - 1].role === 'user') turns.pop();
    }} finally {{
      replyEl.classList.remove('ed-thinking');
      busy = false;
      sendBtn.disabled = false;
    }}
  }}

  formEl.addEventListener('submit', function (e) {{
    e.preventDefault();
    const q = inputEl.value;
    inputEl.value = '';
    ask(q);
  }});

  chipsEl.addEventListener('click', function (e) {{
    const btn = e.target.closest('button[data-q]');
    if (btn) ask(btn.getAttribute('data-q'));
  }});

  if (clearBtn) {{
    clearBtn.addEventListener('click', function () {{
      if (!turns.length) return;
      if (!window.confirm('Clear your chat history with the coach?')) return;
      turns = [];
      saveHistory();
      messagesEl.innerHTML = '';
    }});
  }}

  (async function () {{
    if (turns.length) {{
      turns.forEach(function (turn) {{ addBubble(turn.role, turn.content); }});
      messagesEl.hidden = false;
      if (clearBtn) clearBtn.hidden = false;
    }}
    try {{
      sample = (window.claude && typeof window.claude.use === 'function')
        ? await window.claude.use('sample')
        : null;
    }} catch (err) {{
      sample = null;
    }}
    if (!sample) {{
      emptyEl.classList.remove('coach-skel');
      emptyEl.setAttribute('data-i18n', 'coach_needs_artifact');
      emptyEl.textContent = (function () {{
        const entry = (window.__I18N || {{}}).coach_needs_artifact;
        let lang = 'en';
        try {{ lang = localStorage.getItem('dawnpatrol-lang') || 'en'; }} catch (e) {{ /* default */ }}
        return (entry && entry[lang]) || 'Coach chat only works when this page is opened as a Claude artifact.';
      }})();
      return;
    }}
    emptyEl.hidden = true;
    messagesEl.hidden = false;
    chipsEl.hidden = false;
    formEl.hidden = false;
    if (clearBtn) clearBtn.hidden = !turns.length;
  }})();
}})();
(function () {{
  // Unread indicators: a red dot on any sidebar item whose page content
  // differs from what it looked like the last time it was opened. Runs
  // last (after every other section has finished its own synchronous
  // render), so each page's hash reflects what's actually on screen, not
  // a pre-render snapshot. First-ever load (or any page with no baseline
  // yet, e.g. one added after the viewer's first visit) just seeds a
  // baseline with no dot — nothing is "unread" before there's a "last
  // seen" to compare against.
  const navBtns = document.querySelectorAll('.nav-item[data-page]');
  const pages = document.querySelectorAll('.page');
  if (!navBtns.length || !pages.length) return;
  const INIT_KEY = 'dawnpatrol-notif-init-v2';

  function hashText(s) {{
    let h = 0;
    for (let i = 0; i < s.length; i++) {{ h = (h * 31 + s.charCodeAt(i)) | 0; }}
    return String(h);
  }}
  function seenKey(id) {{ return 'dawnpatrol-seen2-' + id; }}
  // Only the words and numbers on a page count as its content: animation
  // styles, opened cards and route maps built on demand don't, and a number
  // that is mid count-up is read as its final value.
  function pageText(page) {{
    const walker = document.createTreeWalker(page, NodeFilter.SHOW_TEXT, {{
      acceptNode: function (n) {{
        const el = n.parentNode;
        const p = el && el.nodeName;
        if (p === 'SCRIPT' || p === 'STYLE') return NodeFilter.FILTER_REJECT;
        // A route map's live readout changes while it plays; the map itself
        // is drawn from the same activity data shown in text elsewhere.
        if (el && el.closest && el.closest('.act-map')) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      }}
    }});
    const finalOf = window.__enduralFinalText;
    let out = '', n;
    while ((n = walker.nextNode())) {{
      const f = finalOf && n.parentNode ? finalOf(n.parentNode) : undefined;
      out += (f !== undefined ? f : n.nodeValue) + '\u0001';
    }}
    return out;
  }}
  function currentHash(id) {{
    const page = document.getElementById('page-' + id);
    return page ? hashText(pageText(page)) : null;
  }}
  // Hashing reads a whole page, so it waits until entrances have settled and
  // the browser is idle; it never delays showing a page.
  const whenIdle = function (fn) {{
    setTimeout(function () {{
      if (window.requestIdleCallback) window.requestIdleCallback(fn, {{ timeout: 2000 }});
      else fn();
    }}, 1600);
  }};

  function markSeen(id) {{
    const btn = Array.prototype.find.call(navBtns, function (b) {{ return b.getAttribute('data-page') === id; }});
    if (btn) btn.classList.remove('has-unread');
    whenIdle(function () {{
      const h = currentHash(id);
      if (h === null) return;
      try {{ localStorage.setItem(seenKey(id), h); }} catch (e) {{ /* best effort only */ }}
    }});
  }}
  window.__dawnPatrolMarkPageSeen = markSeen;

  let initialized = true;
  try {{ initialized = localStorage.getItem(INIT_KEY) === '1'; }} catch (e) {{ initialized = true; }}

  // The page on screen when the dashboard opens is being read right now.
  const activeBtn = Array.prototype.find.call(navBtns, function (b) {{ return b.classList.contains('active'); }});
  const openedId = activeBtn ? activeBtn.getAttribute('data-page') : null;
  whenIdle(function () {{
    navBtns.forEach(function (btn) {{
      const id = btn.getAttribute('data-page');
      const h = currentHash(id);
      if (h === null) return;
      let seen = null;
      try {{ seen = localStorage.getItem(seenKey(id)); }} catch (e) {{ seen = null; }}
      if (!initialized || seen === null || id === openedId) {{
        try {{ localStorage.setItem(seenKey(id), h); }} catch (e) {{ /* best effort only */ }}
        return;
      }}
      if (seen !== h && !btn.classList.contains('active')) btn.classList.add('has-unread');
    }});
    if (!initialized) {{
      try {{ localStorage.setItem(INIT_KEY, '1'); }} catch (e) {{ /* best effort only */ }}
    }}
  }});
}})();
</script>
<script>{project_js}</script>
<script>{school_js}</script>
<script>{power_js}</script>
<script>{rollstretch_js}</script>
</body>
</html>
"""

    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    if DEMO:
        html_out = demo_page(html_out, span_txt, demo_food)
    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(html_out)
    print(f"Wrote {OUT_HTML}")


if __name__ == "__main__":
    main()
