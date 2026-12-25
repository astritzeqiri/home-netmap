"""Minimal Nginx Proxy Manager API client (enable/disable proxy hosts).

Credentials of a limited NPM user live in /etc/netmap/npm.env:
    NPM_EMAIL=netmap@example.com
    NPM_PASSWORD=...
"""
import json, threading, time, urllib.error, urllib.request
import auth
from config import CFG

NPM_API = (CFG["npm"]["api_url"] or "").rstrip("/")
ENV_FILE = CFG["npm"]["credentials_file"]
SETTINGS_FILE = CFG["npm"]["settings_file"]

_lock = threading.Lock()
_token = {"value": None, "exp": 0}


class NpmError(Exception):
    pass


def settings():
    defaults = {"enabled": True, "allow_control": True}
    try:
        with open(SETTINGS_FILE) as f:
            return {**defaults, **json.load(f)}
    except FileNotFoundError:
        return defaults


def save_settings(body):
    if not isinstance(body, dict) or not all(
        isinstance(body.get(key), bool) for key in ("enabled", "allow_control")
    ):
        raise ValueError("Choose valid Proxy Manager settings.")
    values = {key: body[key] for key in ("enabled", "allow_control")}
    auth._atomic_write(SETTINGS_FILE, values)
    return values


def _creds():
    vals = {}
    try:
        with open(ENV_FILE) as f:
            for line in f:
                k, _, v = line.strip().partition("=")
                if k:
                    vals[k] = v
    except FileNotFoundError:
        pass
    if not vals.get("NPM_EMAIL") or not vals.get("NPM_PASSWORD"):
        raise NpmError("Proxy manager login not configured on the dashboard server (/etc/netmap/npm.env).")
    return vals["NPM_EMAIL"], vals["NPM_PASSWORD"]


def configured():
    if not NPM_API:
        return False
    try:
        _creds()
        return True
    except NpmError:
        return False


def _call(method, path, body=None, token=None):
    req = urllib.request.Request(NPM_API + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read()
            return r.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        try:
            data = json.loads(e.read())
        except Exception:
            data = None
        return e.code, data
    except Exception as e:
        raise NpmError(f"Can't reach the proxy manager: {e}")


def _get_token(force=False):
    with _lock:
        if not force and _token["value"] and _token["exp"] - time.time() > 300:
            return _token["value"]
        email, pw = _creds()
        code, data = _call("POST", "/tokens", {"identity": email, "secret": pw})
        if code != 200 or not data or "token" not in data:
            msg = ((data or {}).get("error") or {}).get("message") or f"HTTP {code}"
            raise NpmError(f"Proxy manager login failed: {msg}")
        _token["value"] = data["token"]
        # NPM tokens last 1 day by default; refresh well before that
        _token["exp"] = time.time() + 6 * 3600
        return _token["value"]


def set_enabled(host_id, enabled):
    action = "enable" if enabled else "disable"
    for attempt in (0, 1):
        code, data = _call("POST", f"/nginx/proxy-hosts/{int(host_id)}/{action}", {}, _get_token(force=attempt == 1))
        if code == 401 and attempt == 0:
            continue
        if code == 200:
            return True
        msg = ((data or {}).get("error") or {}).get("message") or f"HTTP {code}"
        if "already" in msg.lower():  # e.g. "Host is already enabled" - desired state reached
            return True
        if code == 403:
            msg = "the dashboard's proxy-manager user lacks 'Proxy Hosts: Manage' permission"
        raise NpmError(f"Proxy manager refused to {action} host {host_id}: {msg}")
    raise NpmError("Proxy manager authentication failed")
