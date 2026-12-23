"use strict";

const $ = (id) => document.getElementById(id);
const P = ResearchPresentation;
const selected = new Set();

let catalog = null;
let results = [];
let working = false;

const option = (value, label) => {
  const o = document.createElement("option");
  o.value = value;
  o.textContent = label;
  return o;
};

function showError(e) {
  $("error").hidden = false;
  $("error").textContent = e.message || String(e);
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
    const poll = await fetch("/api/jobs/" + data.job_id);
    if (!poll.ok) throw new Error("Unable to poll job status.");
    const task = await poll.json();
    if (task.status === "failed") throw new Error(task.message);
    if (task.status === "complete") return task.result;
  }
}

function lock(value) {
  working = value;
  $("status").classList.toggle("busy", value);
  for (const id of ["retrieve", "saved", "graph", "start", "end", "view", "base"]) {
    $(id).disabled = value;
  }
  document.querySelectorAll("#choices input, .preset-chip").forEach((e) => {
    e.disabled = value;
  });
  if (!value && catalog) {
    $("retrieve").disabled = catalog.offline;
    $("graph").disabled = results.length < 2 || !$("base").value;
  }
}

function renderChoices() {
  const q = $("search").value.toLowerCase().trim();
  const savedSet = new Set(catalog.runs.map((r) => r.series_id));
  const items = catalog.series
    .filter(
      (s) =>
        s.analysis_supported &&
        (selected.has(s.id) || [s.id, s.name, s.definition, s.provider].join(" ").toLowerCase().includes(q))
    )
    .sort(
      (a, b) =>
        Number(selected.has(b.id)) - Number(selected.has(a.id)) ||
        Number(savedSet.has(b.id)) - Number(savedSet.has(a.id)) ||
        a.name.localeCompare(b.name)
    );

  $("choices").replaceChildren(
    ...items.map((s) => {
      const label = document.createElement("label");
      const input = document.createElement("input");
      input.type = "checkbox";
      input.value = s.id;
      input.checked = selected.has(s.id);
      input.disabled = working;
      input.onchange = () => {
        if (input.checked) {
          if (selected.size >= 6) {
            input.checked = false;
            return showError(new Error("Select at most 6 indicators per batch."));
          }
          selected.add(s.id);
        } else {
          selected.delete(s.id);
        }
        results = [];
        $("comparison").hidden = true;
        $("sources").replaceChildren();
        $("selected").textContent = selected.size
          ? `Selected (${selected.size}/6): ${Array.from(selected).join(" · ")}`
          : "No indicators selected.";
      };
      const hasSnap = savedSet.has(s.id) ? " · [Snapshot Ready]" : "";
      label.append(input, `${s.name} (${s.id}) · ${s.provider} · ${s.units} · ${s.frequency}${hasSnap}`);
      return label;
    })
  );
  $("selected").textContent = selected.size
    ? `Selected (${selected.size}/6): ${Array.from(selected).join(" · ")}`
    : "No indicators selected.";
}

function bases() {
  const prior = $("base").value;
  const positive = $("view").value === "indexed";
  const dates = results.length
    ? results[0].rows
        .filter((row) =>
          results.every((r) => {
            const val = r.rows.find((x) => x.observation_date === row.observation_date)?.value;
            return val != null && (positive ? val > 0 : val !== 0);
          })
        )
        .map((r) => r.observation_date)
    : [];
  $("base").replaceChildren(option("", "Select shared base date"), ...dates.map((d) => option(d, d)));
  if (dates.includes(prior)) {
    $("base").value = prior;
  } else if (dates.length) {
    $("base").value = dates[0];
  }
  $("graph").disabled = working || results.length < 2 || !$("base").value;
}

async function renderNormalizedGraph() {
  if (working || results.length < 2 || !$("base").value) return;
  lock(true);
  $("error").hidden = true;
  try {
    const r = await job("/api/compare", {
      result_ids: results.map((x) => x.id),
      view: $("view").value,
      base_date: $("base").value,
    });
    const svg = new DOMParser().parseFromString(r.svg, "image/svg+xml").documentElement;
    svg.removeAttribute("height");
    $("relativeTitle").textContent = r.units;
    svg.querySelectorAll("text").forEach(node=>{
      if (Number(node.getAttribute("y")) < 90) node.remove();
    });
    svg.setAttribute("viewBox", `0 90 1200 ${442+22*r.series.length}`);
    $("chart").replaceChildren(svg);
    $("rateWarning").hidden = !results.some(x => /percent|^rate$/i.test(x.units));
    $("note").textContent = r.note;
    $("csv").href = r.downloads.csv;
    $("excel").href = r.downloads.excel;
    $("native").href = r.downloads.native_csv;
    $("downloadSvg").onclick = () =>
      P.downloadBlob(new Blob([P.figure(r.svg, r)], { type: "image/svg+xml" }), "release-comparison.svg");
    $("downloadPng").onclick = () => P.exportSvgAsPng(P.figure(r.svg, r), "release-comparison.png");

    const tr = document.createElement("tr");
    for (const text of ["Observation Date", ...r.series.map((s) => `${s.series_id} (${r.units})`)]) {
      const th = document.createElement("th");
      th.textContent = text;
      tr.append(th);
    }
    $("head").replaceChildren(tr);

    $("rows").replaceChildren(
      ...r.rows.map((row) => {
        const tr = document.createElement("tr");
        const dt = document.createElement("td");
        dt.textContent = row.observation_date;
        tr.append(dt);
        for (const s of r.series) {
          const td = document.createElement("td");
          td.className = "num-col";
          const val = row.values[s.series_id];
          td.textContent = val === null || val === undefined ? "—" : val.toFixed ? val.toFixed(2) : String(val);
          tr.append(td);
        }
        return tr;
      })
    );

    $("status").textContent = `Normalized trajectory chart ready (Base ${$("base").value} = 100).`;
    $("graphResult").hidden = false;
  } catch (e) {
    showError(e);
  } finally {
    lock(false);
    bases();
  }
}

async function retrieve(mode) {
  if (working) return;
  if (!selected.size) return showError(new Error("Select at least one indicator."));
  results = [];
  $("comparison").hidden = true;
  $("graphResult").hidden = true;
  $("sources").replaceChildren();
  $("error").hidden = true;
  lock(true);

  try {
    if (mode === "saved") catalog = await (await fetch("/api/catalog")).json();
    for (const sid of selected) {
      const entry = catalog.series.find((s) => s.id === sid);
      const snapshot = ["BLS", "BEA", "Census", "NY Fed"].includes(entry.provider);
      const candidates =
        mode === "saved"
          ? catalog.runs
              .filter((r) => r.series_id === sid)
          : [];
      const run = candidates[0] || null;
      if (mode === "saved" && !run) {
        throw new Error(`No local snapshot for ${sid}. Use "Query Live Agency Databases" to pull it online.`);
      }

      $("status").textContent = `${mode === "saved" ? "Loading snapshot" : "Querying live"} ${sid} (${
        results.length + 1
      }/${selected.size})…`;

      const body = {
        mode,
        series_id: sid,
        start: $("start").value,
        end: $("end").value,
        calculation: "level",
        vintage: snapshot ? "snapshot" : "latest",
      };
      if (run) {
        const opened = await job("/api/open", { run_id: run.id });
        body.run_id = run.id;
        if (body.start < opened.input_start) body.start = opened.input_start;
        if (body.end > opened.input_end) body.end = opened.input_end;
        body.vintage = snapshot ? "snapshot" : opened.selected_vintages.at(-1);
      }

      const r = await job("/api/analyze", body);
      results.push(r);

      const valid = r.rows.filter((x) => x.value !== null);
      const lastObs = valid.at(-1);
      const card = document.createElement("div");
      card.className = "kpi-card";
      const lbl = document.createElement("div");
      lbl.className = "kpi-label";
      lbl.textContent = `${r.series_id} · ${r.provider || "FRED"}`;
      const val = document.createElement("div");
      val.className = "kpi-value";
      val.textContent = lastObs ? P.number(lastObs.value, r) : "—";
      const sub = document.createElement("div");
      sub.className = "kpi-sub";
      sub.textContent = `${lastObs ? P.period(lastObs.observation_date, r.frequency) : ""} · ${r.units} · `;
      const dl = document.createElement("a");
      dl.href = r.downloads.csv;
      dl.textContent = "CSV";
      sub.append(dl);
      card.append(lbl, val, sub);
      $("sources").append(card);
    }

    $("comparison").hidden = results.length < 2;
    bases();
    catalog = await (await fetch("/api/catalog")).json();
    $("status").textContent = `${results.length} release series loaded.`;
  } catch (e) {
    showError(e);
  } finally {
    lock(false);
    bases();
  }

  if (results.length >= 2 && $("base").value) {
    await renderNormalizedGraph();
  }
}

$("retrieve").onclick = () => retrieve("fresh");
$("saved").onclick = () => retrieve("saved");
$("search").oninput = renderChoices;
$("graph").onclick = renderNormalizedGraph;

for (const id of ["view", "base"]) {
  $(id).onchange = () => {
    $("graphResult").hidden = true;
    bases();
  };
}
for (const id of ["start", "end"]) {
  $(id).onchange = () => {
    results = [];
    $("comparison").hidden = true;
    $("sources").replaceChildren();
    $("status").textContent = "Sample range updated; reload selected releases.";
  };
}

document.querySelectorAll(".preset-chip[data-bundle]").forEach((btn) => {
  btn.onclick = async () => {
    document.querySelectorAll(".preset-chip[data-bundle]").forEach((b) => b.classList.toggle("active", b === btn));
    selected.clear();
    for (const sid of btn.dataset.bundle.split(",")) {
      if (catalog.series.some((s) => s.id === sid && s.analysis_supported)) {
        selected.add(sid);
      }
    }
    renderChoices();
    await retrieve("saved");
  };
});

(async () => {
  try {
    catalog = await (await fetch("/api/catalog")).json();
    $("end").value = catalog.today;
    const urlSeries = (new URLSearchParams(location.search).get("series") || "")
      .split(",")
      .filter((sid) => catalog.series.some((s) => s.id === sid && s.analysis_supported));

    if (urlSeries.length) {
      urlSeries.slice(0, 6).forEach((sid) => selected.add(sid));
      renderChoices();
      lock(false);
      const savedSet = new Set(catalog.runs.map((r) => r.series_id));
      if (urlSeries.every((sid) => savedSet.has(sid))) {
        await retrieve("saved");
      } else {
        $("status").textContent = "Indicators pre-selected from Release Calendar; load snapshots or query live.";
      }
    } else {
      document.querySelector('[data-bundle="CPIAUCSL,PCEPI"]').classList.add("active");
      ["CPIAUCSL", "PCEPI"].forEach((sid) => {
        if (catalog.series.some((s) => s.id === sid)) selected.add(sid);
      });
      renderChoices();
      lock(false);
      await retrieve("saved");
    }
  } catch (e) {
    showError(e);
  }
})();
