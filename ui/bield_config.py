"""Persistent, write-only Bield credentials and Tailnet display settings."""
import json
import re
import threading
import urllib.parse
import uuid

import auth
from config import CFG


_lock = threading.Lock()


def load():
    try:
        with open(CFG["bield_settings_file"]) as f:
            return {"enabled": True, **json.load(f)}
    except FileNotFoundError:
        return {
            "enabled": True, "url": CFG["bield_ui_url"] or "", "show_map": True, "show_status": True,
            "token": "", "revision": "",
        }


def public(settings):
    return {
        "enabled": settings["enabled"],
        "url": settings["url"],
        "show_map": settings["show_map"],
        "show_status": settings["show_status"],
        "has_token": bool(settings["token"]),
        "revision": settings["revision"],
    }


def _url(value):
    if not isinstance(value, str):
        raise ValueError("Enter a Bield HTTPS URL.")
    value = value.strip()
    if not value:
        return ""
    message = "Enter a Bield HTTPS origin, with no path, query, or credentials."
    if len(value) > 255 or not re.fullmatch(r"https://[A-Za-z0-9.\-:\[\]]+/?", value):
        raise ValueError(message)
    try:
        parts = urllib.parse.urlsplit(value)
        if not parts.hostname or parts.port == 0 or parts.netloc.endswith(":"):
            raise ValueError
    except ValueError:
        raise ValueError(message) from None
    return f"https://{parts.netloc.lower()}"


def update(body, secure):
    if not isinstance(body, dict):
        raise ValueError("Invalid settings.")
    token = body.get("token", "")
    if not isinstance(token, str):
        raise ValueError("Enter a Bield Viewer API token.")
    token = token.strip()
    remove_token = body.get("remove_token", False)
    if (token and not re.fullmatch(r"bield_[A-Za-z0-9]{26}", token)) or (remove_token and token):
        raise ValueError("Enter a Bield Viewer API token or remove the saved token.")
    if token and not secure:
        raise PermissionError("Open Home Netmap over HTTPS to save a token.")

    with _lock:
        current = load()
        if body.get("revision") != current["revision"]:
            raise ValueError("Settings changed. Reload the page and try again.")
        url = _url(body.get("url", current["url"]))
        enabled = body.get("enabled", current["enabled"])
        show_map = body.get("show_map", current["show_map"])
        show_status = body.get("show_status", current["show_status"])
        if not all(isinstance(flag, bool) for flag in (enabled, show_map, show_status, remove_token)):
            raise ValueError("Invalid Bield or Tailnet settings.")
        if token and not url:
            raise ValueError("Enter the Bield URL before saving a token.")
        if not token and not remove_token and url == current["url"]:
            token = current["token"]
        settings = {
            "enabled": enabled, "url": url, "show_map": show_map, "show_status": show_status,
            "token": token, "revision": uuid.uuid4().hex,
        }
        auth._atomic_write(CFG["bield_settings_file"], settings)
        return public(settings)
