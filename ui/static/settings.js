(() => {
  "use strict";
  const $ = (selector) => document.querySelector(selector);
  const tabs = document.querySelectorAll(".settings-nav a");
  const panels = document.querySelectorAll("[data-panel]");
  const forms = {
    bield: { form: $("#bield-settings"), integration: "bield", message: "Bield settings saved." },
    tailnet: { form: $("#tailnet-settings"), integration: "bield", message: "Tailnet display settings saved." },
    npm: { form: $("#npm-settings"), integration: "npm", message: "Proxy Manager settings saved." },
  };
  let bieldRevision;

  function selectSection() {
    const hash = location.hash;
    const active = [...tabs].find((tab) => tab.hash === hash) || tabs[0];
    for (const tab of tabs) {
      if (tab === active) tab.setAttribute("aria-current", "page");
      else tab.removeAttribute("aria-current");
    }
    for (const panel of panels) panel.hidden = `#${panel.dataset.panel}` !== active.hash;
  }

  async function request(integration, options) {
    const response = await fetch(`api/settings/${integration}`, { cache: "no-store", ...options });
    if (response.status === 401) {
      location.replace("login");
      throw new Error("Sign in again to edit settings.");
    }
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Could not load settings.");
    return data;
  }

  function showMessage(form, text, error = false) {
    const message = form.querySelector(".settings-message");
    message.textContent = text;
    message.classList.toggle("error", error);
  }

  function fill(form, settings) {
    for (const input of form.querySelectorAll("input[name]")) {
      if (input.type === "checkbox") input.checked = Boolean(settings[input.name]);
      else input.value = settings[input.name] ?? "";
    }
    if (form === forms.bield.form) {
      form.elements.token.placeholder = settings.has_token ? "Token saved — leave blank to keep it" : "Paste a Viewer token";
      $("#remove-token-option").hidden = !settings.has_token;
    }
    if (form === forms.npm.form) {
      $("#npm-note").textContent = settings.control_configured
        ? "Proxy Manager API credentials are configured."
        : "Proxy-host controls also require NPM API credentials on the server.";
    }
  }

  selectSection();
  window.addEventListener("hashchange", selectSection);

  for (const integration of ["bield", "npm"]) {
    const group = Object.values(forms).filter((entry) => entry.integration === integration);
    request(integration).then((settings) => {
      if (integration === "bield") bieldRevision = settings.revision;
      for (const { form } of group) {
        fill(form, settings);
        form.querySelector("button").disabled = false;
      }
    }).catch((error) => {
      for (const { form } of group) showMessage(form, error.message, true);
    });
  }

  for (const { form, integration, message } of Object.values(forms)) {
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const submit = form.querySelector("button");
      showMessage(form, "");
      submit.disabled = true;
      const values = Object.fromEntries([...form.querySelectorAll("input[name]")].map((input) =>
        [input.name, input.type === "checkbox" ? input.checked : input.value]
      ));
      if (integration === "bield") values.revision = bieldRevision;
      try {
        const settings = await request(integration, {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Netmap": "1" },
          body: JSON.stringify(values),
        });
        if (integration === "bield") bieldRevision = settings.revision;
        fill(form, settings);
        showMessage(form, message);
      } catch (error) {
        showMessage(form, error.message, true);
      } finally {
        submit.disabled = false;
      }
    });
  }
})();
