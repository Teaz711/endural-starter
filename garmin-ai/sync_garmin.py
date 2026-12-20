#!/usr/bin/env python3
"""
Pull recent activities and daily wellness data from Garmin Connect and save
them as plain-English markdown notes plus a machine-readable data.json.

Read-only: this script never writes anything back to Garmin.

Auth:
  - Garmin's official Personal API, when GARMIN_API_KEY (env var) is set:
    used first for everything it covers (HRV, Body Battery, steps,
    activity lists and summaries). See garmin_official.py.
  - Reuses a cached session in TOKEN_DIR (env GARMIN_TOKEN_DIR, default
    "garmin-ai/.garmin_tokens") if one exists, so most runs need no
    credentials at all.
  - Otherwise logs in with GARMIN_EMAIL / GARMIN_PASSWORD (env vars), and
    if Garmin asks for a 2FA/MFA code, reads it from GARMIN_MFA_CODE (env
    var). If MFA is required and no code is available, it exits with a
    clear message instead of hanging (there is no terminal to prompt in
    CI). This login still supplies what the official API doesn't cover
    (Training Readiness, sleep, stress, daily summary, GPS tracks, splits,
    HR zones). With a key set, a failed login no longer stops the sync.

Usage:
  python sync_garmin.py --days 3
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import traceback
from datetime import date, timedelta
from pathlib import Path

from garminconnect import Garmin

import garmin_official
import maps

try:
    from garminconnect import (
        GarminConnectAuthenticationError,
        GarminConnectConnectionError,
    )
except ImportError:  # pragma: no cover - older/newer library versions
    GarminConnectAuthenticationError = Exception
    GarminConnectConnectionError = Exception

BASE_DIR = Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "garmin"
WELLNESS_DIR = OUT_DIR / "wellness"
ACTIVITIES_DIR = OUT_DIR / "activities"
DATA_JSON = OUT_DIR / "data.json"
DETAILS_DIR = OUT_DIR / "details"
MAPS_DIR = OUT_DIR / "maps"
# Full Strava-style detail (GPS track, streams, splits, zones) is kept for
# the newest activities; new ones are fetched a few per run so a backfill
# never hammers Garmin — hourly runs catch up within a couple of hours.
DETAIL_RECENT = 30
DETAIL_FETCH_CAP = 12
TRACK_POINTS = 600
MAP_ATTEMPTS = 3
TOKEN_DIR = Path(os.environ.get("GARMIN_TOKEN_DIR", str(BASE_DIR / ".garmin_tokens")))
API_STATUS_JSON = OUT_DIR / "api_status.json"
OFFICIAL_PROBE_JSON = OUT_DIR / "official_probe.json"


class LoginUnavailable(Exception):
    pass


def log(msg: str) -> None:
    print(msg, flush=True)


def dig(d, *paths, default=None):
    """Try several nested-key paths against a dict/list; return the first hit.

    Each path is a tuple of keys/indexes. Garmin's API shape varies by
    endpoint and has shifted over time, so we try a few known shapes and
    fall back gracefully instead of crashing the whole sync.
    """
    for path in paths:
        cur = d
        try:
            for key in path:
                if isinstance(key, int):
                    cur = cur[key]
                else:
                    cur = cur[key]
            if cur is not None:
                return cur
        except (KeyError, IndexError, TypeError):
            continue
    return default


def fmt_seconds(secs):
    if secs is None:
        return None
    secs = int(secs)
    h, rem = divmod(secs, 3600)
    m, _ = divmod(rem, 60)
    if h:
        return f"{h}h {m}m"
    return f"{m}m"


def slugify(text: str) -> str:
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text or "activity").strip("-").lower()
    return text or "activity"


def login() -> Garmin:
    TOKEN_DIR.mkdir(parents=True, exist_ok=True)
    try:
        garmin = Garmin()
        garmin.login(str(TOKEN_DIR))
        log(f"Logged in using saved session in {TOKEN_DIR}")
        return garmin
    except (
        GarminConnectAuthenticationError,
        GarminConnectConnectionError,
        FileNotFoundError,
    ):
        log("No usable saved session found, logging in with credentials.")

    email = os.environ.get("GARMIN_EMAIL")
    password = os.environ.get("GARMIN_PASSWORD")
    if not email or not password:
        raise LoginUnavailable(
            "No saved session, and GARMIN_EMAIL/GARMIN_PASSWORD are not set."
        )

    mfa_code = os.environ.get("GARMIN_MFA_CODE")
    garmin = Garmin(email=email, password=password, return_on_mfa=True)
    result1, result2 = garmin.login()
    if result1 == "needs_mfa":
        if not mfa_code:
            raise LoginUnavailable(
                "Garmin is asking for a 2FA/MFA code, but no GARMIN_MFA_CODE "
                "was provided. Re-run with that code set (it's only valid for "
                "a few minutes)."
            )
        garmin.resume_login(result2, mfa_code)

    # return_on_mfa=True bypasses this library's automatic token save, so we
    # always persist the session ourselves once login succeeds.
    garmin.client.dump(str(TOKEN_DIR))
    log(f"Login successful, session saved to {TOKEN_DIR} for next time.")
    return garmin


def safe_call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs), None
    except Exception as exc:  # noqa: BLE001 - we want to keep going no matter what
        return None, f"{type(exc).__name__}: {exc}"


def connect_official():
    """(client or None, status text). Never logs the key."""
    key = (os.environ.get("GARMIN_API_KEY") or "").strip()
    if not key:
        return None, "not configured"
    try:
        client = garmin_official.OfficialClient(key)
    except garmin_official.OfficialApiError as exc:
        log(f"Official Garmin API unavailable: {exc}")
        if exc.status in (401, 403):
            return None, "key rejected (expired or deleted?)"
        return None, f"error: {exc}"
    except Exception as exc:  # noqa: BLE001 - network trouble etc.
        log(f"Official Garmin API unavailable: {type(exc).__name__}")
        return None, f"error: {type(exc).__name__}"
    log("Connected to the official Garmin Personal API.")
    return client, "ok"


def build_wellness(garmin: Garmin | None, day: date, official=None) -> dict:
    d = day.isoformat()
    raw = {}
    errors = {}
    sources = {}

    # (key, official call, login call): the official API goes first where
    # it serves the very same response; the login covers the rest.
    plan = [
        ("sleep", None, lambda: garmin.get_sleep_data(d)),
        ("hrv", official and (lambda: official.hrv(d)), lambda: garmin.get_hrv_data(d)),
        ("resting_heart_rate", None, lambda: garmin.get_rhr_day(d)),
        ("body_battery", official and (lambda: official.body_battery(d)), lambda: garmin.get_body_battery(d, d)),
        ("stress", None, lambda: garmin.get_all_day_stress(d)),
        ("steps", official and (lambda: official.steps(d)), lambda: garmin.get_daily_steps(d, d)),
        ("training_readiness", None, lambda: garmin.get_training_readiness(d)),
        ("user_summary", None, lambda: garmin.get_user_summary(d)),
    ]
    for key, via_official, via_login in plan:
        value, err = (None, None)
        if via_official:
            value, err = safe_call(via_official)
            if err is None:
                sources[key] = "official"
        if sources.get(key) != "official" and garmin is not None:
            value, err = safe_call(via_login)
            if err is None:
                sources[key] = "login"
        elif sources.get(key) != "official" and err is None:
            err = "no source available"
        raw[key] = value
        if err and key not in sources:
            errors[key] = err

    return {"date": d, "raw": raw, "errors": errors, "sources": sources}


def summarize_wellness(raw: dict) -> dict:
    """Pull the fields the markdown notes and the dashboard both need out of
    Garmin's raw per-endpoint responses, in one place so the two stay in sync.
    """
    sleep = raw.get("sleep") or {}
    dto = dig(sleep, ("dailySleepDTO",), default=sleep) or {}

    hrv = raw.get("hrv") or {}
    hrv_summary = dig(hrv, ("hrvSummary",), default=hrv) or {}

    rhr_raw = raw.get("resting_heart_rate") or {}
    rhr = dig(
        rhr_raw,
        ("allMetrics", "metricsMap", "WELLNESS_RESTING_HEART_RATE", 0, "value"),
        ("restingHeartRate",),
    )
    if rhr is None:
        rhr = dig(raw.get("user_summary") or {}, ("restingHeartRate",))

    bb_raw = raw.get("body_battery") or []
    bb = bb_raw[0] if isinstance(bb_raw, list) and bb_raw else (bb_raw or {})
    bb_values = dig(bb, ("bodyBatteryValuesArray",), default=[]) or []
    bb_levels = [
        v[1] for v in bb_values
        if isinstance(v, (list, tuple)) and len(v) > 1 and isinstance(v[1], (int, float))
    ]

    stress = raw.get("stress") or {}

    steps_raw = raw.get("steps") or []
    steps_entry = steps_raw[0] if isinstance(steps_raw, list) and steps_raw else (steps_raw or {})
    total_steps = dig(steps_entry, ("totalSteps",))
    if total_steps is None:
        total_steps = dig(raw.get("user_summary") or {}, ("totalSteps",))

    tr_raw = raw.get("training_readiness") or []
    tr = tr_raw[0] if isinstance(tr_raw, list) and tr_raw else (tr_raw or {})

    user_summary = raw.get("user_summary") or {}
    total_kcal = dig(user_summary, ("totalKilocalories",))
    active_kcal = dig(user_summary, ("activeKilocalories",))
    bmr_kcal = dig(user_summary, ("bmrKilocalories",))

    return {
        "sleep_total_secs": dig(dto, ("sleepTimeSeconds",), ("totalSleepSeconds",)),
        "sleep_deep_secs": dig(dto, ("deepSleepSeconds",)),
        "sleep_light_secs": dig(dto, ("lightSleepSeconds",)),
        "sleep_rem_secs": dig(dto, ("remSleepSeconds",)),
        "sleep_awake_secs": dig(dto, ("awakeSleepSeconds",)),
        "sleep_score": dig(dto, ("sleepScores", "overall", "value")),
        "sleep_quality": dig(dto, ("sleepScores", "overall", "qualifierKey")),
        "hrv_last_night": dig(hrv_summary, ("lastNightAvg",), ("lastNight5MinHigh",)),
        "hrv_status": dig(hrv_summary, ("status",)),
        "resting_hr": rhr,
        "bb_charged": dig(bb, ("charged",)),
        "bb_drained": dig(bb, ("drained",)),
        "bb_high": max(bb_levels) if bb_levels else None,
        "bb_low": min(bb_levels) if bb_levels else None,
        "stress_avg": dig(stress, ("avgStressLevel",)),
        "stress_peak": dig(stress, ("maxStressLevel",)),
        "stress_rest_secs": dig(stress, ("restStressDurationInSeconds",)),
        "steps": total_steps,
        "steps_goal": dig(steps_entry, ("stepGoal",)),
        "tr_score": dig(tr, ("score",)),
        "tr_level": dig(tr, ("level",)),
        "tr_feedback": dig(tr, ("feedbackLong",), ("feedbackShort",)),
        # Garmin's short code is a readable phrase ("LISTEN_TO_YOUR_BODY");
        # the long one is internal shorthand ("MOD_HRV_UNBALANCED") — the
        # dashboard shows the short one, the coach context keeps the long.
        "tr_feedback_short": dig(tr, ("feedbackShort",)),
        "total_kcal": total_kcal,
        "active_kcal": active_kcal,
        "bmr_kcal": bmr_kcal,
    }


def render_wellness_markdown(w: dict) -> str:
    d = w["date"]
    raw = w["raw"]
    s = summarize_wellness(raw)
    lines = [f"# Wellness — {d}", ""]

    total = fmt_seconds(s["sleep_total_secs"])
    deep = fmt_seconds(s["sleep_deep_secs"])
    light = fmt_seconds(s["sleep_light_secs"])
    rem = fmt_seconds(s["sleep_rem_secs"])
    awake = fmt_seconds(s["sleep_awake_secs"])
    if any([total, deep, light, rem, s["sleep_score"] is not None]):
        lines.append("## Sleep")
        if total:
            lines.append(f"- Total sleep: {total}")
        if deep:
            lines.append(f"- Deep sleep: {deep}")
        if light:
            lines.append(f"- Light sleep: {light}")
        if rem:
            lines.append(f"- REM sleep: {rem}")
        if awake:
            lines.append(f"- Awake: {awake}")
        if s["sleep_score"] is not None:
            q = f" ({s['sleep_quality']})" if s["sleep_quality"] else ""
            lines.append(f"- Sleep score: {s['sleep_score']}{q}")
        lines.append("")

    if s["hrv_last_night"] is not None or s["resting_hr"] is not None:
        lines.append("## Heart Rate & HRV")
        if s["resting_hr"] is not None:
            lines.append(f"- Resting heart rate: {s['resting_hr']} bpm")
        if s["hrv_last_night"] is not None:
            status = f" ({s['hrv_status']})" if s["hrv_status"] else ""
            lines.append(f"- Overnight HRV: {s['hrv_last_night']} ms{status}")
        lines.append("")

    if s["bb_charged"] is not None or s["bb_drained"] is not None or s["bb_high"] is not None:
        lines.append("## Body Battery")
        if s["bb_charged"] is not None:
            lines.append(f"- Charged during day: +{s['bb_charged']}")
        if s["bb_drained"] is not None:
            lines.append(f"- Drained during day: -{s['bb_drained']}")
        if s["bb_high"] is not None:
            lines.append(f"- Highest: {s['bb_high']}")
            lines.append(f"- Lowest: {s['bb_low']}")
        lines.append("")

    if s["stress_avg"] is not None or s["stress_peak"] is not None:
        lines.append("## Stress")
        if s["stress_avg"] is not None:
            lines.append(f"- Average stress: {s['stress_avg']}")
        if s["stress_peak"] is not None:
            lines.append(f"- Peak stress: {s['stress_peak']}")
        if s["stress_rest_secs"]:
            lines.append(f"- Rest time: {fmt_seconds(s['stress_rest_secs'])}")
        lines.append("")

    if s["steps"] is not None:
        lines.append("## Steps")
        goal_txt = f" (goal {s['steps_goal']:,})" if isinstance(s["steps_goal"], (int, float)) else ""
        lines.append(f"- Steps: {s['steps']:,}{goal_txt}")
        lines.append("")

    if s["tr_score"] is not None:
        lines.append("## Training Readiness")
        level_txt = f" ({s['tr_level']})" if s["tr_level"] else ""
        lines.append(f"- Score: {s['tr_score']}{level_txt}")
        if s["tr_feedback"]:
            lines.append(f"- Note: {s['tr_feedback']}")
        lines.append("")

    if w.get("errors"):
        lines.append("## Notes")
        lines.append(
            "_Some fields could not be read this run; raw data (if any was "
            "returned) is still saved in `data.json`._"
        )
        lines.append("")

    lines.append("<details><summary>Raw data</summary>")
    lines.append("")
    lines.append("```json")
    lines.append(json.dumps(raw, indent=2, default=str))
    lines.append("```")
    lines.append("</details>")
    lines.append("")
    return "\n".join(lines)


def render_activity_markdown(a: dict) -> str:
    name = a.get("activityName") or "Untitled activity"
    activity_type = dig(a, ("activityType", "typeKey"), default="activity")
    start = a.get("startTimeLocal") or a.get("startTimeGMT") or ""
    duration = fmt_seconds(a.get("duration"))
    distance_m = a.get("distance")
    distance_km = f"{distance_m / 1000:.2f} km" if isinstance(distance_m, (int, float)) else None
    avg_hr = a.get("averageHR")
    max_hr = a.get("maxHR")
    calories = a.get("calories")
    avg_pace = a.get("averageSpeed")
    training_effect = a.get("aerobicTrainingEffect")

    lines = [f"# {name}", "", f"- Type: {activity_type}", f"- Start: {start}"]
    if duration:
        lines.append(f"- Duration: {duration}")
    if distance_km:
        lines.append(f"- Distance: {distance_km}")
    if calories is not None:
        lines.append(f"- Calories: {calories}")
    if avg_hr is not None:
        hr_line = f"- Avg heart rate: {avg_hr} bpm"
        if max_hr is not None:
            hr_line += f" (max {max_hr} bpm)"
        lines.append(hr_line)
    if isinstance(avg_pace, (int, float)) and avg_pace > 0:
        lines.append(f"- Avg speed: {avg_pace:.2f} m/s")
    if training_effect is not None:
        lines.append(f"- Aerobic training effect: {training_effect}")
    lines.append("")

    lines.append("<details><summary>Raw data</summary>")
    lines.append("")
    lines.append("```json")
    lines.append(json.dumps(a, indent=2, default=str))
    lines.append("```")
    lines.append("</details>")
    lines.append("")
    return "\n".join(lines)


# Our compact track column -> Garmin detail-metric keys (first one present wins).
TRACK_KEYS = {
    "t": ("sumElapsedDuration", "sumDuration"),
    "mv": ("sumMovingDuration",),
    "d": ("sumDistance",),
    "lat": ("directLatitude",),
    "lon": ("directLongitude",),
    "alt": ("directElevation", "directCorrectedElevation"),
    "hr": ("directHeartRate",),
    "spd": ("directSpeed",),
    "pwr": ("directPower",),
    "cad": ("directBikeCadence", "directDoubleCadence", "directRunCadence"),
}
TRACK_ROUND = {"t": 0, "mv": 0, "d": 3, "lat": 5, "lon": 5, "alt": 1, "hr": 0, "spd": 2, "pwr": 0, "cad": 0}
LAP_FIELDS = (
    "distance", "duration", "movingDuration", "elapsedDuration", "averageSpeed", "averageMovingSpeed",
    "maxSpeed", "averageHR", "maxHR", "averagePower", "maxPower", "normalizedPower", "elevationGain",
    "elevationLoss", "averageBikeCadence", "averageRunCadence", "calories",
)


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None


def extract_track(details) -> dict | None:
    """Garmin's activity details come as a metric-descriptor table plus one
    row of values per sample. Pull the columns we chart into a compact,
    evenly downsampled, columnar track (distance in km, speed in m/s)."""
    if not isinstance(details, dict):
        return None
    index = {}
    for desc in details.get("metricDescriptors") or []:
        if isinstance(desc, dict) and desc.get("key") is not None and isinstance(desc.get("metricsIndex"), int):
            index[desc["key"]] = desc["metricsIndex"]
    rows = [r.get("metrics") for r in details.get("activityDetailMetrics") or []
            if isinstance(r, dict) and isinstance(r.get("metrics"), list)]
    cols = {}
    if rows:
        for name, keys in TRACK_KEYS.items():
            for key in keys:
                i = index.get(key)
                if i is None:
                    continue
                vals = [_num(row[i]) if i < len(row) else None for row in rows]
                if any(v is not None for v in vals):
                    cols[name] = vals
                    break
        if "t" not in cols and index.get("directTimestamp") is not None:
            i = index["directTimestamp"]
            stamps = [_num(row[i]) if i < len(row) else None for row in rows]
            first = next((v for v in stamps if v is not None), None)
            if first is not None:
                cols["t"] = [(v - first) / 1000 if v is not None else None for v in stamps]
    else:
        # No sample table: fall back to the GPS polyline alone.
        poly = dig(details, ("geoPolylineDTO", "polyline"), default=[]) or []
        poly = [p for p in poly if isinstance(p, dict)]
        if poly:
            cols = {
                "lat": [_num(p.get("lat")) for p in poly],
                "lon": [_num(p.get("lon")) for p in poly],
                "alt": [_num(p.get("altitude")) for p in poly],
                "d": [_num(p.get("cumulativeDistance")) for p in poly],
                "spd": [_num(p.get("speed")) for p in poly],
            }
            t0 = _num(poly[0].get("time"))
            if t0 is not None:
                cols["t"] = [(_num(p.get("time")) - t0) / 1000 if _num(p.get("time")) is not None else None for p in poly]
    if not cols:
        return None
    n = max(len(v) for v in cols.values())
    if "d" in cols:
        cols["d"] = [v / 1000 if v is not None else None for v in cols["d"]]
    picks = range(n) if n <= TRACK_POINTS else [round(i * (n - 1) / (TRACK_POINTS - 1)) for i in range(TRACK_POINTS)]
    track = {}
    for name, vals in cols.items():
        digits = TRACK_ROUND.get(name, 2)
        track[name] = [(round(vals[i], digits) if digits else int(round(vals[i]))) if i < len(vals) and vals[i] is not None else None
                       for i in picks]
    track["n"] = len(picks)
    return track


def build_detail(activity_id: str, details, summary, splits, zones) -> dict:
    s = dig(summary, ("summaryDTO",), default={}) or {}
    laps = []
    for lap in dig(splits, ("lapDTOs",), default=[]) or []:
        if isinstance(lap, dict):
            laps.append({k: lap[k] for k in LAP_FIELDS if _num(lap.get(k)) is not None})
    zone_rows = zones if isinstance(zones, list) else dig(zones, ("hrTimeInZones",), default=[]) or []
    return {
        "id": activity_id,
        "v": 1,
        "type": dig(summary, ("activityTypeDTO", "typeKey")),
        "summary": {k: v for k, v in s.items() if isinstance(v, (int, float, str, bool))},
        "track": extract_track(details),
        "laps": laps,
        "zones": [
            {"zone": z.get("zoneNumber"), "secs": _num(z.get("secsInZone")) or 0, "low": _num(z.get("zoneLowBoundary"))}
            for z in zone_rows if isinstance(z, dict) and z.get("zoneNumber") is not None
        ],
        "fetched": date.today().isoformat(),
    }


def ensure_map(detail: dict) -> bool:
    """Render (or retry) the basemap for a GPS activity. Returns True when
    the detail record changed and needs saving."""
    track = detail.get("track") or {}
    if (detail.get("map") or {}).get("style") not in (None, maps.STYLE):
        detail.pop("map")  # rendered from an older tile source: draw it again
        detail.pop("map_attempts", None)
    if detail.get("map") or not track.get("lat") or detail.get("map_attempts", 0) >= MAP_ATTEMPTS:
        return False
    view = maps.fit_view(track["lat"], track.get("lon") or [])
    if not view:
        return False
    try:
        basemap = maps.render_basemap(view)
    except Exception as exc:  # noqa: BLE001 - a missing map must never fail the sync
        detail["map_attempts"] = detail.get("map_attempts", 0) + 1
        log(f"  basemap for {detail['id']} not rendered yet: {exc}")
        return True
    MAPS_DIR.mkdir(parents=True, exist_ok=True)
    body = json.dumps(basemap, separators=(",", ":"))
    (MAPS_DIR / f"{detail['id']}.json").write_text(body)
    (MAPS_DIR / f"{detail['id']}.webp").unlink(missing_ok=True)  # raster map from an older recipe
    detail["map"] = {**view, "style": maps.STYLE, "file": f"{detail['id']}.json"}
    detail.pop("map_attempts", None)
    log(f"  basemap built for {detail['id']} ({len(body) // 1024} KB, zoom {view['z']} x{view.get('s', 1)})")
    return True


def sync_details(garmin: Garmin, data: dict) -> None:
    DETAILS_DIR.mkdir(parents=True, exist_ok=True)
    recent = sorted(data["activities"].values(), key=lambda a: a.get("startTimeLocal") or "", reverse=True)
    fetched = 0
    for a in recent[:DETAIL_RECENT]:
        activity_id = str(a.get("activityId"))
        path = DETAILS_DIR / f"{activity_id}.json"
        if path.exists():
            try:
                detail = json.loads(path.read_text())
            except json.JSONDecodeError:
                detail = None
            if detail is not None:
                if ensure_map(detail):
                    path.write_text(json.dumps(detail, separators=(",", ":")))
                continue
        if fetched >= DETAIL_FETCH_CAP:
            continue
        fetched += 1
        log(f"Fetching detail for {a.get('activityName')} ({activity_id})...")
        details, err1 = safe_call(garmin.get_activity_details, activity_id, 4000, 4000)
        summary, err2 = safe_call(garmin.get_activity, activity_id)
        splits, _ = safe_call(garmin.get_activity_splits, activity_id)
        zones, _ = safe_call(garmin.get_activity_hr_in_timezones, activity_id)
        if details is None and summary is None:
            log(f"  could not fetch detail: {err1 or err2}")
            continue
        detail = build_detail(activity_id, details, summary, splits, zones)
        ensure_map(detail)
        path.write_text(json.dumps(detail, separators=(",", ":")))
        track = detail.get("track") or {}
        log(f"  saved detail: {track.get('n', 0)} samples, gps={'yes' if track.get('lat') else 'no'}, "
            f"{len(detail['laps'])} laps, {len(detail['zones'])} HR zones")


def write_api_status(official_status: str, login_status: str, data: dict, dates: list) -> None:
    """Which source served what, for the dashboard (no secrets, no times
    finer than a day, so an unchanged status doesn't make a new commit)."""
    newest = dates[0].isoformat() if dates else None
    sources = (data["wellness"].get(newest) or {}).get("sources") or {}
    status = {"official": official_status, "login": login_status, "sources": sources}
    try:
        old = json.loads(API_STATUS_JSON.read_text())
    except (OSError, json.JSONDecodeError):
        old = {}
    status["official_last_ok"] = date.today().isoformat() if official_status == "ok" else old.get("official_last_ok")
    API_STATUS_JSON.write_text(json.dumps(status, indent=2, sort_keys=True) + "\n")


def probe_official(official, dates: list) -> None:
    """Record the structure (keys + types, never values) of the official
    endpoints the sync doesn't use yet, so they can be mapped next."""
    if len(dates) < 2:
        return
    d = dates[1].isoformat()  # yesterday: a finished day
    out = {}
    for name, fn in [
        ("daily_sleep", lambda: official.daily_sleep(d)),
        ("daily_heart_rate", lambda: official.daily_heart_rate(d)),
        ("daily_summaries", lambda: official.daily_summaries(d)),
        ("daily_stress", lambda: official.daily_stress(d)),
        ("activities_on", lambda: official.activities_on(d)),
    ]:
        value, err = safe_call(fn)
        out[name] = {"error": err} if err else garmin_official.shape(value)
    OFFICIAL_PROBE_JSON.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")


def load_data_json() -> dict:
    if DATA_JSON.exists():
        try:
            return json.loads(DATA_JSON.read_text())
        except json.JSONDecodeError:
            log(f"WARNING: {DATA_JSON} was not valid JSON, starting fresh.")
    return {"wellness": {}, "activities": {}}


def save_data_json(data: dict) -> None:
    DATA_JSON.write_text(json.dumps(data, indent=2, default=str, sort_keys=True))


def sync(days: int) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    WELLNESS_DIR.mkdir(parents=True, exist_ok=True)
    ACTIVITIES_DIR.mkdir(parents=True, exist_ok=True)

    official, official_status = connect_official()
    try:
        garmin = login()
        login_status = "ok"
    except Exception as exc:  # noqa: BLE001
        if official is None:
            raise
        log(f"Password login unavailable ({type(exc).__name__}); continuing with the official API only.")
        garmin, login_status = None, "unavailable"
    data = load_data_json()

    today = date.today()
    dates = [today - timedelta(days=i) for i in range(days)]

    for day in dates:
        d = day.isoformat()
        log(f"Fetching wellness for {d}...")
        w = build_wellness(garmin, day, official)
        # A source that's down this run must not wipe what an earlier run saved.
        prev = (data["wellness"].get(d) or {}).get("raw") or {}
        for key in list(w["errors"]):
            if prev.get(key) is not None and w["raw"].get(key) is None:
                w["raw"][key] = prev[key]
        data["wellness"][d] = w
        (WELLNESS_DIR / f"{d}.md").write_text(render_wellness_markdown(w))

        log(f"Fetching activities for {d}...")
        items = []
        if garmin is not None:
            activities, err = safe_call(garmin.get_activities_fordate, d)
            if err:
                log(f"  could not fetch activities for {d} via login: {err}")
            else:
                found = dig(activities, ("ActivitiesForDay", "payload"), default=activities)
                items.extend(found if isinstance(found, list) else [])
        if official is not None:
            found, err = safe_call(official.activities_on, d)
            if err:
                log(f"  could not fetch activities for {d} via official API: {err}")
            elif isinstance(found, list):
                items.extend(found)
        for a in items:
            if not isinstance(a, dict) or a.get("activityId") is None:
                continue
            activity_id = str(a.get("activityId"))
            # Both sources describe the same activity; keep every field.
            merged = dict(data["activities"].get(activity_id) or {})
            merged.update(a)
            data["activities"][activity_id] = merged
            a = merged
            name_slug = slugify(a.get("activityName", "activity"))
            fname = f"{d}_{activity_id}_{name_slug}.md"
            (ACTIVITIES_DIR / fname).write_text(render_activity_markdown(a))
            log(f"  saved activity: {a.get('activityName')}")

    save_data_json(data)
    write_api_status(official_status, login_status, data, dates)
    if official is not None:
        probe_official(official, dates)
    if garmin is None:
        log("Skipping GPS/detail sync this run: it needs the password login.")
    else:
        try:
            sync_details(garmin, data)
        except Exception:  # noqa: BLE001 - details are a bonus; never lose the daily sync over them
            traceback.print_exc()
            log("WARNING: activity detail sync failed; summaries are still saved.")
    log(f"Done. Wellness notes and activities saved under {OUT_DIR}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--days", type=int, default=3, help="How many days back to sync (default 3)"
    )
    args = parser.parse_args()
    try:
        sync(args.days)
    except Exception:
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
