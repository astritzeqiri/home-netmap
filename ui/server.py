#!/usr/bin/env python3
"""Home Netmap UI server.

Merges NetAlertX devices (its local API) with the Proxmox host snapshot written by
collector/collect.py into one graph, served at /api/graph, plus the single-page UI.
Configuration: /etc/netmap/config.json (see config.example.json)."""
import json, os, re, sys, time, threading, urllib.parse, urllib.request
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import CFG
import auth, bield_config, npm_api

PORT = int(os.environ.get("NETMAP_PORT") or CFG["port"])
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
HOST_JSON = CFG["host_snapshot"]
NAX_CONF = CFG["netalertx"]["app_conf"]
NAX_API = CFG["netalertx"]["api_url"].rstrip("/")
CACHE_TTL = 20

GROUPS = {
    "smart":    {"label": "Smart home & IoT", "order": 1},
    "personal": {"label": "Computers & phones", "order": 2},
    "network":  {"label": "Network & media", "order": 3},
    "servers":  {"label": "Servers & storage", "order": 4},
    "other":    {"label": "Unidentified", "order": 9},
}
RULES = [  # (group, regex over "name vendor"), first match wins
    ("servers",  r"truenas|synology|qnap|\bnas\b|elitegroup"),
    ("smart",    r"shelly|espressif|esphome|m5stack|lumi united|aqara|meross|roborock|tuya|sonoff|"
                 r"doorbell|panel|bosch|dishwasher|washer|dryer|vacuum|flexispot|philips lighting|signify|ikea|xiaomi|yeelight|tasmota|nest|ring"),
    ("personal", r"apple|iphone|ipad|macbook|asustek|samsung|google|pixel|oneplus|huawei|lenovo|dell|hp inc|"
                 r"intel corporate|microsoft|xbox|playstation|sony interactive|nintendo"),
    ("network",  r"tp-link|ubiquiti|netgear|linksys|belkin|mikrotik|zyxel|wnc corp|sagemcom|lg electronics|"
                 r"roku|amazon|chromecast|sonos|tv\b|android"),
]

_cache = {"t": 0, "data": None}
# enable/disable done from the UI, shown until the host collector's next NPM snapshot catches up
_npm_overrides = {}  # host_id -> (enabled, time)
OVERRIDE_TTL = 150
TRUSTED_PROXIES = set(CFG["trusted_proxies"])
for _g, _extra in CFG["group_patterns"].items():  # site-specific additions, e.g. {"personal": "my-laptop"}
    RULES.insert(0, (_g, _extra))
_lock = threading.Lock()
_npm_action_lock = threading.Lock()


def nax_token():
    if CFG["netalertx"].get("token"):
        return CFG["netalertx"]["token"]
    try:
        with open(NAX_CONF) as f:
            m = re.search(r"^API_TOKEN='([^']+)'", f.read(), re.M)
            return m.group(1) if m else ""
    except OSError:
        return ""


def nax_devices():
    if CFG["netalertx"].get("devices_file"):  # offline/demo mode: a JSON list in NetAlertX's /devices format
        with open(CFG["netalertx"]["devices_file"]) as f:
            return json.load(f)
    req = urllib.request.Request(f"{NAX_API}/devices", headers={"Authorization": f"Bearer {nax_token()}"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r).get("devices", [])


def load_host():
    try:
        with open(HOST_JSON) as f:
            return json.load(f)
    except Exception as e:
        return {"error": str(e)}


def classify(dev):
    if dev.get("devGroup"):
        return "custom:" + dev["devGroup"]
    hay = f"{dev.get('devName','')} {dev.get('devVendor','')} {dev.get('devType','')}".lower()
    for grp, rx in RULES:
        if re.search(rx, hay):
            return grp
    return "other"


def clean_name(n):
    n = (n or "").strip().rstrip(".")
    if n in ("", "(unknown)", "(name not found)"):
        return ""
    return n.replace("?", " ")


def build_graph():
    host = load_host()
    errors = []
    try:
        devices = nax_devices()
    except Exception as e:
        devices, errors = [], [f"NetAlertX: {e}"]
    if "error" in host:
        errors.append(f"host snapshot: {host['error']}")

    pmx = host.get("proxmox", {}) if isinstance(host.get("proxmox"), dict) else {}
    node = pmx.get("node", {})
    host_ip, gateway = node.get("ip"), node.get("gateway")
    guests = pmx.get("guests", [])
    guest_by_mac = {m: g for g in guests for m in g.get("macs", [])}
    docker = host.get("docker", {}) if isinstance(host.get("docker"), dict) else {}
    docker_vmid = docker.get("host_vmid")
    pihole = host.get("pihole", {}) if isinstance(host.get("pihole"), dict) else {}
    dns = pihole.get("clients", {})

    nodes, edges, seen_guests, used_groups = [], [], set(), set()

    def add(id_, kind, label, parent=None, **data):
        d = {"id": id_, "kind": kind, "label": label, **data}
        if parent:
            d["parent"] = parent
        nodes.append({"data": d})

    # --- Internet / router -------------------------------------------------
    inet = next((d for d in devices if d.get("devMac") == "internet"), None)
    add("internet", "internet", "Internet",
        ip=inet.get("devLastIP") if inet else None,
        fqdn=clean_name(inet.get("devName")) if inet else None,
        online=bool(inet.get("devPresentLastScan")) if inet else True)
    router = next((d for d in devices if d.get("devLastIP") == gateway), None)
    router_id = "router"
    add(router_id, "router", clean_name(router.get("devName")).split(".")[0].title() if router else "Router",
        **(device_payload(router, dns) if router else {"ip": gateway, "online": True}))
    edges.append({"data": {"id": "e:inet", "source": "internet", "target": router_id, "kind": "wan"}})

    # --- Proxmox host compound ---------------------------------------------
    pmx_id = "pmx"
    host_dev = next((d for d in devices if d.get("devLastIP") == host_ip), None)
    add(pmx_id, "proxmox", f"Proxmox · {host_ip or ''}", ip=host_ip, node=node, storage=pmx.get("storage", []),
        dns=dns.get(host_ip), **({k: v for k, v in device_payload(host_dev, {}).items() if k in ("mac", "vendor", "first_seen", "last_seen", "online")} if host_dev else {"online": True}))
    edges.append({"data": {"id": "e:pmx", "source": router_id, "target": pmx_id, "kind": "lan"}})

    def guest_payload(g, dev):
        ip = (dev or {}).get("devLastIP") or (g.get("ips") or [None])[0]
        p = {"guest": g, "ip": ip, "online": g.get("status") == "running", "dns": dns.get(ip)}
        if dev:
            p.update({k: v for k, v in device_payload(dev, {}).items() if k in ("mac", "first_seen", "last_seen", "nax_id")})
        return p

    for g in guests:
        dev = next((d for d in devices if d.get("devMac") in g.get("macs", [])), None)
        gid = f"vm:{g['vmid']}"
        label = f"{g['name']}  ({'CT' if g['type'] == 'lxc' else 'VM'} {g['vmid']})"
        add(gid, "docker-host" if g["vmid"] == docker_vmid else "guest", label, parent=pmx_id, **guest_payload(g, dev))
        seen_guests.add(g["vmid"])
        if dev:
            dev["_placed"] = True

    for c in docker.get("containers", []):
        add(f"ct:{c['name']}", "container", c["name"], parent=f"vm:{docker_vmid}",
            container=c, online=c.get("state") == "running")

    if host_dev:
        host_dev["_placed"] = True
    if router:
        router["_placed"] = True
    if inet:
        inet["_placed"] = True

    # --- Everything else on the LAN ----------------------------------------
    for d in devices:
        if d.get("_placed") or d.get("devIsArchived"):
            continue
        grp = classify(d)
        gid = f"grp:{grp}"
        if gid not in used_groups:
            used_groups.add(gid)
            meta = GROUPS.get(grp, {"label": grp.split(":", 1)[-1], "order": 5})
            add(gid, "group", meta["label"], order=meta["order"])
            edges.append({"data": {"id": f"e:{gid}", "source": router_id, "target": gid, "kind": "lan"}})
        payload = device_payload(d, dns)
        add(f"dev:{d['devMac']}", "device", payload["name"], parent=gid, group=grp, **payload)
        if d.get("devParentMAC") and d["devParentMAC"] not in ("", "Internet"):
            edges.append({"data": {"id": f"e:p:{d['devMac']}", "source": f"dev:{d['devParentMAC']}",
                                   "target": f"dev:{d['devMac']}", "kind": "parent"}})

    # --- Reverse proxy (Nginx Proxy Manager) domains -------------------------
    npm_settings = npm_api.settings()
    npm = host.get("npm", {}) if npm_settings["enabled"] and isinstance(host.get("npm"), dict) else {}
    if npm.get("error"):
        errors.append(f"NPM: {npm['error']}")
    npm_hosts = npm.get("hosts", [])
    npm_stats = {"total": 0, "enabled": 0, "linked": 0}
    if npm_hosts:
        add_npm_domains(npm, nodes, edges, add, docker, host_ip, router_id, npm_stats)

    # drop parent edges whose source isn't a node we drew
    ids = {n["data"]["id"] for n in nodes}
    edges = [e for e in edges if e["data"]["source"] in ids and e["data"]["target"] in ids]

    online = sum(1 for d in devices if d.get("devPresentLastScan") and d.get("devMac") != "internet")
    containers = docker.get("containers", [])
    summary = {
        "devices": len([d for d in devices if d.get("devMac") != "internet"]),
        "online": online,
        "new": sum(1 for d in devices if d.get("devIsNew") and d.get("devMac") != "internet"),
        "guests": len(guests), "guests_running": sum(1 for g in guests if g.get("status") == "running"),
        "containers": len(containers), "containers_running": sum(1 for c in containers if c.get("state") == "running"),
        "dns_total": pihole.get("total"), "dns_blocked": pihole.get("blocked"),
        "dns_clients": len(dns),
        "host": {k: node.get(k) for k in ("cpu", "cpus", "mem_used", "mem_total", "thinpool_pct", "uptime", "loadavg")},
        "domains": npm_stats["total"] if npm_hosts else None, "domains_enabled": npm_stats["enabled"] if npm_hosts else None,
        "domains_linked": npm_stats["linked"] if npm_hosts else None,
        "snapshot_age": int(time.time() - host["generated"]) if host.get("generated") else None,
    }
    return {"generated": int(time.time()), "summary": summary, "errors": errors,
            "npm_enabled": npm_settings["enabled"],
            "npm_control": npm_settings["enabled"] and npm_settings["allow_control"] and npm_api.configured(),
            "elements": {"nodes": nodes, "edges": edges}}


DOMAIN_ZONES = [(z["suffix"], z["id"], z.get("label") or "*" + z["suffix"]) for z in CFG["npm"]["zones"]]


def add_npm_domains(npm, nodes, edges, add, docker, host_ip, router_id, stats):
    """One node per public hostname, grouped by zone, with an edge to the service it proxies to."""
    # IP -> node id; guests win over plain devices that share the IP
    rank = {"router": 4, "proxmox": 3, "guest": 2, "docker-host": 2, "device": 1}
    ip_node = {}
    for n in nodes:
        d = n["data"]
        ip, k = d.get("ip"), d.get("kind")
        if ip and k in rank and rank[k] >= rank.get(ip_node.get(ip, (None, ""))[1], 0):
            ip_node[ip] = (d["id"], k)
    docker_vmid = docker.get("host_vmid")
    docker_ip = next((n["data"].get("ip") for n in nodes if n["data"]["id"] == f"vm:{docker_vmid}"), None)
    port_ct = {}
    for c in docker.get("containers", []):
        for p in c.get("ports", []):
            port_ct.setdefault(str(p), f"ct:{c['name']}")

    def target_of(h):
        fh, fp = str(h.get("forward_host") or ""), str(h.get("forward_port") or "")
        if fh == docker_ip and fp in port_ct:
            return port_ct[fp]
        if fh in ip_node:
            return ip_node[fh][0]
        return None

    # dedupe: NPM holds several rows for the same hostname; prefer the enabled, newest one
    by_name = {}
    now = time.time()
    for h in npm["hosts"]:
        ov = _npm_overrides.get(h.get("id"))
        if ov and now - ov[1] < OVERRIDE_TTL:
            h = dict(h, enabled=1 if ov[0] else 0)
        names = h.get("domain_names") or []
        if not names:
            continue
        key = names[0].lower()
        cur = by_name.get(key)
        if cur is None or (h.get("enabled"), h.get("id")) > (cur.get("enabled"), cur.get("id")):
            h = dict(h, _dupes=(cur or {}).get("_dupes", 0) + (1 if cur else 0))
            by_name[key] = h
        else:
            cur["_dupes"] = cur.get("_dupes", 0) + 1

    npm_vm = f"vm:{npm.get('ct')}"
    node_by_id = {n["data"]["id"]: n["data"] for n in nodes}
    per_target, all_hosts = {}, []
    for name, h in sorted(by_name.items()):
        zone = next((z for suf, z, _ in DOMAIN_ZONES if name.endswith(suf)), "other")
        enabled = bool(h.get("enabled"))
        tgt = target_of(h)
        rec = {"domain": name, "domains": h.get("domain_names"), "zone": zone, "enabled": enabled,
               "forward": f"{h.get('forward_scheme')}://{h.get('forward_host')}:{h.get('forward_port')}",
               "ssl": bool(h.get("certificate_id")), "ssl_forced": bool(h.get("ssl_forced")),
               "cert_name": h.get("cert_name"), "cert_expires": h.get("cert_expires"),
               "access_list": bool(h.get("access_list_id")), "websockets": bool(h.get("allow_websocket_upgrade")),
               "npm_id": h.get("id"), "dupes": h.get("_dupes", 0), "target_id": tgt,
               "target_label": node_by_id.get(tgt, {}).get("label") if tgt else None}
        all_hosts.append(rec)
        stats["total"] += 1
        stats["enabled"] += enabled
        if tgt:
            stats["linked"] += 1
            per_target.setdefault(tgt, []).append(rec)
    for tgt, recs in per_target.items():
        d = node_by_id[tgt]
        d["proxied"] = recs
        d["proxied_on"] = sum(r["enabled"] for r in recs)
        d["proxied_names"] = " ".join(r["domain"] for r in recs)
        # no line to compounds that contain NPM itself (the Proxmox box) - it renders as a loop
        if npm_vm in node_by_id and tgt not in (npm_vm, "pmx"):
            edges.append({"data": {"id": f"e:r:{tgt}", "source": npm_vm, "target": tgt, "kind": "route",
                                   "enabled": d["proxied_on"] > 0, "count": len(recs)}})
    if npm_vm in node_by_id:
        node_by_id[npm_vm]["proxy_hosts"] = all_hosts
        node_by_id[npm_vm]["is_npm"] = True


def device_payload(d, dns):
    ip = d.get("devLastIP")
    name = clean_name(d.get("devName")) or clean_name(d.get("devFQDN")) or ip or d.get("devMac")
    return {
        "name": name, "ip": ip, "mac": d.get("devMac"), "vendor": d.get("devVendor") or "",
        "online": bool(d.get("devPresentLastScan")), "is_new": bool(d.get("devIsNew")),
        "first_seen": d.get("devFirstConnection"), "last_seen": d.get("devLastConnection"),
        "type": d.get("devType") or "", "owner": d.get("devOwner") or "", "location": d.get("devLocation") or "",
        "comments": d.get("devComments") or "", "favorite": bool(d.get("devFavorite")),
        "name_source": d.get("devNameSource"), "ssid": d.get("devSSID") or "",
        "nax_id": d.get("devMac"), "dns": dns.get(ip) if ip else None,
    }


def graph():
    with _lock:
        if not _cache["data"] or time.time() - _cache["t"] > CACHE_TTL:
            _cache["data"], _cache["t"] = build_graph(), time.time()
        return _cache["data"]


def _asset_version():
    """Changes on every deploy (file contents), so asset URLs bust proxy and browser caches."""
    import hashlib
    h = hashlib.sha256()
    for root, _, files in os.walk(STATIC):
        for f in sorted(files):
            with open(os.path.join(root, f), "rb") as fh:
                h.update(f.encode()); h.update(fh.read())
    return h.hexdigest()[:10]


ASSET_VER = _asset_version()
_ASSET_RE = re.compile(r'((?:src|href)=")((?:vendor/)?[\w.-]+\.(?:js|css))(")')


PUBLIC = {"/login", "/login.html", "/login.js", "/style.css", "/healthz", "/api/login", "/api/auth-status"}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=STATIC, **kw)

    def log_message(self, *a):
        pass

    # ----- helpers -----
    def client_ip(self):
        ip = self.client_address[0]
        if ip in TRUSTED_PROXIES:  # behind our reverse proxy: last X-Forwarded-For hop is the real client
            xff = [x.strip() for x in (self.headers.get("X-Forwarded-For") or "").split(",") if x.strip()]
            if xff:
                return xff[-1]
        return ip

    def is_https(self):
        return self.headers.get("X-Forwarded-Proto", "").lower() == "https"

    def user(self):
        return auth.session_user(auth.cookie_from(self.headers.get("Cookie")))

    def send_page(self, name):
        with open(os.path.join(STATIC, name), encoding="utf-8") as f:
            body = _ASSET_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}?v={ASSET_VER}{m.group(3)}", f.read()).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self):
        if not any(h.lower().startswith(b"cache-control") for h in getattr(self, "_headers_buffer", [])):
            self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        super().end_headers()

    def send_json(self, code, obj, cookie=None):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body)

    def session_cookie(self, token, max_age):
        return (f"{auth.COOKIE}={token}; Path=/; Max-Age={max_age}; HttpOnly; SameSite=Strict"
                + ("; Secure" if self.is_https() else ""))

    def read_json(self):
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            return None
        n = int(self.headers.get("Content-Length") or 0)
        if n > 10_000:
            return None
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return None

    def redirect(self, where):
        self.send_response(302)
        self.send_header("Location", where)
        self.send_header("Content-Length", "0")
        self.end_headers()

    # ----- routes -----
    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == "/healthz":
            self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"ok"); return
        if path in ("/login", "/login.html"):
            if self.user():
                return self.redirect("./")
            return self.send_page("login.html")
        # static assets (js/css/vendor) hold no network data and are public, so a caching proxy
        # in front can never store a 401 for them; the page and every /api/ call need a session
        protected = path.startswith("/api/") or path in ("/", "/index.html", "/settings", "/settings.html")
        if protected and path not in PUBLIC and not self.user():
            if path.startswith("/api/"):
                return self.send_json(401, {"error": "login required"})
            return self.redirect("login")
        if path in ("/", "/index.html"):
            return self.send_page("index.html")
        if path in ("/settings", "/settings.html"):
            return self.send_page("settings.html")
        if path == "/api/settings/bield":
            return self.send_json(200, bield_config.public(bield_config.load()))
        if path == "/api/settings/npm":
            return self.send_json(200, {**npm_api.settings(), "control_configured": npm_api.configured()})
        if path == "/api/graph":
            return self.send_json(200, graph())
        if path == "/api/tailnet":
            settings = bield_config.load()
            if not settings["enabled"] or not settings["url"] or not settings["show_status"]:
                return self.send_json(200, {"state": "disabled"})
            host = load_host()
            if time.time() - host.get("generated", 0) > 180:
                return self.send_json(200, {"state": "unavailable"})
            status = host.get("bield", {})
            if status.get("revision", "") != settings["revision"]:
                state = "pending" if settings["token"] else "setup"
                return self.send_json(200, {"state": state})
            return self.send_json(200, status or {"state": "setup"})
        if path == "/api/me":
            settings = bield_config.load()
            npm = npm_api.settings()
            return self.send_json(200, {"user": self.user(),
                "npm_control": npm["enabled"] and npm["allow_control"] and npm_api.configured(), "links": {
                "netalertx": CFG["netalertx"]["ui_url"], "proxmox": CFG["proxmox_ui_url"],
                "bield": settings["url"] if settings["enabled"] else None,
                "npm": (CFG["npm"]["ui_url"] or "").rstrip("/") or None},
                "tailnet": {"show_map": settings["show_map"], "show_status": settings["show_status"]},
                "zones": [{"id": z, "label": label} for _, z, label in DOMAIN_ZONES]})
        if path == "/api/auth-status":
            return self.send_json(200, {"configured": auth.configured()})
        super().do_GET()

    def do_POST(self):
        path = urllib.parse.urlsplit(self.path).path
        # every state-changing call must be same-origin JSON with our custom header (blocks cross-site forms)
        if self.headers.get("X-Netmap") != "1":
            return self.send_json(403, {"error": "bad request"})
        if path == "/api/login":
            ip = self.client_ip()
            if auth.locked_out(ip):
                return self.send_json(429, {"error": "Too many failed attempts. Try again in a few minutes."})
            if not auth.configured():
                return self.send_json(503, {"error": "No dashboard account has been set up yet."})
            body = self.read_json() or {}
            u, pw = str(body.get("username", ""))[:64], str(body.get("password", ""))[:256]
            if not auth.verify(u, pw):
                auth.record_fail(ip)
                time.sleep(0.5)
                return self.send_json(401, {"error": "Wrong username or password."})
            auth.clear_fails(ip)
            token = auth.create_session(u, ip)
            return self.send_json(200, {"ok": True, "user": u}, cookie=self.session_cookie(token, auth.SESSION_TTL))
        if path == "/api/logout":
            auth.destroy_session(auth.cookie_from(self.headers.get("Cookie")))
            return self.send_json(200, {"ok": True}, cookie=self.session_cookie("", 0))
        user = self.user()
        if not user:
            return self.send_json(401, {"error": "login required"})
        if path == "/api/settings/bield":
            secure = self.client_address[0] in TRUSTED_PROXIES and self.is_https()
            try:
                settings = bield_config.update(self.read_json(), secure)
            except ValueError as error:
                return self.send_json(400, {"error": str(error)})
            except PermissionError as error:
                return self.send_json(403, {"error": str(error)})
            except OSError:
                return self.send_json(500, {"error": "Could not save Bield settings."})
            print(f"[settings] {user}@{self.client_ip()} updated Bield settings", flush=True)
            return self.send_json(200, settings)
        if path == "/api/settings/npm":
            try:
                body = self.read_json()
                with _npm_action_lock, _lock:
                    settings = npm_api.save_settings(body)
                    _cache["data"] = None
            except ValueError as error:
                return self.send_json(400, {"error": str(error)})
            except OSError:
                return self.send_json(500, {"error": "Could not save Proxy Manager settings."})
            print(f"[settings] {user}@{self.client_ip()} updated Proxy Manager settings", flush=True)
            return self.send_json(200, {**settings, "control_configured": npm_api.configured()})
        m = re.fullmatch(r"/api/npm/hosts/(\d+)/(enable|disable)", path)
        if m:
            host_id, enable = int(m.group(1)), m.group(2) == "enable"
            try:
                with _npm_action_lock:
                    settings = npm_api.settings()
                    if not settings["enabled"] or not settings["allow_control"]:
                        return self.send_json(403, {"error": "Proxy host controls are disabled in Home Netmap settings."})
                    npm_api.set_enabled(host_id, enable)
            except npm_api.NpmError as e:
                return self.send_json(502, {"error": str(e)})
            _npm_overrides[host_id] = (enable, time.time())
            with _lock:
                _cache["data"] = None
            print(f"[npm] {user}@{self.client_ip()} {'enabled' if enable else 'disabled'} proxy host {host_id}", flush=True)
            return self.send_json(200, {"ok": True, "id": host_id, "enabled": enable})
        self.send_json(404, {"error": "not found"})


if __name__ == "__main__":
    ThreadingHTTPServer((CFG["bind"], PORT), Handler).serve_forever()
