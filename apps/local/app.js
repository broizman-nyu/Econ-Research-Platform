"use strict";

const $ = (id) => document.getElementById(id);
const P = ResearchPresentation;
const SNAPSHOT_PROVIDERS=['BLS','BEA','Census','NY Fed'];

let catalog = null;
let source = null;
let displayed = null;
let currentComparison = null;
let busy = false;
let activeTab = "chart";
let inspectedDate = null;
let inspectedSeries = null;
let comparisonPins = [];
let homeFrequencyEditor = null;
let singleFrequencyComparison = null;

$("selectionToggle").onclick = () => {
  const expanded = document.body.classList.toggle("controls-open");
  $("selectionToggle").setAttribute("aria-expanded", String(expanded));
};

function option(value, label) {
  const o = document.createElement("option");
  o.value = value;
  o.textContent = label;
  return o;
}

function status(text) {
  $("status").textContent = text;
}

function providerReady(providerName) {
  if (!catalog || catalog.offline) {
    return false;
  }
  const key = providerName === "FRED/ALFRED" ? "FRED" : providerName;
  const info = catalog.providers?.[key];
  return info ? Boolean(info.ready) : !catalog.offline;
}

function showDatabase(info) {
  const label = $("databaseStatus");
  if (!info?.series) return;
  const mode = info.running ? "Sync in progress" : info.automatic ? "Automatic sync on" : "Automatic sync off";
  const checked = info.checked ? ` \u00b7 Last check ${P.timestamp(info.checked)}` : "";
  const issues = info.failures ? ` \u00b7 ${info.failures} failed checks` : "";
  label.hidden = false;
  label.textContent = `SQLite \u00b7 ${info.series} series \u00b7 ${mode}${checked}${issues}`;
  if (info.retrieved !== catalog.database?.retrieved) {
    const reload = document.createElement("button");
    reload.type = "button";
    reload.className = "text-button";
    reload.textContent = "New data available. Reload series";
    reload.onclick = () => location.assign("/?series=" + encodeURIComponent($("series").value));
    label.append(" ", reload);
  }
}

function renderProviderPills() {
  showDatabase(catalog.database);
  const box = $("providerPills");
  if (!box || !catalog?.providers) {
    return;
  }
  box.replaceChildren();
  for (const [name, info] of Object.entries(catalog.providers)) {
    const badge = document.createElement("span");
    badge.className = `badge ${info.ready ? "badge-ready" : "badge-saved"}`;
    badge.textContent = info.ready ? `${name} · Live` : catalog.offline ? `${name} · Offline` : `${name} · Snapshot`;
    badge.title = info.ready
      ? `${name} live API connector ready`
      : info.key_required
        ? `Add ${name.toUpperCase()}_API_KEY in .env to enable live ${name} pulls (bundled snapshots remain active)`
        : `${name} running in offline snapshot mode`;
    box.append(badge);
  }
}

function updatePresetHighlight() {
  const currentId = $("series").value;
  document.querySelectorAll(".preset-chip[data-preset]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.preset === currentId);
  });
}

function configureHomeFrequency(entry, keep = false) {
  const previous = keep ? homeFrequencyEditor?.read() : {};
  const frequencies =
    entry.provider === "BEA" ? entry.supported_api_frequencies : [FrequencyControls.code(entry.frequency)];
  const prior = $("nativeFrequency").value;
  $("nativeFrequency").replaceChildren(...frequencies.map((f) => option(f, FrequencyControls.labels[f] || f)));
  $("nativeFrequency").value =
    keep && frequencies.includes(prior) ? prior : FrequencyControls.code(entry.frequency);
  $("nativeFrequencyControls").hidden = entry.provider !== "BEA" || frequencies.length < 2;
  $("homeFrequencyEditor").replaceChildren();
  homeFrequencyEditor = FrequencyControls.editor(
    $("homeFrequencyEditor"),
    { ...entry, frequency: FrequencyControls.labels[$("nativeFrequency").value] || entry.frequency },
    previous,
    () => dirty()
  );
  syncHomeFrequency();
}

function syncHomeFrequency() {
  const enabled = $("homeFrequencyEnabled").checked;
  $("homeFrequencyFields").hidden = !enabled;
  $("calculation").hidden = enabled;
  document.querySelector('label[for="calculation"]').hidden = enabled;
  homeFrequencyEditor?.sync();
}

function frequencyComparisonRequest() {
  return {
    result_ids: comparisonPins.map((pin) => pin.id),
    common_frequency: $("comparisonFrequency").value,
    partial_periods: $("comparisonPartialPeriods").checked,
    frequency_options: comparisonPins.map(
      (pin) =>
        pin.frequencyOptions || {
          source_frequency: FrequencyControls.code(pin.frequency),
          transformation: "level",
          axis: "primary",
        }
    ),
  };
}

function selectTab(name, focus = false) {
  activeTab = name;
  for (const key of ["chart", "data", "learn"]) {
    const selected = key === name;
    $("tab-" + key).setAttribute("aria-selected", String(selected));
    $("tab-" + key).tabIndex = selected ? 0 : -1;
    $("panel-" + key).hidden = !selected;
  }
  if (focus) {
    $("tab-" + name).focus();
  }
  if (name === "chart") {
    requestAnimationFrame(() => window.onresize?.());
  }
}

for (const name of ["chart", "data", "learn"]) {
  $("tab-" + name).onclick = () => selectTab(name);
  $("tab-" + name).onkeydown = (e) => {
    const keys = ["chart", "data", "learn"];
    let i = keys.indexOf(name);
    if (e.key === "ArrowRight") i = (i + 1) % 3;
    else if (e.key === "ArrowLeft") i = (i + 2) % 3;
    else if (e.key === "Home") i = 0;
    else if (e.key === "End") i = 2;
    else return;
    e.preventDefault();
    selectTab(keys[i], true);
  };
}

$("openFullExplanation").onclick = () => selectTab("learn", true);

function savedText(run) {
  const entry = catalog.series.find((s) => s.id === run.series_id);
  const tag = run.database ? `[SQLite ${run.frequency} \u00b7 ${run.latest}] ` : run.bundled ? "[Baseline] " : "";
  const calcLabel = entry?.calculations.find((c) => c.id === run.calculation)?.label || "Original level";
  return `${tag}${P.date(run.start)} → ${P.date(run.end)} · ${calcLabel} · Retrieved ${P.timestamp(
    run.retrieved_at?.at(-1) || run.created_at
  )}`;
}

function savedCaption() {
  const run = catalog.runs.find((r) => r.id === $("saved").value);
  $("savedLabel").textContent = run ? savedText(run) : "No local snapshot saved for this series yet.";
}

function controls(working) {
  busy = working;
  $("status").classList.toggle("busy", working);
  document.querySelectorAll("aside button, aside select, aside input, .preset-chip").forEach((el) => {
    el.disabled = working;
  });
  if (!working && catalog) {
    const entry = catalog.series.find((s) => s.id === $("series").value);
    const canFetchLive = Boolean(entry?.analysis_supported && providerReady(entry.provider));
    $("fetch").disabled = !canFetchLive;
    $("refresh").disabled = !canFetchLive || SNAPSHOT_PROVIDERS.includes(entry?.provider);
    $("apply").disabled = source ? false : !canFetchLive;
    $("apply").textContent = source ? "Apply to Loaded Snapshot" : "Analyze Live Series";
    $("open").disabled = !$("saved").value;
    $("openComparison").disabled = !$("savedComparison").value;
    $("showComparison").disabled = comparisonPins.length < 2;
    $("clearComparison").disabled = !comparisonPins.length;
    updateComparisonPins();
    syncHomeFrequency();
  }
}

function dirty() {
  if (displayed) {
    $("origin").textContent = "Parameters modified — click Apply or Fetch Live API Release to refresh";
  }
  $("error").hidden = true;
}

async function job(path, body, message) {
  if (busy) {
    throw new Error("An analysis job is already running.");
  }
  controls(true);
  $("error").hidden = true;
  status(message);
  try {
    const response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Research-Token": P.getToken() },
      body: JSON.stringify(body),
    });
    const submitted = await response.json();
    if (!response.ok) {
      throw new Error(submitted.message);
    }
    for (;;) {
      await new Promise((r) => setTimeout(r, 140));
      const res = await fetch("/api/jobs/" + submitted.job_id);
      const task = await res.json();
      if (task.status === "failed") {
        throw new Error(task.message);
      }
      if (task.status === "complete") {
        return task.result;
      }
    }
  } catch (e) {
    $("error").textContent =
      e instanceof TypeError
        ? "Local server unreachable. Ensure the application server is running."
        : e.message;
    $("error").hidden = false;
    status("Request did not complete; prior displayed results and snapshots remain intact.");
    throw e;
  } finally {
    controls(false);
  }
}

function vintageOptions(dates, saved) {
  const entry = catalog.series.find((s) => s.id === $("series").value);
  const snapshotProvider = SNAPSHOT_PROVIDERS.includes(entry?.provider);
  $("vintageControls").hidden = snapshotProvider;
  $("snapshotHint").hidden = !snapshotProvider;
  if (snapshotProvider) {
    $("vintage").replaceChildren(option("snapshot", "Agency retrieval snapshot"));
    return;
  }
  const latest = dates.at(-1);
  const previous = dates.at(-2);
  $("vintage").replaceChildren(
    option("latest", "Latest release" + (latest ? ` (${latest})` : "")),
    option("previous", "Prior vintage" + (previous ? ` (${previous})` : "")),
    ...dates
      .toReversed()
      .map((v) => option(v, `${v}${saved.includes(v) ? " · cached" : " · live query"}`))
  );
  $("vintageHint").textContent = dates.length
    ? `${dates.length} ALFRED change dates indexed (${saved.length} cached in snapshot).`
    : "Load a snapshot or query ALFRED for historical vintage dates.";
}

function savedChoices() {
  document.querySelector(".indicator-info").open = false;
  updatePresetHighlight();
  const entry = catalog.series.find((s) => s.id === $("series").value);
  if (!entry) {
    $("indicatorName").textContent = "";
    $("savedLabel").textContent = "";
    $("saved").replaceChildren();
    $("calculation").replaceChildren();
    source = null;
    controls(false);
    return;
  }

  const matchingRuns = catalog.runs.filter((r) => r.series_id === entry.id);
  $("saved").replaceChildren(
    option("", matchingRuns.length ? `Select snapshot (${matchingRuns.length} available)` : "No saved snapshots"),
    ...matchingRuns.map((r) => option(r.id, savedText(r)))
  );
  if (matchingRuns.length) {
    $("saved").value = matchingRuns[0].id;
  }

  $("calculation").replaceChildren(...entry.calculations.map((c) => option(c.id, c.label)));
  if (entry.default_calculation) {
    $("calculation").value = entry.default_calculation;
  }

  configureHomeFrequency(entry);
  $("dateHint").textContent = entry.frequency.startsWith("Weekly")
    ? "Weekly series use native week-ending dates."
    : entry.frequency.startsWith("Quarterly")
      ? "Quarterly alignment starts Jan 1, Apr 1, Jul 1, or Oct 1."
      : "Monthly alignment starts on the 1st of the month.";

  $("seriesCategory").textContent = entry.category;
  $("seriesDefinition").textContent = entry.definition + (entry.variant_note ? " " + entry.variant_note : "");
  $("capability").textContent = entry.capability;
  $("catalogMetadata").textContent = `${entry.provider}: ${entry.source_id || entry.id} · ${entry.units} · ${entry.frequency} · ${entry.seasonal_adjustment}`;
  $("catalogMethod").href = entry.methodology_url;

  const tenYearStart = `${Number(catalog.today.slice(0, 4)) - 9}-01-01`;
  const defaultStart = tenYearStart > "2017-01-01" ? tenYearStart : "2017-01-01";
  $("start").value =
    entry.default_start ||
    ((entry.minimum_reviewed_date || "") > defaultStart ? entry.minimum_reviewed_date : defaultStart);

  $("indicatorName").textContent = entry.name;
  $("series").setAttribute("aria-describedby", "indicatorName");
  savedCaption();
  source = null;
  vintageOptions([], []);
  controls(false);
}

async function openSaved(apply = true, forceCalculation = null, asOf = null) {
  const id = $("saved").value;
  if (!id && !asOf) return;
  const request = asOf ? { series_id: $("series").value, as_of: asOf } : { run_id: id };
  source = await job("/api/open", request, "Loading verified local data...");
  $("saved").value = source.run_id;
  savedCaption();
  $("start").value = source.start;
  $("end").value = source.end;
  $("calculation").value = forceCalculation || source.calculation;
  if (source.source_frequency) {
    $("nativeFrequency").value = source.source_frequency;
    configureHomeFrequency(
      catalog.series.find((s) => s.id === $("series").value),
      true
    );
  }
  vintageOptions(source.available_vintages, source.saved_vintages);
  $("vintage").value = SNAPSHOT_PROVIDERS.includes(source.provider)
    ? "snapshot"
    : source.selected_vintages.at(-1);
  controls(false);
  if (apply) {
    await analyze("saved");
  } else {
    status(`Snapshot loaded (${source.input_start} to ${source.input_end}). Click Apply to render.`);
  }
}

async function analyze(mode) {
  if (busy) return;
  if (!$("start").value || !$("end").value) {
    $("error").textContent = "Specify both start and end dates.";
    $("error").hidden = false;
    return;
  }
  const entry = catalog.series.find((s) => s.id === $("series").value);
  const result = await job(
    "/api/analyze",
    {
      mode,
      run_id: source?.run_id,
      series_id: $("series").value,
      start: $("start").value,
      end: $("end").value,
      vintage: $("vintage").value,
      calculation: $("homeFrequencyEnabled").checked ? "level" : $("calculation").value,
      ...(entry.provider === "BEA" ? { source_frequency: $("nativeFrequency").value } : {}),
    },
    mode === "fresh"
      ? `Querying official ${entry.provider} endpoint…`
      : "Loading verified local observations…"
  );

  render(result);
  catalog = await (await fetch("/api/catalog")).json();
  renderProviderPills();

  if (mode === "fresh") {
    const run = catalog.runs.find((r) => r.id === result.saved_run_id);
    if (run) {
      const matchingRuns = catalog.runs.filter((r) => r.series_id === $("series").value);
      $("saved").replaceChildren(
        option("", `Select snapshot (${matchingRuns.length} available)`),
        ...matchingRuns.map((r) => option(r.id, savedText(r)))
      );
      $("saved").value = run.id;
      source = await job("/api/open", { run_id: run.id }, "Indexing vintage metadata…");
      vintageOptions(source.available_vintages, source.saved_vintages);
      $("vintage").value = SNAPSHOT_PROVIDERS.includes(result.provider) ? "snapshot" : result.vintage;
      $("savedLabel").textContent = `Saved immutable snapshot: ${run.name}`;
      controls(false);
    }
  }

  if ($("homeFrequencyEnabled").checked) {
    const converted = await job(
      "/api/compare",
      {
        result_ids: [result.id],
        common_frequency: $("homeDisplayFrequency").value,
        partial_periods: $("homePartialPeriods").checked,
        frequency_options: [homeFrequencyEditor.read()],
      },
      "Applying frequency conversion & transformation…"
    );
    renderComparison(converted);
  }
  status(`Ready · ${result.title} (${result.series_id}) · ${result.rows.length} periods.`);
}

function updateKpiStrip(r) {
  const valid = r.rows.filter((row) => row.value !== null && Number.isFinite(row.value));
  if (!valid.length) {
    $("kpiLatest").textContent = "No data";
    $("kpiLatestPeriod").textContent = "—";
    $("kpiDelta").textContent = "—";
    $("kpiDeltaSub").textContent = "—";
    $("kpiMean").textContent = "—";
    $("kpiSd").textContent = "—";
    $("kpiRange").textContent = "—";
    $("kpiObsCount").textContent = "0 observations";
    return;
  }

  const latest = valid.at(-1);
  const prev = valid.length >= 2 ? valid.at(-2) : null;
  $("kpiLatest").textContent = `${P.number(latest.value, r)}`;
  $("kpiLatestPeriod").textContent = `${P.period(latest.observation_date, r.frequency)} · ${r.units}`;

  const deltaEl = $("kpiDelta");
  deltaEl.className = "kpi-value";
  if (prev) {
    const diff = latest.value - prev.value;
    const sign = diff > 0 ? "+" : "";
    const isRate = /percent|rate|pp/i.test(r.units);
    deltaEl.textContent = `${sign}${P.number(diff, { ...r, calculation: "change" })} ${isRate ? "pp" : ""}`.trim();
    deltaEl.classList.add(diff > 0 ? "kpi-pos" : diff < 0 ? "kpi-neg" : "");
    const pctStr =
      !isRate && prev.value > 0
        ? ` (${diff >= 0 ? "+" : ""}${(((latest.value - prev.value) / prev.value) * 100).toFixed(2)}%)`
        : "";
    $("kpiDeltaSub").textContent = `vs. ${P.period(prev.observation_date, r.frequency)}${pctStr}`;
  } else {
    deltaEl.textContent = "—";
    $("kpiDeltaSub").textContent = "Single observation";
  }

  const vals = valid.map((x) => x.value);
  const mean = vals.reduce((a, b) => a + b, 0) / vals.length;
  const sd =
    vals.length >= 2
      ? Math.sqrt(vals.reduce((acc, v) => acc + (v - mean) ** 2, 0) / (vals.length - 1))
      : null;
  $("kpiMean").textContent = P.number(mean, r);
  $("kpiSd").textContent = sd !== null ? `Sample σ = ${P.number(sd, r)}` : "Sample σ unavailable";

  const minVal = Math.min(...vals);
  const maxVal = Math.max(...vals);
  $("kpiRange").textContent = `${P.number(minVal, r)} – ${P.number(maxVal, r)}`;
  $("kpiObsCount").textContent = `${valid.length} observed (${r.rows.length - valid.length} missing)`;
}

function renderLearning(example, row) {
  const r = displayed;
  const level = r.calculation === "level";
  $("learning").hidden = false;
  $("exampleSummary").textContent = `${P.period(row.observation_date, r.frequency)} · ${P.number(
    row.value,
    r
  )} ${r.units}${r.vintage ? " · Vintage " + P.date(r.vintage) : ""}`;
  $("equation").hidden = level;
  $("arithmetic").hidden = level;
  $("equation").textContent = example?.equation || "";
  $("variables").textContent = level
    ? `Units: ${r.units}. Native published observation without derived rate transformation.`
    : example.variables;

  const inputs = level
    ? [
        {
          variable: "Published source value",
          date: row.observation_date,
          original_value: row.original_value,
          units: r.units,
        },
      ]
    : example.inputs;
  $("inputs").replaceChildren(
    ...inputs.map((x) => {
      const li = document.createElement("li");
      const rawVal =
        x.original_value === null
          ? "No saved observation"
          : [".", "-", "--", "NA", ""].includes(x.original_value)
            ? "Missing"
            : x.original_value;
      li.textContent = `${x.variable}: ${P.period(x.date, r.frequency)} (${x.date}) = ${rawVal} ${x.units}`;
      return li;
    })
  );

  $("arithmetic").textContent = level
    ? ""
    : example.substituted_arithmetic === null
      ? "Insufficient or missing input observation."
      : `${example.substituted_arithmetic} ≈ ${P.number(row.value, r)} ${r.units}`;

  $("missingReason").textContent =
    row.value !== null
      ? ""
      : level && example?.unavailable_reason
        ? example.unavailable_reason
        : level
          ? `Observation for ${P.period(row.observation_date, r.frequency)} is missing in this release. ${P.footnotes(
              row.footnotes
            )}`
          : example.unavailable_reason;

  $("rounding").textContent = P.rounding(r, row.value || 0);
  $("meaning").textContent = level ? example?.economic_meaning || r.definition.definition : example.economic_meaning;

  const assumptions =
    level && (r.details.metadata.coverage_version || ["BEA", "Census"].includes(r.provider))
      ? example.assumptions
      : level
        ? [
            `${r.seasonal_adjustment}. ${
              r.details.metadata.annual_rate_convention === "annual rate"
                ? "Expressed at a seasonally adjusted annual rate (SAAR)."
                : "Not annualized."
            }`,
            r.details.metadata.caveat ||
              "Macroeconomic releases are subject to statistical revision; exact vintage provenance is preserved.",
          ]
        : example.assumptions;

  $("assumptions").replaceChildren(
    ...assumptions.map((x) => {
      const li = document.createElement("li");
      li.textContent = x;
      return li;
    })
  );
  if (level) {
    const li = document.createElement("li");
    li.textContent = P.footnotes(row.footnotes);
    $("assumptions").append(li);
  }

  const links = example?.links || [
    { label: "Official agency methodology", url: r.methodology_url },
    { label: "Primary source series", url: r.source_url },
  ];
  $("learningLinks").replaceChildren(
    ...links.map((x) => {
      const p = document.createElement("p");
      const a = document.createElement("a");
      a.textContent = x.label + " ↗";
      a.href = x.url;
      a.target = "_blank";
      a.rel = "noreferrer";
      p.append(a);
      return p;
    })
  );

  $("learningVersion").textContent = level
    ? "Native published level; zero transformation applied."
    : `Transformation engine v${example.transformation_version} · Full precision: ${example.result_decimal ?? "missing"}`;

  $("chartCalculation").textContent = "Specification: " + r.label;
  $("chartFormula").hidden = level;
  $("chartFormula").textContent = example?.equation || "";
  $("chartMeaning").textContent = level
    ? `${r.definition.definition} (${r.units}).`
    : $("meaning").textContent.split(". ")[0] + ".";

  for (const [target, origin] of [
    ["chartExampleSummary", "exampleSummary"],
    ["chartVariables", "variables"],
    ["chartArithmetic", "arithmetic"],
    ["chartMissing", "missingReason"],
    ["chartRounding", "rounding"],
  ]) {
    $(target).textContent = $(origin).textContent;
  }
  $("chartInputs").replaceChildren(...[...$("inputs").children].map((x) => x.cloneNode(true)));
  $("chartArithmetic").hidden = level;
  $("chartMethod").href = r.methodology_url;

  const exact = row.value === null ? "Missing" : example?.result_decimal ?? row.original_value ?? String(row.value);
  $("hover").textContent += `  |  Exact: ${exact}${row.value === null ? "" : " " + r.units}`;

  const savedRun = r.origin === "saved" ? catalog.runs.find((x) => x.id === source?.run_id) : null;
  const entry = catalog.series.find((x) => x.id === r.series_id);
  const fields = [
    ["Series Title", r.title],
    ["Identifier", r.series_id],
    ["Specification", r.label],
    ["Units", r.units],
    ["Frequency", r.frequency],
    ["Seasonal Adjustment", r.seasonal_adjustment],
    ["Provenance Mode", r.origin === "fresh" ? "Live agency API retrieval" : savedRun?.database ? "Verified SQLite observations" : "Verified local snapshot replay"],
    ["Sample Window", `${P.date(r.start)} to ${P.date(r.end)}`],
    [
      "Returned Coverage",
      `${P.period(r.rows[0].observation_date, r.frequency)} to ${P.period(r.rows.at(-1).observation_date, r.frequency)}`,
    ],
    ["ALFRED Vintage", r.vintage ? P.date(r.vintage) : "Agency retrieval snapshot"],
    ["Retrieved (UTC)", r.retrieved_at.map(P.timestamp).join("; ")],
    ["Inspected Period", P.period(row.observation_date, r.frequency)],
    ["Full-Precision Value", exact],
    ["Statistical Agency", r.source_agency],
    ["Snapshot SHA-256", r.details.snapshot_id],
    ["Snapshot Source", savedRun?.name || "Fresh API retrieval"],
    [
      "Snapshot Calculation",
      savedRun ? entry?.calculations.find((x) => x.id === savedRun.calculation)?.label || savedRun.calculation : "Live",
    ],
    ["Methodology URL", r.methodology_url],
  ];

  $("metadataRows").replaceChildren(
    ...fields.map(([name, value]) => {
      const tr = document.createElement("tr");
      const th = document.createElement("th");
      const td = document.createElement("td");
      th.scope = "row";
      th.textContent = name;
      td.textContent = value ?? "Not supplied";
      tr.append(th, td);
      return tr;
    })
  );

  $("details").textContent = JSON.stringify(
    {
      series_id: r.series_id,
      retrieved_at: r.retrieved_at,
      vintage: r.vintage,
      selected_observation: row,
      learning: example || null,
      saved_run: savedRun,
      ...r.details,
    },
    null,
    2
  );
}

function render(r) {
  if (innerWidth <= 780) {
    document.body.classList.remove("controls-open");
    $("selectionToggle").setAttribute("aria-expanded", "false");
  }
  displayed = r;
  $("empty").hidden = true;
  $("comparison").hidden = true;
  $("result").hidden = false;

  $("origin").textContent =
    r.origin === "fresh"
      ? `${r.provider || "FRED/ALFRED"} · Live API Release`
      : `${r.provider || "FRED/ALFRED"} · Verified Snapshot`;
  $("title").textContent = `${r.title} (${r.series_id})`;
  $("displayedCalculation").textContent = r.label;
  $("subtitle").textContent = `${r.units} · ${r.frequency} · ${r.seasonal_adjustment} · ${r.source_agency}`;

  updateKpiStrip(r);

  $("range").textContent = `Window: ${P.date(r.start)} – ${P.date(r.end)}`;
  $("coverage").textContent = `Observed: ${P.period(r.rows[0].observation_date, r.frequency)} – ${P.period(
    r.rows.at(-1).observation_date,
    r.frequency
  )}`;
  $("vintageLabel").textContent = r.vintage ? `Vintage: ${P.date(r.vintage)}` : "Agency snapshot";
  $("retrieval").textContent = `Retrieved: ${r.retrieved_at.map(P.timestamp).join("; ")}`;

  $("explanation").textContent = r.calculation === "level" ? r.definition.definition : r.explanation;
  $("caveat").textContent =
    r.calculation === "level"
      ? "Native observations preserve published source units and seasonal adjustment."
      : r.provider === "BLS"
        ? r.details.methods.revisions
        : r.series_id === "CPIAUCSL"
          ? "Computed over seasonally adjusted CPI-U; headline media YoY headlines often cite unadjusted CPIAUCNS."
          : r.series_id === "GDPC1"
            ? "Annualized quarterly growth compounds the single-quarter pace over four quarters ((X_t / X_{t-1})^4 - 1)."
            : r.series_id === "UNRATE"
              ? "Changes in percentage rates are reported in percentage points (pp), not relative percent growth."
              : "Derived transformations operate strictly within the selected vintage without filling gaps.";

  $("methodLink").href = r.methodology_url;
  $("sourceLink").href = r.source_url;
  $("notes").textContent = r.rows.some((x) => x.value === null)
    ? `${r.rows.filter((x) => x.value === null).length} missing period(s) left blank without interpolation.`
    : "";

  $("excel").href = r.downloads.excel;
  $("csv").href = r.downloads.csv;
  $("downloadSvg").onclick = () =>
    P.downloadBlob(new Blob([r.svg], { type: "image/svg+xml" }), `${r.series_id}-${r.calculation}.svg`);
  $("downloadPng").onclick = () => P.exportSvgAsPng(r.svg, `${r.series_id}-${r.calculation}.png`);

  $("rowCount").textContent = `(${r.rows.length} periods)`;
  $("valueHeader").textContent = r.units;
  $("rows").replaceChildren(
    ...r.rows.map((row) => {
      const tr = document.createElement("tr");
      tr.dataset.date = row.observation_date;
      if (row.value === null) tr.className = "missing";
      for (const [idx, text] of [
        P.period(row.observation_date, r.frequency),
        "Audit",
        P.number(row.value, r),
        P.status(row),
      ].entries()) {
        const td = document.createElement("td");
        if (idx === 2) td.className = "num-col";
        td.textContent = text;
        tr.append(td);
      }
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = "Inspect";
      btn.setAttribute("aria-label", "Inspect " + P.period(row.observation_date, r.frequency));
      btn.setAttribute("aria-pressed", "false");
      tr.children[1].replaceChildren(btn);
      return tr;
    })
  );

  const svg = new DOMParser().parseFromString(r.svg, "image/svg+xml").documentElement;
  svg.querySelectorAll("text").forEach((t) => {
    if (t.textContent.startsWith("No computable")) t.textContent = "No calculable observations in window";
    if (Number(t.getAttribute("y")) < 145 || Number(t.getAttribute("y")) > 525) t.remove();
    else if (/^\d{4}-\d{2}$/.test(t.textContent)) t.textContent = P.period(t.textContent + "-01", "Monthly");
    else if (/^\d{4}Q[1-4]$/.test(t.textContent)) t.textContent = `${t.textContent.slice(0, 4)} ${t.textContent.slice(4)}`;
  });
  svg.setAttribute("viewBox", "0 135 1200 390");
  svg.removeAttribute("height");
  svg.setAttribute("aria-hidden", "true");
  $("chart").replaceChildren(svg);

  const grid = [...svg.querySelectorAll("line")].filter((l) => l.getAttribute("x1") !== l.getAttribute("x2"));
  const points = [...svg.querySelectorAll("circle")];
  const valid = r.rows.filter((x) => x.value !== null);
  if (points.length === valid.length && valid.length && grid.length) {
    const top = Math.min(...grid.map((l) => Number(l.getAttribute("y1"))));
    const bottom = Math.max(...grid.map((l) => Number(l.getAttribute("y1"))));
    const min = valid.reduce((a, x, i) => (x.value < valid[a].value ? i : a), 0);
    const max = valid.reduce((a, x, i) => (x.value > valid[a].value ? i : a), 0);
    const lo = valid[min].value;
    const hi = valid[max].value;
    const yl = Number(points[min].getAttribute("cy"));
    const yh = Number(points[max].getAttribute("cy"));
    const scale = hi === lo ? null : (yh - yl) / (hi - lo);
    const y = (v) => (scale === null ? yl : yl + (v - lo) * scale);
    const ticks = scale === null ? [lo] : P.ticks(lo + (bottom - yl) / scale, lo + (top - yl) / scale);
    const x1 = grid[0].getAttribute("x1");
    const x2 = grid[0].getAttribute("x2");
    grid.forEach((l) => l.remove());
    svg.querySelectorAll("text").forEach((t) => {
      if (Number(t.getAttribute("x")) < 100 && Number(t.getAttribute("y")) < 495) t.remove();
    });
    for (const value of ticks) {
      const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
      const label = document.createElementNS("http://www.w3.org/2000/svg", "text");
      for (const [k, v] of Object.entries({
        x1,
        x2,
        y1: y(value),
        y2: y(value),
        stroke: value === 0 ? "#64748b" : "#e2e8f0",
      })) {
        line.setAttribute(k, v);
      }
      label.setAttribute("x", "88");
      label.setAttribute("y", String(y(value) + 5));
      label.setAttribute("fill", "#475569");
      label.textContent = P.tickLabel(value);
      svg.append(line, label);
    }
  }

  function chartLabels() {
    const width = $("chart").clientWidth;
    if (!width) return;
    const narrow = width < 700;
    const bea = r.provider === "BEA";
    const world = narrow ? (bea ? 1410 : 1290) : 1200;
    svg.setAttribute("viewBox", narrow ? (bea ? "-210 135 1410 430" : "-90 135 1290 430") : "0 135 1200 390");
    const dates = [...svg.querySelectorAll("text")].filter((t) => Number(t.getAttribute("y")) >= 495);
    svg.querySelectorAll("text").forEach((t) => {
      t.setAttribute("font-size", String(Math.max(13, (12 * world) / width)));
      if (Number(t.getAttribute("y")) < 495 && Number(t.getAttribute("x")) < 100) {
        t.setAttribute("text-anchor", "end");
        t.setAttribute("x", "88");
      }
    });
    dates.forEach((t, i) => {
      if (!t.dataset.originalY) t.dataset.originalY = t.getAttribute("y");
      t.setAttribute("y", narrow ? "548" : t.dataset.originalY);
      t.setAttribute("text-anchor", i === 0 ? "start" : i === dates.length - 1 ? "end" : "middle");
      t.classList.toggle(
        "svg-label-hidden",
        narrow && i !== 0 && i !== dates.length - 1 && i !== Math.floor(dates.length / 2)
      );
    });
  }
  window.onresize = chartLabels;
  requestAnimationFrame(chartLabels);

  const lines = [...svg.querySelectorAll("line")].filter((l) => l.getAttribute("x1") !== l.getAttribute("x2"));
  const left = lines.length ? Number(lines[0].getAttribute("x1")) : 105;
  const right = lines.length ? Number(lines[0].getAttribute("x2")) : 1080;
  const days = r.rows.map((x) => Date.parse(x.observation_date));
  const xs = days.map((d) => left + ((d - days[0]) / Math.max(1, days.at(-1) - days[0])) * (right - left));
  const cursor = document.createElementNS("http://www.w3.org/2000/svg", "line");
  cursor.setAttribute("y1", "145");
  cursor.setAttribute("y2", "480");
  cursor.setAttribute("stroke", "#1d4ed8");
  cursor.setAttribute("stroke-width", "1.5");
  cursor.setAttribute("stroke-dasharray", "4 4");
  cursor.setAttribute("visibility", "hidden");
  svg.append(cursor);

  const examples = new Map((r.learning || []).map((x) => [x.observation_date, x]));
  $("inspectObservation").replaceChildren(
    ...r.rows.map((row) =>
      option(
        row.observation_date,
        P.period(row.observation_date, r.frequency) + (row.value === null ? " · Missing" : "")
      )
    )
  );

  let active = -1;
  function inspect(index) {
    if (active >= 0) {
      const old = $("rows").children[active];
      old?.classList.remove("selected");
      old?.querySelector("button")?.setAttribute("aria-pressed", "false");
    }
    active = Math.max(0, Math.min(r.rows.length - 1, index));
    const row = r.rows[active];
    inspectedDate = row.observation_date;
    inspectedSeries = r.series_id;
    cursor.setAttribute("x1", String(xs[active]));
    cursor.setAttribute("x2", String(xs[active]));
    cursor.setAttribute("visibility", "visible");
    $("hover").textContent = `${P.period(row.observation_date, r.frequency)}  |  ${P.number(row.value, r)} ${
      r.units
    }  |  ${P.status(row)}`;
    $("selectedValue").textContent = `${P.number(row.value, r)} ${r.units}`;
    $("rows").children[active].classList.add("selected");
    $("rows").children[active].querySelector("button").setAttribute("aria-pressed", "true");
    $("inspectObservation").value = row.observation_date;
    renderLearning(examples.get(row.observation_date), row);
  }

  $("chart").onpointermove = (e) => {
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse());
    let best = 0;
    xs.forEach((x, i) => {
      if (Math.abs(x - p.x) < Math.abs(xs[best] - p.x)) best = i;
    });
    inspect(best);
  };
  $("chart").onkeydown = (e) => {
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      e.preventDefault();
      inspect(active + (e.key === "ArrowRight" ? 1 : -1));
    }
  };
  $("inspectObservation").onchange = () =>
    inspect(r.rows.findIndex((x) => x.observation_date === $("inspectObservation").value));
  [...$("rows").children].forEach((tr, i) => {
    tr.onclick = () => inspect(i);
  });

  const previous =
    inspectedSeries === r.series_id ? r.rows.findIndex((x) => x.observation_date === inspectedDate) : -1;
  inspect(previous >= 0 ? previous : r.rows.length - 1);
  selectTab(activeTab);
}

function updateComparisonPins() {
  $("comparisonPins").replaceChildren(
    ...comparisonPins.map((pin) => {
      const item = document.createElement("li");
      const name = document.createElement("span");
      const remove = document.createElement("button");
      name.textContent = `${pin.series_id}: ${pin.title} · ${pin.label} (${pin.units})`;
      remove.type = "button";
      remove.className = "text-button";
      remove.textContent = "Remove";
      remove.disabled = busy;
      remove.onclick = () => {
        comparisonPins = comparisonPins.filter((x) => x.id !== pin.id);
        updateComparisonPins();
        $("comparison").hidden = true;
        if (displayed) {
          $("result").hidden = false;
          $("empty").hidden = true;
        } else {
          $("empty").hidden = false;
        }
        status("Removed indicator from overlay.");
      };
      item.append(name, remove);
      return item;
    })
  );

  const configured = $("comparisonFrequencyEnabled").checked;
  $("comparisonFrequencyFields").hidden = !configured;
  if (configured) {
    for (const [index, pin] of comparisonPins.entries()) {
      const details = document.createElement("details");
      const summary = document.createElement("summary");
      details.className = "pin-settings";
      summary.textContent = "Cadence, transform & axis";
      details.append(summary);
      const entry = {
        ...catalog.series.find((s) => s.id === pin.series_id),
        frequency: pin.frequency,
        units: pin.units,
      };
      const ed = FrequencyControls.editor(
        details,
        entry,
        pin.frequencyOptions || { axis: index && pin.units !== comparisonPins[0].units ? "secondary" : "primary" },
        (values) => {
          pin.frequencyOptions = values;
          $("comparison").hidden = true;
          status("Overlay settings updated; click Render Overlay Chart.");
        },
        () => $("comparisonFrequency").value
      );
      pin.frequencyOptions = ed.read();
      $("comparisonPins").children[index].append(details);
    }
  }

  const groups =
    !configured &&
    comparisonPins.length >= 2 &&
    comparisonPins.every(
      (pin) =>
        pin.group_scheme &&
        ["Annual", "Quarterly"].includes(pin.frequency) &&
        pin.frequency === comparisonPins[0].frequency
    );
  $("comparisonView").disabled = busy || !groups;
  if (!groups) $("comparisonView").value = "level";
  $("comparisonBase").disabled = busy || !groups || $("comparisonView").value !== "indexed";
  $("showComparison").disabled =
    busy || comparisonPins.length < 2 || ($("comparisonView").value === "indexed" && !$("comparisonBase").value);
  $("clearComparison").disabled = busy || !comparisonPins.length;
  $("comparisonReason").textContent =
    comparisonPins.length < 2
      ? `${comparisonPins.length} pinned. Pin ${2 - comparisonPins.length} more compatible series.`
      : `${comparisonPins.length} series ready to overlay.`;
}

function measureKey(result) {
  const quarterlyGrowth = ["comparable growth rates", "seasonally adjusted annualized quarter-over-quarter growth"];
  const publishedBasis = {
    BEA_GDP_GROWTH: "annual rate",
    BEA_PCE_INFLATION: "annualized quarterly growth",
    BEA_CORE_PCE_INFLATION: "annualized quarterly growth",
    BEA_GDP_PRICE_GROWTH: "annualized quarterly growth",
  };
  if (
    result.frequency === "Quarterly" &&
    result.seasonal_adjustment === "Seasonally Adjusted Annual Rate" &&
    result.units.trim().toLowerCase() === "percent at annual rate"
  ) {
    const basis = result.annual_rate_convention;
    if (
      result.series_id === "GDPC1" &&
      result.calculation === "qoq_annualized_pct" &&
      (result.provider == null || result.provider === "FRED/ALFRED") &&
      ["annual rate", "annualized quarterly growth"].includes(basis)
    ) {
      return JSON.stringify(quarterlyGrowth);
    }
    if (
      Object.hasOwn(publishedBasis, result.series_id) &&
      result.calculation === "level" &&
      result.provider === "BEA" &&
      result.measure_kind === "source-published calculation" &&
      basis === publishedBasis[result.series_id]
    ) {
      return JSON.stringify(quarterlyGrowth);
    }
  }
  if (
    ["EIUIR", "EIUIQ"].includes(result.series_id) &&
    result.calculation === "level" &&
    result.provider === "BLS" &&
    (result.measure_kind || "native level") === "native level" &&
    result.units === "Index 2000=100" &&
    result.frequency === "Monthly" &&
    result.seasonal_adjustment === "Not Seasonally Adjusted" &&
    result.annual_rate_convention === "not annualized"
  ) {
    return JSON.stringify(["native level", "BLS import/export merchandise price index"]);
  }
  if (
    ["TDSP", "MDSP", "CDSP"].includes(result.series_id) &&
    result.calculation === "level" &&
    result.measure_kind === "source-published calculation" &&
    result.source_agency === "Board of Governors of the Federal Reserve System (US)" &&
    result.units === "Percent" &&
    result.frequency === "Quarterly" &&
    result.seasonal_adjustment === "Seasonally Adjusted" &&
    result.annual_rate_convention === "not annualized"
  ) {
    return JSON.stringify(["source-published calculation", "Federal Reserve household debt-service ratio"]);
  }
  const dfaAssets = [
    "WFRBLB50081", "WFRBLN40054", "WFRBLN09027", "WFRBLT01000",
    "WFRBLB50083", "WFRBLN40056", "WFRBLN09029", "WFRBLT01002",
    "WFRBLB50095", "WFRBLN40068", "WFRBLN09041", "WFRBLT01014",
    "WFRBLDEB50", "WFRBLDEN40", "WFRBLDEN09", "WFRBLTOP1DE",
  ];
  if (
    dfaAssets.includes(result.series_id) &&
    result.calculation === "level" &&
    result.units === "Millions of Dollars" &&
    result.frequency === "Quarterly" &&
    result.seasonal_adjustment === "Not Seasonally Adjusted" &&
    result.annual_rate_convention === "not annualized" &&
    result.group_scheme === "DFA wealth percentile"
  ) {
    return JSON.stringify(["native level", "DFA household assets and selected components"]);
  }
  const savedKey = result.comparison_measure_key?.[0] === quarterlyGrowth[0] ? null : result.comparison_measure_key;
  return JSON.stringify(
    savedKey || [
      result.calculation !== "level" ? "derived calculation" : result.measure_kind || "native level",
      result.calculation !== "level" ? result.calculation : result.concept_group || result.series_id,
    ]
  );
}

function unitKey(units) {
  return units.trim().toLowerCase() === "percent" ? "percent" : units;
}

function comparisonMismatch(pin, result) {
  const differences = [];
  const resultKey = measureKey(result);
  const quarterlyGrowth = pin.measure_key === resultKey && JSON.parse(resultKey)[0] === "comparable growth rates";
  const ageIds=['LNS14000012','LNS14000036','LNS14000048','LNS14000089','LNS14000091','LNS14000093','LNS14024230'];
  const ageTotal =
    (pin.series_id === "UNRATE" && ageIds.includes(result.series_id)) ||
    (result.series_id === "UNRATE" && ageIds.includes(pin.series_id));
  const compatibleAgeTotal =
    ageTotal &&
    [pin, result].every(
      (x) =>
        x.units === "Percent" &&
        x.frequency === "Monthly" &&
        x.seasonal_adjustment === "Seasonally Adjusted" &&
        x.annual_rate_convention === "not annualized"
    );

  if (!quarterlyGrowth && unitKey(pin.units) !== unitKey(result.units)) differences.push("output units");
  if (pin.measure_key !== resultKey && !compatibleAgeTotal) differences.push("measure type or economic concept");
  if (
    pin.frequency !== result.frequency &&
    (pin.measure_key.includes("BEA real chained-2017-dollar NIPA quarterly flow") ||
      resultKey.includes("BEA real chained-2017-dollar NIPA quarterly flow") ||
      pin.measure_key.includes("BEA real nonresidential investment annualized quarter-over-quarter growth") ||
      resultKey.includes("BEA real nonresidential investment annualized quarter-over-quarter growth"))
  ) {
    differences.push("frequency");
  }
  if (pin.seasonal_adjustment !== result.seasonal_adjustment) differences.push("seasonal adjustment");
  if (!quarterlyGrowth && pin.annual_rate_convention !== result.annual_rate_convention)
    differences.push("annual-rate basis");
  if ((pin.group_scheme || result.group_scheme) && !compatibleAgeTotal) {
    if (pin.population !== result.population) differences.push("population");
    if (pin.group_scheme !== result.group_scheme) differences.push("group definition");
    if (pin.group_reference !== result.group_reference) differences.push("group reference");
    if (pin.frequency !== result.frequency) differences.push("frequency");
  }

  if (!differences.length) return null;
  return (
    `Incompatible native bases (${differences.join(", ")}). ` +
    `Enable "Align mixed frequencies or dual axes" under Multi-Series Overlay (or open Multi-Frequency Lab) to compare heterogeneous series.`
  );
}

function renderComparison(r) {
  currentComparison = r;
  $("empty").hidden = true;
  $("result").hidden = true;
  $("comparison").hidden = false;

  $("comparisonAddCurrent").hidden =
    r.comparison_kind !== "frequency" ||
    r.series.length !== 1 ||
    !displayed ||
    r.series[0].series_id !== displayed.series_id;
  singleFrequencyComparison = $("comparisonAddCurrent").hidden ? null : r;

  if (r.title && r.id && !Array.from($("savedComparison").options).some((o) => o.value === r.id)) {
    $("savedComparison").add(option(r.id, `${r.title} · ${r.saved_at || "saved"}`), 1);
  }
  if (r.title && r.id) $("savedComparison").value = r.id;

  $("comparisonTitle").textContent = r.title || "Multi-Series Comparative Overlay";
  $("comparisonSubtitle").textContent = `${r.series.length} series · ${r.units} · ${r.rows.length} periods (${
    r.overlap_dates ?? r.rows.filter((row) => r.series.every((s) => row.values[s.series_id] != null)).length
  } complete overlaps)`;
  $("comparisonNote").textContent = r.note;
  $("comparisonExcel").href = r.downloads.excel;
  $("comparisonCsv").href = r.downloads.csv;
  $("comparisonNativeCsv").hidden = !r.downloads.native_csv;
  if (r.downloads.native_csv) $("comparisonNativeCsv").href = r.downloads.native_csv;

  $("comparisonSvgBtn").onclick = () =>
    P.downloadBlob(new Blob([r.svg], { type: "image/svg+xml" }), "macro-overlay.svg");
  $("comparisonPngBtn").onclick = () => P.exportSvgAsPng(r.svg, "macro-overlay.png");

  const svg = new DOMParser().parseFromString(r.svg, "image/svg+xml").documentElement;
  svg.removeAttribute("height");
  $("comparisonChart").replaceChildren(svg);

  $("comparisonHeaders").replaceChildren(
    ...[
      "Observation Date",
      ...r.series.map((s) => `${s.series_id} · ${s.transformation || s.label} (${s.units})`),
    ].map((lbl) => {
      const th = document.createElement("th");
      th.textContent = lbl;
      return th;
    })
  );

  $("comparisonRows").replaceChildren(
    ...r.rows.map((row) => {
      const tr = document.createElement("tr");
      const dt = document.createElement("td");
      dt.textContent = row.observation_date;
      tr.append(dt);
      for (const s of r.series) {
        const cell = document.createElement("td");
        const val = document.createElement("strong");
        const st = document.createElement("small");
        val.textContent = row.values[s.series_id] === null ? "—" : String(row.values[s.series_id]);
        st.textContent = row.statuses[s.series_id];
        cell.append(val, st);
        tr.append(cell);
      }
      return tr;
    })
  );

  const common = r.rows.filter((row) => r.series.every((s) => row.values[s.series_id] !== null));
  const srcRows = r.native_rows || r.rows;
  const positive = srcRows.filter((row) => r.series.every((s) => row.values[s.series_id] > 0));
  const priorBase = $("comparisonBase").value;
  $("comparisonBase").replaceChildren(
    option("", "Select common base period"),
    ...positive.map((row) => option(row.observation_date, row.observation_date))
  );
  if (positive.some((row) => row.observation_date === priorBase)) $("comparisonBase").value = priorBase;
  if (r.base_date) $("comparisonBase").value = r.base_date;
  updateComparisonPins();

  $("comparisonDate").replaceChildren(
    option("", "Select shared date"),
    ...common.map((row) => option(row.observation_date, row.observation_date))
  );
  $("comparisonPoint").textContent = common.length
    ? `${common.length} shared dates with complete observations across all pinned series.`
    : "No overlapping observation dates across all pinned series.";
  $("comparisonDate").onchange = () => {
    const row = common.find((item) => item.observation_date === $("comparisonDate").value);
    $("comparisonPoint").textContent = row
      ? `${row.observation_date}: ${r.series
          .map((s) => `${s.series_id} = ${row.values[s.series_id]} ${s.units}`)
          .join("  ·  ")}`
      : "Select a shared date to inspect cross-series values.";
  };

  status("Multi-series overlay chart and Excel/CSV workbook ready.");
  controls(false);
}

function attempt(fn) {
  return () => fn().catch(() => {});
}

$("addComparison").onclick = attempt(async () => {
  if (busy || !displayed) return;
  const problem = comparisonPins.some((pin) => pin.series_id === displayed.series_id)
    ? "This series is already pinned."
    : comparisonPins.length >= 6
      ? "Overlay supports up to 6 series."
      : $("comparisonFrequencyEnabled").checked
        ? displayed.calculation !== "level"
          ? "Select Original level before pinning to a frequency-aligned overlay."
          : null
        : comparisonPins.length
          ? comparisonMismatch(comparisonPins[0], displayed)
          : null;
  if (problem) {
    $("error").textContent = problem;
    $("error").hidden = false;
    $("comparisonReason").textContent = problem;
    return;
  }
  comparisonPins.push({
    id: displayed.id,
    series_id: displayed.series_id,
    title: displayed.title,
    label: displayed.label,
    units: displayed.units,
    measure_key: measureKey(displayed),
    frequency: displayed.frequency,
    seasonal_adjustment: displayed.seasonal_adjustment,
    annual_rate_convention: displayed.annual_rate_convention,
    population: displayed.population,
    group_scheme: displayed.group_scheme,
    group_reference: displayed.group_reference,
    frequencyOptions:
      displayed.frequencyOptions || ($("homeFrequencyEnabled").checked ? homeFrequencyEditor.read() : undefined),
  });
  updateComparisonPins();
  controls(false);
  if (comparisonPins.length >= 2 && !$("comparisonFrequencyEnabled").checked) {
    const r = await job(
      "/api/compare",
      { result_ids: comparisonPins.map((pin) => pin.id) },
      "Building comparative overlay & Excel workbook…"
    );
    renderComparison(r);
  } else {
    status("Series pinned. Select and load a second indicator to overlay.");
  }
});

$("comparisonView").onchange = updateComparisonPins;
$("comparisonBase").onchange = updateComparisonPins;
$("showComparison").onclick = attempt(async () => {
  const req = $("comparisonFrequencyEnabled").checked
    ? frequencyComparisonRequest()
    : {
        result_ids: comparisonPins.map((pin) => pin.id),
        view: $("comparisonView").value,
        base_date: $("comparisonBase").value || undefined,
      };
  const r = await job("/api/compare", req, "Rendering multi-series overlay…");
  renderComparison(r);
});
$("comparisonFrequencyEnabled").onchange = () => {
  updateComparisonPins();
  $("comparison").hidden = true;
};
$("comparisonAddCurrent").onclick = () => {
  if (busy) return;
  if (!comparisonPins.length) {
    $("comparisonFrequency").value = singleFrequencyComparison?.common_frequency || $("homeDisplayFrequency").value;
    $("comparisonPartialPeriods").checked = singleFrequencyComparison?.partial_periods || false;
  }
  if (singleFrequencyComparison) displayed.frequencyOptions = singleFrequencyComparison.series[0].options;
  $("comparisonFrequencyEnabled").checked = true;
  updateComparisonPins();
  $("addComparison").onclick();
};
$("comparisonFrequency").onchange = () => {
  updateComparisonPins();
  $("comparison").hidden = true;
};
$("comparisonPartialPeriods").onchange = () => {
  $("comparison").hidden = true;
};
$("homeFrequencyEnabled").onchange = () => {
  syncHomeFrequency();
  dirty();
};
$("homeDisplayFrequency").onchange = () => {
  syncHomeFrequency();
  dirty();
};
$("homePartialPeriods").onchange = dirty;
$("nativeFrequency").onchange = () => {
  configureHomeFrequency(
    catalog.series.find((s) => s.id === $("series").value),
    true
  );
  dirty();
};
$("savedComparison").onchange = () => controls(false);
$("openComparison").onclick = attempt(async () => {
  const r = await job(
    "/api/comparison/open",
    { comparison_id: $("savedComparison").value },
    "Loading saved multi-series chart…"
  );
  renderComparison(r);
});
$("clearComparison").onclick = () => {
  comparisonPins = [];
  updateComparisonPins();
  controls(false);
  $("comparison").hidden = true;
  if (displayed) {
    $("result").hidden = false;
    $("empty").hidden = true;
  } else {
    $("empty").hidden = false;
  }
  status("Cleared pinned series.");
};

function filterCatalog() {
  const q = $("search").value.trim().toLowerCase();
  const category = $("category").value;
  const entries = catalog.series.filter(
    (s) =>
      (!category || s.category === category) &&
      [s.name, s.id, s.source_id, ...(s.aliases || []), s.definition, s.provider, s.category]
        .join(" ")
        .toLowerCase()
        .includes(q)
  );
  $("series").replaceChildren(
    ...entries.map((s) => option(s.id, `${s.name} (${s.id})${s.analysis_supported ? "" : " · Catalog only"}`))
  );
  $("catalogCount").textContent = `${entries.length} of ${catalog.series.length} series`;
  savedChoices();
}

async function selectAndLoadSeries(seriesId) {
  if (catalog.database && displayed) catalog = await (await fetch("/api/catalog")).json();
  if (!catalog.series.some((s) => s.id === seriesId)) return;
  if ($("search").value || $("category").value) {
    $("search").value = "";
    $("category").value = "";
    filterCatalog();
  }
  $("series").value = seriesId;
  savedChoices();
  const entry = catalog.series.find((s) => s.id === seriesId);
  const matchingRuns = catalog.runs.filter((r) => r.series_id === seriesId);
  if (matchingRuns.length) {
    $("saved").value = matchingRuns[0].id;
    await openSaved(true, "level");
  } else if (entry?.analysis_supported && providerReady(entry.provider)) {
    await analyze("fresh");
  } else {
    status(
      `No local snapshot for ${seriesId}. Configure ${entry?.provider || "provider"} API key in .env to fetch live.`
    );
  }
}

$("search").oninput = filterCatalog;
$("category").onchange = filterCatalog;
$("loadAsOf").onclick = attempt(async () => {
  if (!$("asOf").value) return status("Select an as-of date first.");
  await openSaved(true, "level", $("asOf").value);
});
$("open").onclick = attempt(() => openSaved(true));
$("apply").onclick = attempt(() => analyze(source ? "saved" : "fresh"));
$("fetch").onclick = attempt(() => analyze("fresh"));
$("refresh").onclick = attempt(async () => {
  const dates = await job(
    "/api/vintages",
    { series_id: $("series").value },
    "Querying ALFRED real-time vintage dates…"
  );
  vintageOptions(dates.available_vintages, source?.saved_vintages || []);
  status(`Retrieved ${dates.available_vintages.length} ALFRED vintage dates.`);
});
$("series").onchange = attempt(async () => {
  savedChoices();
  dirty();
  if (catalog.runs.find((r) => r.id === $("saved").value)?.database) await openSaved(false);
});
$("saved").onchange = () => {
  savedCaption();
  controls(false);
};
for (const id of ["start", "end", "vintage", "calculation"]) {
  $(id).onchange = dirty;
}

document.querySelectorAll(".preset-chip[data-preset]").forEach((btn) => {
  btn.onclick = attempt(() => selectAndLoadSeries(btn.dataset.preset));
});

(async () => {
  try {
    catalog = await (await fetch("/api/catalog")).json();
    renderProviderPills();
    $("end").value = catalog.today;
    $("asOfSearch").hidden = !catalog.database;
    $("asOf").value = catalog.today;
    $("asOf").max = catalog.today;
    $("category").replaceChildren(
      option("", "All sectors & categories"),
      ...[...new Set(catalog.series.map((s) => s.category))].sort().map((c) => option(c, c))
    );
    $("series").replaceChildren(
      ...catalog.series.map((s) =>
        option(s.id, `${s.name} (${s.id})${s.analysis_supported ? "" : " · Catalog only"}`)
      )
    );
    $("savedComparison").replaceChildren(
      option("", "Select a saved comparison"),
      ...(catalog.saved_comparisons || []).map((item) => option(item.id, `${item.title} · ${item.saved_at || "saved"}`))
    );

    const linked = new URLSearchParams(location.search).get("series");
    const initialId =
      linked && catalog.series.some((s) => s.id === linked)
        ? linked
        : catalog.series.some((s) => s.id === "GDPC1")
          ? "GDPC1"
          : catalog.series.find((s) => s.analysis_supported)?.id || "";

    await selectAndLoadSeries(initialId);
    if (catalog.database) {
      setInterval(async () => {
        try {
          const response = await fetch("/api/database");
          if (response.ok) showDatabase(await response.json());
        } catch { /* Keep the last confirmed status when disconnected. */ }
      }, 30000);
    }
  } catch (e) {
    $("error").textContent = e.message;
    $("error").hidden = false;
  }
})();
