/* Home Netmap — interactive topology of the home LAN. */
(() => {
  "use strict";
  const REFRESH_MS = 30000;
  // site links and domain zones come from the server config via /api/me
  let LINKS = {}, ZONES = [], npmEnabled = true;
  const npmUrl = () => npmEnabled && LINKS.npm ? `${LINKS.npm}/nginx/proxy` : null;
  const pushLink = (links, url, label) => { if (url) links.push([url, label]); };
  const POS_KEY = "netmap.positions.v6";

  // ---------- helpers ----------
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const fmtBytes = (b) => {
    if (b == null || isNaN(b)) return "–";
    const u = ["B", "KB", "MB", "GB", "TB"]; let i = 0; b = Number(b);
    while (b >= 1024 && i < u.length - 1) { b /= 1024; i++; }
    return `${b.toFixed(b >= 100 || i === 0 ? 0 : 1)} ${u[i]}`;
  };
  const fmtNum = (n) => (n == null ? "–" : Number(n).toLocaleString());
  const fmtDur = (s) => {
    if (!s) return "–"; s = Number(s);
    const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
    return d ? `${d}d ${h}h` : h ? `${h}h ${m}m` : `${m}m`;
  };
  const pct = (a, b) => (b ? (100 * a) / b : 0);
  const ago = (ts) => {
    if (!ts) return "–";
    const t = typeof ts === "number" ? ts * 1000 : Date.parse(ts.replace(" ", "T"));
    if (isNaN(t)) return ts;
    const s = Math.max(0, (Date.now() - t) / 1000);
    return s < 90 ? "just now" : s < 3600 ? `${Math.round(s / 60)} min ago` : s < 86400 ? `${Math.round(s / 3600)} h ago` : `${Math.round(s / 86400)} d ago`;
  };
  const loadPos = () => { try { return JSON.parse(localStorage.getItem(POS_KEY) || "{}"); } catch { return {}; } };
  const savePos = (p) => { try { localStorage.setItem(POS_KEY, JSON.stringify(p)); } catch { /* ignore */ } };

  // ---------- icons (white line icons on coloured nodes) ----------
  const ICON_PATHS = {
    internet: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6-3.8-9S9.5 5.6 12 3z"/>',
    router: '<rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 16.5h.01M11 16.5h.01M8 9a6 6 0 0 1 8 0M5.5 6.5a9.5 9.5 0 0 1 13 0"/>',
    proxmox: '<rect x="3" y="4" width="18" height="7" rx="1.5"/><rect x="3" y="13" width="18" height="7" rx="1.5"/><path d="M7 7.5h.01M7 16.5h.01"/>',
    guest: '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M9 9h6v6H9z"/>',
    container: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M12 12l8-4.5M12 12v9M12 12L4 7.5"/>',
    smart: '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
    personal: '<rect x="4" y="5" width="16" height="11" rx="1.5"/><path d="M2 19h20"/>',
    network: '<path d="M5 12.5a10 10 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0M12 19.5h.01M1.5 9a15 15 0 0 1 21 0"/>',
    servers: '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
    domain: '<path d="M10 14a3.5 3.5 0 0 0 5 0l3-3a3.5 3.5 0 0 0-5-5l-1 1"/><path d="M14 10a3.5 3.5 0 0 0-5 0l-3 3a3.5 3.5 0 0 0 5 5l1-1"/>',
    npm: '<path d="M4 12h16M12 4v16"/><circle cx="12" cy="12" r="9"/><path d="M8 8l-3 4 3 4M16 8l3 4-3 4"/>',
    other: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6M12 17h.01"/>',
  };
  const iconUri = (k) => "data:image/svg+xml;utf8," + encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICON_PATHS[k] || ICON_PATHS.other}</svg>`);

  const groupKey = (d) => (d.group && !String(d.group).startsWith("custom:") ? d.group : d.group ? "other" : null);
  const colorFor = (d) => {
    switch (d.kind) {
      case "internet": return css("--g-internet");
      case "router": return css("--g-router");
      case "guest": case "docker-host": return css("--g-guest");
      case "container": return css("--g-container");
      case "domain": return d.enabled ? css("--g-domain") : css("--off");
      case "dzone": return css("--g-domain");
      case "device": return css(`--g-${groupKey(d) || "other"}`) || css("--g-other");
      default: return css("--g-other");
    }
  };
  const iconFor = (d) => {
    if (d.kind === "device") return iconUri(groupKey(d) || "other");
    if (d.kind === "docker-host") return iconUri("guest");
    if (d.kind === "dzone") return iconUri("npm");
    return iconUri(d.kind);
  };

  // ---------- state ----------
  let cy, data = null, selectedId = null, showContainers = true, showOffline = true, showRoutes = false;
  let positions = loadPos();

  const GROUP_VARS = { smart: "--g-smart", personal: "--g-personal", network: "--g-network", servers: "--g-servers", other: "--g-other" };
  function styles() {
    const bg = css("--label-bg");
    const st = [
      { selector: "node", style: {
        "label": "data(short)", "font-size": 10, "font-weight": 500, "color": css("--label"),
        "font-family": "Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif",
        "text-valign": "bottom", "text-margin-y": 5, "text-wrap": "ellipsis", "text-max-width": 120, "min-zoomed-font-size": 7,
        "text-background-color": bg, "text-background-opacity": 0.72, "text-background-padding": 2, "text-background-shape": "roundrectangle",
        "background-color": (n) => colorFor(n.data()), "background-image": (n) => iconFor(n.data()), "background-clip": "none",
        "background-width": "52%", "background-height": "52%", "width": 30, "height": 30,
        "border-width": 5, "border-color": (n) => colorFor(n.data()), "border-opacity": 0.22,
        "transition-property": "opacity, border-width, border-opacity, underlay-opacity", "transition-duration": 180,
        "underlay-color": css("--accent"), "underlay-opacity": 0, "underlay-padding": 9, "underlay-shape": "ellipse",
      } },
      { selector: "node[kind='internet']", style: { "width": 54, "height": 54, "font-size": 12, "font-weight": 700, "border-width": 8 } },
      { selector: "node[kind='router']", style: { "width": 54, "height": 54, "font-size": 12, "font-weight": 700, "border-width": 9, "border-opacity": 0.25 } },
      { selector: "node[kind='guest']", style: { "shape": "round-rectangle", "width": 30, "height": 30, "border-width": 4, "underlay-shape": "round-rectangle" } },
      { selector: "node[kind='container']", style: { "shape": "round-rectangle", "width": 20, "height": 20, "border-width": 3, "font-size": 8, "text-max-width": 84, "text-margin-y": 3, "underlay-shape": "round-rectangle" } },
      { selector: "node[kind='domain']", style: { "shape": "round-tag", "width": 22, "height": 22, "border-width": 3, "font-size": 9, "text-max-width": 110, "text-margin-y": 3 } },
      { selector: "node[kind='domain'][!enabled]", style: { "opacity": 0.55, "border-opacity": 0.1 } },
      { selector: "node[kind='container'][!online]", style: { "background-color": css("--bad"), "border-color": css("--bad") } },
      { selector: ":parent", style: {
        "shape": "round-rectangle", "corner-radius": 16, "background-image": "none",
        "background-color": css("--g-other"), "background-opacity": 0.05,
        "border-width": 1, "border-color": css("--g-other"), "border-opacity": 0.3, "border-style": "solid",
        "padding": 22, "text-valign": "top", "text-halign": "center", "text-margin-y": -7,
        "font-size": 11, "font-weight": 700, "text-transform": "uppercase", "color": css("--muted"),
        "text-max-width": 320, "text-background-opacity": 0, "underlay-opacity": 0,
      } },
    ];
    for (const [g, v] of Object.entries(GROUP_VARS)) {
      st.push({ selector: `node[id='grp:${g}']`, style: { "background-color": css(v), "border-color": css(v), "color": css(v), "background-opacity": 0.06, "border-opacity": 0.35 } });
    }
    st.push(
      { selector: "node[kind='proxmox']", style: { "background-color": css("--g-guest"), "background-opacity": 0.06, "border-color": css("--g-guest"), "border-width": 1.5, "border-opacity": 0.55, "font-size": 12.5, "color": css("--g-guest"), "padding": 26 } },
      { selector: "node[kind='dzone']", style: { "background-color": css("--g-domain"), "border-color": css("--g-domain"), "color": css("--g-domain"), "background-opacity": 0.04, "border-opacity": 0.4, "border-style": "dashed", "text-transform": "none", "font-size": 11 } },
      { selector: "node[kind='dzone'][zone='root']", style: { "background-opacity": 0.05, "border-style": "solid", "border-opacity": 0.55, "border-width": 1.5, "font-size": 12.5, "text-transform": "uppercase", "padding": 26 } },
      { selector: "node[kind='docker-host']:parent", style: { "background-color": css("--g-container"), "background-opacity": 0.06, "border-color": css("--g-container"), "border-opacity": 0.5, "border-style": "dashed", "color": css("--g-container") } },
      { selector: "node[kind='device'][!online], node[kind='guest'][!online]", style: { "background-color": css("--off"), "border-color": css("--off"), "opacity": 0.6 } },
      { selector: "node.isnew", style: { "border-color": css("--accent"), "border-opacity": 0.9, "border-width": 3 } },
      { selector: "edge", style: {
        "width": 1.5, "line-color": css("--edge"), "curve-style": "straight", "opacity": 0.95,
        "transition-property": "line-color, width, opacity", "transition-duration": 180,
      } },
      { selector: "edge[kind='wan']", style: { "width": 2.5, "line-style": "dashed", "line-dash-pattern": [6, 5], "line-color": css("--g-router") , "opacity": 0.7 } },
      { selector: "edge[kind='parent']", style: { "target-arrow-shape": "triangle", "target-arrow-color": css("--edge"), "arrow-scale": 0.7 } },
      { selector: "node[proxied_on > 0]:childless", style: {
        "outline-width": 2, "outline-color": css("--g-domain"), "outline-offset": 2.5, "outline-opacity": 0.9 } },
      { selector: "node[kind='container'][proxied_on > 0]:childless", style: { "outline-width": 1.5, "outline-offset": 2 } },
      { selector: "node[?is_npm]", style: { "background-color": css("--g-domain"), "border-color": css("--g-domain"), "border-opacity": 0.3 } },
      { selector: "edge[kind='route']", style: {
        "width": 1.6, "line-color": css("--g-domain"), "target-arrow-color": css("--g-domain"), "target-arrow-shape": "triangle", "arrow-scale": 0.7,
        "curve-style": "unbundled-bezier", "control-point-distances": [40], "control-point-weights": [0.5],
        "opacity": 0, "events": "no", "z-index": 40,
        "label": (e) => (e.data("count") > 1 ? String(e.data("count")) : ""), "font-size": 9, "font-weight": 700, "color": "#fff",
        "text-background-color": css("--g-domain"), "text-background-opacity": 1, "text-background-padding": 2, "text-background-shape": "roundrectangle", "text-opacity": 0,
        "transition-property": "opacity, text-opacity", "transition-duration": 180 } },
      { selector: "edge[kind='route'][!enabled]", style: { "line-style": "dashed", "line-dash-pattern": [3, 4], "line-color": css("--off"), "target-arrow-color": css("--off"), "text-background-color": css("--off") } },
      { selector: "edge[kind='route'].showall", style: { "opacity": 0.45 } },
      { selector: "edge[kind='route'].hover, edge[kind='route'].focus", style: { "opacity": 0.95, "text-opacity": 1 } },
      { selector: "node.hover:childless", style: { "underlay-opacity": 0.16, "border-opacity": 0.45 } },
      { selector: "edge.hover", style: { "line-color": css("--accent"), "width": 2.5 } },
      { selector: "node:selected", style: { "underlay-opacity": 0.28, "border-color": css("--accent"), "border-opacity": 1, "border-width": 3 } },
      { selector: ":parent:selected", style: { "underlay-opacity": 0, "border-width": 2, "border-opacity": 1 } },
      { selector: ".dim", style: { "opacity": 0.12 } },
      { selector: ".hit:childless", style: { "underlay-color": css("--warn"), "underlay-opacity": 0.35, "z-index": 99 } },
      { selector: ".hit:parent", style: { "border-color": css("--warn"), "border-opacity": 1, "border-width": 2 } },
      { selector: ".hidden", style: { "display": "none" } },
    );
    return st;
  }

  // Friendlier display names: "shellyplus2pm-10061ccceb64" -> "Shelly Plus 2PM · eb64"
  function shortLabel(d) {
    const raw = String(d.label ?? "");
    if (d.kind !== "device" || /^\d+\.\d+\.\d+\.\d+$/.test(raw)) return raw;
    let name = raw.replace(/\.(lan|local|home|localdomain)$/i, "");
    let m = name.match(/^shelly(plus|pro)?(\w*?)-([0-9a-f]{6,})$/i);
    if (m) return `Shelly${m[1] ? " " + m[1][0].toUpperCase() + m[1].slice(1) : ""}${m[2] ? " " + m[2].toUpperCase() : ""} · ${m[3].slice(-4)}`;
    m = name.match(/^(.*?)[-_]([0-9a-f]{6,}|\d{6,})$/i);
    let suffix = "";
    if (m && m[1]) { name = m[1]; suffix = /[a-f]/i.test(m[2]) ? ` · ${m[2].slice(-4)}` : ""; }
    if (/^[a-z0-9_-]+$/.test(name) && /[-_]/.test(name)) {
      name = name.split(/[-_]/).filter(Boolean).map((w, i) => (i === 0 ? w[0].toUpperCase() + w.slice(1) : w)).join(" ");
    } else if (/^[a-z]/.test(name) && name === name.toLowerCase()) name = name[0].toUpperCase() + name.slice(1);
    return name + suffix;
  }

  function layout(fit = true, onlyNew = false) {
    const opts = {
      name: "fcose", quality: "proof", animate: !onlyNew, animationDuration: 600, randomize: !onlyNew,
      fit, padding: 60, nodeDimensionsIncludeLabels: true, packComponents: true,
      nodeRepulsion: () => 6500, idealEdgeLength: (e) => (e.data("kind") === "wan" ? 110 : 90),
      edgeElasticity: () => 0.3, nestingFactor: 0.15, gravity: 0.3, gravityCompound: 1.2, gravityRangeCompound: 1.4,
      numIter: 3500, tile: true, tilingPaddingVertical: 14, tilingPaddingHorizontal: 14,
      fixedNodeConstraint: undefined,
    };
    if (onlyNew) {
      const fixed = cy.nodes().filter((n) => !n.isParent() && positions[n.id()]).map((n) => ({ nodeId: n.id(), position: positions[n.id()] }));
      if (fixed.length) opts.fixedNodeConstraint = fixed;
    }
    // proxy edges cross the whole map; let only the physical topology drive placement
    const l = cy.elements().not("edge[kind='proxy'], edge[kind='route']").layout(opts);
    l.one("layoutstop", () => {
      // dock the reverse-proxy block right next to the Proxmox box (where NPM lives)
      const pmx = cy.getElementById("pmx"), npm = cy.getElementById("npm");
      if (!onlyNew && pmx.nonempty() && npm.nonempty()) {
        const pb = pmx.boundingBox({ includeLabels: false }), nb = npm.boundingBox({ includeLabels: false });
        npm.descendants().filter((n) => !n.isParent()).shift({ x: pb.x2 + 70 - nb.x1, y: pb.y1 - nb.y1 });
        if (fit) cy.fit(cy.elements(":visible"), 60);
      }
      rememberAll();
    });
    l.run();
  }

  function rememberAll() {
    positions = {};
    cy.nodes().forEach((n) => { if (!n.isParent()) positions[n.id()] = { ...n.position() }; });
    savePos(positions);
  }

  // ---------- data ----------
  async function fetchGraph() {
    const r = await fetch("api/graph", { cache: "no-store" });
    if (r.status === 401) { location.replace("login"); throw new Error("signed out"); }
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return r.json();
  }

  function applyGraph(g, first) {
    data = g;
    npmEnabled = g.npm_enabled;
    npmControl = g.npm_control;
    const routesButton = $("#btn-domains");
    routesButton.hidden = !npmEnabled;
    if (!npmEnabled) {
      showRoutes = false;
      routesButton.classList.remove("on");
      if (selectedId === DOMAINS_VIEW) $("#panel-close").click();
    }
    g.elements.nodes.forEach((n) => { n.data.short = shortLabel(n.data); });
    const els = [...g.elements.nodes, ...g.elements.edges];
    const newIds = new Set(els.map((e) => e.data.id));
    if (first) {
      cy.add(els);
    } else {
      cy.batch(() => {
        cy.elements().forEach((e) => { if (!newIds.has(e.id())) e.remove(); });
        els.forEach((e) => {
          const ex = cy.getElementById(e.data.id);
          if (ex.empty()) { cy.add(e); return; }
          if (ex.isNode()) {
            for (const key of ["proxied", "proxied_on", "proxied_names", "proxy_hosts", "is_npm"]) {
              if (!(key in e.data) && ex.data(key) !== undefined) ex.removeData(key);
            }
          }
          ex.data(e.data);
        });
      });
    }
    const leaves = cy.nodes().filter((n) => !n.isParent());
    const known = leaves.filter((n) => positions[n.id()]);
    if (first && known.length === leaves.length && leaves.length) {
      leaves.forEach((n) => n.position(positions[n.id()]));
      cy.fit(undefined, 60);
    } else if (first || known.length < leaves.length) {
      layout(first, !first && known.length > 0);
    }
    const realNew = g.summary.new > 0 && g.summary.new < g.summary.devices;
    cy.nodes().forEach((n) => n.toggleClass("isnew", realNew && !!n.data("is_new")));
    applyFilters();
    renderKpis(g.summary);
    renderLegend();
    if (selectedId === DOMAINS_VIEW) { if (document.activeElement !== $("#dom-q")) renderDomainsPanel(); }
    else if (selectedId) { const n = cy.getElementById(selectedId); if (n.nonempty()) renderPanel(n); }
    const st = $("#status");
    st.classList.toggle("err", !!g.errors.length);
    st.title = g.errors.length ? g.errors.join("\n") : `Host snapshot ${g.summary.snapshot_age ?? "?"}s old`;
    st.innerHTML = `<i class="live"></i>` + (g.errors.length ? `${g.errors.length} source error${g.errors.length > 1 ? "s" : ""}` :
      `Live · ${new Date(g.generated * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`);
  }

  async function refresh(first = false) {
    try { applyGraph(await fetchGraph(), first); }
    catch (e) { const st = $("#status"); st.classList.add("err"); st.innerHTML = `<i class="live"></i>Refresh failed: ${esc(e.message)}`; }
  }

  // ---------- header ----------
  async function refreshTailnet() {
    let data;
    try {
      const response = await fetch("api/tailnet", { cache: "no-store" });
      if (!response.ok) throw new Error("Tailnet status unavailable");
      data = await response.json();
    } catch {
      data = { state: "unavailable" };
    }
    const kpis = $("#tailnet-kpis");
    const alerts = $("#tailnet-alerts");
    const note = $("#tailnet-note");
    kpis.hidden = data.state !== "ready";
    alerts.hidden = kpis.hidden || data.alerts.length === 0;
    if (kpis.hidden) {
      const messages = {
        setup: "Add a Bield Viewer token in Home Netmap settings.",
        pending: "Waiting for the collector to pick up the saved Bield settings.",
        auth: "Bield rejected the token or it does not have the Viewer role.",
      };
      note.textContent = messages[data.state] || "Tailnet status is currently unavailable.";
      return;
    }
    const cards = [
      ["Devices online", `${data.online}/${data.devices}`],
      ["Open alerts", data.open_alerts],
      ["Checks passing", data.live_checks ? `${data.passing}/${data.live_checks}` : "–"],
      ["Health score", data.score == null ? "–" : `${data.score}%`],
    ];
    kpis.innerHTML = cards.map(([label, value]) =>
      `<div class="kpi"><span class="k-label">${label}</span><span class="k-val">${esc(value)}</span></div>`
    ).join("");
    alerts.innerHTML = data.alerts.map(({ title, severity }) =>
      `<li data-severity="${esc(severity)}">${esc(title)}</li>`
    ).join("");
    const updated = new Date(data.updated * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    const more = data.open_alerts - data.alerts.length;
    note.textContent = [
      data.open_alerts === 0 ? "No open alerts." : more > 0 ? `${more} more in Bield.` : "",
      `Updated ${updated}`,
    ].filter(Boolean).join(" · ");
  }

  function renderKpis(s) {
    const compact = (n) => n == null ? "–" : n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e4 ? (n / 1e3).toFixed(1) + "k" : fmtNum(n);
    const blockedPct = s.dns_total ? ((100 * s.dns_blocked) / s.dns_total).toFixed(1) + "% blocked" : "";
    const memP = s.host?.mem_total ? pct(s.host.mem_used, s.host.mem_total) : null;
    const tone = (a, b) => (a === b ? "ok" : "warn");
    const newHint = s.new > 0 && s.new < s.devices ? `<span class="k-hint warn">${s.new} new</span>` : `<span class="k-hint ${tone(s.online, s.devices)}">${s.online === s.devices ? "all online" : `${s.devices - s.online} offline`}</span>`;
    const cards = [
      ["--g-smart", "Devices", `${s.online}<small>/${s.devices}</small>`, newHint],
      ["--g-guest", "Guests", `${s.guests_running}<small>/${s.guests}</small>`, `<span class="k-hint ${tone(s.guests_running, s.guests)}">${s.guests_running === s.guests ? "all running" : `${s.guests - s.guests_running} stopped`}</span>`],
      ["--g-container", "Containers", `${s.containers_running}<small>/${s.containers}</small>`, `<span class="k-hint ${s.containers_running === s.containers ? "ok" : "bad"}">${s.containers_running === s.containers ? "all running" : `${s.containers - s.containers_running} down`}</span>`],
      ["--g-personal", "DNS · 24h", compact(s.dns_total), `<span class="k-hint">${blockedPct}</span>`],
      ...(s.domains != null ? [["--g-domain", "Domains", `${s.domains_enabled}<small>/${s.domains}</small>`, `<span class="k-hint">${s.domains - s.domains_enabled} disabled</span>`]] : []),
      [memP > 90 ? "--bad" : memP > 75 ? "--warn" : "--g-network", "Host RAM", memP == null ? "–" : `${Math.round(memP)}<small>%</small>`,
        `<span class="k-hint">load ${s.host?.loadavg?.[0] ?? "–"}</span>` + (memP == null ? "" : `<div class="meter"><i style="width:${memP.toFixed(0)}%"></i></div>`)],
    ];
    $("#kpis").innerHTML = cards.map(([c, l, v, h]) => {
      const act = l === "Domains" ? ` data-open="domains" role="button" tabindex="0" title="Show all proxied domains"` : "";
      return `<div class="kpi${act ? " clickable" : ""}${act && selectedId === DOMAINS_VIEW ? " active" : ""}" style="--c:var(${c})"${act}><span class="k-label">${l}</span><span class="k-val">${v}</span>${h}</div>`;
    }).join("");
  }

  function renderLegend() {
    const items = [
      ["--g-smart", "Smart home"], ["--g-personal", "Computers & phones"], ["--g-network", "Network & media"],
      ["--g-servers", "Servers"], ["--g-guest", "Proxmox guest"], ["--g-container", "Container"], ["--g-domain", "Behind reverse proxy"],
      ["--g-other", "Unidentified"], ["--off", "Offline"],
    ];
    $("#legend").innerHTML = items.map(([v, l]) => `<span><i style="background:${css(v)};box-shadow:0 0 0 3px color-mix(in srgb, ${css(v)} 25%, transparent)"></i>${l}</span>`).join("") +
      (cy && cy.nodes(".isnew").nonempty() ? `<span><i style="border:2px solid ${css("--accent")};background:none"></i>New</span>` : "");
  }

  // ---------- filters / search ----------
  function applyFilters() {
    cy.batch(() => {
      cy.nodes("[kind='container']").toggleClass("hidden", !showContainers);
      cy.nodes("[kind='device'],[kind='guest']").forEach((n) => n.toggleClass("hidden", !showOffline && !n.data("online")));
      cy.edges("[kind='route']").toggleClass("showall", showRoutes);
    });
    runSearch();
  }

  function runSearch() {
    const q = $("#search").value.trim().toLowerCase();
    cy.batch(() => {
      cy.elements().removeClass("dim hit");
      if (!q) return;
      const hits = cy.nodes().filter((n) => {
        if (n.isParent() && n.data("kind") === "group") return false;
        const d = n.data();
        return [d.label, d.ip, d.mac, d.vendor, d.container?.image, d.guest?.name, d.domain, d.proxied_names].some((v) => v && String(v).toLowerCase().includes(q));
      });
      cy.elements().addClass("dim");
      hits.removeClass("dim").addClass("hit");
      hits.ancestors().removeClass("dim");
    });
  }

  // ---------- details panel ----------
  const bar = (label, used, total, text) => {
    const p = Math.min(100, pct(used, total));
    const cls = p > 90 ? "bad" : p > 75 ? "warn" : "";
    return `<div class="bar"><div class="lbl"><span>${esc(label)}</span><span>${esc(text ?? `${fmtBytes(used)} / ${fmtBytes(total)}`)}</span></div>
      <div class="track"><div class="fill ${cls}" style="width:${p.toFixed(1)}%"></div></div></div>`;
  };
  const kv = (rows) => `<dl class="kv">${rows.filter((r) => r[1] !== undefined && r[1] !== null && r[1] !== "").map(([k, v, raw]) => `<dt>${esc(k)}</dt><dd>${raw ? v : esc(v)}</dd>`).join("")}</dl>`;
  const statusPill = (d) => (d.online ? `<span class="pill ok">online</span>` : `<span class="pill bad">offline</span>`) + (d.is_new ? `<span class="pill new">new</span>` : "");
  const list = (rows) => rows?.length ? `<ul class="toplist">${rows.map(([a, b]) => `<li><span>${esc(a)}</span><span>${fmtNum(b)}</span></li>`).join("")}</ul>` : `<div class="note">None</div>`;

  function dnsBlock(dns, kind) {
    if (!dns) {
      return `<h3>DNS (Pi-hole, 24h)</h3><div class="note">No queries seen from this IP. ${kind === "device" ? "Its DNS goes through the router, so Pi-hole can't attribute it to this device." : ""}</div>`;
    }
    const bp = dns.queries ? ((100 * (dns.blocked || 0)) / dns.queries).toFixed(1) : "0";
    return `<h3>DNS (Pi-hole, 24h)</h3>${kv([["Queries", fmtNum(dns.queries)], ["Blocked", `${fmtNum(dns.blocked)} (${bp}%)`], ["Last query", ago(dns.last_query)]])}
      <h3>Top domains</h3>${list(dns.top)}<h3>Top blocked</h3>${list(dns.top_blocked)}`;
  }

  function renderPanel(n) {
    const d = n.data();
    let h = "";
    const links = [];
    if (d.kind === "domain") {
      const tgt = d.target_id ? cy.getElementById(d.target_id) : null;
      const tname = tgt && tgt.nonempty() ? tgt.data("label") : "unresolved";
      const tagP = (on, t) => `<span class="pill ${on ? "ok" : "muted"}">${t}</span>`;
      h += `<h2>${esc(d.domain)}</h2><div class="sub">Proxied by Nginx Proxy Manager → ${esc(tname)}</div>
        ${d.enabled ? '<span class="pill ok">enabled</span>' : '<span class="pill bad">disabled</span>'}${tagP(d.ssl, d.ssl ? "SSL" : "no SSL")}${d.ssl_forced ? tagP(true, "force HTTPS") : ""}${d.access_list ? tagP(true, "access list") : ""}${d.websockets ? tagP(true, "websockets") : ""}
        ${kv([["Domains", (d.domains || []).join(", ")], ["Forwards to", d.forward], ["Target", tgt && tgt.nonempty() ? `<a href="#" class="goto" data-id="${esc(d.target_id)}">${esc(tname)}</a>` : "not on the map", true],
              ["Certificate", d.cert_name], ["Cert expires", d.cert_expires ? (() => { const dd = Math.round((Date.parse(d.cert_expires.replace(" ", "T")) - Date.now()) / 86400000); return `${d.cert_expires.slice(0, 10)} (${dd >= 0 ? `in ${dd} days` : `expired ${-dd} days ago`})`; })() : ""],
              ["NPM host id", d.npm_id], ["Duplicates", d.dupes ? `${d.dupes} older/disabled entr${d.dupes > 1 ? "ies" : "y"} for this name` : ""]])}`;
      if (d.enabled) for (const dn of d.domains || []) links.push([`${d.ssl ? "https" : "http"}://${dn}`, `Open ${dn.split(".")[0]}`]);
      pushLink(links, npmUrl(), "Edit in NPM");
    } else if (d.kind === "dzone") {
      const kids = n.descendants("[kind='domain']").sort((a, b) => a.data("domain").localeCompare(b.data("domain")));
      const on = kids.filter((k) => k.data("enabled")).length;
      h += `<h2>${esc(d.label)}</h2><div class="sub">${kids.length} proxy hosts · ${on} enabled</div><ul class="members">` +
        kids.map((k) => `<li data-id="${esc(k.id())}"><span class="dot" style="background:${k.data("enabled") ? css("--g-domain") : css("--off")}"></span>${esc(k.data("domain"))}<span class="ip">${esc(k.data("ip"))}</span></li>`).join("") + `</ul>`;
      pushLink(links, npmUrl(), "Open NPM");
    } else if (d.kind === "group") {
      const kids = n.children().sort((a, b) => a.data("label").localeCompare(b.data("label")));
      const on = kids.filter((k) => k.data("online")).length;
      h += `<h2>${esc(d.label)}</h2><div class="sub">${kids.length} devices · ${on} online</div><ul class="members">` +
        kids.map((k) => `<li data-id="${esc(k.id())}"><span class="dot" style="background:${k.data("online") ? colorFor(k.data()) : css("--off")}"></span>${esc(k.data("label"))}<span class="ip">${esc(k.data("ip") || "")}</span></li>`).join("") + `</ul>`;
    } else if (d.kind === "internet") {
      h += `<h2>Internet</h2><div class="sub">WAN uplink</div>${kv([["Public IP", d.ip], ["Reverse DNS", d.fqdn]])}`;
    } else if (d.kind === "proxmox") {
      const nd = d.node || {};
      h += `<h2>Proxmox host</h2><div class="sub">${esc(nd.pve || "")}</div>${statusPill(d)}
        ${kv([["IP", d.ip], ["MAC", d.mac], ["CPU", nd.cpu_model], ["Uptime", fmtDur(nd.uptime)], ["Load", (nd.loadavg || []).join(" · ")], ["Kernel", nd.kernel]])}
        <h3>Resources</h3>${bar("CPU", (nd.cpu || 0) * 100, 100, `${((nd.cpu || 0) * 100).toFixed(1)}% of ${nd.cpus} cores`)}
        ${bar("Memory", nd.mem_used, nd.mem_total)}${bar("Root disk", nd.root_used, nd.root_total)}
        ${nd.thinpool_pct != null ? bar("LVM thin pool", nd.thinpool_pct, 100, `${nd.thinpool_pct.toFixed(1)}%`) : ""}
        <h3>Storage</h3>${(d.storage || []).map((s) => bar(`${s.storage} (${s.type})`, s.used, s.total)).join("")}
        ${dnsBlock(d.dns, "host")}`;
      pushLink(links, LINKS.proxmox, "Open Proxmox");
    } else if (d.kind === "guest" || d.kind === "docker-host") {
      const g = d.guest || {};
      h += `<h2>${esc(g.name)}</h2><div class="sub">${g.type === "lxc" ? "LXC container" : "QEMU VM"} ${g.vmid}${g.tags?.length ? " · " + esc(g.tags.join(", ")) : ""}</div>
        ${d.online ? '<span class="pill ok">running</span>' : '<span class="pill bad">' + esc(g.status) + "</span>"}
        ${kv([["IP", d.ip], ["MAC", d.mac || (g.macs || [])[0]], ["Uptime", fmtDur(g.uptime)], ["Net in / out", `${fmtBytes(g.netin)} / ${fmtBytes(g.netout)}`], ["First seen", d.first_seen]])}
        <h3>Resources</h3>${bar("CPU", (g.cpu || 0) * 100, 100, `${((g.cpu || 0) * 100).toFixed(1)}% of ${g.maxcpu} cores`)}
        ${bar("Memory", g.mem, g.maxmem)}${g.type === "lxc" ? bar("Disk", g.disk, g.maxdisk) : kv([["Disk size", fmtBytes(g.maxdisk)]])}`;
      if (d.kind === "docker-host") {
        const kids = n.children();
        const run = kids.filter((k) => k.data("online")).length;
        h += `<h3>Docker · ${run}/${kids.length} running</h3><ul class="members">` +
          kids.sort((a, b) => a.data("label").localeCompare(b.data("label"))).map((k) => `<li data-id="${esc(k.id())}"><span class="dot" style="background:${k.data("online") ? css("--g-container") : css("--bad")}"></span>${esc(k.data("label"))}<span class="ip">${esc(k.data("container").cpu || "")}</span></li>`).join("") + `</ul>`;
      }
      h += dnsBlock(d.dns, "guest");
      if (LINKS.proxmox) links.push([`${LINKS.proxmox}/#v1:0:=${g.type === "lxc" ? "lxc" : "qemu"}%2F${g.vmid}`, "Open in Proxmox"]);
      if (d.mac && LINKS.netalertx) links.push([`${LINKS.netalertx}/deviceDetails.php?mac=${encodeURIComponent(d.mac)}`, "NetAlertX"]);
    } else if (d.kind === "container") {
      const c = d.container || {};
      h += `<h2>${esc(c.name)}</h2><div class="sub">${esc(c.image)}</div>
        ${d.online ? '<span class="pill ok">running</span>' : '<span class="pill bad">' + esc(c.state) + "</span>"}
        ${kv([["Status", c.status], ["Compose", c.project], ["Networks", (c.networks || []).join(", ")],
              ["Ports", (c.ports || []).map((p) => n.parent().data("ip") ? `<a href="http://${n.parent().data("ip")}:${p}" target="_blank" rel="noopener">${p}</a>` : p).join(" "), true],
              ["CPU", c.cpu], ["Memory", c.mem ? `${c.mem} (${c.mem_pct})` : ""], ["Net I/O", c.net_io], ["Block I/O", c.block_io], ["Created", c.created]])}`;
    } else {
      const grp = n.parent().nonempty() ? n.parent().data("label") : "";
      h += `<h2>${esc(d.label)}</h2><div class="sub">${esc(d.vendor || "Unknown vendor")}${grp ? " · " + esc(grp) : ""}</div>${statusPill(d)}
        ${kv([["IP", d.ip], ["MAC", d.mac], ["Type", d.type], ["Owner", d.owner], ["Location", d.location], ["SSID", d.ssid],
              ["First seen", d.first_seen], ["Last seen", `${d.last_seen || "–"} (${ago(d.last_seen)})`], ["Name from", d.name_source], ["Notes", d.comments]])}
        ${dnsBlock(d.dns, d.kind === "router" ? "router" : "device")}`;
      if (d.kind === "router" && data?.summary?.dns_clients < 15) {
        h += `<div class="note">Pi-hole only sees ${data.summary.dns_clients} clients: the router hands itself out as DNS and forwards to Pi-hole, so most devices show up as the router. Point the router's DHCP DNS setting at Pi-hole for per-device DNS stats.</div>`;
      }
      if (d.mac && LINKS.netalertx) links.push([`${LINKS.netalertx}/deviceDetails.php?mac=${encodeURIComponent(d.mac)}`, "Edit in NetAlertX"]);
      if (d.ip) links.push([`http://${d.ip}`, "Open web UI"]);
    }
    const domRow = (r, right) => `<li class="dom${r.enabled ? "" : " off"}"><span class="dot" style="background:${r.enabled ? css("--g-domain") : css("--off")}"></span>` +
      (r.enabled ? `<a href="${r.ssl ? "https" : "http"}://${esc(r.domain)}" target="_blank" rel="noopener">${esc(r.domain)}</a>` : `<span>${esc(r.domain)}</span>`) +
      `<span class="ip">${right}</span>${switchHtml(r)}</li>`;
    if (d.proxied?.length) {
      const on = d.proxied.filter((r) => r.enabled).length;
      h += `<h3>Reverse proxy · ${on}/${d.proxied.length} enabled</h3><ul class="members">` +
        d.proxied.map((r) => domRow(r, r.enabled ? `${r.ssl ? "🔒 " : ""}:${esc(r.forward.split(":").pop())}` : "disabled")).join("") + `</ul>`;
    }
    if (d.proxy_hosts?.length) {
      const zones = [...ZONES.map((z) => [z.id, z.label]), ["other", ZONES.length ? "Other" : "Domains"]];
      for (const [z, title] of zones) {
        const rows = d.proxy_hosts.filter((r) => r.zone === z);
        if (!rows.length) continue;
        h += `<h3>${title} · ${rows.filter((r) => r.enabled).length}/${rows.length}</h3><ul class="members">` +
          rows.map((r) => domRow(r, r.target_id ? `<a href="#" class="goto" data-id="${esc(r.target_id)}">→ ${esc((r.target_label || "").replace(/\s+\(.*\)$/, ""))}</a>` : "→ ?")).join("") + `</ul>`;
      }
      pushLink(links, npmUrl(), "Open Nginx Proxy Manager");
    }
    if (links.length) h += `<div class="links">${links.map(([u, t]) => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(t)} ↗</a>`).join("")}</div>`;
    const badgeColor = d.kind === "group" ? css(GROUP_VARS[String(d.id).replace("grp:", "")] || "--g-other") : d.kind === "proxmox" ? css("--g-guest") : colorFor(d);
    const badgeIcon = d.kind === "group" ? iconUri(String(d.id).replace("grp:", "")) : d.kind === "proxmox" ? iconUri("proxmox") : iconFor(d);
    h = h.replace(/<h2>([\s\S]*?)<\/h2>(<div class="sub">[\s\S]*?<\/div>)?/, (_, t, sub) =>
      `<div class="ph"><span class="badge" style="--c:${badgeColor}"><img src="${badgeIcon}" alt=""></span><div><h2>${t}</h2>${sub || ""}</div></div>`);
    $("#panel-body").innerHTML = h;
    $("#panel").hidden = false;
    $("#panel-body").querySelectorAll("a.goto").forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); select(a.dataset.id, true); }));
    $("#panel-body").querySelectorAll(".members li").forEach((li) => li.addEventListener("click", () => select(li.dataset.id, true)));
  }

  // route edges (NPM -> service) relevant to a node
  function routesFor(n) {
    if (n.data("is_npm")) return cy.edges("[kind='route']");
    return (n.isParent() ? n.descendants() : n).connectedEdges("[kind='route']");
  }

  // ---------- all-domains panel ----------
  const DOMAINS_VIEW = "__domains";
  const domState = { q: "", zone: "all", status: "all" };

  // ---------- enable / disable proxy hosts ----------
  let npmControl = false;
  const pendingHosts = new Set();
  const switchHtml = (r) => !npmControl || !r.npm_id ? "" :
    `<button class="switch${r.enabled ? " on" : ""}${pendingHosts.has(r.npm_id) ? " busy" : ""}" role="switch" aria-checked="${r.enabled}"
      data-npm="${r.npm_id}" data-domain="${esc(r.domain)}" data-enabled="${r.enabled ? 1 : 0}" title="${r.enabled ? "Disable" : "Enable"} in Nginx Proxy Manager"><i></i></button>`;

  function toast(msg, kind = "") {
    let t = $("#toast");
    if (!t) { t = document.createElement("div"); t.id = "toast"; document.body.appendChild(t); }
    t.className = `toast ${kind}`; t.textContent = msg; t.hidden = false;
    clearTimeout(toast._t); toast._t = setTimeout(() => { t.hidden = true; }, kind === "bad" ? 7000 : 3500);
  }

  function rerenderPanel() {
    if (selectedId === DOMAINS_VIEW) renderDomainsPanel();
    else if (selectedId) { const n = cy.getElementById(selectedId); if (n.nonempty()) renderPanel(n); }
  }

  async function toggleHost(btn) {
    const id = Number(btn.dataset.npm), domain = btn.dataset.domain, enable = btn.dataset.enabled !== "1";
    if (pendingHosts.has(id)) return;
    if (!enable && !confirm(`Disable ${domain}?\n\nIt stops responding right away (Nginx Proxy Manager host #${id}).`)) return;
    pendingHosts.add(id); rerenderPanel();
    try {
      const r = await fetch(`api/npm/hosts/${id}/${enable ? "enable" : "disable"}`, { method: "POST", headers: { "Content-Type": "application/json", "X-Netmap": "1" }, body: "{}" });
      const d = await r.json().catch(() => ({}));
      if (r.status === 401) { location.replace("login"); return; }
      if (!r.ok) throw new Error(d.error || `HTTP ${r.status}`);
      toast(`${domain} ${enable ? "enabled" : "disabled"}`, enable ? "ok" : "");
    } catch (e) {
      toast(e.message, "bad");
    } finally {
      pendingHosts.delete(id);
      await refresh(false);
      rerenderPanel();
    }
  }

  function renderDomainsPanel() {
    const npmNode = cy.nodes("[?is_npm]");
    const all = npmNode.nonempty() ? npmNode.data("proxy_hosts") || [] : [];
    const zones = [["all", "All"], ...ZONES.map((z) => [z.id, z.label.replace(/^(\*\.[^.]+)\..*$/, "$1")]), ["other", "Other"]]
      .filter(([z]) => z !== "other" || all.some((r) => r.zone === "other"));
    const statuses = [["all", "Any"], ["on", "Enabled"], ["off", "Disabled"]];
    const zoneOk = (r, z) => z === "all" || r.zone === z;
    const statusOk = (r, st) => st === "all" || (st === "on" ? r.enabled : !r.enabled);
    const countZ = (z) => all.filter((r) => zoneOk(r, z) && statusOk(r, domState.status)).length;
    const countS = (st) => all.filter((r) => zoneOk(r, domState.zone) && statusOk(r, st)).length;
    const enabled = all.filter((r) => r.enabled).length;
    $("#panel-body").innerHTML = `
      <div class="ph"><span class="badge" style="--c:${css("--g-domain")}"><img src="${iconUri("domain")}" alt=""></span>
        <div><h2>Proxied domains</h2><div class="sub">Nginx Proxy Manager · ${enabled} enabled of ${all.length}</div></div></div>
      <div class="dom-tools">
        <label class="search dom-search">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
          <input id="dom-q" type="search" placeholder="Filter domains or targets" autocomplete="off" value="${esc(domState.q)}">
        </label>
        ${npmUrl() ? `<a class="btn-primary" href="${npmUrl()}" target="_blank" rel="noopener">Open NPM ↗</a>` : ""}
      </div>
      <div class="filters">
        <div class="frow"><span class="flabel">Zone</span><div class="chips">${zones.map(([z, t]) => `<button class="chip${domState.zone === z ? " on" : ""}" data-zone="${z}">${t}<span>${countZ(z)}</span></button>`).join("")}</div></div>
        <div class="frow"><span class="flabel">Status</span><div class="chips">${statuses.map(([st, t]) => `<button class="chip st-${st}${domState.status === st ? " on" : ""}" data-status="${st}">${t}<span>${countS(st)}</span></button>`).join("")}</div></div>
      </div>
      <div class="dom-count" id="dom-count"></div>
      <ul class="domlist" id="domlist"></ul>`;
    const draw = () => {
      const q = domState.q.trim().toLowerCase();
      const rows = all.filter((r) => {
        if (!zoneOk(r, domState.zone) || !statusOk(r, domState.status)) return false;
        if (!q) return true;
        return [r.domain, ...(r.domains || []), r.forward, r.target_label].some((v) => v && String(v).toLowerCase().includes(q));
      }).sort((a, b) => (b.enabled - a.enabled) || a.domain.localeCompare(b.domain));
      const filtered = domState.q || domState.zone !== "all" || domState.status !== "all";
      $("#dom-count").innerHTML = `Showing <b>${rows.length}</b> of ${all.length}` + (filtered ? ` · <a href="#" id="dom-reset">clear filters</a>` : "");
      $("#dom-reset")?.addEventListener("click", (e) => { e.preventDefault(); Object.assign(domState, { q: "", zone: "all", status: "all" }); renderDomainsPanel(); });
      $("#domlist").innerHTML = rows.length ? rows.map((r) => {
        const tgt = r.target_id ? cy.getElementById(r.target_id) : null;
        const tname = (r.target_label || "").replace(/\s+\(.*\)$/, "");
        const tcolor = tgt && tgt.nonempty() ? colorFor(tgt.data()) : css("--off");
        const url = `${r.ssl ? "https" : "http"}://${r.domain}`;
        return `<li class="${r.enabled ? "" : "off"}">
          <div class="d-main">
            ${r.enabled ? `<a class="d-name" href="${esc(url)}" target="_blank" rel="noopener">${esc(r.domain)}</a>` : `<span class="d-name">${esc(r.domain)}</span>`}
            <span class="d-tags">${switchHtml(r) ? "" : r.enabled ? "" : '<i class="tag bad">disabled</i>'}${r.ssl ? '<i class="tag">SSL</i>' : '<i class="tag warn">no SSL</i>'}${r.access_list ? '<i class="tag">ACL</i>' : ""}${r.dupes ? `<i class="tag muted" title="${r.dupes} duplicate NPM entr${r.dupes > 1 ? "ies" : "y"}">×${r.dupes + 1}</i>` : ""}${switchHtml(r)}</span>
          </div>
          <div class="d-target">
            <span class="arrow">→</span>
            ${r.target_id ? `<a href="#" class="goto" data-id="${esc(r.target_id)}"><i class="tdot" style="background:${tcolor}"></i>${esc(tname || r.target_id)}</a>` : `<span class="unres">not on map</span>`}
            <code>${esc(r.forward.replace(/^https?:\/\//, ""))}</code>
          </div></li>`;
      }).join("") : `<li class="empty">No domains match.</li>`;
      $("#domlist").querySelectorAll("a.goto").forEach((a) => a.addEventListener("click", (e) => {
        e.preventDefault();
        const n = cy.getElementById(a.dataset.id); if (n.empty()) return;
        cy.edges(".focus").removeClass("focus"); routesFor(n).addClass("focus");
        cy.$(":selected").unselect(); n.select();
        cy.animate({ center: { eles: n }, zoom: Math.max(cy.zoom(), 1.3) }, { duration: 350 });
      }));
    };
    draw();
    $("#dom-q").addEventListener("input", (e) => { domState.q = e.target.value; draw(); });
    $("#dom-q").addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); if (e.target.value) { e.target.value = ""; domState.q = ""; draw(); } else e.target.blur(); } });
    $("#panel-body").querySelectorAll(".chip").forEach((b) => b.addEventListener("click", () => {
      if (b.dataset.zone) domState.zone = b.dataset.zone; else domState.status = b.dataset.status;
      renderDomainsPanel();
    }));
    $("#panel").hidden = false;
  }

  function openDomains() {
    selectedId = DOMAINS_VIEW;
    cy.$(":selected").unselect();
    cy.edges(".focus").removeClass("focus");
    renderDomainsPanel();
    document.querySelectorAll(".kpi.clickable").forEach((k) => k.classList.add("active"));
    setTimeout(() => $("#dom-q")?.focus(), 50);
  }

  function select(id, center) {
    const n = cy.getElementById(id);
    if (n.empty()) return;
    cy.$(":selected").unselect();
    n.select(); selectedId = id; renderPanel(n);
    document.querySelectorAll(".kpi.active").forEach((k) => k.classList.remove("active"));
    cy.edges(".focus").removeClass("focus");
    const fe = routesFor(n).addClass("focus");
    fe.add(fe.connectedNodes()).add(fe.connectedNodes().ancestors()).removeClass("dim");
    if (center) cy.animate({ center: { eles: n }, zoom: Math.max(cy.zoom(), 1.2) }, { duration: 300 });
  }

  // ---------- boot ----------
  function init() {
    cy = cytoscape({ container: $("#cy"), style: styles(), minZoom: 0.15, maxZoom: 4, boxSelectionEnabled: false });
    cy.on("tap", "node", (e) => select(e.target.id(), false));
    cy.on("tap", (e) => { if (e.target === cy && selectedId !== DOMAINS_VIEW) $("#panel-close").click(); });
    cy.on("dragfree", "node", () => rememberAll());
    cy.on("mouseover", "node", (e) => { const n = e.target; n.addClass("hover"); n.connectedEdges().not("[kind='route']").addClass("hover"); routesFor(n).addClass("hover"); $("#cy").style.cursor = "pointer"; });
    cy.on("mouseout", "node", (e) => { e.target.removeClass("hover"); cy.edges(".hover").removeClass("hover"); $("#cy").style.cursor = ""; });
    $("#panel-body").addEventListener("click", (e) => { const b = e.target.closest(".switch"); if (b) { e.preventDefault(); e.stopPropagation(); toggleHost(b); } });
    fetch("api/me", { cache: "no-store" }).then((r) => r.ok ? r.json() : null).then((me) => {
      if (!me) return;
      LINKS = me.links || {}; ZONES = me.zones || [];
      const { show_map: showMap = true, show_status: showStatus = true } = me.tailnet || {};
      if (typeof LINKS.bield === "string" && LINKS.bield.startsWith("https://") && (showMap || showStatus)) {
        const button = $("#btn-tailnet");
        const dialog = $("#tailnet");
        const frame = $("#tailnet-map");
        frame.hidden = !showMap;
        dialog.classList.toggle("tailnet-summary", !showMap);
        $("#tailnet-map-note").hidden = !showMap;
        $("#tailnet-status").hidden = !showStatus;
        $("#bield-link").href = LINKS.bield;
        button.onclick = () => {
          if (showMap) frame.src = new URL("/embed/map", LINKS.bield).href;
          dialog.showModal();
          if (showStatus) refreshTailnet();
        };
        dialog.addEventListener("close", () => frame.removeAttribute("src"));
        button.hidden = false;
      }
      $("#btn-logout").title = `Sign out (${me.user})`;
      rerenderPanel();
    }).catch(() => {});
    $("#btn-logout").onclick = async () => {
      await fetch("api/logout", { method: "POST", headers: { "Content-Type": "application/json", "X-Netmap": "1" }, body: "{}" }).catch(() => {});
      location.replace("login");
    };
    $("#panel-close").onclick = () => { $("#panel").hidden = true; selectedId = null; cy.$(":selected").unselect(); cy.edges(".focus").removeClass("focus"); document.querySelectorAll(".kpi.active").forEach((k) => k.classList.remove("active")); };
    $("#kpis").addEventListener("click", (e) => { const k = e.target.closest("[data-open='domains']"); if (k) { selectedId === DOMAINS_VIEW ? $("#panel-close").click() : openDomains(); } });
    $("#kpis").addEventListener("keydown", (e) => { if ((e.key === "Enter" || e.key === " ") && e.target.closest("[data-open='domains']")) { e.preventDefault(); openDomains(); } });
    $("#search").addEventListener("input", runSearch);
    $("#search").addEventListener("keydown", (e) => {
      if (e.key === "Enter") { const h = cy.nodes(".hit"); if (h.nonempty()) { select(h[0].id(), true); } }
      if (e.key === "Escape") { e.target.value = ""; runSearch(); }
    });
    $("#btn-containers").onclick = (e) => { showContainers = !showContainers; e.currentTarget.classList.toggle("on", showContainers); applyFilters(); };
    $("#btn-domains").onclick = (e) => { showRoutes = !showRoutes; e.currentTarget.classList.toggle("on", showRoutes); applyFilters(); };
    $("#btn-offline").onclick = (e) => { showOffline = !showOffline; e.currentTarget.classList.toggle("on", showOffline); applyFilters(); };
    $("#btn-layout").onclick = () => { positions = {}; savePos(positions); layout(true); };
    $("#btn-fit").onclick = () => cy.animate({ fit: { eles: cy.elements(":visible"), padding: 60 } }, { duration: 300 });
    const restyle = () => { cy.style(styles()); renderLegend(); if (selectedId === DOMAINS_VIEW) renderDomainsPanel(); else if (selectedId) { const n = cy.getElementById(selectedId); if (n.nonempty()) renderPanel(n); } };
    window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", restyle);
    $("#btn-theme").onclick = () => {
      const dark = document.documentElement.dataset.theme ? document.documentElement.dataset.theme === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
      const next = dark ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      try { localStorage.setItem("netmap.theme", next); } catch { /* ignore */ }
      restyle();
    };
    document.addEventListener("keydown", (e) => {
      if (e.key === "/" && !["search", "dom-q"].includes(document.activeElement?.id)) { e.preventDefault(); $("#search").focus(); }
      if (e.key === "Escape" && !["search", "dom-q"].includes(document.activeElement?.id)) $("#panel-close").click();
    });
    refresh(true);
    setInterval(() => {
      if (document.hidden) return;
      refresh(false);
      if ($("#tailnet").open && !$("#tailnet-status").hidden) refreshTailnet();
    }, REFRESH_MS);
  }
  init();
})();
