import json
from pathlib import Path
import base64, hashlib, secrets, re
import time
from urllib.parse import urlparse, parse_qs
import requests
from html.parser import HTMLParser

AUTH_DOMAIN  = "auth.onepeloton.com"
CLIENT_ID    = "WVoJxVDdPoFx4RNewvvg6ch2mZ7bwnsM"
REDIRECT_URI = "https://members.onepeloton.com/callback"
AUDIENCE     = "https://api.onepeloton.com/"
SCOPE        = "offline_access openid peloton-api.members:default"
AUTH0_CLIENT = "eyJuYW1lIjoiYXV0aDAuanMtdWxwIiwidmVyc2lvbiI6IjkuMTQuMyJ9"
TOKEN_CACHE = Path("peloton_token.json")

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

def _login(username: str, password: str) -> dict:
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

    # Auth0 transforms the state internally and puts it in the login page URL.
    # Extract it from there so we send the value Auth0 expects.
    url_params = parse_qs(urlparse(r.url).query)
    auth0_state = url_params.get("state", [state])[0]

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
        "state":                 auth0_state,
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
    if cred_r.status_code == 401:
        raise RuntimeError("Invalid Peloton credentials: check your username and password.")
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

def _refresh_token(refresh_tok: str) -> dict:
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

def _load_token_cache() -> dict | None:
    if TOKEN_CACHE.exists():
        try:
            t = json.loads(TOKEN_CACHE.read_text())
            # access_token expires_at is stored as a unix timestamp
            if t.get("expires_at", 0) > time.time() + 300:
                return t
        except Exception:
            pass
    return None

def _save_token_cache(token: dict):
    # expires_in is in seconds; store absolute expiry
    token["expires_at"] = time.time() + token.get("expires_in", 172800)
    TOKEN_CACHE.write_text(json.dumps(token))

def get_access_token(username: str, password: str) -> str:
    cached = _load_token_cache()
    if cached:
        return cached["access_token"]

    # Try refresh first
    if TOKEN_CACHE.exists():
        try:
            old = json.loads(TOKEN_CACHE.read_text())
            if old.get("refresh_token"):
                token = _refresh_token(old["refresh_token"])
                _save_token_cache(token)
                return token["access_token"]
        except Exception:
            pass

    token = _login(username, password)
    _save_token_cache(token)
    return token["access_token"]
