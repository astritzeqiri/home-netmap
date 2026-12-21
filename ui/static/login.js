(() => {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const err = (msg) => { $("#error").textContent = msg; $("#error").hidden = !msg; };

  fetch("api/auth-status", { cache: "no-store" }).then((r) => r.ok ? r.json() : null).then((s) => {
    if (s && !s.configured) { $("#setup").hidden = false; $("#submit").disabled = true; }
  }).catch(() => {});

  $("#login").addEventListener("submit", async (e) => {
    e.preventDefault();
    err("");
    const btn = $("#submit");
    btn.disabled = true; btn.textContent = "Signing in…";
    try {
      const r = await fetch("api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Netmap": "1" },
        body: JSON.stringify({ username: $("#username").value.trim(), password: $("#password").value }),
      });
      const d = await r.json().catch(() => ({}));
      if (r.ok) { location.replace("./"); return; }
      err(d.error || `Sign-in failed (HTTP ${r.status})`);
      $("#password").select();
    } catch (ex) {
      err(`Can't reach the dashboard server: ${ex.message}`);
    }
    btn.disabled = false; btn.textContent = "Sign in";
  });
})();
