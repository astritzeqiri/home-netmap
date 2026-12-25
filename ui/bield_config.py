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
            return json.load(f)
    except FileNotFoundError:
        return {
            "url": CFG["bield_ui_url"] or "", "show_map": True, "show_status": True,
            "token": "", "revision": "",
        }


def public(settings):
    return {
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
    url = _url(body.get("url"))
    show_map, show_status = body.get("show_map"), body.get("show_status")
    remove_token = body.get("remove_token", False)
    if not all(isinstance(flag, bool) for flag in (show_map, show_status, remove_token)):
        raise ValueError("Invalid Tailnet display settings.")
    token = body.get("token", "")
    if not isinstance(token, str):
        raise ValueError("Enter a Bield Viewer API token.")
    token = token.strip()
    if (token and not re.fullmatch(r"bield_[A-Za-z0-9]{26}", token)) or (remove_token and token):
        raise ValueError("Enter a Bield Viewer API token or remove the saved token.")
    if token and not url:
        raise ValueError("Enter the Bield URL before saving a token.")
    if token and not secure:
        raise PermissionError("Open Home Netmap over HTTPS to save a token.")

    with _lock:
        current = load()
        if body.get("revision") != current["revision"]:
            raise ValueError("Settings changed. Reload the page and try again.")
        if not token and not remove_token and url == current["url"]:
            token = current["token"]
        settings = {
            "url": url, "show_map": show_map, "show_status": show_status,
            "token": token, "revision": uuid.uuid4().hex,
        }
        auth._atomic_write(CFG["bield_settings_file"], settings)
        return public(settings)
