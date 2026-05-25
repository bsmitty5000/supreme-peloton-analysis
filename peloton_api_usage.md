# Peloton API Usage Guide

## Why the current `entry.py` login fails

The old `POST /auth/login` endpoint returns `403 Access forbidden. Endpoint no longer accepting requests.` Peloton has retired session-based login. **All clients must now use OAuth2 with PKCE via Auth0.**

Your current `login()` function targets the dead endpoint. Every call after it also fails because no bearer token is obtained.

---

## New Authentication: OAuth2 + PKCE (Auth0)

### Auth parameters (from peloton-to-garmin `Settings.cs`)

| Parameter | Value |
|---|---|
| Auth domain | `auth.onepeloton.com` |
| Client ID | `WVoJxVDdPoFx4RNewvvg6ch2mZ7bwnsM` |
| Authorize path | `/authorize` |
| Token path | `/oauth/token` |
| Audience | `https://api.onepeloton.com/` |
| Scope | `offline_access openid peloton-api.members:default` |
| Redirect URI | `https://members.onepeloton.com/callback` |
| Auth0-Client header | `eyJuYW1lIjoiYXV0aDAuanMtdWxwIiwidmVyc2lvbiI6IjkuMTQuMyJ9` |
| Bearer token TTL | 172800 seconds (48 hours) |

### Full flow (6 steps)

```
1. Generate PKCE pair  →  code_verifier (64 random bytes, base64url)
                           code_challenge (SHA-256 of verifier, base64url)
2. GET /authorize      →  starts the Auth0 flow, follow redirects,
                           capture _csrf cookie at /usernamepassword/login
3. POST /usernamepassword/login  →  submit credentials + PKCE + CSRF
4. Parse response      →  either a Location header or a hidden HTML form
5. Follow redirects    →  extract `code` query param from the callback URL
6. POST /oauth/token   →  exchange code + code_verifier for access_token + refresh_token
```

### Python implementation

```python
import os, base64, hashlib, secrets, re
import requests
from html.parser import HTMLParser

AUTH_DOMAIN  = "auth.onepeloton.com"
CLIENT_ID    = "WVoJxVDdPoFx4RNewvvg6ch2mZ7bwnsM"
REDIRECT_URI = "https://members.onepeloton.com/callback"
AUDIENCE     = "https://api.onepeloton.com/"
SCOPE        = "offline_access openid peloton-api.members:default"
AUTH0_CLIENT = "eyJuYW1lIjoiYXV0aDAuanMtdWxwIiwidmVyc2lvbiI6IjkuMTQuMyJ9"
API_BASE     = "https://api.onepeloton.com/api"
COMMON_HEADERS = {
    "Peloton-Platform": "web",
    "Accept": "application/json,text/plain,*/*",
}


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _pkce_pair():
    verifier  = _b64url(secrets.token_bytes(64))
    challenge = _b64url(hashlib.sha256(verifier.encode()).digest())
    return verifier, challenge


class _HiddenFormParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.action = ""
        self.fields = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form" and "action" in attrs:
            self.action = attrs["action"]
        if tag == "input" and attrs.get("type") == "hidden":
            name = attrs.get("name", "")
            if name:
                self.fields[name] = attrs.get("value", "")


def login(username: str, password: str) -> dict:
    """
    Full OAuth2 PKCE login.  Returns a token dict with keys:
      access_token, refresh_token, expires_in, token_type
    Raises RuntimeError on failure.
    """
    verifier, challenge = _pkce_pair()
    state = _b64url(secrets.token_bytes(32))
    nonce = _b64url(secrets.token_bytes(32))

    session = requests.Session()

    # ── Step 1: GET /authorize to seed cookies ──────────────────────────────
    authorize_url = (
        f"https://{AUTH_DOMAIN}/authorize"
        f"?client_id={CLIENT_ID}"
        f"&audience={requests.utils.quote(AUDIENCE)}"
        f"&scope={requests.utils.quote(SCOPE)}"
        f"&response_type=code"
        f"&response_mode=query"
        f"&redirect_uri={requests.utils.quote(REDIRECT_URI)}"
        f"&state={state}"
        f"&nonce={nonce}"
        f"&code_challenge={challenge}"
        f"&code_challenge_method=S256"
        f"&auth0Client={AUTH0_CLIENT}"
    )
    r = session.get(authorize_url, allow_redirects=True, timeout=30)
    login_url = r.url  # where we ended up after redirects

    # ── Step 2: find CSRF cookie ────────────────────────────────────────────
    csrf = None
    for cookie in session.cookies:
        if cookie.name == "_csrf" and "usernamepassword" in (cookie.path or ""):
            csrf = cookie.value
            break
    if csrf is None:
        # fall back: accept any _csrf in the jar
        csrf = session.cookies.get("_csrf", "")

    # ── Step 3: POST credentials ────────────────────────────────────────────
    payload = {
        "client_id":             CLIENT_ID,
        "redirect_uri":          REDIRECT_URI,
        "tenant":                "peloton-prod",
        "response_type":         "code",
        "scope":                 SCOPE,
        "audience":              AUDIENCE,
        "_csrf":                 csrf,
        "state":                 state,
        "_intstate":             "deprecated",
        "nonce":                 nonce,
        "username":              username,
        "password":              password,
        "connection":            "pelo-user-password",
        "code_challenge":        challenge,
        "code_challenge_method": "S256",
    }
    cred_r = session.post(
        f"https://{AUTH_DOMAIN}/usernamepassword/login",
        json=payload,
        headers={
            "Content-Type": "application/json",
            "Accept": "*/*",
            "Origin": f"https://{AUTH_DOMAIN}",
            "Referer": login_url,
            "Auth0-Client": AUTH0_CLIENT,
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:145.0) Gecko/20100101 Firefox/145.0",
        },
        allow_redirects=False,
        timeout=30,
    )

    # ── Step 4: follow Location or parse hidden form ─────────────────────────
    code = _extract_code_from_response(session, cred_r, AUTH_DOMAIN)

    # ── Step 5: exchange code for tokens ────────────────────────────────────
    token_r = session.post(
        f"https://{AUTH_DOMAIN}/oauth/token",
        json={
            "grant_type":    "authorization_code",
            "client_id":     CLIENT_ID,
            "code_verifier": verifier,
            "code":          code,
            "redirect_uri":  REDIRECT_URI,
        },
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        timeout=30,
    )
    if token_r.status_code >= 400:
        raise RuntimeError(f"Token exchange failed: {token_r.status_code} {token_r.text[:300]}")

    token = token_r.json()
    if not token.get("access_token"):
        raise RuntimeError(f"No access_token in response: {token}")
    return token


def refresh_token(refresh_tok: str) -> dict:
    """Exchange a refresh_token for a new access_token."""
    r = requests.post(
        f"https://{AUTH_DOMAIN}/oauth/token",
        headers={"Content-Type": "application/x-www-form-urlencoded; charset=utf-8"},
        data={
            "grant_type":    "refresh_token",
            "client_id":     CLIENT_ID,
            "refresh_token": refresh_tok,
        },
        timeout=30,
    )
    r.raise_for_status()
    return r.json()


def _extract_code_from_response(session, response, auth_domain):
    """Returns the OAuth2 `code` from wherever Auth0 put it."""
    # Direct Location header
    location = response.headers.get("Location", "")
    if location:
        code = _code_from_url(location)
        if code:
            return code
        # Follow the redirect chain
        next_url = location if location.startswith("http") else f"https://{auth_domain}{location}"
        return _follow_to_code(session, next_url)

    # Hidden form in HTML body
    body = response.text
    if "<form" in body:
        parser = _HiddenFormParser()
        parser.feed(body)
        if parser.action:
            action = parser.action if parser.action.startswith("http") else f"https://{auth_domain}{parser.action}"
            form_r = session.post(
                action,
                data=parser.fields,
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Accept": "text/html,application/xhtml+xml,*/*",
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:145.0) Gecko/20100101 Firefox/145.0",
                },
                allow_redirects=True,
                timeout=30,
            )
            code = _code_from_url(form_r.url)
            if code:
                return code
            loc = form_r.headers.get("Location", "")
            if loc:
                return _code_from_url(loc) or _follow_to_code(session, loc)

    raise RuntimeError(f"Could not find authorization code (status {response.status_code})")


def _code_from_url(url: str) -> str:
    m = re.search(r"[?&]code=([^&]+)", url)
    return m.group(1) if m else None


def _follow_to_code(session, url):
    r = session.get(url, allow_redirects=True,
                    headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:145.0) Gecko/20100101 Firefox/145.0"},
                    timeout=30)
    code = _code_from_url(r.url)
    if code:
        return code
    loc = r.headers.get("Location", "")
    code = _code_from_url(loc)
    if code:
        return code
    raise RuntimeError(f"Code not found after redirect, landed at: {r.url}")
```

---

## Making authenticated API calls

All API requests need:
- `Authorization: Bearer {access_token}`
- `Peloton-Platform: web`

```python
def _api_headers(access_token: str) -> dict:
    return {
        **COMMON_HEADERS,
        "Authorization": f"Bearer {access_token}",
    }
```

---

## API Endpoints

### Get current user

```
GET https://api.onepeloton.com/api/me
```

```python
def get_me(access_token: str) -> dict:
    r = requests.get(f"{API_BASE}/me", headers=_api_headers(access_token), timeout=30)
    r.raise_for_status()
    return r.json()
# Returns: { "id": "...", "username": "...", "email": "...", ... }
```

### List workouts (paginated)

```
GET https://api.onepeloton.com/api/user/{user_id}/workouts
  ?limit=100&page=0&sort_by=-created&joins=ride,ride.instructor
```

```python
def list_workouts(access_token: str, user_id: str, limit: int = 2000) -> list:
    out, page, per_page = [], 0, 100
    while True:
        r = requests.get(
            f"{API_BASE}/user/{user_id}/workouts",
            headers=_api_headers(access_token),
            params={"limit": per_page, "page": page, "sort_by": "-created", "joins": "ride,ride.instructor"},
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
```

**Workout object shape:**
```json
{
  "id": "abc123",
  "start_time": 1640995200,
  "end_time":   1640997000,
  "status": "COMPLETE",
  "fitness_discipline": "cycling",
  "has_pedaling_metrics": true,
  "total_work": 450000,
  "ride": { "id": "...", "title": "30 Min HIIT Ride", "instructor": { ... } }
}
```

### Get a single workout

```
GET https://api.onepeloton.com/api/workout/{workout_id}?joins=ride,ride.instructor
```

### Get per-second performance data (power, HR, cadence, speed)

```
GET https://api.onepeloton.com/api/workout/{workout_id}/performance_graph?every_n=1
```

```python
def performance_graph(access_token: str, workout_id: str) -> dict | None:
    r = requests.get(
        f"{API_BASE}/workout/{workout_id}/performance_graph",
        headers=_api_headers(access_token),
        params={"every_n": 1},
        timeout=30,
    )
    if r.status_code != 200:
        return None
    return r.json()
```

**Response shape:**
```json
{
  "duration": 1800,
  "metrics": [
    {
      "slug": "output",
      "display_name": "Output",
      "display_unit": "watts",
      "values": [120, 125, 130, ...]
    },
    {
      "slug": "heart_rate",
      "display_name": "Heart Rate",
      "display_unit": "bpm",
      "values": [135, 136, 138, ...]
    },
    {
      "slug": "cadence",
      "display_unit": "rpm",
      "values": [80, 82, 83, ...]
    },
    {
      "slug": "speed",
      "display_unit": "mph",
      "values": [17.2, 17.5, ...]
    },
    {
      "slug": "resistance",
      "display_unit": "%",
      "values": [40, 42, ...]
    }
  ],
  "summaries": [
    { "slug": "total_output", "value": 234 },
    { "slug": "avg_watts",    "value": 178 }
  ],
  "segment_list": [...]
}
```

Metric slugs vary by workout type. For cycling the most common are:
`output`, `heart_rate`, `cadence`, `speed`, `resistance`, `distance`.

### Get class segments (ride structure / intervals)

```
GET https://api.onepeloton.com/api/ride/{ride_id}/details
```

---

## Putting it together — updated `main()` pattern

Replace the current `login()` call and credential handling in `entry.py` with:

```python
import json, os, time
from pathlib import Path

TOKEN_CACHE = Path("peloton_token.json")

def load_token_cache() -> dict | None:
    if TOKEN_CACHE.exists():
        try:
            t = json.loads(TOKEN_CACHE.read_text())
            # access_token expires_at is stored as a unix timestamp
            if t.get("expires_at", 0) > time.time() + 300:
                return t
        except Exception:
            pass
    return None

def save_token_cache(token: dict):
    # expires_in is in seconds; store absolute expiry
    token["expires_at"] = time.time() + token.get("expires_in", 172800)
    TOKEN_CACHE.write_text(json.dumps(token))

def get_access_token(username: str, password: str) -> str:
    cached = load_token_cache()
    if cached:
        return cached["access_token"]

    # Try refresh first
    if TOKEN_CACHE.exists():
        try:
            old = json.loads(TOKEN_CACHE.read_text())
            if old.get("refresh_token"):
                token = refresh_token(old["refresh_token"])
                save_token_cache(token)
                return token["access_token"]
        except Exception:
            pass

    token = login(username, password)
    save_token_cache(token)
    return token["access_token"]


def main():
    config   = load_config()
    username = os.getenv("PELOTON_USER") or config.get("peloton_credentials", {}).get("username")
    password = os.getenv("PELOTON_PASS") or config.get("peloton_credentials", {}).get("password")

    if not username or not password:
        print("ERROR: set PELOTON_USER and PELOTON_PASS", file=sys.stderr)
        sys.exit(1)

    access_token = get_access_token(username, password)

    me      = get_me(access_token)
    user_id = me["id"]

    workouts = list_workouts(access_token, user_id)
    print(f"Found {len(workouts)} workouts.")

    for w in workouts:
        pg = performance_graph(access_token, w["id"])
        # ... rest of your existing processing logic
```

---

## Rate limiting

Peloton has no documented limits but practical ceiling is ~100 req/min. The existing `time.sleep(0.1)` between workouts is fine. Add `time.sleep(0.2)` between pagination calls.

## Error codes

| Status | Meaning |
|---|---|
| 200 | OK |
| 401 | Token expired — call `refresh_token()` or re-login |
| 403 | Endpoint blocked / account suspended |
| 404 | Workout not found (deleted or private) |
| 429 | Rate limited — back off and retry |

## Token file security

`peloton_token.json` will contain your bearer token. Add it to `.gitignore` and restrict its permissions:

```
# .gitignore
peloton_token.json
config.json
```
