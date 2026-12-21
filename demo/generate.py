#!/usr/bin/env python3
"""Generate a fictional home lab so Home Netmap can run without Proxmox or NetAlertX.

    python3 demo/generate.py /tmp/netmap-demo
    NETMAP_CONFIG=/tmp/netmap-demo/config.json python3 ui/server.py
    # open http://localhost:8088 and sign in as demo / demo1234

Everything here is made up: 192.168.1.0/24, example.com domains, random MACs.
"""
import hashlib, json, os, random, sys, time

random.seed(7)
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "/tmp/netmap-demo")
os.makedirs(OUT, exist_ok=True)
NOW = time.time()
NET = "192.168.1."
GW, PVE = NET + "1", NET + "2"


def ts(sec_ago):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(NOW - sec_ago))


def mac(prefix="02"):
    return prefix + ":" + ":".join(f"{random.randrange(256):02x}" for _ in range(5))


# ---------------------------------------------------------------- LAN devices
# (name, vendor, type, last octet, online, is_new)
LAN = [
    # smart home
    ("shellyplus2pm-a8032ab1c2d4", "Espressif Inc.", "IoT", 101, 1, 0),
    ("shellyplus2pm-a8032ab19e70", "Espressif Inc.", "IoT", 102, 1, 0),
    ("shellyplus1pm-c4d8d5531f08", "Espressif Inc.", "IoT", 103, 1, 0),
    ("shellypro4pm-34987a6611b2", "Espressif Inc.", "IoT", 104, 1, 0),
    ("shellyplug-s-7c87ce65a0f1", "Espressif Inc.", "IoT", 105, 1, 0),
    ("Hue Bridge", "Signify Netherlands B.V.", "IoT", 110, 1, 0),
    ("IKEA Dirigera Hub", "IKEA of Sweden", "IoT", 111, 1, 0),
    ("Aqara Hub M2", "Lumi United Technology", "IoT", 112, 1, 0),
    ("Roborock S8", "Roborock Technology", "IoT", 113, 1, 0),
    ("Front Doorbell", "Amazon Technologies Inc.", "IoT", 114, 1, 0),
    ("Nest Thermostat", "Nest Labs Inc.", "IoT", 115, 1, 0),
    ("esphome-air-quality", "Espressif Inc.", "IoT", 116, 1, 1),
    ("Meross Garage Opener", "Meross Technology", "IoT", 117, 1, 0),
    ("Bosch Dishwasher", "BSH Hausgeraete GmbH", "IoT", 118, 0, 0),
    ("tasmota-desk-lamp", "Espressif Inc.", "IoT", 119, 1, 0),
    # computers & phones
    ("Alex MacBook Pro", "Apple, Inc.", "Laptop", 140, 1, 0),
    ("Alex iPhone", "Apple, Inc.", "Phone", 141, 1, 0),
    ("Sam iPad", "Apple, Inc.", "Tablet", 142, 1, 0),
    ("Sam Pixel 8", "Google, Inc.", "Phone", 143, 1, 0),
    ("gaming-pc", "ASUSTek COMPUTER INC.", "Desktop", 144, 1, 0),
    ("work-laptop", "Dell Inc.", "Laptop", 145, 0, 0),
    ("PlayStation 5", "Sony Interactive Entertainment Inc.", "Game Console", 146, 1, 0),
    ("Nintendo Switch", "Nintendo Co.,Ltd", "Game Console", 147, 0, 0),
    # network & media
    ("Living Room TV", "LG Electronics", "TV", 160, 1, 0),
    ("Sonos Kitchen", "Sonos, Inc.", "Speaker", 161, 1, 0),
    ("Sonos Living Room", "Sonos, Inc.", "Speaker", 162, 1, 0),
    ("Bedroom TV", "Roku, Inc.", "TV", 163, 1, 0),
    ("Fire TV Stick", "Amazon Technologies Inc.", "TV", 164, 0, 0),
    ("U6 Pro Upstairs", "Ubiquiti Inc", "AP", 4, 1, 0),
    ("U6 Lite Downstairs", "Ubiquiti Inc", "AP", 5, 1, 0),
    ("Office Switch", "TP-LINK TECHNOLOGIES CO.,LTD.", "Switch", 6, 1, 0),
    # servers & storage
    ("synology-ds923", "Synology Incorporated", "NAS", 40, 1, 0),
    ("backup-nas", "QNAP Systems, Inc.", "NAS", 41, 1, 0),
    # unknown
    ("", "", "", 187, 1, 1),
    ("", "Murata Manufacturing Co., Ltd.", "", 203, 0, 0),
]

devices = [
    {"devMac": "internet", "devName": "Internet", "devLastIP": "203.0.113.42", "devPresentLastScan": 1},
    {"devMac": mac("74"), "devName": "gateway.lan", "devVendor": "Ubiquiti Inc", "devType": "Router",
     "devLastIP": GW, "devPresentLastScan": 1, "devFirstConnection": ts(400 * 86400), "devLastConnection": ts(30)},
    {"devMac": mac("bc"), "devName": "pve.lan", "devVendor": "Intel Corporate", "devType": "Server",
     "devLastIP": PVE, "devPresentLastScan": 1, "devFirstConnection": ts(380 * 86400), "devLastConnection": ts(30)},
]
for name, vendor, typ, octet, online, new in LAN:
    first = random.randint(2, 300) * 86400 if not new else random.randint(600, 7200)
    devices.append({
        "devMac": mac(), "devName": name or "(unknown)", "devVendor": vendor, "devType": typ,
        "devLastIP": NET + str(octet), "devPresentLastScan": online, "devIsNew": new,
        "devFirstConnection": ts(first), "devLastConnection": ts(random.randint(20, 90) if online else random.randint(3, 40) * 3600),
        "devNameSource": "DIGSCAN" if name else "", "devOwner": "Alex" if name.startswith("Alex") else "",
        "devLocation": "Living room" if "Living" in name else "",
    })

# ---------------------------------------------------------------- Proxmox
GB = 1024 ** 3
# (vmid, name, type, status, last octet, cores, mem used GB, mem max GB, disk max GB, tags)
GUESTS = [
    (100, "home-assistant", "qemu", "running", 20, 2, 3.1, 4, 32, ["automation"]),
    (101, "docker", "lxc", "running", 30, 6, 11.4, 16, 200, ["apps"]),
    (102, "pihole", "lxc", "running", 53, 1, 0.21, 1, 8, ["dns"]),
    (103, "nginx-proxy-manager", "lxc", "running", 10, 1, 0.38, 1, 8, ["proxy"]),
    (104, "netalertx", "lxc", "running", 50, 2, 0.9, 2, 16, ["monitoring"]),
    (105, "tailscale", "lxc", "running", 60, 1, 0.07, 0.5, 4, ["vpn"]),
    (106, "dev-box", "qemu", "running", 70, 4, 5.2, 8, 64, []),
    (107, "windows-11", "qemu", "stopped", 71, 4, 0, 8, 128, []),
]
guests = []
for vmid, name, typ, status, octet, cores, used, mx, disk, tags in GUESTS:
    run = status == "running"
    guests.append({
        "vmid": vmid, "name": name, "type": typ, "status": status, "cpu": random.uniform(0.01, 0.2) if run else 0,
        "maxcpu": cores, "mem": int(used * GB), "maxmem": int(mx * GB), "disk": int(disk * GB * random.uniform(0.2, 0.6)),
        "maxdisk": int(disk * GB), "netin": random.randint(10**9, 9 * 10**10) if run else 0,
        "netout": random.randint(10**9, 4 * 10**10) if run else 0, "uptime": random.randint(4, 30) * 86400 if run else 0,
        "macs": [mac("bc")], "ips": [NET + str(octet)], "tags": tags,
    })
    devices.append({"devMac": guests[-1]["macs"][0], "devName": name, "devVendor": "Proxmox Server Solutions GmbH",
                    "devLastIP": NET + str(octet), "devPresentLastScan": int(run), "devFirstConnection": ts(200 * 86400),
                    "devLastConnection": ts(40)})

proxmox = {
    "node": {"name": "pve", "ip": PVE, "gateway": GW, "cpu": 0.17, "cpus": 12, "cpu_model": "Intel(R) Core(TM) i5-12500T",
             "loadavg": ["1.84", "1.62", "1.55"], "uptime": 23 * 86400 + 5 * 3600, "mem_used": int(22.6 * GB), "mem_total": 32 * GB,
             "root_used": int(18 * GB), "root_total": 94 * GB, "pve": "pve-manager/8.3.0", "kernel": "Linux 6.8.12-4-pve",
             "thinpool_pct": 41.7},
    "guests": guests,
    "storage": [
        {"storage": "local", "type": "dir", "used": 18 * GB, "total": 94 * GB, "avail": 76 * GB},
        {"storage": "local-lvm", "type": "lvmthin", "used": 340 * GB, "total": 816 * GB, "avail": 476 * GB},
        {"storage": "nas-media", "type": "nfs", "used": 6100 * GB, "total": 10800 * GB, "avail": 4700 * GB},
    ],
}

# ---------------------------------------------------------------- Docker (inside CT 101)
# (name, image, port, project, state, mem MiB)
CONTAINERS = [
    ("jellyfin", "jellyfin/jellyfin:latest", 8096, "media", "running", 1840),
    ("sonarr", "lscr.io/linuxserver/sonarr:latest", 8989, "media", "running", 310),
    ("radarr", "lscr.io/linuxserver/radarr:latest", 7878, "media", "running", 285),
    ("prowlarr", "lscr.io/linuxserver/prowlarr:latest", 9696, "media", "running", 160),
    ("bazarr", "lscr.io/linuxserver/bazarr:latest", 6767, "media", "running", 220),
    ("qbittorrent", "lscr.io/linuxserver/qbittorrent:latest", 8080, "media", "running", 540),
    ("immich-server", "ghcr.io/immich-app/immich-server:release", 2283, "immich", "running", 760),
    ("immich-machine-learning", "ghcr.io/immich-app/immich-machine-learning:release", None, "immich", "running", 1320),
    ("immich-postgres", "tensorchord/pgvecto-rs:pg14-v0.2.0", None, "immich", "running", 180),
    ("immich-redis", "redis:7-alpine", None, "immich", "running", 12),
    ("paperless-ngx", "ghcr.io/paperless-ngx/paperless-ngx:latest", 8000, "paperless", "running", 640),
    ("vaultwarden", "vaultwarden/server:latest", 8081, "vaultwarden", "running", 38),
    ("uptime-kuma", "louislam/uptime-kuma:1", 3001, "monitoring", "running", 120),
    ("grafana", "grafana/grafana:latest", 3000, "monitoring", "running", 140),
    ("prometheus", "prom/prometheus:latest", 9090, "monitoring", "running", 410),
    ("mosquitto", "eclipse-mosquitto:2", 1883, "iot", "running", 9),
    ("zigbee2mqtt", "koenkk/zigbee2mqtt:latest", 8090, "iot", "running", 95),
    ("frigate", "ghcr.io/blakeblackshear/frigate:stable", 5000, "nvr", "running", 1650),
    ("homepage", "ghcr.io/gethomepage/homepage:latest", 3002, "dashboard", "running", 85),
    ("gitea", "gitea/gitea:latest", 3003, "gitea", "running", 170),
    ("watchtower", "containrrr/watchtower:latest", None, "watchtower", "exited", 0),
]
containers = []
for name, image, port, project, state, mem in CONTAINERS:
    up = state == "running"
    containers.append({
        "name": name, "image": image, "state": state,
        "status": f"Up {random.randint(2, 20)} days" + (" (healthy)" if random.random() < 0.5 else "") if up else "Exited (0) 3 days ago",
        "networks": [f"{project}_default"], "ports": [str(port)] if port else [], "project": project,
        "created": ts(random.randint(20, 120) * 86400) + " +0000 UTC",
        "cpu": f"{random.uniform(0, 6 if mem > 500 else 1):.2f}%" if up else "0.00%",
        "mem": f"{mem}MiB / 16GiB" if up else "0B / 0B", "mem_pct": f"{mem / 163.84:.2f}%" if up else "0.00%",
        "net_io": f"{random.randint(10, 900)}MB / {random.randint(5, 400)}MB", "block_io": f"{random.randint(1, 50)}GB / {random.randint(1, 20)}GB",
    })

# ---------------------------------------------------------------- Pi-hole (last 24h)
SITES = ["api.github.com", "www.google.com", "i.ytimg.com", "time.apple.com", "connectivitycheck.gstatic.com",
         "api.openweathermap.org", "ntp.ubuntu.com", "registry-1.docker.io", "graph.facebook.com", "spclient.wg.spotify.com"]
ADS = ["doubleclick.net", "app-measurement.com", "telemetry.microsoft.com", "ads.youtube.com", "metrics.icloud.com"]
clients, total, blocked = {}, 0, 0
for d in devices[1:]:
    if not d.get("devPresentLastScan"):
        continue
    ip = d["devLastIP"]
    q = random.randint(15000, 40000) if ip == GW else random.randint(200, 9000)
    b = int(q * random.uniform(0.01, 0.12))
    total, blocked = total + q, blocked + b
    clients[ip] = {"ip": ip, "name": d.get("devName", ""), "queries": q, "blocked": b, "last_query": NOW - random.randint(1, 300),
                   "top": sorted([[s, random.randint(20, q // 4)] for s in random.sample(SITES, 5)], key=lambda x: -x[1]),
                   "top_blocked": sorted([[s, random.randint(1, max(2, b // 3))] for s in random.sample(ADS, 3)], key=lambda x: -x[1])}
pihole = {"window_hours": 24, "total": total, "blocked": blocked, "clients": clients}

# ---------------------------------------------------------------- Nginx Proxy Manager
DOCKER_IP = NET + "30"
# (domain, forward ip, port, enabled, ssl)
ROUTES = [
    ("jellyfin.lan.example.com", DOCKER_IP, 8096, 1, 1), ("jellyfin.example.com", DOCKER_IP, 8096, 1, 1),
    ("sonarr.lan.example.com", DOCKER_IP, 8989, 1, 1), ("radarr.lan.example.com", DOCKER_IP, 7878, 1, 1),
    ("prowlarr.lan.example.com", DOCKER_IP, 9696, 1, 1), ("bazarr.lan.example.com", DOCKER_IP, 6767, 1, 1),
    ("torrent.lan.example.com", DOCKER_IP, 8080, 1, 1), ("photos.lan.example.com", DOCKER_IP, 2283, 1, 1),
    ("photos.example.com", DOCKER_IP, 2283, 1, 1), ("docs.lan.example.com", DOCKER_IP, 8000, 1, 1),
    ("vault.example.com", DOCKER_IP, 8081, 1, 1), ("status.example.com", DOCKER_IP, 3001, 1, 1),
    ("grafana.lan.example.com", DOCKER_IP, 3000, 1, 1), ("prometheus.lan.example.com", DOCKER_IP, 9090, 0, 1),
    ("zigbee.lan.example.com", DOCKER_IP, 8090, 1, 1), ("cameras.lan.example.com", DOCKER_IP, 5000, 1, 1),
    ("home.lan.example.com", DOCKER_IP, 3002, 1, 1), ("git.example.com", DOCKER_IP, 3003, 1, 1),
    ("ha.lan.example.com", NET + "20", 8123, 1, 1), ("ha.example.com", NET + "20", 8123, 1, 1),
    ("pihole.lan.example.com", NET + "53", 80, 1, 1), ("proxy.lan.example.com", NET + "10", 81, 1, 1),
    ("netmap.lan.example.com", NET + "50", 8088, 1, 1), ("alerts.lan.example.com", NET + "50", 20211, 1, 1),
    ("nas.lan.example.com", NET + "40", 5001, 1, 1), ("backup.lan.example.com", NET + "41", 8080, 0, 0),
    ("code.lan.example.com", NET + "70", 8443, 1, 1), ("staging.example.com", NET + "70", 3000, 0, 1),
    ("pve.lan.example.com", PVE, 8006, 1, 1), ("old-cloud.example.com", NET + "99", 443, 0, 0),
]
cert_exp = ts(-62 * 86400)
npm_hosts = [{
    "id": i + 1, "domain_names": [dom], "forward_scheme": "https" if port in (5001, 8006, 8443, 443) else "http",
    "forward_host": ip, "forward_port": port, "enabled": en, "ssl_forced": ssl, "certificate_id": 1 if ssl else 0,
    "access_list_id": 1 if ".lan." in dom and dom.startswith(("pve", "proxy")) else 0, "allow_websocket_upgrade": 1,
    "block_exploits": 1, "cert_name": ("*.lan.example.com" if ".lan." in dom else "*.example.com") if ssl else None,
    "cert_expires": cert_exp if ssl else None,
} for i, (dom, ip, port, en, ssl) in enumerate(ROUTES)]

host = {"generated": int(NOW), "proxmox": proxmox, "docker": {"host_vmid": 101, "containers": containers},
        "pihole": pihole, "npm": {"ct": 103, "hosts": npm_hosts}}

# ---------------------------------------------------------------- config + demo login
salt = os.urandom(16).hex()
users = {"demo": {"salt": salt, "iter": 310000,
                  "hash": hashlib.pbkdf2_hmac("sha256", b"demo1234", bytes.fromhex(salt), 310000).hex()}}
config = {
    "port": int(os.environ.get("NETMAP_PORT", 8088)),
    "host_snapshot": f"{OUT}/host.json",
    "netalertx": {"devices_file": f"{OUT}/devices.json", "ui_url": "http://192.168.1.50:20211"},
    "proxmox_ui_url": "https://192.168.1.2:8006",
    "npm": {"api_url": "http://127.0.0.1:9/api", "ui_url": "http://192.168.1.10:81", "credentials_file": f"{OUT}/npm.env",
            "zones": [{"id": "lan", "suffix": ".lan.example.com"}, {"id": "public", "suffix": ".example.com", "label": "Public"}]},
    "auth": {"users_file": f"{OUT}/auth.json", "sessions_file": f"{OUT}/sessions.json"},
}
for name, obj in (("devices.json", devices), ("host.json", host), ("auth.json", {"users": users}), ("config.json", config)):
    with open(os.path.join(OUT, name), "w") as f:
        json.dump(obj, f, indent=1)
with open(os.path.join(OUT, "npm.env"), "w") as f:  # makes the on/off switches visible; toggling fails harmlessly
    f.write("NPM_EMAIL=demo@example.com\nNPM_PASSWORD=demo\n")
print(f"demo data in {OUT}: {len(devices)} devices, {len(guests)} guests, {len(containers)} containers, {len(npm_hosts)} domains")
print(f"run:  NETMAP_CONFIG={OUT}/config.json python3 ui/server.py   (login demo / demo1234)")
