"""Garmin Connect Personal API (the official, key-based API).

The key (GitHub secret GARMIN_API_KEY) is traded for a bearer token that
lasts up to 24 hours; every request then uses that token. Only the key's
holder can create one, in Garmin Connect → Settings → Personal API.

The paths below are the ones Garmin's own Python client wraps
(github.com/garmin/connect-personal-api-python). Several are the same
paths the password-based sync already calls, so their responses come back
in the shapes the dashboard already reads.
"""

from __future__ import annotations

import requests

BASE_URL = "https://personal.connectapi.garmin.com"
TOKEN_PATH = "/personalapitoken-service/personal-api/personal-api-key/token"
TIMEOUT = 30


class OfficialApiError(Exception):
    def __init__(self, status: int | None, message: str):
        super().__init__(message)
        self.status = status


class OfficialClient:
    def __init__(self, api_key: str):
        self._session = requests.Session()
        resp = self._session.post(
            BASE_URL + TOKEN_PATH,
            headers={"Accept": "*/*", "Authorization": f"ApiKey {api_key}"},
            timeout=TIMEOUT,
        )
        if not resp.ok:
            # Never echo the response body: it could quote the request.
            raise OfficialApiError(resp.status_code, f"token exchange failed (HTTP {resp.status_code})")
        token = resp.text.strip()
        if not token:
            raise OfficialApiError(None, "token exchange returned an empty token")
        self._headers = {"Accept": "application/json", "Authorization": f"Bearer {token}"}

    def get(self, path: str, params: dict | None = None):
        resp = self._session.get(BASE_URL + path, headers=self._headers, params=params, timeout=TIMEOUT)
        if not resp.ok:
            raise OfficialApiError(resp.status_code, f"GET {path} failed (HTTP {resp.status_code})")
        return resp.json() if resp.content else None

    # Same paths as the password-based library uses → same response shapes.
    def hrv(self, d: str):
        return self.get(f"/hrv-service/hrv/{d}")

    def body_battery(self, d: str):
        return self.get("/wellness-service/wellness/bodyBattery/reports/daily", {"startDate": d, "endDate": d})

    def steps(self, d: str):
        return self.get(f"/usersummary-service/stats/steps/daily/{d}/{d}")

    def activity(self, activity_id: str):
        return self.get(f"/activity-service/activity/{activity_id}")

    def activities_on(self, d: str):
        return self.get(
            "/activitylist-service/activities/search/activities",
            {"start": 0, "limit": 50, "startDate": d, "endDate": d},
        )

    # Official-only paths: response shapes still being mapped (see probe()).
    def daily_sleep(self, d: str):
        return self.get("/sleep-service/sleep/dailySleep", {"date": d})

    def daily_heart_rate(self, d: str):
        return self.get("/wellness-service/wellness/dailyHeartRate", {"date": d})

    def daily_summaries(self, d: str):
        return self.get("/usersummary-service/v2/dailysummaries", {"startDate": d, "endDate": d})

    def daily_stress(self, d: str):
        return self.get(f"/usersummary-service/stats/stress/daily/{d}/{d}")


def shape(value, depth: int = 0):
    """The structure of a response (keys and value types, no values), so it
    can be committed safely and used to map new endpoints."""
    if depth > 4:
        return "…"
    if isinstance(value, dict):
        return {k: shape(v, depth + 1) for k, v in sorted(value.items())}
    if isinstance(value, list):
        return [shape(value[0], depth + 1)] if value else []
    return type(value).__name__
