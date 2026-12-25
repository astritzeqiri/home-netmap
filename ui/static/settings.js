(() => {
  "use strict";
  const $ = (selector) => document.querySelector(selector);
  const form = $("#bield-settings");
  const submit = form.querySelector("button");
  let revision;

  function showError(message) {
    const error = $("#settings-error");
    error.textContent = message;
    error.hidden = !message;
  }

  function fill(settings) {
    revision = settings.revision;
    $("#bield-url").value = settings.url;
    $("#show-map").checked = settings.show_map;
    $("#show-status").checked = settings.show_status;
    $("#bield-token").value = "";
    $("#bield-token").placeholder = settings.has_token ? "Token saved — leave blank to keep it" : "Paste a Viewer token";
    $("#remove-token").checked = false;
    $("#remove-token-option").hidden = !settings.has_token;
  }

  async function request(options) {
    const response = await fetch("api/settings/bield", { cache: "no-store", ...options });
    if (response.status === 401) {
      location.replace("login");
      throw new Error("Sign in again to edit settings.");
    }
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Could not load Bield settings.");
    return data;
  }

  request().then((settings) => {
    fill(settings);
    submit.disabled = false;
  }).catch((error) => showError(error.message));

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    showError("");
    $("#settings-status").textContent = "";
    submit.disabled = true;
    try {
      const settings = await request({
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Netmap": "1" },
        body: JSON.stringify({
          revision,
          url: $("#bield-url").value,
          token: $("#bield-token").value,
          remove_token: $("#remove-token").checked,
          show_map: $("#show-map").checked,
          show_status: $("#show-status").checked,
        }),
      });
      fill(settings);
      $("#settings-status").textContent = "Saved. Status and alerts refresh with the next collector run.";
    } catch (error) {
      showError(error.message);
    } finally {
      submit.disabled = false;
    }
  });
})();
