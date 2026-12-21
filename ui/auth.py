#!/usr/bin/env python3
"""Tiny single-file auth for the Netmap UI.

Users are stored as PBKDF2-SHA256 hashes (default /etc/netmap/auth.json). Sessions are random
tokens; only their SHA-256 is persisted (default /var/lib/netmap-ui/sessions.json).

CLI:  python3 auth.py set-password <username>     (prompts, or reads stdin if piped)
      python3 auth.py list | remove <username>
"""
import getpass, hashlib, hmac, json, os, secrets, sys, tempfile, threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import CFG

AUTH_FILE = CFG["auth"]["users_file"]
SESS_FILE = CFG["auth"]["sessions_file"]
COOKIE = "netmap_session"
SESSION_TTL = int(CFG["auth"]["session_days"]) * 86400
ITERATIONS = 310_000
MAX_FAILS, FAIL_WINDOW = 5, 600  # 5 wrong passwords per IP per 10 min, then locked for the rest of the window

_lock = threading.Lock()
_sessions = None
_fails = {}


def _atomic_write(path, obj, mode=0o600):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp.")
    with os.fdopen(fd, "w") as f:
        json.dump(obj, f)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def _hash(pw, salt, it=ITERATIONS):
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), it).hex()


def load_users():
    try:
        with open(AUTH_FILE) as f:
            return json.load(f).get("users", {})
    except FileNotFoundError:
        return {}


def configured():
    return bool(load_users())


def verify(username, password):
    users = load_users()
    u = users.get(username)
    if not u:  # spend the same time so usernames can't be probed by timing
        _hash(password, "00" * 16)
        return False
    return hmac.compare_digest(_hash(password, u["salt"], u.get("iter", ITERATIONS)), u["hash"])


# ---------- rate limiting ----------
def locked_out(ip):
    now = time.time()
    with _lock:
        _fails[ip] = [t for t in _fails.get(ip, []) if now - t < FAIL_WINDOW]
        return len(_fails[ip]) >= MAX_FAILS


def record_fail(ip):
    with _lock:
        _fails.setdefault(ip, []).append(time.time())


def clear_fails(ip):
    with _lock:
        _fails.pop(ip, None)


# ---------- sessions ----------
def _load_sessions():
    global _sessions
    if _sessions is None:
        try:
            with open(SESS_FILE) as f:
                _sessions = json.load(f)
        except Exception:
            _sessions = {}
    now = time.time()
    _sessions = {k: v for k, v in _sessions.items() if v.get("exp", 0) > now}
    return _sessions


def _key(token):
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(username, ip):
    token = secrets.token_urlsafe(32)
    with _lock:
        s = _load_sessions()
        s[_key(token)] = {"user": username, "exp": time.time() + SESSION_TTL, "created": int(time.time()), "ip": ip}
        _atomic_write(SESS_FILE, s)
    return token


def session_user(token):
    if not token:
        return None
    with _lock:
        v = _load_sessions().get(_key(token))
    if not v or v["user"] not in load_users():  # removed users lose their sessions
        return None
    return v["user"]


def destroy_session(token):
    if not token:
        return
    with _lock:
        s = _load_sessions()
        if s.pop(_key(token), None):
            _atomic_write(SESS_FILE, s)


def cookie_from(header):
    for part in (header or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == COOKIE:
            return v
    return None


# ---------- CLI ----------
def _cli():
    if len(sys.argv) < 2 or sys.argv[1] not in ("set-password", "list", "remove"):
        print(__doc__)
        sys.exit(1)
    users = load_users()
    if sys.argv[1] == "list":
        print("\n".join(users) or "(no users)")
        return
    if len(sys.argv) < 3:
        sys.exit("username required")
    name = sys.argv[2]
    if sys.argv[1] == "remove":
        users.pop(name, None)
        _atomic_write(AUTH_FILE, {"users": users})
        print(f"removed {name}")
        return
    if sys.stdin.isatty():
        pw = getpass.getpass(f"New password for {name}: ")
        if pw != getpass.getpass("Repeat: "):
            sys.exit("passwords don't match")
    else:
        pw = sys.stdin.readline().rstrip("\n")
    if len(pw) < 8:
        sys.exit("use at least 8 characters")
    salt = secrets.token_hex(16)
    users[name] = {"salt": salt, "hash": _hash(pw, salt), "iter": ITERATIONS, "updated": int(time.time())}
    _atomic_write(AUTH_FILE, {"users": users})
    print(f"password set for {name}")


if __name__ == "__main__":
    _cli()
