

from datetime import datetime, timezone
from typing import Any

import requests

from peloton.auth import get_access_token
from peloton.models import PelotonUser


API_BASE     = "https://api.onepeloton.com/api"
COMMON_HEADERS = {
    "Peloton-Platform": "web",
    "Accept": "application/json,text/plain,*/*",
}

class PelotonClient:
    def __init__(self, username: str, password: str):
        self._token = get_access_token(username, password)
        self._user: PelotonUser = self.get_me()

    def get_me(self) -> PelotonUser:
        r = requests.get(f"{API_BASE}/me", headers=self._api_headers(), timeout=30)
        r.raise_for_status()
        return PelotonUser.model_validate(r.json())
    
    def get_workouts(self, limit: int = 2000) -> list[dict[str, Any]]:
        out, page, per_page = [], 0, 100 if limit > 100 else limit
        extra_params = {}
        extra_params["joins"] = "ride"
        while True:
            r = requests.get(
                f"{API_BASE}/user/{self._user.id}/workouts",
                headers=self._api_headers(),
                params={"limit": per_page, "page": page, **extra_params},
                timeout=30,
            )
            if r.status_code != 200:
                break
            data = r.json()
            items = data.get("data", [])
            out.extend(items)
            if len(out) >= limit or len(items) < per_page:
                break
            page += 1
        return out
    
    def get_workouts_from_time(self, from_time: int | None = None) -> list[dict[str, Any]]:
        if from_time is None:
            return self.get_workouts()
        out = []
        extra_params = {}
        extra_params["joins"] = "ride"
        now = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        extra_params["from"] = datetime.fromtimestamp(from_time, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        extra_params["to"] = now
        r = requests.get(
            f"{API_BASE}/user/{self._user.id}/workouts",
            headers=self._api_headers(),
            params={**extra_params},
            timeout=30,
        )
        if r.status_code != 200:
            return out
        
        data = r.json()
        items = data.get("data", [])
        out.extend(items)
        return out
    
    def get_workout(self, workout_id: str) -> dict[str, Any] | None:
        r = requests.get(
            f"{API_BASE}/workout/{workout_id}",
            headers=self._api_headers(),
            params={"every_n": 1},
            timeout=30,
        )
        if r.status_code != 200:
            return None
        return r.json()

    def get_ride_details(self, ride_id: str) -> dict[str, Any] | None:
        r = requests.get(
            f"{API_BASE}/ride/{ride_id}/details",
            headers=self._api_headers(),
            params={"every_n": 1},
            timeout=30,
        )
        if r.status_code != 200:
            return None
        return r.json()

    def get_workout_performance(self, workout_id: str) -> dict[str, Any] | None:
        r = requests.get(
            f"{API_BASE}/workout/{workout_id}/performance_graph",
            headers=self._api_headers(),
            params={"every_n": 1},
            timeout=30,
        )
        if r.status_code != 200:
            return None
        return r.json()
  
    def _api_headers(self) -> dict:
        return {
            **COMMON_HEADERS,
            "Authorization": f"Bearer {self._token}",
        }
