/* Shared page controller. Native navigation/forms work before this file loads. */
(() => {
  "use strict";
  const id = (name) => document.getElementById(name);
  const text = (node, value) => {
    // Only leaf labels can be text destinations. Never erase a page or form.
    if (!node) return;
    if (
      node.childElementCount ||
      ["BODY", "MAIN", "FORM", "HTML"].includes(node.tagName)
    )
      throw new Error("Invalid text destination");
    if (node.textContent !== String(value ?? ""))
      node.textContent = String(value ?? "");
  };
  const notice = (name, value) => {
    const node = id(name);
    if (node) {
      node.hidden = !value;
      text(node, value);
      if (name === "networkError") globalThis.RedHealth?.attention();
    }
  };
  const currency = (value) =>
    new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: "USD",
    }).format(Number(value) || 0);
  const eastern = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York",
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZoneName: "short",
  });
  const date = (value) =>
    value
      ? eastern.format(new Date(value * 1000))
      : "Waiting for first source update";
  document.documentElement.classList.add("js");
  let toastTimer;
  function toast(message) {
    notice("toast", message);
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => notice("toast", ""), 4000);
  }
  document.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-copy]");
    if (!button) return;
    try {
      await navigator.clipboard.writeText(button.dataset.copy);
      toast("Username copied.");
    } catch {
      toast("Select and copy the username manually.");
    }
  });
  let dirty = false;
  const dirtyForms = new Set();
  const pendingReviews = new Set();
  const draftStates = new WeakMap();
  const updateDraftLabel = () => {
    dirty = dirtyForms.size > 0;
    text(id("saveLabel"), pendingReviews.size
      ? "Confirmation required — not published"
      : dirty ? "Unsaved changes" : "All changes saved");
  };
  document.querySelectorAll("[data-dirty]").forEach((form) => {
    // Files need their own signature; URLSearchParams reduces every File to
    // the same string and would miss a changed avatar selection.
    const signature = () =>
      JSON.stringify(
        [...new FormData(form)].map(([key, value]) => [
          key,
          typeof value === "string"
            ? value
            : [value.name, value.size, value.lastModified],
        ]),
      );
    let initial = signature();
    if (form.dataset.pendingReview === "true") pendingReviews.add(form);
    const update = () => {
      if (pendingReviews.has(form) || signature() !== initial) dirtyForms.add(form);
      else dirtyForms.delete(form);
      updateDraftLabel();
    };
    form.addEventListener("input", update);
    form.addEventListener("change", update);
    form.addEventListener("reset", () => setTimeout(update, 0));
    draftStates.set(form, {
      saved: () => { pendingReviews.delete(form); initial = signature(); update(); },
      discard: () => {
        // This explicit navigation abandons only this form's draft. Keep any
        // other form's unsaved-change warning active.
        dirtyForms.delete(form);
        dirty = dirtyForms.size > 0;
      },
    });
    if (pendingReviews.has(form)) update();
    form.addEventListener("submit", (event) => {
      queueMicrotask(() => {
        if (!event.defaultPrevented) {
          dirtyForms.delete(form);
          dirty = dirtyForms.size > 0;
        }
      });
    });
  });
  document.addEventListener("admin:saved", (event) => {
    const state = draftStates.get(event.detail.form);
    if (state) state.saved();
  });
  document.addEventListener("click", (event) => {
    const link = event.target.closest("[data-discard-draft]");
    if (!link || event.defaultPrevented || event.button !== 0 ||
        event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const form = link.closest("form");
    if (form) draftStates.get(form)?.discard();
  });
  globalThis.RedAdminDrafts = {
    hasOtherDrafts: form => [...dirtyForms].some(item => item !== form),
    isDirty: form => dirtyForms.has(form),
  };
  window.addEventListener("beforeunload", (event) => {
    if (dirty) {
      event.preventDefault();
      event.returnValue = "";
    }
  });
  document.querySelectorAll("[data-confirm]").forEach((form) =>
    form.addEventListener("submit", (event) => {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    }),
  );
  id("raceForm")?.addEventListener("input", () => {
    const sum = [...id("raceForm").querySelectorAll('[name^="prize_"]')].reduce(
      (n, input) => n + Number(input.value.replace(/[$,\s]/g, "")),
      0,
    );
    text(
      id("prizeTotal"),
      Number.isFinite(sum) ? currency(sum) + " total" : "Review prize amounts",
    );
  });
  // The date picker stores Eastern local wall time. Server validation handles
  // nonexistent/ambiguous DST times; a shortcut never silently publishes a race.
  function easternInput(stamp) {
    const parts = new Intl.DateTimeFormat("en-US", {
      timeZone: "America/New_York",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
    }).formatToParts(new Date(stamp));
    const v = Object.fromEntries(parts.map((p) => [p.type, p.value]));
    return `${v.year}-${v.month}-${v.day}T${v.hour}:${v.minute}`;
  }
  function daysAfter(value, days) {
    const d = new Date(value + "Z");
    d.setUTCDate(d.getUTCDate() + days);
    return d.toISOString().slice(0, 16);
  }
  id("startNow")?.addEventListener("click", () => {
    id("f-start_et").value = easternInput(Date.now());
    id("f-end_et").value = daysAfter(id("f-start_et").value, 7);
    id("f-start_et").dispatchEvent(new Event("input", { bubbles: true }));
  });
  id("shuffleResetWeek")?.addEventListener("click", async () => {
    const button=id("shuffleResetWeek"),start=id("f-start_et"),end=id("f-end_et");
    if(!button||!start||!end||button.disabled)return;
    const requestedDates = [start.value, end.value];
    button.disabled=true;
    const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),15000);
    try {
      const response=await fetch('/admin/schedule-defaults',{credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'},signal:controller.signal});
      if(!response.ok)throw Error('The current week could not be confirmed. Your dates are unchanged.');
      const value=await response.json();
      if(!value.shuffle?.start_input||!value.shuffle?.end_input)throw Error('The server did not return the current week. Your dates are unchanged.');
      if (start.value !== requestedDates[0] || end.value !== requestedDates[1]) {
        toast('Your newer date edits were kept. Select the current week again if you want to replace them.');
        return;
      }
      start.value=value.shuffle.start_input;end.value=value.shuffle.end_input;
      start.dispatchEvent(new Event('input',{bubbles:true}));
      end.dispatchEvent(new Event('input',{bubbles:true}));
      toast('Current Tuesday 6 PM Eastern week selected. Review and save to publish.');
    } catch(error) { toast(error.name==='AbortError'?'Current-week request timed out. Your dates are unchanged.':error.message); }
    finally { clearTimeout(timeout);button.disabled=false; }
  });
    id("nextRace")?.addEventListener("click", () => {
    const start = id("f-start_et"),
      end = id("f-end_et");
    const savedDuration = new Date(end.value + 'Z') - new Date(start.value + 'Z');
    const duration = Number.isFinite(savedDuration) && savedDuration > 0 ? savedDuration : 7 * 86400000;
    start.value = end.value || easternInput(Date.now());
    // Preserve Eastern wall-time duration, including custom partial days.
    end.value = new Date(new Date(start.value + 'Z').getTime() + duration).toISOString().slice(0,16);
    start.dispatchEvent(new Event("input", { bubbles: true }));
    toast("Draft prepared. Review the dates before saving.");
  });

  if (!document.body.dataset.feed) return;
  const isAdmin = document.body.dataset.page === "admin";
  let site = {},
    offset = 0,
    sourceAt = 0,
    clockWindowKey = "",
    jobs = {},
    busy = false,
    timer,
    next = 0,
    urgentUntil = 0;
  let pollAgain = false,
    lastWork = "",
    receipt = null;
  let publicCache = null,
    publicETag = "",
    lastProviderFailure = "";
  let participantVersion = "",
    redVersion = "",
    historyVersion = "";
  try {
    const boot = JSON.parse(document.body.dataset.bootstrap);
    site = boot.site;
    offset = boot.server_time * 1000 - Date.now();
  } catch {}
  function clock() {
    if (document.hidden) return;
    const now = (Date.now() + offset) / 1000;
    const view = globalThis.RedRaceClock.calculate(site, now);
    const state = view.phase;
    const badge = id("raceBadge");
    text(badge, state.charAt(0).toUpperCase() + state.slice(1));
    if (badge && badge.className !== "badge state-" + state) badge.className = "badge state-" + state;
    const countdown = id("countdown");
    if (countdown?.hasAttribute("data-race-clock")) globalThis.RedRaceClock.render(countdown, site, now);
    else text(countdown, view.text);
    text(id("clockLabel"), view.label);
    const periodKey = String(site.start_time) + ':' + String(site.end_time);
    if (periodKey !== clockWindowKey) {
      text(id("raceWindow"), site.start_time
        ? date(site.start_time) + " → " + date(site.end_time)
        : "Choose the race dates in Race settings.");
      clockWindowKey = periodKey;
    }
    if (id("endedNotice")) id("endedNotice").hidden = state !== "ended";
    if (!isAdmin) document.dispatchEvent(new CustomEvent('race:tick', {detail: {now}}));
    for (const [name, job] of Object.entries(jobs)) {
      const remaining = Math.max(0, Math.ceil(job.next_check - now));
      text(
        id(name + "Freshness"),
        `Last successful check: ${date(job.last_success)} · Content last changed: ${job.changed_at ? date(job.changed_at) : "No recorded change yet"}`,
      );
      text(
        id(name + "Timing"),
        job.state === "checking"
          ? "Checking now…"
          : `${job.duration_ms || 0} ms · ${job.next_check ? "Next check in " + remaining + "s" : "Check queued"} · Last success: ${date(job.last_success)}`,
      );
    }
  }
  function filterRed() {
    const q = (id("redSearch")?.value || "").trim().toLowerCase();
    id("redBody")
      ?.querySelectorAll("[data-red-name]")
      .forEach(
        (row) => (row.hidden = !row.dataset.redName.toLowerCase().includes(q)),
      );
  }
  id("redSearch")?.addEventListener("input", filterRed);
  function checkingSoon(job) {
    const pending =
      job.pending || job.requested > job.completed || job.state === "queued";
    return (
      job.state === "checking" ||
      (pending &&
        (!job.next_check || job.next_check <= (Date.now() + offset) / 1000 + 3))
    );
  }
  function progress(value) {
    for (const name of ["shuffle", "kick"]) {
      const job = jobs[name] || {},
        pending =
          job.pending ||
          job.requested > job.completed ||
          job.state === "queued";
      let message = "Automatic check is starting.";
      if (job.state === "checking")
        message = job.pending
          ? "Checking now; your follow-up refresh is queued."
          : "Checking the provider now…";
      else if (pending) {
        message =
          job.next_check > (Date.now() + offset) / 1000 + 3
            ? "Queued. Retry scheduled for " + date(job.next_check) + "."
            : "Refresh queued; waiting for the worker.";
        if (job.error)
          message +=
            " Last check" +
            (job.http_status ? " (HTTP " + job.http_status + ")" : "") +
            ": " +
            job.error;
      } else if (job.error)
        message =
          "Check failed" +
          (job.http_status ? " (HTTP " + job.http_status + ")" : "") +
          ": " +
          job.error;
      else if (
        name === "shuffle" &&
        ["updated", "unchanged"].includes(job.result)
      )
        message =
          (job.result === "updated" ? "Published " : "Confirmed ") +
          (value.count || 0) +
          " qualifying players. Last check: " +
          date(job.completed_at) +
          ".";
      else if (name === "shuffle" && job.result === "empty")
        message =
          value.leaderboard_message ||
          "Check completed; no qualifying wagers were returned.";
      else if (["upcoming", "unconfigured"].includes(job.result))
        message =
          value.leaderboard_message ||
          "Waiting for the configured race to start.";
      else if (job.result === "superseded")
        message =
          "The old settings were superseded; a check for the current settings is queued.";
      else if (job.result === "shared")
        message = "Another app instance is checking this provider.";
      else if (name === "kick" && ["live", "offline"].includes(job.result))
        message =
          "Confirmed " +
          job.result +
          " on Kick. Last check: " +
          date(job.completed_at) +
          ".";
      text(id(name + "Progress"), message);
      const summary = job.error
        ? "Needs attention"
        : job.state === "checking"
          ? "Checking now"
          : pending
            ? "Queued"
            : name === "kick" && ["live", "offline"].includes(job.result)
              ? job.result === "live"
                ? "Live"
                : "Offline"
              : job.result === "waiting"
                ? "Waiting for data"
                : job.result === "upcoming"
                  ? "Race upcoming"
                  : job.result === "unconfigured"
                    ? "Set race dates"
                    : "Up to date";
      text(
        id(name + "Summary"),
        `${name === "shuffle" ? "Shuffle" : "Kick"} · ${summary}`,
      );
      id(name + "Summary")?.classList.toggle("has-error", Boolean(job.error));
    }
    const failure = JSON.stringify(
      Object.entries(jobs)
        .filter(([, job]) => job.error)
        .map(([name, job]) => [name, job.error, job.http_status]),
    );
    if (
      failure !== "[]" &&
      failure !== lastProviderFailure &&
      id("connectionDetails")
    )
      id("connectionDetails").open = true;
    lastProviderFailure = failure;
    text(
      id("publishedWindow"),
      "Published window: " +
        date(site.start_time) +
        " → " +
        date(site.end_time),
    );
    const work = JSON.stringify([
      value.runtime_id,
      ...Object.values(jobs).map((job) => [job.requested, job.runs, job.state]),
    ]);
    if (work !== lastWork && Object.values(jobs).some(checkingSoon))
      urgentUntil = Date.now() + 90000;
    lastWork = work;
    if (receipt && value.runtime_id) {
      if (receipt.runtime_id !== value.runtime_id) {
        receipt = null;
        toast("The backend restarted. Current update progress is shown below.");
      } else if (
        Object.entries(receipt.requests).every(
          ([name, target]) => jobs[name]?.completed >= target,
        )
      ) {
        const failed = Object.keys(receipt.requests).some(
          (name) => jobs[name]?.error,
        );
        toast(
          failed
            ? "Refresh finished with a provider error. See update progress below."
            : "Refresh finished. See the update result below.",
        );
        receipt = null;
      }
    }
  }
  function cell(value, className = "") {
    const td = document.createElement("td");
    td.textContent = String(value ?? "—");
    td.className = className;
    return td;
  }
  function updateTable(body, rows, red = false) {
    if (!body) return;
    const positions = red ? 0 : Math.min(15, Math.max(0, Math.floor(Number(body.dataset.positions) || 0)));
    const encoded = JSON.stringify([positions, rows]);
    if (encoded === (red ? redVersion : participantVersion)) return;
    if (red) redVersion = encoded;
    else participantVersion = encoded;
    const scroll = body.closest(".table-scroll"),
      top = scroll?.scrollTop,
      left = scroll?.scrollLeft;
    const focused = document.activeElement,
      focusRow = focused?.closest("tr"),
      focusName = focusRow?.dataset.player || focusRow?.dataset.redName;
    const focusCopy = focused?.hasAttribute("data-copy");
    const fragment = document.createDocumentFragment();
    rows.forEach((r, index) => {
      const tr = document.createElement("tr");
      tr.dataset[red ? "redName" : "player"] = r.username;
      tr.append(cell(red ? index + 1 : r.rank, "rank"));
      const name = cell("");
      const strong = document.createElement("strong");
      strong.textContent = r.username;
      name.append(strong);
      const copy = document.createElement("button");
      copy.type = "button";
      copy.className = "copy-button";
      copy.dataset.copy = r.username;
      copy.textContent = "Copy name";
      copy.setAttribute("aria-label", "Copy " + r.username);
      name.append(copy);
      if (!red && r.source === "override") {
        const label = document.createElement("span");
        label.className = "tag";
        label.textContent = "Adjusted";
        name.append(label);
      }
      tr.append(name, cell(red ? r.weighted : r.wager, "number accent"));
      if (!red) tr.append(cell(r.original_weighted_str, "number"));
      tr.append(cell(red ? r.raw : r.raw_wager_str, "number"));
      if (!red) {
        const action = cell(""),
          link = document.createElement("a");
        link.href =
          "/admin?tab=players&edit=" +
          encodeURIComponent(r.username) +
          "#override";
        link.className = "text-link";
        link.textContent = "Edit";
        action.append(link);
        tr.append(action);
      }
      fragment.append(tr);
    });
    // Slots describe unfilled places, never players or recorded wager totals.
    // Keep these display-only rows out of the API, exports, and edit controls.
    if (positions) {
      const occupied = new Set(rows.map(row => Number(row.rank)));
      for (let position = 1; position <= positions; position++) {
        if (occupied.has(position)) continue;
        const tr = document.createElement("tr");
        tr.dataset.openPosition = String(position);
        const name = cell("", "muted");
        const label = document.createElement("strong");
        label.textContent = "Open position";
        name.append(label);
        tr.append(
          cell(String(position).padStart(2, "0"), "rank"),
          name,
          cell("—", "number muted"),
          cell("—", "number muted"),
          cell("—", "number muted"),
          cell("—", "muted"),
        );
        fragment.append(tr);
      }
    }
    if (!rows.length && !positions) {
      const tr = document.createElement("tr"),
        td = cell(
          red
            ? "No confirmed Code Red wagerers for this window."
            : "No matching qualifying wagers.",
          "empty",
        );
      td.colSpan = red ? 4 : 6;
      tr.append(td);
      fragment.append(tr);
    }
    body.replaceChildren(fragment);
    if (scroll) {
      scroll.scrollTop = top;
      scroll.scrollLeft = left;
    }
    if (focusName)
      [...body.rows]
        .find(
          (row) => (row.dataset.player || row.dataset.redName) === focusName,
        )
        ?.querySelector(focusCopy ? "button" : "a")
        ?.focus({ preventScroll: true });
    if (red) filterRed();
  }
  function updateProviderSummaries(value) {
    const shuffle = value.jobs?.shuffle || {}, freshness = value.freshness || {};
    const empire = value.empiredrop || {}, period = empire.schedule || {};
    const labels = {
      'shuffle-status': shuffle.error ? 'Needs attention' : shuffle.checking ? 'Checking provider' : freshness.label || 'Awaiting a confirmed update',
      'shuffle-detail': freshness.warning || 'Checks run every 90 seconds',
      'shuffle-success': shuffle.last_success ? date(shuffle.last_success) : 'No confirmed update yet',
      'shuffle-attempt': 'Last attempt: ' + (shuffle.attempt_at ? date(shuffle.attempt_at) : 'Not attempted'),
      'shuffle-count': value.count ?? 0,
      'shuffle-filled': Math.min(15, value.diagnostics?.loaded_players ?? value.count ?? 0),
      'shuffle-source-count': value.diagnostics?.received ?? 0,
      'shuffle-pool': value.site?.total_prize || 'Not announced',
      'shuffle-window': [value.site?.start_et, value.site?.end_et].filter(Boolean).join(' → '),
      'shuffle-error': shuffle.error || '',
      'storage-state': value.health?.ready ? 'Available' : 'Needs attention',
    };
    if (typeof value.shuffle_weekly === 'boolean') labels['shuffle-mode'] = 'MANUAL DATES';
    if (empire.schedule) Object.assign(labels, {
      'empire-mode': period.mode === 'monthly' ? 'MONTHLY RACE' : 'SELECTED RACE',
      'empire-status': empire.label || 'Awaiting a confirmed update',
      'empire-pool': empire.prize_pool?.announced && empire.prize_pool.currency === 'USD' ? empire.prize_pool.formatted : 'Not announced',
      'empire-count': Array.isArray(empire.rows) ? empire.rows.length : 0,
      'empire-capacity': 'Up to ' + (empire.rows_limit || empire.provider_race?.provider_rows_limit || 10) + ' leaderboard positions',
      'empire-window': [period.start_et, period.end_et].filter(Boolean).join(' → '),
      'empire-success': empire.updated_at ? date(empire.updated_at) : 'No confirmed update yet',
    });
    document.querySelectorAll('[data-provider-summary]').forEach(node => {
      const key = node.dataset.providerSummary;
      if (Object.hasOwn(labels, key)) text(node, labels[key]);
      if (key === 'shuffle-error') node.hidden = !shuffle.error;
    });
  }
  function apply(value, began) {
    if (!value.site || !value.freshness || !Number.isFinite(value.server_time))
      throw new Error("The update response is incomplete.");
    site = value.site;
    offset = value.server_time * 1000 - (began + Date.now()) / 2;
    sourceAt = value.freshness.updated_at;
    text(id("raceTitle"), "RedHunllef Wager Race");
    text(id("raceDescription"), site.race_description);
    text(id("sponsorName"), site.sponsor_name);
    text(id("poolTotal"), site.total_prize);
    text(id("playerCount"), value.count);
    text(id("dataState"), value.freshness.label);
    text(id("sourceTime"), sourceAt ? "Last verified: " + date(sourceAt) : "No verified update yet");
    notice("leaderboardMessage", !isAdmin && value.freshness.warning ? "" : value.leaderboard_message || "");
    notice(
      "sourceWarning",
      [value.freshness.warning, isAdmin ? value.freshness.error : ""]
        .filter(Boolean)
        .join(" "),
    );
    document
      .querySelectorAll("[data-site-text]")
      .forEach((node) => text(node, node.dataset.siteText === "site_name" ? "RedHunllef Wager Race" : site[node.dataset.siteText]));
    document.querySelectorAll("[data-site-link]").forEach((a) => {
      const href = site[a.dataset.siteLink];
      a.hidden = !href;
      if (href && /^https?:\/\//.test(href)) a.href = href;
    });
    for (const name of ["sponsorLink", "shuffleJoinLink"]) {
      if (id(name) && /^https?:\/\//.test(site.sponsor_url)) id(name).href = site.sponsor_url;
    }
    if (isAdmin) {
      jobs = value.jobs || {};
      updateProviderSummaries(value);
      if (value.health) globalThis.RedHealth?.render(value.health);
      if (value.checkpoint && id("recoveryReminder")) {
        id("recoveryReminder").hidden = !value.checkpoint.changes;
        text(id("recoveryReminderDetail"), value.checkpoint.details);
      }
      if (value.checkpoint) {
        text(id("checkpointLabel"), value.checkpoint.label);
        text(id("checkpointDetails"), value.checkpoint.details);
        text(
          id("checkpointTime"),
          value.checkpoint.generated_at
            ? "Last export generated: " + date(value.checkpoint.generated_at)
            : "No export generated yet.",
        );
        id("checkpointLabel")?.classList.toggle(
          "accent",
          value.checkpoint.changes,
        );
      }
      progress(value);
      const historyDiagnostics = id("historyDiagnostics");
      const historyKey = JSON.stringify(value.history?.weeks || []);
      if (
        historyDiagnostics &&
        value.history?.weeks &&
        historyKey !== historyVersion
      ) {
        historyVersion = historyKey;
        historyDiagnostics.replaceChildren(
          ...value.history.weeks.map((week) => {
            const article = document.createElement("article");
            for (const [tag, content] of [
              ["strong", week.label],
              [
                "p",
                (week.message || "Results confirmed.") +
                  (week.http_status ? ` HTTP ${week.http_status}.` : ""),
              ],
              [
                "small",
                `Last result: ${date(week.updated_at)}` +
                  (week.retry_at ? ` · Retry: ${date(week.retry_at)}` : ""),
              ],
            ]) {
              const node = document.createElement(tag);
              node.textContent = content;
              article.append(node);
            }
            return article;
          }),
        );
      }
      updateTable(id("participantsBody"), value.participants || []);
      if (id("codeRed")?.open && value.red)
        updateTable(id("redBody"), value.red, true);
      text(id("redCount"), Math.min(100, value.red_total || 0) + " / 100");
      text(
        id("redMembership"),
        (value.diagnostics?.missing_campaign || 0) +
          " source rows have no campaign metadata; membership cannot be verified for those rows.",
      );
      for (const name of ["shuffle", "kick"])
        text(
          id(name + "Message"),
          jobs[name]?.error ||
            (name === "shuffle"
              ? value.freshness.label
              : value.stream?.available
                ? value.stream.live
                  ? "Live on Kick"
                  : "Kick offline"
                : "Kick status unavailable"),
        );
      const stream = value.stream || {};
      text(
        id("streamDetail"),
        stream.available && stream.live
          ? [
              stream.title,
              stream.viewers
                ? stream.viewers.toLocaleString() + " watching"
                : "Viewer count unavailable",
            ]
              .filter(Boolean)
              .join(" · ")
          : "",
      );
      document
        .querySelectorAll("[data-diagnostic]")
        .forEach((node) =>
          text(node, value.diagnostics?.[node.dataset.diagnostic]),
        );
      text(
        id("browserCheck"),
        "Dashboard synced " +
          date(value.server_time) +
          " · live auto-sync active (10s)",
      );
    } else {
      const rows = new Map((value.rows || []).map((row) => [row.rank, row]));
      document.querySelectorAll("[data-rank]").forEach((node) => {
        const n = Number(node.dataset.rank),
          row = rows.get(n);
        text(
          node.querySelector("[data-name]"),
          row?.username || "Open position",
        );
        text(node.querySelector("[data-wager]"), row?.wager || "—");
        text(node.querySelector("[data-prize]"), currency(site.prizes[n]));
      });
      document.dispatchEvent(new CustomEvent('shuffle:update',{detail:{rows:value.rows||[],server_time:value.server_time}}));
      if (id('shuffleNext')) id('shuffleNext').textContent = value.shuffle_next_check ? 'Next check: '+date(value.shuffle_next_check) : 'Provider check queued';
      if (value.empiredrop)
        document.dispatchEvent(new CustomEvent('empiredrop:update', { detail: {...value.empiredrop, shuffle_site: value.site, server_time: value.server_time} }));
      text(
        id("streamStatus"),
        !value.stream?.available
          ? "Kick status unavailable"
          : value.stream.live
            ? "● Live on Kick"
            : "Kick offline",
      );
      document.dispatchEvent(new CustomEvent('public:sync', { detail: value }));
    }
    clock();
  }
  async function getJSON(url, options = {}) {
    const controller = new AbortController(),
      timeout = setTimeout(() => controller.abort(), 10000);
    try {
      const conditional =
        !isAdmin &&
        !options.method &&
        new URL(url, location.origin).pathname === "/public-state";
      const headers = { Accept: "application/json", ...options.headers };
      if (conditional && publicETag) headers["If-None-Match"] = publicETag;
      const response = await fetch(url, {
        ...options,
        credentials: "same-origin",
        cache: "no-store",
        signal: controller.signal,
        headers,
      });
      const clockHeader = response.headers?.get("X-Server-Time");
      const currentTime =
        clockHeader && Number.isFinite(Number(clockHeader))
          ? Number(clockHeader)
          : null;
      if (conditional && response.status === 304) {
        if (!publicCache)
          throw new Error("The cached update is unavailable. Reload the page.");
        return {
          ...publicCache,
          server_time: currentTime ?? Date.now() / 1000,
        };
      }
      if (isAdmin && [401, 403].includes(response.status)) {
        document.dispatchEvent(new Event("admin:expired"));
        throw new Error(
          "Your session expired. Sign in again to resume updates.",
        );
      }
      if (
        response.redirected &&
        response.url &&
        new URL(response.url, location.origin).pathname === "/admin/login"
      ) {
        throw new Error(
          "Your session expired. Sign in again to resume updates.",
        );
      }
      if (!response.headers.get("content-type")?.includes("application/json")) {
        const hint =
          response.status === 404
            ? "The update endpoint was not found. Reload the page after installing the complete update."
            : response.status >= 500
              ? "Check the backend runtime logs. Previous results are retained."
              : "Reload the page and sign in again if needed.";
        // Never render an HTML error/proxy page into the dashboard.
        throw new Error(
          `Expected JSON but received a non-JSON response (HTTP ${response.status}). ${hint}`,
        );
      }
      let value;
      try {
        value = await response.json();
      } catch {
        throw new Error(
          `The server returned invalid JSON (HTTP ${response.status}). Check the runtime logs.`,
        );
      }
      if (!response.ok)
        throw new Error(
          `${value?.error || "The server could not complete this request."} (HTTP ${response.status})` +
            (response.status >= 500 && value?.request_id
              ? ` Reference: ${value.request_id}.`
              : ""),
        );
      if (conditional) {
        publicCache = value;
        publicETag = response.headers.get("ETag") || "";
        value = {
          ...value,
          server_time: currentTime ?? value.server_time ?? Date.now() / 1000,
        };
      }
      return value;
    } finally {
      clearTimeout(timeout);
    }
  }
  async function poll() {
    if (document.hidden) return;
    if (busy) {
      pollAgain = true;
      return;
    }
    busy = true;
    clearTimeout(timer);
    const began = Date.now();
    try {
      const url = new URL(document.body.dataset.feed, location.origin);
      if (isAdmin) {
        for (const [key, value] of new URLSearchParams(location.search))
          url.searchParams.set(key, value);
        url.searchParams.set(
          "tab",
          document.body.dataset.adminTab ||
            url.searchParams.get("tab") ||
            "overview",
        );
        // Rankings already have a five-second conditional feed. Do not send
        // the same private lists again in the slower provider-status response.
        if (id("codeRed")?.open) url.searchParams.set("code_red", "1");
      }
      const result = await getJSON(url);
      apply(result, began);
      notice("networkError", "");
      if (
        result.release &&
        document.body.dataset.release &&
        result.release !== document.body.dataset.release
      )
        notice(
          "networkError",
          "A newer version was deployed. Save your draft, then reload.",
        );
    } catch (error) {
      notice(
        "networkError",
        error.name === "AbortError"
          ? "Dashboard request timed out. Previous results are retained; updates will retry."
          : isAdmin
            ? error.message
            : "Connection delayed. Saved standings remain visible; retrying automatically.",
      );
    } finally {
      busy = false;
      const baseMs = isAdmin ? 10000 : 12000;
      const coldOrDelayed = !isAdmin && (
        !sourceAt ||
        (publicCache?.freshness?.state && publicCache.freshness.state !== "current")
      );
      const adminWorking = isAdmin && (
        Object.values(jobs).some(checkingSoon) ||
        (!sourceAt && site?.race_state === "active")
      );
      const targetMs = (isAdmin && (adminWorking || Date.now() < urgentUntil))
        ? 2000
        : coldOrDelayed
          ? 3000
          : baseMs;
      next = Date.now() + targetMs;
      const delay = pollAgain ? 50 : Math.max(250, next - Date.now());
      pollAgain = false;
      if (!document.hidden) timer = setTimeout(poll, delay);
    }
  }
  document.querySelectorAll("[data-refresh]").forEach((form) =>
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const button = form.querySelector("button");
      if (button.disabled) return;
      button.disabled = true;
      try {
        // A hidden input named "action" shadows form.action in real browsers.
        // Read the HTML attribute so every refresh reaches the backend route.
        const value = await getJSON(form.getAttribute("action"), {
          method: "POST",
          body: new FormData(form),
        });
        receipt = value.requests
          ? { runtime_id: value.runtime_id, requests: value.requests }
          : null;
        jobs = value.jobs || jobs;
        toast(value.message);
        urgentUntil = Date.now() + 90000;
        next = 0;
        await poll();
      } catch (error) {
        toast(error.message);
      } finally {
        button.disabled = false;
      }
    }),
  );
  document
    .querySelectorAll("[data-recovery-download]")
    .forEach((link) =>
      link.addEventListener("click", () => setTimeout(() => void poll(), 1000)),
    );
  id("codeRed")?.addEventListener("toggle", () => {
    if (id("codeRed").open) {
      next = 0;
      poll();
    }
  });
  document.addEventListener("visibilitychange", () => {
    clearTimeout(timer);
    if (!document.hidden) {
      next = 0;
      poll();
    }
  });
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) {
      next = 0;
      poll();
    }
  });
  document.addEventListener("redhunllef:sync-now", () => {
    next = 0;
    poll();
  });
  clock();
  setInterval(clock, 1000);
  poll();
})();
