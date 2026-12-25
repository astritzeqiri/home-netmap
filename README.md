<p align="center">
  <img src="docs/banner.png" alt="Home Netmap: your whole home lab on one live map" width="100%">
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-6b9bff?style=flat-square"></a>
  <img alt="Python 3.9+" src="https://img.shields.io/badge/python-3.9%2B-3776ab?style=flat-square&logo=python&logoColor=white">
  <img alt="Proxmox VE 8" src="https://img.shields.io/badge/Proxmox%20VE-8-e57000?style=flat-square&logo=proxmox&logoColor=white">
  <img alt="Zero dependencies" src="https://img.shields.io/badge/dependencies-none-34d399?style=flat-square">
  <img alt="Self-hosted" src="https://img.shields.io/badge/self--hosted-yes-f472b6?style=flat-square">
</p>

<p align="center">
  <a href="#features">Features</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#try-the-demo">Demo</a> ·
  <a href="#install">Install</a> ·
  <a href="#configuration">Configuration</a>
</p>

<p align="center">
  <img src="docs/screenshots/map-dark.png" alt="Home Netmap: full network map, dark theme" width="100%">
</p>

**Home Netmap** is a live, interactive topology map of a Proxmox home lab. It shows every device on
the LAN, every VM and LXC, every Docker container, and which reverse-proxy domains route to what,
all on one page.

It's a small, dependency-free Python service with a [Cytoscape.js](https://js.cytoscape.org/)
front end. It combines data you probably already have:

| Source | What it adds |
|--------|--------------|
| [NetAlertX](https://github.com/jokob-sk/NetAlertX) | LAN devices (ARP scan): name, vendor, IP/MAC, online state, first/last seen |
| Proxmox VE | Node CPU/RAM/storage, VMs and LXCs with status and resources |
| Docker (inside an LXC) | Containers, images, published ports, live CPU/memory |
| Pi-hole v6 | DNS queries and block rate per client over the last 24 h |
| Nginx Proxy Manager | Proxy hosts: which domain forwards to which device, container or guest |

## Features

- **Auto-grouped map**: smart home, computers and phones, network and media, servers. Proxmox guests and Docker containers are nested inside their host.
- **Click anything** for a details panel with resources, DNS stats, published ports, the domains that route to it, and deep links into Proxmox, NetAlertX and NPM.
- **Reverse-proxy routes on demand**: hover or select a service to see its routes. Services behind the proxy get a ring.
- **Domains panel**: searchable list of every proxy host with zone and enabled/disabled filters, SSL/cert status, and the target each domain resolves to.
- **Enable or disable proxy hosts** right from the dashboard, through a limited NPM user.
- **Built-in login**: PBKDF2-hashed passwords, 30-day HttpOnly sessions, per-IP lockout, CSRF header check.
- Search (`/`), light and dark themes, saved node positions, mobile layout. Refreshes every 30 s.

## Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/reverse-proxy.png" alt="Reverse-proxy routes"><br><sub><b>Reverse-proxy routes.</b> Select Nginx Proxy Manager to see every domain it forwards and where it lands.</sub></td>
    <td width="50%"><img src="docs/screenshots/domains.png" alt="Domains panel"><br><sub><b>Domains panel.</b> Search and filter all proxy hosts by zone and status, and switch them on or off.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/service-panel.png" alt="Container details"><br><sub><b>Container details.</b> Status, ports and live resources, plus the domains that route to it.</sub></td>
    <td><img src="docs/screenshots/proxmox-light.png" alt="Proxmox host, light theme"><br><sub><b>Proxmox host (light theme).</b> CPU, memory, thin pool and storage at a glance.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/map-light.png" alt="Map, light theme"><br><sub><b>Light theme.</b> Follows your system setting, or toggle it yourself.</sub></td>
    <td><img src="docs/screenshots/login.png" alt="Sign-in page"><br><sub><b>Built-in sign-in.</b> Hashed passwords, 30-day sessions, brute-force lockout.</sub></td>
  </tr>
</table>

<p align="center"><img src="docs/screenshots/mobile.png" alt="Mobile layout" width="300"><br><sub>Works on phones too.</sub></p>

<sub>All screenshots use the fictional demo network from <code>demo/generate.py</code>.</sub>

## Try the demo

No Proxmox needed. This runs the real server against a fictional home lab with 45 devices,
8 guests, 21 containers and 30 domains:

```bash
git clone https://github.com/astritzeqiri/home-netmap.git && cd home-netmap
python3 demo/generate.py /tmp/netmap-demo
NETMAP_CONFIG=/tmp/netmap-demo/config.json python3 ui/server.py
```

Open http://localhost:8088 and sign in as `demo` / `demo1234`. In the demo, the domain switches
show but can't change anything. To regenerate the README images, run `demo/screenshots.py`
(needs Playwright).

## How it fits together

```
Proxmox host                                   UI container (e.g. the NetAlertX LXC)
┌──────────────────────────────┐               ┌──────────────────────────────────────┐
│ collector/collect.py (timer) │  host.json    │ ui/server.py  :8088                  │
│  pvesh, pct exec → docker,   ├──────────────►│  + NetAlertX API (localhost)         │
│  pihole-FTL, NPM sqlite      │  (bind mount) │  + NPM API (on/off switches)         │
└──────────────────────────────┘               │  → /api/graph + static UI            │
                                               └──────────────────────────────────────┘
```

The collector runs on the Proxmox host because only the host can see every guest. It writes one
JSON snapshot each minute. The UI server runs next to NetAlertX and merges the two.

## Requirements

- Proxmox VE 8 (tested on 8.3) with Python 3.9+ on the host
- NetAlertX in an LXC (the UI server runs in the same container, Python 3.9+, stdlib only)
- Optional: Docker inside an LXC, Pi-hole v6 in an LXC, Nginx Proxy Manager in an LXC (with `sqlite3` installed)

## Install

### 1. Collector (on the Proxmox host)

```bash
git clone https://github.com/astritzeqiri/home-netmap.git /usr/local/lib/netmap
cd /usr/local/lib/netmap
mkdir -p /etc/netmap
cp collector/collector.example.json /etc/netmap/collector.json   # set your node name and container IDs
cp collector/netmap-collect.service collector/netmap-collect.timer /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now netmap-collect.timer
cat /var/lib/netmap/host.json | head -c 300                       # check it works
```

### 2. Share the snapshot with the UI container

Bind-mount the snapshot directory read-only into the NetAlertX container (`<ctid>` is its ID):

```bash
pct set <ctid> -mp0 /var/lib/netmap,mp=/srv/netmap-host,ro=1
pct reboot <ctid>
```

### 3. UI server

```bash
./deploy.sh <ctid>
pct push <ctid> config.example.json /etc/netmap/config.json   # then edit it inside the container
pct exec <ctid> -- systemctl restart netmap
```

Open `http://<container-ip>:8088`.

### 4. Create a login

```bash
pct exec <ctid> -- python3 /opt/netmap/auth.py set-password <username>
```

Other commands: `auth.py list` and `auth.py remove <username>`. Until a user exists, the sign-in page shows this hint.

### 5. Optional: domain on/off switches

1. In Nginx Proxy Manager, create a non-admin user with **Proxy Hosts: Manage** and everything else **Hidden**.
2. Store its login in the UI container (not in `config.json`):

   ```bash
   pct exec <ctid> -- bash -c 'read -rp "NPM email: " E; read -rsp "NPM password: " P; echo
     printf "NPM_EMAIL=%s\nNPM_PASSWORD=%s\n" "$E" "$P" > /etc/netmap/npm.env; chmod 600 /etc/netmap/npm.env'
   ```

3. Set `npm.api_url` in `config.json` and reload the dashboard. In **Settings → Proxy
   Manager**, you can hide the integration or leave routes visible and disable proxy-host
   changes. These switches affect Home Netmap only; they do not stop NPM or change its proxy
   hosts. Changes made through the dashboard are logged to `journalctl -u netmap`.

### 6. Optional: Bield and Tailnet

1. To collect Bield status and alerts, add a `bield` object to `/etc/netmap/collector.json`.
   Set `settings_ct` to the Home Netmap UI container ID. If the Proxmox host cannot reach Bield
   directly, set `ct` to the ID of a Tailscale-connected container with `curl`. For example:

   ```json
   { "bield": { "settings_ct": 111, "ct": 108 } }
   ```

   If the UI and collector run on the same machine, omit `settings_ct`. If the UI's
   `bield_settings_file` is customized, set the same path as `bield.settings_file` in the
   collector. The collector only publishes the summary and alert titles, never the token.

2. Open Home Netmap over HTTPS and use **Settings → Bield** to enable the integration and enter
   Bield's HTTPS origin and a **Viewer** API token from **Bield → Settings → API tokens**.
   In **Settings → Tailnet**, choose whether to show the live map, the status strip and open
   alerts, or both. Status refreshes on the next collector run. Tokens are stored in a
   root-only file in the UI container and cannot be
   retrieved through the settings page. If you previously configured a token on Proxmox, enter
   it again when moving to dashboard-managed settings.

3. For the live map, add the exact Home Netmap origin to Bield's **Settings → General → Sites
   that can show the map**. The map loads directly from Bield in the browser, so its viewers
   need a Tailscale connection and Bield access. The collected status and alerts are visible
   to users signed in to Home Netmap.

## Configuration

See [`config.example.json`](config.example.json) for the UI server and
[`collector/collector.example.json`](collector/collector.example.json) for the collector. Every
key is optional, and an integration without a container ID is skipped.

## Behind a reverse proxy

The dashboard works behind NPM or any other proxy. Add the proxy's IP to `trusted_proxies`, so
lockouts and the audit log see the real client IP. Asset URLs are version-stamped on every
deploy, so NPM's **Cache Assets** can't serve stale files. Leaving it off is still simplest.

## Security notes

- Everything except the login page and static JS/CSS requires a session. That includes the page itself and all `/api/` calls.
- The NetAlertX API token is read from NetAlertX's own `app.conf`, and the NPM password lives in a root-only file. Neither is ever sent to the browser.
- Intended for a trusted LAN or VPN. Don't expose it to the internet without HTTPS and a strong password.

## License

[MIT](LICENSE). Vendored libraries are MIT-licensed too, see [`ui/static/vendor/README.md`](ui/static/vendor/README.md).
