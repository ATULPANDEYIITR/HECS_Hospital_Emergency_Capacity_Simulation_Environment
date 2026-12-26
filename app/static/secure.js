(() => {
  "use strict";
  const originalFetch = window.fetch.bind(window);
  const cookie = name => {
    const prefix = name + "=";
    const entry = document.cookie.split(";").map(v => v.trim()).find(v => v.startsWith(prefix));
    return entry ? decodeURIComponent(entry.slice(prefix.length)) : "";
  };
  window.fetch = (input, init = {}) => {
    const url = new URL(typeof input === "string" ? input : input.url, location.href);
    const method = String(init.method || (input instanceof Request ? input.method : "GET")).toUpperCase();
    const headers = new Headers(init.headers || (input instanceof Request ? input.headers : undefined));
    if (url.origin === location.origin && ["POST", "PATCH", "PUT", "DELETE"].includes(method) && url.pathname !== "/api/auth/login") {
      const csrf = cookie("hecs_csrf");
      if (csrf) headers.set("X-CSRF-Token", csrf);
    }
    return originalFetch(input, { ...init, credentials: "same-origin", headers });
  };

  const app = document.querySelector(".app-shell");
  const main = document.querySelector(".main-content");
  const topActions = document.querySelector(".top-actions");
  let user = null, selectedCase = null, casesPanel = null, adminPanel = null, users = [];

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const cookieOptions = { headers: { "Content-Type": "application/json" } };
  async function api(path, options = {}) {
    const response = await window.fetch(path, options);
    let data = {};
    try { data = await response.json(); } catch (_) {}
    if (!response.ok) {
      if (response.status === 401) showLogin("Your session expired. Please sign in again.");
      throw new Error(data.error || "Request failed.");
    }
    return data;
  }

  const gate = el("div", "secure-overlay");
  const authCard = el("section", "secure-auth-card");
  const authBrand = el("div", "secure-brand", "HECS · SECURE WORKSPACE");
  const authTitle = el("h1", "", "Sign in");
  const authText = el("p", "secure-muted", "Use your named account to access simulation tools and operational investigation cases.");
  const loginForm = el("form", "secure-form");
  loginForm.innerHTML = '<label>Username<input name="username" autocomplete="username" minlength="3" maxlength="64" required></label><label>Password<input name="password" type="password" autocomplete="current-password" required></label><button class="primary-button" type="submit">Sign in <span aria-hidden="true">↗</span></button>';
  const authError = el("p", "secure-error");
  authError.setAttribute("role", "alert");
  loginForm.append(authError);
  authCard.append(authBrand, authTitle, authText, loginForm);
  gate.append(authCard);
  document.body.append(gate);

  function showLogin(message) {
    app.hidden = true;
    gate.hidden = false;
    authError.textContent = message || "";
    authCard.replaceChildren(authBrand, authTitle, authText, loginForm);
    loginForm.elements.username.focus();
  }

  function showPasswordChange() {
    authCard.replaceChildren();
    authCard.append(el("div", "secure-brand", "HECS · ACCOUNT SECURITY"), el("h1", "", "Change temporary password"),
      el("p", "secure-muted", "Set a new password before entering the workspace."));
    const form = el("form", "secure-form");
    form.innerHTML = '<label>Temporary password<input name="current_password" type="password" autocomplete="current-password" required></label><label>New password<input name="new_password" type="password" minlength="12" maxlength="128" autocomplete="new-password" required></label><button class="primary-button" type="submit">Update password</button>';
    const error = el("p", "secure-error");
    form.append(error);
    form.addEventListener("submit", async event => {
      event.preventDefault();
      try {
        await api("/api/auth/change-password", { method: "POST", ...cookieOptions, body: JSON.stringify(Object.fromEntries(new FormData(form))) });
        showLogin("Password changed. Sign in with your new password.");
      } catch (err) { error.textContent = err.message; }
    });
    authCard.append(form);
    gate.hidden = false;
  }

  loginForm.addEventListener("submit", async event => {
    event.preventDefault();
    authError.textContent = "";
    const submit = loginForm.querySelector("button");
    submit.disabled = true;
    try {
      const result = await api("/api/auth/login", { method: "POST", ...cookieOptions, body: JSON.stringify(Object.fromEntries(new FormData(loginForm))) });
      await enterWorkspace(result.user);
    } catch (err) { authError.textContent = err.message; }
    finally { submit.disabled = false; loginForm.elements.password.value = ""; }
  });

  function renderIdentity() {
    topActions.replaceChildren();
    const details = el("span", "secure-identity");
    details.append(el("strong", "", user.display_name), el("small", "", user.role.toUpperCase()));
    const logout = el("button", "secure-logout", "Sign out");
    logout.type = "button";
    logout.addEventListener("click", async () => {
      try { await api("/api/auth/logout", { method: "POST", ...cookieOptions, body: "{}" }); } catch (_) {}
      location.reload();
    });
    topActions.append(details, logout);
  }

  function addField(form, name, value) {
    const input = form.elements[name];
    if (input) input.value = value || "";
  }

  function buildCasesPanel() {
    const panel = el("section", "secure-panel");
    panel.id = "hecs-cases";
    panel.innerHTML = [
      '<div class="secure-section-head"><div><span class="panel-kicker">OPERATIONAL INVESTIGATIONS</span><h2>Investigation cases</h2><p>Operational incident records only. Do not enter patient names, identifiers or clinical records.</p></div><button class="outline-button" type="button" id="refresh-cases">Refresh</button></div>',
      '<div class="secure-case-grid">',
      '<form id="create-case" class="secure-subpanel"><h3>Create investigation</h3>',
      '<label>Case title<input name="title" minlength="5" maxlength="160" required></label>',
      '<label>Incident type<select name="incident_type"><option value="capacity_disruption">Capacity disruption</option><option value="staffing_shortage">Staffing shortage</option><option value="demand_surge">Demand surge</option><option value="bed_blockage">Bed blockage</option><option value="equipment_outage">Equipment outage</option><option value="service_disruption">Service disruption</option><option value="other">Other</option></select></label>',
      '<label>Priority<select name="priority"><option value="normal">Normal</option><option value="low">Low</option><option value="high">High</option><option value="critical">Critical</option></select></label>',
      '<label>Location / unit code<input name="location_code" maxlength="100"></label>',
      '<label>Incident date and time<input name="incident_at" type="datetime-local"></label>',
      '<label>Summary<textarea name="summary" rows="4" maxlength="5000" placeholder="Operational facts only. No patient-identifiable data."></textarea></label>',
      '<button class="primary-button" type="submit">Create case <span aria-hidden="true">↗</span></button><p id="create-feedback" class="secure-feedback" role="status"></p></form>',
      '<div class="secure-subpanel"><div class="secure-list-head"><h3>Case register</h3><span id="case-count" class="secure-muted"></span></div>',
      '<div class="secure-table-wrap"><table class="secure-table"><thead><tr><th>Case</th><th>Priority</th><th>Status</th><th>Assigned</th></tr></thead><tbody id="case-rows"></tbody></table></div><p id="list-feedback" class="secure-feedback"></p></div></div>',
      '<div id="case-detail" class="secure-subpanel secure-case-detail" hidden><div class="secure-list-head"><div><h3 id="detail-title">Case details</h3><p id="detail-meta" class="secure-muted"></p></div><span id="detail-status" class="secure-state"></span></div>',
      '<form id="update-case" class="secure-detail-grid"><label>Title<input name="title" maxlength="160" required></label>',
      '<label>Incident type<select name="incident_type"><option value="capacity_disruption">Capacity disruption</option><option value="staffing_shortage">Staffing shortage</option><option value="demand_surge">Demand surge</option><option value="bed_blockage">Bed blockage</option><option value="equipment_outage">Equipment outage</option><option value="service_disruption">Service disruption</option><option value="other">Other</option></select></label>',
      '<label>Priority<select name="priority"><option value="low">Low</option><option value="normal">Normal</option><option value="high">High</option><option value="critical">Critical</option></select></label>',
      '<label>Status<select name="status"><option value="open">Open</option><option value="in_progress">In progress</option><option value="under_review">Under review</option><option value="closed">Closed</option></select></label>',
      '<label id="assignee-wrap">Assigned investigator<select name="assigned_to" id="assignee"><option value="">Unassigned</option></select></label>',
      '<label>Location / unit code<input name="location_code" maxlength="100"></label>',
      '<label class="secure-span-two">Summary<textarea name="summary" rows="3" maxlength="5000"></textarea></label>',
      '<label id="review-wrap" class="secure-span-two">Review note<textarea name="review_note" rows="2" maxlength="3000"></textarea></label>',
      '<div class="secure-detail-actions secure-span-two"><button class="primary-button" type="submit">Save changes</button><button class="outline-button" type="button" id="run-case">Run simulation and attach</button></div></form>',
      '<p id="detail-feedback" class="secure-feedback" role="status"></p><div class="secure-history"><h4>Activity history</h4><div id="events"></div></div><div class="secure-history"><h4>Attached simulations</h4><div id="simulations"></div></div></div>'
    ].join("");
    panel.querySelector("#refresh-cases").addEventListener("click", refreshCases);
    panel.querySelector("#case-rows").addEventListener("click", event => {
      const button = event.target.closest("[data-case-id]");
      if (button) openCase(button.dataset.caseId);
    });
    panel.querySelector("#create-case").addEventListener("submit", async event => {
      event.preventDefault();
      const form = event.currentTarget, data = Object.fromEntries(new FormData(form));
      const feedback = panel.querySelector("#create-feedback");
      try {
        data.incident_at = data.incident_at ? new Date(data.incident_at).toISOString() : null;
        data.tags = [];
        const result = await api("/api/cases", { method: "POST", ...cookieOptions, body: JSON.stringify(data) });
        feedback.textContent = "Created " + result.case.case_number;
        form.reset();
        await refreshCases();
        await openCase(result.case.id);
      } catch (err) { feedback.textContent = err.message; }
    });
    panel.querySelector("#update-case").addEventListener("submit", async event => {
      event.preventDefault();
      if (!selectedCase) return;
      const form = event.currentTarget, raw = Object.fromEntries(new FormData(form)), changes = {};
      ["title", "incident_type", "priority", "status", "location_code", "summary"].forEach(key => {
        if (raw[key] !== "") changes[key] = raw[key];
      });
      if (user.role === "admin") changes.assigned_to = raw.assigned_to || null;
      if (user.role === "reviewer") changes.review_note = raw.review_note || "";
      try {
        await api("/api/cases/" + selectedCase, { method: "PATCH", ...cookieOptions, body: JSON.stringify(changes) });
        panel.querySelector("#detail-feedback").textContent = "Case updated.";
        await refreshCases();
        await openCase(selectedCase);
      } catch (err) { panel.querySelector("#detail-feedback").textContent = err.message; }
    });
    panel.querySelector("#run-case").addEventListener("click", runCaseSimulation);
    if (!["admin", "investigator"].includes(user.role)) {
      panel.querySelector("#create-case").hidden = true;
    }
    return panel;
  }

  async function refreshCases() {
    try {
      const data = await api("/api/cases?limit=100");
      const tbody = casesPanel.querySelector("#case-rows");
      tbody.replaceChildren();
      casesPanel.querySelector("#case-count").textContent = data.total + " case(s)";
      if (!data.items.length) {
        const row = el("tr"), cell = el("td", "secure-empty-row", "No cases registered.");
        cell.colSpan = 4; row.append(cell); tbody.append(row);
      }
      data.items.forEach(item => {
        const row = el("tr", "secure-case-row"), cell = el("td");
        const open = el("button", "secure-case-open", item.case_number + " · " + item.title);
        open.type = "button"; open.dataset.caseId = item.id; cell.append(open);
        row.append(cell, el("td", "", item.priority), el("td", "", item.status.replaceAll("_", " ")), el("td", "", item.assigned_to_name || "Unassigned"));
        tbody.append(row);
      });
      casesPanel.querySelector("#list-feedback").textContent = "";
    } catch (err) { casesPanel.querySelector("#list-feedback").textContent = err.message; }
  }

  function applyCasePermissions(form, record) {
    const role = user.role, investigator = role === "investigator", reviewer = role === "reviewer", admin = role === "admin";
    for (const field of form.elements) {
      if (!field.name) continue;
      if (reviewer) field.disabled = !["status", "review_note"].includes(field.name);
      else if (role === "viewer") field.disabled = true;
      else if (investigator && ["assigned_to", "review_note"].includes(field.name)) field.disabled = true;
    }
    form.elements.status.querySelectorAll("option").forEach(option => {
      if (investigator) option.disabled = !["open", "in_progress"].includes(option.value);
      if (reviewer) option.disabled = !["under_review", "closed"].includes(option.value);
    });
    form.querySelector("#assignee-wrap").hidden = !admin;
    form.querySelector("#review-wrap").hidden = !admin && !reviewer;
    form.querySelector("#run-case").hidden = !(admin || investigator);
    form.querySelector('button[type="submit"]').hidden = role === "viewer";
    if (investigator && record.status === "closed") form.elements.status.disabled = true;
  }

  async function openCase(id) {
    try {
      const data = await api("/api/cases/" + id), record = data.case;
      selectedCase = id;
      const detail = casesPanel.querySelector("#case-detail");
      detail.hidden = false;
      casesPanel.querySelector("#detail-title").textContent = record.case_number + " · " + record.title;
      casesPanel.querySelector("#detail-meta").textContent = "Created by " + record.created_by_name + " · " + new Date(record.created_at).toLocaleString();
      casesPanel.querySelector("#detail-status").textContent = record.status.toUpperCase().replaceAll("_", " ");
      const form = casesPanel.querySelector("#update-case");
      ["title", "incident_type", "priority", "status", "location_code", "summary", "review_note"].forEach(key => addField(form, key, record[key]));
      const select = form.elements.assigned_to;
      select.replaceChildren(new Option("Unassigned", ""));
      if (user.role === "admin") users.filter(person => person.is_active && ["admin", "investigator"].includes(person.role))
        .forEach(person => select.add(new Option(person.display_name + " · " + person.username, person.id)));
      select.value = record.assigned_to || "";
      applyCasePermissions(form, record);
      const events = casesPanel.querySelector("#events");
      events.replaceChildren();
      (record.events || []).forEach(event => {
        const item = el("div", "secure-event");
        item.append(el("strong", "", event.event_type.replaceAll("_", " ")),
          el("span", "", event.display_name + " · " + new Date(event.created_at).toLocaleString()),
          el("p", "", JSON.stringify(event.details)));
        events.append(item);
      });
      const simulations = casesPanel.querySelector("#simulations");
      simulations.replaceChildren();
      (record.simulations || []).forEach(run => {
        const item = el("div", "secure-event");
        const summary = run.result && run.result.summary;
        item.append(el("strong", "", "Simulation " + String(run.id).slice(0, 8)),
          el("span", "", new Date(run.created_at).toLocaleString() + " · arrivals " + (summary ? summary.total_arrivals : "Monte Carlo")));
        simulations.append(item);
      });
    } catch (err) { casesPanel.querySelector("#detail-feedback").textContent = err.message; }
  }

  async function runCaseSimulation() {
    if (!selectedCase) return;
    const form = document.getElementById("scenario-form"), raw = Object.fromEntries(new FormData(form));
    const replications = Number(raw.replications); delete raw.replications;
    const integers = new Set(["horizon_hours", "step_minutes", "ed_bays", "nurses", "physicians", "inpatient_beds", "seed"]);
    const config = {};
    Object.entries(raw).forEach(([key, value]) => {
      config[key] = integers.has(key) ? Number.parseInt(value, 10) : (key === "arrival_profile" ? value : Number(value));
    });
    const button = casesPanel.querySelector("#run-case");
    button.disabled = true;
    try {
      const result = await api("/api/cases/" + selectedCase + "/simulations", {
        method: "POST", ...cookieOptions, body: JSON.stringify({ config, replications })
      });
      casesPanel.querySelector("#detail-feedback").textContent = "Simulation stored with case record: " + result.simulation.id;
      await openCase(selectedCase);
    } catch (err) { casesPanel.querySelector("#detail-feedback").textContent = err.message; }
    finally { button.disabled = false; }
  }

  function buildAdminPanel() {
    const panel = el("section", "secure-panel");
    panel.id = "hecs-admin";
    panel.innerHTML = [
      '<div class="secure-section-head"><div><span class="panel-kicker">ACCESS CONTROL</span><h2>Named users and roles</h2><p>Provision accounts, assign roles and deactivate access.</p></div></div>',
      '<div class="secure-case-grid"><form id="create-user" class="secure-subpanel"><h3>Create named account</h3>',
      '<label>Username<input name="username" minlength="3" maxlength="64" required></label><label>Display name<input name="display_name" maxlength="120" required></label>',
      '<label>Email (optional)<input name="email" type="email" maxlength="254"></label><label>Temporary password<input name="password" type="password" minlength="12" maxlength="128" required></label>',
      '<label>Role<select name="role"><option value="investigator">Investigator</option><option value="reviewer">Reviewer</option><option value="viewer">Viewer</option><option value="admin">Administrator</option></select></label>',
      '<button class="primary-button" type="submit">Create account</button><p id="user-feedback" class="secure-feedback" role="status"></p><p class="secure-hint">New accounts must change their temporary password at first sign-in.</p></form>',
      '<div class="secure-subpanel"><div class="secure-list-head"><h3>User directory</h3><button id="refresh-users" type="button" class="outline-button">Refresh</button></div><div id="user-list" class="secure-user-list"></div></div></div>'
    ].join("");
    panel.querySelector("#create-user").addEventListener("submit", async event => {
      event.preventDefault();
      const form = event.currentTarget, values = Object.fromEntries(new FormData(form));
      try {
        await api("/api/admin/users", { method: "POST", ...cookieOptions, body: JSON.stringify(values) });
        panel.querySelector("#user-feedback").textContent = "Account created. Share its temporary password securely.";
        form.reset(); await refreshUsers();
      } catch (err) { panel.querySelector("#user-feedback").textContent = err.message; }
    });
    panel.querySelector("#refresh-users").addEventListener("click", refreshUsers);
    panel.querySelector("#user-list").addEventListener("click", async event => {
      const button = event.target.closest("[data-user-id]");
      if (!button) return;
      const account = users.find(item => item.id === button.dataset.userId);
      if (!account || account.id === user.id) return;
      try {
        await api("/api/admin/users/" + account.id, {
          method: "PATCH", ...cookieOptions, body: JSON.stringify({ is_active: !account.is_active })
        });
        await refreshUsers();
      } catch (err) { panel.querySelector("#user-feedback").textContent = err.message; }
    });
    return panel;
  }

  async function refreshUsers() {
    if (!adminPanel) return;
    const data = await api("/api/admin/users");
    users = data.items;
    const host = adminPanel.querySelector("#user-list"); host.replaceChildren();
    users.forEach(account => {
      const row = el("div", "secure-user-row"), labels = el("div");
      labels.append(el("strong", "", account.display_name),
        el("small", "", account.username + " · " + account.role + (account.must_change_password ? " · password change required" : "")));
      const roleSelect = el("select", "secure-role-select");
      ["admin", "investigator", "reviewer", "viewer"].forEach(role => roleSelect.add(new Option(role, role)));
      roleSelect.value = account.role;
      roleSelect.disabled = account.id === user.id;
      roleSelect.addEventListener("change", async () => {
        try {
          await api("/api/admin/users/" + account.id, {
            method: "PATCH", ...cookieOptions, body: JSON.stringify({ role: roleSelect.value })
          });
          await refreshUsers();
        } catch (err) {
          adminPanel.querySelector("#user-feedback").textContent = err.message;
          roleSelect.value = account.role;
        }
      });
      const button = el("button", account.is_active ? "outline-button" : "secure-reactivate", account.is_active ? "Deactivate" : "Reactivate");
      button.type = "button"; button.dataset.userId = account.id; button.disabled = account.id === user.id;
      row.append(labels, roleSelect, button); host.append(row);
    });
  }

  async function enterWorkspace(account) {
    user = account;
    if (user.must_change_password) { showPasswordChange(); return; }
    app.hidden = false; gate.hidden = true; renderIdentity();
    const canSimulate = ["admin", "investigator"].includes(user.role);
    const scenarioForm = document.getElementById("scenario-form");
    if (scenarioForm) scenarioForm.hidden = !canSimulate;
    const comparison = document.getElementById("comparison");
    if (comparison) comparison.hidden = !canSimulate;
    const comparisonLink = document.querySelector('.nav-link[href="#comparison"]');
    if (comparisonLink) comparisonLink.hidden = !canSimulate;
    casesPanel = buildCasesPanel();
    main.insertBefore(casesPanel, document.querySelector(".disclaimer"));
    if (user.role === "admin") {
      adminPanel = buildAdminPanel(); casesPanel.after(adminPanel);
      await refreshUsers();
    }
    const sidebar = document.querySelector(".sidebar");
    if (sidebar && !sidebar.querySelector("#cases-link")) {
      const link = el("button", "nav-link", "Investigation cases");
      link.id = "cases-link"; link.type = "button";
      link.addEventListener("click", () => casesPanel.scrollIntoView({ behavior: "smooth", block: "start" }));
      const first = sidebar.querySelector(".nav-link");
      first.parentElement.insertBefore(link, first.nextSibling);
    }
    await refreshCases();
  }

  async function init() {
    app.hidden = true;
    try {
      const session = await api("/api/auth/session");
      if (session.authenticated) await enterWorkspace(session.user);
      else showLogin("");
    } catch (_) { showLogin("HECS could not validate the session. Check the service and database."); }
  }
  init();
})();
