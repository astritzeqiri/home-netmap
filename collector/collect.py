#!/usr/bin/env python3
"""Home Netmap host collector (runs on the Proxmox host, e.g. every minute via systemd timer).

Gathers Proxmox node/guest/storage stats and, optionally, Docker (inside an LXC), Pi-hole and
Nginx Proxy Manager data from their containers into one JSON snapshot that the UI server reads.

Config: /etc/netmap/collector.json (override with NETMAP_COLLECTOR_CONFIG), see collector.example.json.
Any integration whose container id is null/missing is skipped."""
import json, os, re, socket, subprocess, time, tempfile

CONFIG_PATH = os.environ.get("NETMAP_COLLECTOR_CONFIG", "/etc/netmap/collector.json")
try:
    with open(CONFIG_PATH) as _f:
        CFG = json.load(_f)
except FileNotFoundError:
    CFG = {}

OUT = CFG.get("output", "/var/lib/netmap/host.json")
OUT_DIR = os.path.dirname(OUT)
NODE = CFG.get("node") or socket.gethostname()
BRIDGE = CFG.get("bridge", "vmbr0")
DOCKER_CT = str(CFG["docker_ct"]) if CFG.get("docker_ct") else None
NPM_CT = str(CFG["npm_ct"]) if CFG.get("npm_ct") else None
PIHOLE_CT = str(CFG["pihole_ct"]) if CFG.get("pihole_ct") else None
BLOCKED = "(1,4,5,6,7,8,9,10,11,15,16)"


def run(cmd, timeout=30):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.stdout if r.returncode == 0 else ""
    except Exception:
        return ""


def pvesh(path, *args):
    out = run(["pvesh", "get", path, *args, "--output-format", "json"])
    try:
        return json.loads(out)
    except Exception:
        return None


def guest_config(kind, vmid):
    path = f"/etc/pve/{'lxc' if kind == 'lxc' else 'qemu-server'}/{vmid}.conf"
    macs, ips, tags = [], [], []
    try:
        with open(path) as f:
            for line in f:
                if line.startswith("["):  # snapshot sections
                    break
                if re.match(r"^net\d+:", line):
                    m = re.search(r"([0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5})", line)
                    if m:
                        macs.append(m.group(1).lower())
                    ip = re.search(r"ip=([0-9./]+)", line)
                    if ip:
                        ips.append(ip.group(1).split("/")[0])
                if line.startswith("tags:"):
                    tags = [t for t in re.split(r"[;, ]", line[5:].strip()) if t]
    except OSError:
        pass
    return macs, ips, tags


def collect_proxmox():
    status = pvesh(f"/nodes/{NODE}/status") or {}
    guests = []
    for r in pvesh("/cluster/resources", "--type", "vm") or []:
        kind = r.get("type")
        macs, ips, tags = guest_config(kind, r.get("vmid"))
        guests.append({
            "vmid": r.get("vmid"), "name": r.get("name"), "type": kind,
            "status": r.get("status"), "cpu": r.get("cpu"), "maxcpu": r.get("maxcpu"),
            "mem": r.get("mem"), "maxmem": r.get("maxmem"),
            "disk": r.get("disk"), "maxdisk": r.get("maxdisk"),
            "netin": r.get("netin"), "netout": r.get("netout"),
            "uptime": r.get("uptime"), "macs": macs, "ips": ips, "tags": tags,
        })
    # LXC disk usage from inside (Proxmox reports it); thin-pool fill per volume via lvs
    lvs = {}
    for line in run(["lvs", "--noheadings", "--separator", "|", "-o", "lv_name,data_percent", "pve"]).splitlines():
        p = [x.strip() for x in line.split("|")]
        if len(p) == 2 and p[1]:
            lvs[p[0]] = float(p[1])
    storage = []
    for s in pvesh(f"/nodes/{NODE}/storage") or []:
        if s.get("active"):
            storage.append({k: s.get(k) for k in ("storage", "type", "used", "total", "avail")})
    mem = status.get("memory", {})
    root = status.get("rootfs", {})
    br = run(["ip", "-4", "-o", "addr", "show", BRIDGE])
    host_ip = (re.search(r"inet ([0-9.]+)", br) or [None, None])[1]
    gw = (re.search(r"default via ([0-9.]+)", run(["ip", "route"])) or [None, None])[1]
    return {
        "node": {
            "name": NODE, "ip": host_ip, "gateway": gw, "cpu": status.get("cpu"), "cpus": status.get("cpuinfo", {}).get("cpus"),
            "cpu_model": status.get("cpuinfo", {}).get("model"),
            "loadavg": status.get("loadavg"), "uptime": status.get("uptime"),
            "mem_used": mem.get("used"), "mem_total": mem.get("total"),
            "root_used": root.get("used"), "root_total": root.get("total"),
            "pve": status.get("pveversion"), "kernel": status.get("kversion"),
            "thinpool_pct": lvs.get("data"),
        },
        "guests": guests,
        "storage": storage,
    }


def collect_docker():
    containers = []
    ps = run(["pct", "exec", DOCKER_CT, "--", "docker", "ps", "-a", "--no-trunc", "--format", "{{json .}}"])
    stats = {}
    st = run(["pct", "exec", DOCKER_CT, "--", "docker", "stats", "--no-stream", "--format", "{{json .}}"], timeout=40)
    for line in st.splitlines():
        try:
            d = json.loads(line)
            stats[d["Name"]] = d
        except Exception:
            pass
    for line in ps.splitlines():
        try:
            d = json.loads(line)
        except Exception:
            continue
        labels = dict(kv.split("=", 1) for kv in d.get("Labels", "").split(",") if "=" in kv)
        s = stats.get(d["Names"], {})
        ports = sorted({m.group(1) for m in re.finditer(r"(?:0\.0\.0\.0|\[::\]):(\d+)->", d.get("Ports", ""))}, key=int)
        containers.append({
            "name": d["Names"], "image": d["Image"], "state": d["State"], "status": d["Status"],
            "networks": [n for n in d.get("Networks", "").split(",") if n],
            "ports": ports, "project": labels.get("com.docker.compose.project", ""),
            "created": d.get("CreatedAt"),
            "cpu": s.get("CPUPerc"), "mem": s.get("MemUsage"), "mem_pct": s.get("MemPerc"),
            "net_io": s.get("NetIO"), "block_io": s.get("BlockIO"),
        })
    return {"host_vmid": int(DOCKER_CT), "containers": containers}


def collect_pihole():
    since = "strftime('%s','now')-86400"
    sql = f"""
.mode json
SELECT c.ip AS ip, c.name AS name, COUNT(*) AS queries,
       SUM(q.status IN {BLOCKED}) AS blocked, MAX(q.timestamp) AS last_query
  FROM query_storage q JOIN client_by_id c ON c.id = q.client
 WHERE q.timestamp > {since} GROUP BY c.ip;
SELECT ip, domain, n FROM (
  SELECT c.ip AS ip, d.domain AS domain, COUNT(*) AS n,
         ROW_NUMBER() OVER (PARTITION BY c.ip ORDER BY COUNT(*) DESC) AS rk
    FROM query_storage q JOIN client_by_id c ON c.id = q.client
    JOIN domain_by_id d ON d.id = q.domain
   WHERE q.timestamp > {since} GROUP BY c.ip, d.domain) WHERE rk <= 5;
SELECT ip, domain, n FROM (
  SELECT c.ip AS ip, d.domain AS domain, COUNT(*) AS n,
         ROW_NUMBER() OVER (PARTITION BY c.ip ORDER BY COUNT(*) DESC) AS rk
    FROM query_storage q JOIN client_by_id c ON c.id = q.client
    JOIN domain_by_id d ON d.id = q.domain
   WHERE q.timestamp > {since} AND q.status IN {BLOCKED} GROUP BY c.ip, d.domain) WHERE rk <= 5;
"""
    try:
        r = subprocess.run(["pct", "exec", PIHOLE_CT, "--", "pihole-FTL", "sqlite3", "-readonly",
                            "/etc/pihole/pihole-FTL.db"], input=sql, capture_output=True, text=True, timeout=60)
        out = r.stdout
    except Exception:
        return {}
    # sqlite prints one JSON array per statement
    arrays, dec, i = [], json.JSONDecoder(), 0
    out = out.strip()
    while i < len(out):
        while i < len(out) and out[i].isspace():
            i += 1
        if i >= len(out):
            break
        obj, i = dec.raw_decode(out, i)
        arrays.append(obj)
    while len(arrays) < 3:
        arrays.append([])
    clients = {row["ip"]: {**row, "top": [], "top_blocked": []} for row in arrays[0]}
    for key, arr in (("top", arrays[1]), ("top_blocked", arrays[2])):
        for row in arr:
            if row["ip"] in clients:
                clients[row["ip"]][key].append([row["domain"], row["n"]])
    total = sum(c["queries"] for c in clients.values())
    blocked = sum(c["blocked"] or 0 for c in clients.values())
    return {"window_hours": 24, "total": total, "blocked": blocked, "clients": clients}


def collect_npm():
    sql = """SELECT p.id, p.domain_names, p.forward_scheme, p.forward_host, p.forward_port, p.enabled,
       p.ssl_forced, p.certificate_id, p.access_list_id, p.allow_websocket_upgrade, p.block_exploits,
       c.nice_name AS cert_name, c.expires_on AS cert_expires
  FROM proxy_host p LEFT JOIN certificate c ON c.id = p.certificate_id AND c.is_deleted = 0
 WHERE p.is_deleted = 0;"""
    out = run(["pct", "exec", NPM_CT, "--", "sqlite3", "-readonly", "-json", "/data/database.sqlite", sql])
    hosts = []
    for h in json.loads(out or "[]"):
        try:
            h["domain_names"] = json.loads(h["domain_names"])
        except Exception:
            h["domain_names"] = [h["domain_names"]]
        hosts.append(h)
    return {"ct": int(NPM_CT), "hosts": hosts}


def main():
    data = {"generated": int(time.time())}
    sources = [("proxmox", collect_proxmox, True), ("docker", collect_docker, DOCKER_CT),
               ("pihole", collect_pihole, PIHOLE_CT), ("npm", collect_npm, NPM_CT)]
    for key, fn, enabled in sources:
        if not enabled:
            continue
        t = time.time()
        try:
            data[key] = fn()
        except Exception as e:  # keep the rest of the snapshot even if one source fails
            data[key] = {"error": str(e)}
        data.setdefault("timings", {})[key] = round(time.time() - t, 2)
    os.makedirs(OUT_DIR, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=OUT_DIR, prefix=".host.")
    with os.fdopen(fd, "w") as f:
        json.dump(data, f)
    os.chmod(tmp, 0o644)
    os.replace(tmp, OUT)


if __name__ == "__main__":
    main()
