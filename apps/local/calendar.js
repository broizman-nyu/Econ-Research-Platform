"use strict";

const $ = (id) => document.getElementById(id);

let events = [];
let dataCatalog = [];
let viewMonth = null;
const selectedSeries = new Set();

function updateSelected() {
  $("selectedCount").textContent = `${selectedSeries.size} indicator${selectedSeries.size === 1 ? "" : "s"} selected`;
  $("compareReleases").href =
    selectedSeries.size > 0
      ? "/release-data.html?series=" + encodeURIComponent([...selectedSeries].join(","))
      : "/release-data.html";
  document.querySelectorAll("[data-compare-series]").forEach((input) => {
    input.checked = selectedSeries.has(input.dataset.compareSeries);
  });
}

const monthText = (month) =>
  new Intl.DateTimeFormat("en-US", { month: "long", year: "numeric", timeZone: "UTC" }).format(
    new Date(month + "-01T00:00:00Z")
  );

function setMonth(month) {
  viewMonth = month;
  const [year, number] = month.split("-").map(Number);
  const next = new Date(Date.UTC(year, number, 1)).toISOString().slice(0, 10);
  $("from").value = month + "-01";
  $("to").value = new Date(Date.parse(next + "T00:00:00Z") - 86400000).toISOString().slice(0, 10);
  $("monthLabel").textContent = monthText(month);
  render();
}

function easternDate() {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York",
    year: "numeric",
    month: "2-digit", day: "2-digit",
  }).formatToParts(new Date());
  const part = (type) => parts.find((item) => item.type === type).value;
  return `${part("year")}-${part("month")}-${part("day")}`;
}

function moveMonth(delta) {
  const anchor = viewMonth || easternDate().slice(0, 7);
  const [year, month] = anchor.split("-").map(Number);
  setMonth(new Date(Date.UTC(year, month - 1 + delta, 1)).toISOString().slice(0, 7));
}

function eventCard(event, today) {
  const article = document.createElement("article");
  article.className = "calendar-event";

  const topBar = document.createElement("div");
  topBar.className = "row-between-center";

  const when = document.createElement("p");
  when.className = "calendar-when";
  when.textContent = `${event.date} · ${event.time ? event.time + (event.timezone ? " ET" : " (local schedule time)") : "Time not listed"}`;

  const badges = document.createElement("div");
  badges.className = "badge-row";

  const agencyBadge = document.createElement("span");
  agencyBadge.className = "badge badge-saved";
  agencyBadge.textContent = event.agency;

  const pubBadge = document.createElement("span");
  pubBadge.className = `badge ${event.publication_status === "published" ? "badge-ready" : "badge-warn"}`;
  pubBadge.textContent = event.publication_status === "published" ? "Published" : event.date < today ? "Publication unconfirmed" : "Scheduled";

  badges.append(agencyBadge, pubBadge);
  topBar.append(when, badges);

  const title = document.createElement("h2");
  title.textContent = event.name;

  const details = document.createElement("p");
  details.className = "my-4";
  details.textContent = `${event.category} · Reference Period: ${event.reference_period} · Stage: ${event.stage}`;

  const states = document.createElement("p");
  states.className = "calendar-states";
  states.textContent = `Schedule check: ${event.verification_status} (${event.source_checked_at}) · Provider status: ${
    event.provider_data_status
  }${event.data_retrieved_at ? " · Retrieved " + event.data_retrieved_at : ""}`;

  const links = document.createElement("div");
  links.className = "calendar-series";

  const source = document.createElement("a");
  source.href = event.source_url.endsWith(".ics") ? "https://www.bea.gov/news/schedule/full" : event.source_url;
  source.target = "_blank";
  source.rel = "noreferrer";
  source.textContent = event.publication_status === "published" ? "Official release ↗" : event.source_url.endsWith(".pdf") ? "Federal schedule (PDF)" : "Agency schedule ↗";
  links.append(source);

  const database = document.createElement("a");
  database.href =
    {
      BLS: "https://www.bls.gov/data/",
      Census: "https://www.census.gov/data.html",
      BEA: "https://www.bea.gov/data",
    }[event.agency] || event.source_url;
  database.target = "_blank";
  database.rel = "noreferrer";
  database.textContent = `${event.agency} data tables ↗`;
  links.append(database);

  if (event.series_ids.length) {
    links.append(document.createTextNode(" · Workbench: "));
    for (const id of event.series_ids) {
      const a = document.createElement("a");
      a.href = "/?series=" + encodeURIComponent(id);
      a.textContent = id;
      a.className = "fw-600";
      links.append(a);
    }
  }

  const dataBox = document.createElement("div");
  dataBox.className = "calendar-series";
  const mapped = event.series_ids
    .map((id) => dataCatalog.find((s) => s.id === id && s.analysis_supported))
    .filter(Boolean);

  if (mapped.length) {
    const retrieve = document.createElement("a");
    retrieve.href = "/release-data.html?series=" + encodeURIComponent(mapped.slice(0, 6).map((s) => s.id).join(","));
    retrieve.textContent = "Compare release series →";
    retrieve.className = "fw-600";
    dataBox.append(retrieve);

    for (const series of mapped) {
      const label = document.createElement("label");
      const input = document.createElement("input");
      input.type = "checkbox";
      input.dataset.compareSeries = series.id;
      input.checked = selectedSeries.has(series.id);
      input.onchange = () => {
        if (input.checked && selectedSeries.size >= 6) {
          input.checked = false;
          $("selectedCount").textContent = "Maximum 6 indicators";
          return;
        }
        if (input.checked) selectedSeries.add(series.id);
        else selectedSeries.delete(series.id);
        updateSelected();
      };
      const latest = series.latest_observation ? ` \u00b7 Local data through ${series.latest_observation}` : "";
      label.append(input, `${series.name} (${series.id})${latest}`);
      dataBox.append(label);
    }
  }

  article.append(topBar, title, details, states, links);
  if (mapped.length) {
    article.append(dataBox);
  }
  return article;
}

function render() {
  const category = $("category").value;
  const from = $("from").value;
  const to = $("to").value;
  const shown = events.filter(
    (e) => (!category || e.category === category) && (!from || e.date >= from) && (!to || e.date <= to)
  );
  $("count").textContent = `Showing ${shown.length} of ${events.length} verified U.S. statistical releases.`;
  const today = easternDate();
  $("events").replaceChildren(...shown.map((event) => eventCard(event, today)));
  if (!shown.length) {
    const p = document.createElement("p");
    p.className = "card";
    p.textContent = "No verified releases match the selected filter range.";
    $("events").append(p);
  }
}

for (const id of ["category", "from", "to"]) {
  $(id).onchange = () => {
    if (id !== "category") {
      viewMonth = null;
      $("monthLabel").textContent = "Custom range";
    }
    render();
  };
}

$("previousMonth").onclick = () => moveMonth(-1);
$("nextMonth").onclick = () => moveMonth(1);
$("thisMonth").onclick = () => setMonth(easternDate().slice(0, 7));
$("allDates").onclick = () => {
  viewMonth = null;
  $("from").value = "";
  $("to").value = "";
  $("monthLabel").textContent = "All verified dates";
  render();
};

function showStatus(payload) {
  const checks = payload.checks || [];
  const hours = payload.interval_hours;
  const mode = payload.offline ? "Offline" : payload.automatic
    ? `Automatic checks every ${hours === 1 ? "hour" : hours + " hours"} while the app is running`
    : "Automatic checks off";
  const last = checks.map((check) => check.attempted).sort().pop();
  $("scheduleStatus").textContent = mode + " · Schedule dates do not confirm publication" + (last
    ? " \u00b7 Last check " + ResearchPresentation.timestamp(last)
    : " \u00b7 Showing the bundled schedule");
  const labels = {
    current: "agency schedule checked",
    "federal fallback": "using saved details and the federal schedule for key dates",
    unavailable: "check failed, showing saved dates",
    "next year unavailable": "next year's schedule unavailable",
  };
  $("sourceStatus").textContent = checks.map(({ agency, status }) =>
    agency + " \u2014 " + (labels[status] || status)).join(" \u00b7 ");
}

let lastView;
async function refreshView() {
  try {
    const response = await fetch("/api/calendar");
    if (!response.ok) throw new Error("Release calendar unavailable.");
    const payload = await response.json();
    showStatus(payload);
    $("scope").textContent = payload.scope;
    dataCatalog = payload.series || [];
    const view = JSON.stringify([payload.events, dataCatalog, easternDate()]);
    if (view !== lastView) {
      events = payload.events;
      const category = $("category");
      const current = category.value;
      const names = [...new Set(events.map((e) => e.category))].sort();
      category.replaceChildren(new Option("All categories", ""), ...names.map((name) => new Option(name, name)));
      if (names.includes(current)) category.value = current;
      render();
      lastView = view;
    }
    $("error").hidden = true;
  } catch {
    $("error").hidden = false;
    $("error").textContent = "Could not reach the local calendar. Retrying in one minute.";
  } finally {
    // Read local SQLite changes only. Network checks run on the server's schedule.
    window.setTimeout(refreshView, 60000);
  }
}

setMonth(easternDate().slice(0, 7));
refreshView();
