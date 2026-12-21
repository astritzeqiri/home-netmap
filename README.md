# Home Netmap

A live, interactive topology map of a Proxmox home lab: every device on the LAN, every VM and
LXC, every Docker container, and which reverse-proxy domains route to what, all on one page.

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

3. Set `npm.api_url` in `config.json` and reload the dashboard. Every change is logged to `journalctl -u netmap`.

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
