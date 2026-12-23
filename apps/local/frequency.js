"use strict";

const $ = (id) => document.getElementById(id);
const P = ResearchPresentation;

let catalog = null;
let entries = [];
let busy = false;

const labels = { D: "Daily", W: "Weekly", M: "Monthly", Q: "Quarterly", A: "Annual" };
const transformations = {
  level: "Original level",
  change: "Absolute change",
  pct_change: "Percentage change",
  mom_pct: "Month-over-month (%)",
  qoq_pct: "Quarter-over-quarter (%)",
  yoy_pct: "Year-over-year (%)",
  mom_annualized_pct: "Monthly annualized growth (%)",
  qoq_annualized_pct: "Quarterly annualized growth (%)",
  index: "Index to base period (= 100)",
  log: "Natural logarithm",
  rolling_average: "Rolling average",
  rolling_std: "Rolling standard deviation (sample)",
  bp_change: "Basis-point change (bp)",
    pp_change: "Percentage-point change (pp)",
};

const TEMPLATES = {
  "cpi-gdp": {
    start: "2019-01-01",
    common: "Q",
    items: [
      { sid: "GDPC1", agg: "automatic", transform: "yoy_pct", axis: "primary" },
      { sid: "CPIAUCSL", agg: "average", transform: "yoy_pct", axis: "primary" },
    ],
  },
  labor: {
    start: "2024-01-01",
    common: "M",
    items: [
      { sid: "CES0000000001", agg: "automatic", transform: "change", axis: "primary" },
      { sid: "UNRATE", agg: "automatic", transform: "level", axis: "secondary" },
    ],
  },
  "policy-inflation": {
    start: "2019-01-01",
    common: "M",
    items: [
      { sid: "FEDFUNDS", agg: "automatic", transform: "level", axis: "primary" },
      { sid: "CPIAUCSL", agg: "automatic", transform: "yoy_pct", axis: "secondary" },
    ],
  },
  "bea-core": {
    start: "2024-01-01",
    common: "Q",
    items: [
      { sid: "BEA_CORE_PCE_PRICE", agg: "average", transform: "level", axis: "primary" },
      { sid: "BEA_GDP", agg: "automatic", transform: "level", axis: "secondary" },
    ],
  },
};

function option(v, t) {
  const e = document.createElement("option");
  e.value = v;
  e.textContent = t;
  return e;
}

function fail(e) {
  $("error").hidden = false;
  $("error").textContent = e.message || String(e);
}

function buildSelect(values, selectedValue) {
  const e = document.createElement("select");
  for (const [v, t] of Object.entries(values)) {
    e.append(option(v, t));
  }
  if (selectedValue) {
    e.value = selectedValue;
  }
  return e;
}

function addField(box, labelText, input) {
  const wrap = document.createElement("label");
  wrap.append(labelText, input);
  box.append(wrap);
  return input;
}

function code(f) {
  return Object.keys(labels).find((k) => String(f).startsWith(labels[k])) || f;
}

function optionState(e) {
  const s = catalog.series.find((item) => item.id === e.series.value);
  const f = $("common").value === "native" ? e.source.value : $("common").value;
  const growth = ["pct_change", "mom_pct", "qoq_pct", "yoy_pct", "mom_annualized_pct", "qoq_annualized_pct"];

  for (const o of e.transform.options) {
    const t = o.value;
    o.disabled = Boolean(
      (s.already_percentage_change && growth.includes(t)) ||
        (t.startsWith("mom_") && f !== "M") ||
        (t.startsWith("qoq_") && f !== "Q") ||
        (t === "yoy_pct" && !["M", "Q", "A"].includes(f)) ||
        (t === "bp_change" && !["GS2","GS10","FEDFUNDS","MORTGAGE30US","TERMCBCCALLNS","TERMCBCCINTNS"].includes(s.id)) ||
        (t === "pp_change" && !/percent|^rate$/i.test(s.units))
    );
  }
  if (e.transform.selectedOptions[0]?.disabled) {
    e.transform.value = "level";
  }

  e.window.parentElement.hidden = !e.transform.value.startsWith("rolling_");
  e.base.parentElement.hidden = e.transform.value !== "index";

  const dimensional = ["level", "change", "rolling_average", "rolling_std"].includes(e.transform.value);
  e.display.options[1].disabled = !dimensional || !s.units.startsWith("Millions");
  e.display.options[2].disabled = !dimensional || !s.units.startsWith("Billions");
  if (e.display.selectedOptions[0]?.disabled) {
    e.display.value = "original";
  }
}

function invalidate() {
  entries.forEach((e) => {
    e.result = null;
  });
  $("graph").disabled = true;
  $("result").hidden = true;
}

function addSlot(sid, preset = {}) {
  if (entries.length >= 6) return null;
  const box = document.createElement("fieldset");
  const legend = document.createElement("legend");
  legend.textContent = `Series Slot ${entries.length + 1}`;
  box.append(legend);

  const choices = catalog.series.filter((s) => s.analysis_supported);
  const entry = { box };

  entry.series = addField(
    box,
    "Indicator",
    buildSelect(Object.fromEntries(choices.map((s) => [s.id, `${s.name} (${s.id})`])), sid)
  );
  entry.source = addField(box, "Native source cadence", buildSelect({}));
  entry.aggregation = addField(
    box,
    "Aggregation rule",
    buildSelect(
      {
        automatic: "Automatic from metadata",
        average: "Arithmetic average",
        sum: "Period sum",
        last: "End of period",
        first: "Start of period",
        minimum: "Minimum",
        maximum: "Maximum",
      },
      preset.agg || "automatic"
    )
  );
  entry.transform = addField(box, "Transformation", buildSelect(transformations, preset.transform || "level"));
  entry.display = addField(
    box,
    "Display scale",
    buildSelect({
      original: "Original / calculated units",
      billions: "Billions (from millions)",
      millions: "Millions (from billions)",
    })
  );
  entry.axis = addField(
    box,
    "Y-axis assignment",
    buildSelect(
      { primary: "Primary (left)", secondary: "Secondary (right)" },
      preset.axis || (entries.length ? "secondary" : "primary")
    )
  );

  entry.window = addField(box, "Rolling window (periods)", document.createElement("input"));
  entry.window.type = "number";
  entry.window.min = 2;
  entry.window.max = 1000;
  entry.window.value = 3;

  entry.base = addField(box, "Index base date", document.createElement("input"));
  entry.base.type = "date";
  entry.base.value = $("start").value;

  entry.evidence = document.createElement("p");
  entry.evidence.className = "hint";
  box.append(entry.evidence);

  const remove = document.createElement("button");
  remove.type = "button";
  remove.className = "secondary";
  remove.textContent = "Remove Slot";
  remove.onclick = () => {
    entries = entries.filter((x) => x !== entry);
    box.remove();
    invalidate();
  };
  box.append(remove);

  function sourceOptions(keepTransform = false) {
    const s = choices.find((item) => item.id === entry.series.value);
    const freqs = s.supported_api_frequencies?.length ? s.supported_api_frequencies : [code(s.frequency)];
    entry.source.replaceChildren(...freqs.map((f) => option(f, labels[f] || f)));
    const common = $("common").value;
    entry.source.value = freqs.includes(common) ? common : code(s.frequency);
    entry.evidence.textContent = `${s.provider} · ${s.units} · ${s.seasonal_adjustment}`;
    if (!keepTransform) {
      entry.transform.value = "level";
    }
    invalidate();
  }

  entry.series.onchange = () => {
    sourceOptions(false);
    optionState(entry);
  };
  entry.source.onchange = () => {
    invalidate();
    optionState(entry);
  };
  for (const input of [entry.aggregation, entry.transform, entry.display, entry.axis, entry.window, entry.base]) {
    input.onchange = () => {
      $("result").hidden = true;
      optionState(entry);
    };
  }

  entries.push(entry);
  $("selections").append(box);
  sourceOptions(Boolean(preset.transform));
  if (preset.transform) {
    entry.transform.value = preset.transform;
  }
  optionState(entry);
  return entry;
}

async function job(path, body) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Research-Token": P.getToken() },
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.message);
  for (;;) {
    await new Promise((r) => setTimeout(r, 140));
    const r = await fetch("/api/jobs/" + data.job_id);
    const task = await r.json();
    if (task.status === "failed") throw new Error(task.message);
    if (task.status === "complete") return task.result;
  }
}

function lock(value) {
  busy = value;
  $("status").classList.toggle("busy", value);
  document.querySelectorAll("button, input, select").forEach((e) => {
    e.disabled = value;
  });
  if (!value && catalog) {
    $("fresh").disabled = catalog.offline;
    $("graph").disabled = entries.length < 1 || entries.some((e) => !e.result);
    entries.forEach(optionState);
  }
}

async function attempt(fn) {
  if (busy) return;
  lock(true);
  $("error").hidden = true;
  try {
    await fn();
  } catch (e) {
    fail(e);
  } finally {
    lock(false);
  }
}

async function retrieve(mode) {
  if (entries.length < 1) throw new Error("Add at least one indicator slot.");
  invalidate();
  if (mode === "saved") catalog = await (await fetch("/api/catalog")).json();

  for (const entry of entries) {
    const sid = entry.series.value;
    const s = catalog.series.find((item) => item.id === sid);
    const snapshot = ["BEA", "BLS", "Census", "NY Fed"].includes(s.provider);
    $("status").textContent = `${mode === "saved" ? "Loading snapshot" : "Fetching live"} for ${sid} (${
      labels[entry.source.value]
    })…`;

    const body = {
      mode,
      series_id: sid,
      start: $("start").value,
      end: $("end").value,
      calculation: "level",
      vintage: snapshot ? "snapshot" : "latest",
    };
    if (s.provider === "BEA") {
      body.source_frequency = entry.source.value;
    }

    if (mode === "saved") {
      const candidates = catalog.runs
        .filter((r) => r.series_id === sid)
        .sort((a, b) => Number(b.frequency === entry.source.value) - Number(a.frequency === entry.source.value));
      let opened = null;
      let run = null;
      for (const candidate of candidates) {
        const d = await job("/api/open", { run_id: candidate.id });
        if (!d.source_frequency || d.source_frequency === entry.source.value) {
          opened = d;
          run = candidate;
          break;
        }
        if (s.provider === "BEA" && d.source_frequency) {
          entry.source.value = d.source_frequency;
          body.source_frequency = d.source_frequency;
          opened = d;
          run = candidate;
          break;
        }
      }
      if (!run) {
        throw new Error(`No saved snapshot for ${sid}. Click "Fetch Live Agency Data" to pull it first.`);
      }
      body.run_id = run.id;
      if (body.start < opened.input_start) body.start = opened.input_start;
      if (body.end > opened.input_end) body.end = opened.input_end;
      if (!snapshot) {
        body.vintage = opened.selected_vintages.at(-1);
      }
    }

    entry.result = await job("/api/analyze", body);
    entry.evidence.textContent = `Loaded: ${entry.result.frequency} · ${entry.result.units} · ${
      entry.result.vintage ? "Vintage " + entry.result.vintage : "Agency snapshot"
    }`;
  }

  catalog = await (await fetch("/api/catalog")).json();
  $("status").textContent = "Source snapshots loaded. Building aligned comparison…";
}

async function buildGraph() {
  const r = await job("/api/compare", {
    result_ids: entries.map((e) => e.result.id),
    common_frequency: $("common").value,
    partial_periods: $("partial").checked,
    frequency_options: entries.map((e) => ({
      source_frequency: e.source.value,
      aggregation: e.aggregation.value,
      transformation: e.transform.value,
      display_units: e.display.value,
      axis: e.axis.value,
      window: Number(e.window.value),
      base_period: e.base.value,
    })),
  });
  render(r);
}

function render(r) {
  $("result").hidden = false;
  $("title").textContent = r.series.map(s=>s.series_id).join("  /  ") +
    " · " + (labels[r.common_frequency] || "Native frequency");
  $("note").textContent = (r.series.some(s => s.axis === "secondary") ?
    "Independent scales. Compare timing, not line heights. " : "Shared scale. ") +
    r.note;

  const svg = new DOMParser().parseFromString(r.svg, "image/svg+xml").documentElement;
  svg.removeAttribute("height");
  // Keep the standalone export header, but avoid repeating it inside the workspace.
  svg.querySelectorAll("text").forEach(node=>{
    if (Number(node.getAttribute("y")) < 70) node.remove();
  });
  svg.setAttribute("viewBox", `0 62 1200 ${430 + 23*r.series.length}`);
  $("chart").replaceChildren(svg);

  $("csv").href = r.downloads.csv;
  $("excel").href = r.downloads.excel;
  $("native").hidden = !r.downloads.native_csv;
  if (r.downloads.native_csv) $("native").href = r.downloads.native_csv;
  $("downloadSvg").onclick = () =>
    P.downloadBlob(new Blob([P.figure(r.svg, r)], { type: "image/svg+xml" }), "frequency-aligned.svg");
  $("downloadPng").onclick = () => P.exportSvgAsPng(P.figure(r.svg, r), "frequency-aligned.png");

  $("provenance").replaceChildren(
    ...r.series.map((s) => {
      const p = document.createElement("p");
      p.textContent = `${s.series_id} (${s.title}): ${s.source_frequency} → ${s.frequency} · Aggregation: ${
        s.aggregation
      } · Transform: ${s.transformation} · Units: ${s.units} · Axis: ${s.axis} · ${
        s.vintage ? "Vintage " + s.vintage : "Snapshot"
      } (${s.snapshot_id.slice(0, 12)}…)`;
      return p;
    })
  );

  const head = document.createElement("tr");
  for (const t of ["Calendar Period", ...r.series.map((s) => `${s.series_id} (${s.units})`)]) {
    const th = document.createElement("th");
    th.textContent = t;
    head.append(th);
  }
  $("head").replaceChildren(head);

  $("rows").replaceChildren(
    ...r.rows.map((row) => {
      const tr = document.createElement("tr");
      const day = document.createElement("td");
      day.textContent = row.observation_date;
      tr.append(day);
      for (const s of r.series) {
        const td = document.createElement("td");
        td.className = "num-col";
        const val = row.values[s.series_id];
        const st = row.statuses[s.series_id];
        td.textContent = val === null || val === undefined ? `— (${st})` : `${val.toFixed ? val.toFixed(3) : val}`;
        td.title = st;
        tr.append(td);
      }
      return tr;
    })
  );

  $("status").textContent = `Aligned ${r.series.length} series across ${r.rows.length} calendar periods.`;
}

async function applyTemplate(tplKey) {
  const tpl = TEMPLATES[tplKey];
  if (!tpl) return;
  document.querySelectorAll(".preset-chip[data-tpl]").forEach((b) => {
    b.classList.toggle("active", b.dataset.tpl === tplKey);
  });
  $("start").value = tpl.start;
  $("common").value = tpl.common;
  entries = [];
  $("selections").replaceChildren();
  for (const item of tpl.items) {
    addSlot(item.sid, item);
  }
  await retrieve("saved");
  await buildGraph();
}

$("add").onclick = () => addSlot();
$("fresh").onclick = () =>
  attempt(async () => {
    await retrieve("fresh");
    await buildGraph();
  });
$("saved").onclick = () =>
  attempt(async () => {
    await retrieve("saved");
    await buildGraph();
  });
$("graph").onclick = () => attempt(buildGraph);

for (const id of ["start", "end"]) {
  $(id).onchange = invalidate;
}
$("common").onchange = () => {
  entries.forEach(optionState);
  $("result").hidden = true;
  $("status").textContent = "Target chart frequency updated; reload sources or rebuild comparison.";
};
$("openComparison").onclick = () =>
  attempt(async () => render(await job("/api/comparison/open", { comparison_id: $("savedComparison").value })));

document.querySelectorAll(".preset-chip[data-tpl]").forEach((btn) => {
  btn.onclick = () => attempt(() => applyTemplate(btn.dataset.tpl));
});

(async () => {
  try {
    catalog = await (await fetch("/api/catalog")).json();
    $("end").value = catalog.today;
    $("savedComparison").replaceChildren(
      option("", "Select a saved frequency comparison"),
      ...catalog.saved_comparisons
        .filter((x) => x.title === "Frequency and transformation comparison")
        .map((x) => option(x.id, `${x.title} · ${x.saved_at}`))
    );
    await attempt(() => applyTemplate("cpi-gdp"));
  } catch (e) {
    fail(e);
  }
})();
