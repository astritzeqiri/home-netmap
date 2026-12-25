"""Loads the UI server config (/etc/netmap/config.json, or the path in NETMAP_CONFIG).

Every key is optional; see config.example.json for the full list with comments."""
import json, os

PATH = os.environ.get("NETMAP_CONFIG", "/etc/netmap/config.json")

DEFAULTS = {
    "port": 8088,
    "bind": "0.0.0.0",
    # snapshot written by collector/collect.py on the Proxmox host (bind-mount it into the UI container)
    "host_snapshot": "/srv/netmap-host/host.json",
    "netalertx": {
        "api_url": "http://127.0.0.1:20212",
        "app_conf": "/opt/netalertx/data/config/app.conf",  # API_TOKEN is read from here...
        "token": None,                                       # ...unless given explicitly
        "ui_url": None,                                      # link target for "Edit in NetAlertX"
        "devices_file": None,                                # read devices from a JSON file instead (demo mode)
    },
    "proxmox_ui_url": None,
    "bield_ui_url": None,
    "bield_settings_file": "/var/lib/netmap-ui/bield.json",
    "npm": {
        "api_url": None,          # e.g. http://192.168.1.10:81/api - enables enable/disable switches
        "ui_url": None,           # e.g. http://192.168.1.10:81
        "credentials_file": "/etc/netmap/npm.env",
        "settings_file": "/var/lib/netmap-ui/npm-settings.json",
        # group proxied domains in the UI; anything not matching lands in "Other"
        "zones": [],              # [{"id": "lan", "suffix": ".lan.example.com", "label": "*.lan.example.com"}]
    },
    # reverse proxies whose X-Forwarded-For is trusted for the client IP (login rate limiting, audit log)
    "trusted_proxies": [],
    # extra regex alternatives per device group, matched against "name vendor"
    "group_patterns": {},
    "auth": {
        "users_file": "/etc/netmap/auth.json",
        "sessions_file": "/var/lib/netmap-ui/sessions.json",
        "session_days": 30,
    },
}


def _merge(base, over):
    out = dict(base)
    for k, v in (over or {}).items():
        out[k] = _merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


def load():
    try:
        with open(PATH) as f:
            user = json.load(f)
    except FileNotFoundError:
        user = {}
    return _merge(DEFAULTS, {k: v for k, v in user.items() if not k.startswith("_")})


CFG = load()
