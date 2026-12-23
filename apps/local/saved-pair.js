"use strict";

const $ = (id) => document.getElementById(id);

let catalog = null;
let runs = [];
const unitChoices = { A: {}, B: {} };

const option = (value, label) => {
  const item = document.createElement("option");
  item.value = value;
  item.textContent = label;
  return item;
};

const selected = (side) => ({
  run_id: $("run" + side).value,
  vintage: $("vintage" + side).value,
});

function chooseConversionMethod(side) {
  const record = catalog?.series.find((item) => item.id === $("series" + side).value);
  const frequency = record?.frequency || "";
  const choices = frequency.startsWith("Monthly")
    ? [
        option("average", "Arithmetic average of 3 months"),
        option("sum", "Sum of 3 months"),
        option("last", "End-of-quarter month"),
        option("none", "No quarterly conversion"),
      ]
    : frequency.startsWith("Quarterly")
      ? [option("native", "Native quarterly (no conversion)")]
      : [option("none", "Unsupported frequency")];
  $("method" + side).replaceChildren(...choices);
}

function showError(error) {
  $("error").hidden = false;
  $("error").textContent = error.message || String(error);
  $("status").classList.remove("busy");
  $("status").textContent = "Pair comparison did not complete; underlying snapshots remain untouched.";
}

function chooseVintage(side) {
  const choices = unitChoices[side][$("vintage" + side).value] || [];
  $("unit" + side).replaceChildren(...choices.map((c) => option(c.units, c.label)));
  $("unitHint" + side).textContent =
    choices.length > 1
      ? "Optional display unit scaling available (native values preserved)."
      : "Native published units.";
}

async function chooseRun(side) {
  $("vintage" + side).replaceChildren();
  $("unit" + side).replaceChildren();
  const id = $("run" + side).value;
  if (!id) return null;
  const response = await fetch("/api/pair-run/" + encodeURIComponent(id));
  const data = await response.json();
  if (!response.ok) throw new Error(data.message);
  unitChoices[side] = data.unit_choices;
  $("vintage" + side).replaceChildren(
    ...data.saved_vintages.map((v) => option(v, v === "snapshot" ? "Agency retrieval snapshot" : `Vintage ${v}`))
  );
  $("vintage" + side).value = data.saved_vintages.at(-1);
  chooseVintage(side);
  return data;
}

async function chooseSeries(side) {
  chooseConversionMethod(side);
  const matches = runs
    .filter((r) => r.series_id === $("series" + side).value);
  $("run" + side).replaceChildren(
    option("", "Select a snapshot"),
    ...matches.map((r) =>
      option(
        r.id,
        `${r.bundled ? "[Baseline] " : ""}${r.name} · ${r.start} to ${r.end}`
      )
    )
  );
  $("vintage" + side).replaceChildren();
  $("unit" + side).replaceChildren();
  unitChoices[side] = {};
  if (matches.length) {
    $("run" + side).value = matches[0].id;
    return chooseRun(side);
  }
  return null;
}

for (const side of ["A", "B"]) {
  $("series" + side).onchange = () => chooseSeries(side).catch(showError);
  $("run" + side).onchange = () => chooseRun(side).catch(showError);
  $("vintage" + side).onchange = () => chooseVintage(side);
}

function renderRecessionContext(data) {
  const context = data.recession_context;
  $("recessionInfo").hidden = !context;
  if (!context) return;
  $("recessionMeaning").textContent =
    "Historical NBER peak-to-trough recession intervals (retrospective context, not a real-time trading rule).";
  $("recessionMeaningDetail").textContent = context.meaning;
  $("recessionAssumptions").replaceChildren(
    ...context.assumptions.map((value) => {
      const li = document.createElement("li");
      li.textContent = value;
      return li;
    })
  );
  const srcLink = document.createElement("a");
  srcLink.href = context.source_url;
  srcLink.target = "_blank";
  srcLink.rel = "noreferrer";
  srcLink.textContent = context.source + " ↗";
  $("recessionSource").replaceChildren(
    srcLink,
    document.createTextNode(` · Chronology updated ${context.source_updated}.`)
  );
  $("recessionBoundaries").textContent = `Monthly: ${context.monthly_convention} · Quarterly: ${context.quarterly_convention}`;
}

function renderRebasing(data) {
  const rebase = data.rebasing;
  $("rebaseResult").hidden = rebase.status !== "available";
  $("rebaseStatus").textContent =
    rebase.status === "available"
      ? `Normalized to 100 on shared base date ${rebase.base_date}.`
      : rebase.reason;
  $("rebaseChart").replaceChildren();
  $("rebaseObservation").replaceChildren();
  $("rebaseHead").replaceChildren();
  $("rebaseRows").replaceChildren();
  if (rebase.status !== "available") return;

  $("rebaseSummary").textContent = `Base ${rebase.base_date} = 100 · Window ${data.start} to ${data.end}.`;
  const svg = new DOMParser().parseFromString(rebase.svg, "image/svg+xml").documentElement;
  svg.removeAttribute("height");
  $("rebaseChart").append(svg);

  $("rebaseMeaning").textContent = rebase.meaning;
  $("rebaseAssumptions").replaceChildren(
    ...rebase.assumptions.map((v) => {
      const li = document.createElement("li");
      li.textContent = v;
      return li;
    })
  );
  $("rebaseHead").replaceChildren(
    ...["Observation Date", ...data.series.map((s) => `${s.series_id} (Base = 100; native ${s.source_units})`)].map(
      (lbl) => {
        const th = document.createElement("th");
        th.textContent = lbl;
        return th;
      }
    )
  );
  $("rebaseRows").replaceChildren(
    ...rebase.rows.map((row) => {
      const tr = document.createElement("tr");
      const dt = document.createElement("td");
      dt.textContent = row.observation_date;
      tr.append(dt);
      for (const s of data.series) {
        const cell = document.createElement("td");
        const val = document.createElement("strong");
        const st = document.createElement("small");
        val.textContent = row.display[s.series_id] ?? "—";
        st.textContent = row.statuses[s.series_id];
        cell.append(val, st);
        tr.append(cell);
      }
      return tr;
    })
  );
  $("rebaseObservation").replaceChildren(
    ...rebase.rows.map((row) => option(row.observation_date, row.observation_date))
  );
  $("rebaseObservation").value = rebase.base_date;
  const showMath = () => {
    const row = rebase.rows.find((item) => item.observation_date === $("rebaseObservation").value);
    if (!row) return;
    $("rebaseMath").replaceChildren(
      ...data.series.map((s) => {
        const p = document.createElement("p");
        p.textContent = row.math[s.series_id];
        return p;
      })
    );
  };
  $("rebaseObservation").onchange = showMath;
  showMath();
}

function renderConversion(data) {
  const conversion = data.conversion;
  $("conversionResult").hidden = conversion.status !== "available";
  $("conversionStatus").textContent =
    conversion.status === "available"
      ? "Complete calendar quarters aggregated using explicit monthly-to-quarterly methods."
      : conversion.reason;
  $("conversionCharts").replaceChildren();
  $("conversionObservation").replaceChildren();
  $("conversionHead").replaceChildren();
  $("conversionRows").replaceChildren();
  if (conversion.status !== "available") return;

  $("conversionSummary").textContent = conversion.series
    .map((s) => `${s.series_id}: ${s.method_label} (${s.source_frequency} → Quarterly ${s.units})`)
    .join("  ·  ");

  $("conversionCharts").replaceChildren(
    ...conversion.charts.map((chart) => {
      const panel = document.createElement("section");
      const heading = document.createElement("h3");
      heading.textContent = `Quarterly ${chart.series_ids.join(" + ")} (${chart.units})`;
      panel.append(heading);
      if (chart.svg) {
        const svg = new DOMParser().parseFromString(chart.svg, "image/svg+xml").documentElement;
        svg.removeAttribute("height");
        panel.append(svg);
      }
      return panel;
    })
  );

  $("conversionMeaning").textContent = conversion.meaning;
  $("conversionAssumptions").replaceChildren(
    ...conversion.assumptions.map((v) => {
      const li = document.createElement("li");
      li.textContent = v;
      return li;
    })
  );
  $("conversionHead").replaceChildren(
    ...["Calendar Quarter", ...conversion.series.map((s) => `${s.series_id} · ${s.method_label} (${s.units})`)].map(
      (lbl) => {
        const th = document.createElement("th");
        th.textContent = lbl;
        return th;
      }
    )
  );
  $("conversionRows").replaceChildren(
    ...conversion.rows.map((row) => {
      const tr = document.createElement("tr");
      const pd = document.createElement("td");
      pd.textContent = row.period;
      tr.append(pd);
      for (const s of conversion.series) {
        const cell = document.createElement("td");
        const val = document.createElement("strong");
        const st = document.createElement("small");
        val.textContent = row.display[s.series_id] ?? "—";
        st.textContent = row.statuses[s.series_id];
        cell.append(val, st);
        tr.append(cell);
      }
      return tr;
    })
  );
  $("conversionObservation").replaceChildren(...conversion.rows.map((row) => option(row.period, row.period)));
  const showMath = () => {
    const row = conversion.rows.find((item) => item.period === $("conversionObservation").value);
    if (!row) return;
    $("conversionMath").replaceChildren(
      ...conversion.series.map((s) => {
        const p = document.createElement("p");
        p.textContent = row.math[s.series_id];
        return p;
      })
    );
  };
  $("conversionObservation").onchange = showMath;
  showMath();
}

function render(data) {
  $("result").hidden = false;
  $("mode").textContent =
    data.chart_mode === "shared axis"
      ? "Shared vertical scale: displayed units and economic concept match."
      : `Independent panels & vertical scales (${data.axis_reason}).`;
  $("note").textContent = data.note;

  renderRecessionContext(data);

  $("provenance").replaceChildren(
    ...data.series.map((s) => {
      const sec = document.createElement("section");
      const h3 = document.createElement("h3");
      const p = document.createElement("p");
      const a = document.createElement("a");
      h3.textContent = `${s.title} (${s.series_id})`;
      p.className = "hint";
      p.textContent = `${s.units} · ${s.frequency} · ${s.source_agency} · ${
        s.vintage ? "Vintage " + s.vintage : s.vintage_kind
      } · SHA-256 ${s.snapshot_id.slice(0, 12)}…`;
      a.href = s.source_url;
      a.target = "_blank";
      a.rel = "noreferrer";
      a.textContent = "Primary source series ↗";
      sec.append(h3, p, a);
      return sec;
    })
  );

  const scatter = data.scatter;
  $("scatterSummary").textContent = `${scatter.paired_count} exact-date paired observations (${scatter.excluded_count} dates excluded) · ${data.start} to ${data.end}`;
  $("scatterAxes").textContent = `X-Axis: ${data.series[0].title} (${data.series[0].series_id}, ${data.series[0].units})  ·  Y-Axis: ${data.series[1].title} (${data.series[1].series_id}, ${data.series[1].units})`;

  if (scatter.stats) {
    $("scatterStatsGrid").hidden = false;
    $("statPairN").textContent = String(scatter.stats.n);
    $("statExcluded").textContent = `${scatter.excluded_count} unmatched/missing`;
    $("statPearsonR").textContent =
      scatter.stats.pearson_r !== null ? scatter.stats.pearson_r.toFixed(4) : "Undefined (constant)";
    if (scatter.stats.ols) {
      $("statOlsSlope").textContent = scatter.stats.ols.slope.toFixed(4);
      $("statOlsIntercept").textContent = `Intercept β₀ = ${scatter.stats.ols.intercept.toFixed(3)}`;
      $("statOlsR2").textContent = scatter.stats.ols.r2 !== null ? scatter.stats.ols.r2.toFixed(4) : "—";
      $("statResidSd").textContent =
        scatter.stats.ols.residual_sd !== null
          ? `Residual σ = ${scatter.stats.ols.residual_sd.toFixed(3)}`
          : "df = 0";
    } else {
      $("statOlsSlope").textContent = "—";
      $("statOlsIntercept").textContent = "Zero X variance";
      $("statOlsR2").textContent = "—";
      $("statResidSd").textContent = "—";
    }
  } else {
    $("scatterStatsGrid").hidden = true;
  }

  $("scatterMessage").textContent = !scatter.compatible_frequencies
    ? "Native frequencies differ (e.g., Monthly vs. Quarterly); inspect the Derived Quarterly Comparison panel below for cross-frequency pairing."
    : scatter.paired_count === 0
      ? "Zero overlapping exact-date pairs in this date window."
      : "Descriptive bivariate sample statistics over exact-date observations (levels correlation/OLS does not establish structural causality).";

  if (scatter.stats) {
    const [x,y] = data.series;
    $("scatterMessage").textContent = (scatter.stats.ols ?
      `Slope in ${y.units} per unit of ${x.series_id} (${x.units}). ` : "") +
      "Common trends, policy responses, serial dependence and breaks can dominate a levels regression. Check alternative dates or growth rates before interpreting this association. No causal inference.";
  }
  $("scatterChart").replaceChildren();
  if (scatter.svg) {
    const svg = new DOMParser().parseFromString(scatter.svg, "image/svg+xml").documentElement;
    svg.removeAttribute("height");
    $("scatterChart").append(svg);
  }
  $("scatterExclusions").replaceChildren(
    ...Object.entries(scatter.excluded_by_reason).map(([reason, count]) => {
      const li = document.createElement("li");
      li.textContent = `${count} date(s): ${reason}`;
      return li;
    })
  );

  renderRebasing(data);
  renderConversion(data);

  $("charts").replaceChildren(
    ...data.charts.map((chart) => {
      const panel = document.createElement("section");
      const h3 = document.createElement("h3");
      h3.textContent = `${chart.series_ids.join(" + ")} · ${chart.units}${
        data.chart_mode === "separate panels" ? " (Independent scale)" : ""
      }`;
      panel.append(h3);
      if (chart.recession_context) {
        const note = document.createElement("p");
        note.className = "hint";
        note.textContent =
          chart.recession_context.status === "available"
            ? `NBER recession shading active (${chart.recession_context.shaded_observation_dates.length} shaded observations).`
            : chart.recession_context.reason;
        panel.append(note);
      }
      if (chart.svg) {
        const svg = new DOMParser().parseFromString(chart.svg, "image/svg+xml").documentElement;
        svg.removeAttribute("height");
        panel.append(svg);
      }
      return panel;
    })
  );

  $("head").replaceChildren(
    ...[
      "Observation Date",
      ...data.series.map((s) => `${s.series_id} (${s.units} · ${s.frequency})`),
      "Scatter Pairing",
    ].map((lbl) => {
      const th = document.createElement("th");
      th.textContent = lbl;
      return th;
    })
  );

  $("rows").replaceChildren(
    ...data.rows.map((row) => {
      const tr = document.createElement("tr");
      const dt = document.createElement("td");
      dt.textContent = row.observation_date;
      tr.append(dt);
      for (const s of data.series) {
        const cell = document.createElement("td");
        const val = document.createElement("strong");
        const st = document.createElement("small");
        val.textContent = row.values[s.series_id] === null ? "—" : String(row.values[s.series_id]);
        st.textContent = row.statuses[s.series_id];
        cell.append(val, st);
        tr.append(cell);
      }
      const sc = document.createElement("td");
      sc.textContent = row.scatter_status;
      tr.append(sc);
      return tr;
    })
  );

  $("status").classList.remove("busy");
  $("status").textContent = `Pair analysis complete · ${data.rows.length} aligned dates (${scatter.paired_count} exact-date pairs).`;
}

async function runPairComparison() {
  try {
    $("error").hidden = true;
    $("status").classList.add("busy");
    $("status").textContent = "Aligning snapshots & computing bivariate diagnostics…";
    if (!selected("A").run_id || !selected("B").run_id || !selected("A").vintage || !selected("B").vintage) {
      throw new Error("Select a valid snapshot and vintage for both Series X and Series Y.");
    }
    const response = await fetch("/api/saved-pair", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Research-Token": ResearchPresentation.getToken() },
      body: JSON.stringify({
        selections: [selected("A"), selected("B")],
        start: $("from").value,
        end: $("to").value,
        base_date: $("baseDate").value || null,
        show_recessions: $("showRecessions").checked,
        conversion_methods: [$("methodA").value, $("methodB").value],
        display_units: [$("unitA").value, $("unitB").value],
      }),
    });
    const submitted = await response.json();
    if (!response.ok) throw new Error(submitted.message);
    for (;;) {
      await new Promise((resolve) => setTimeout(resolve, 120));
      const task = await (await fetch("/api/jobs/" + submitted.job_id)).json();
      if (task.status === "failed") throw new Error(task.message);
      if (task.status === "complete") {
        render(task.result);
        break;
      }
    }
  } catch (error) {
    showError(error);
  }
}

$("compare").onclick = runPairComparison;

(async () => {
  try {
    catalog = await (await fetch("/api/catalog")).json();
    runs = catalog.runs;
    const ids = new Set(runs.map((r) => r.series_id));
    const series = catalog.series
      .filter((s) => s.analysis_supported && ids.has(s.id))
      .sort((a, b) => a.name.localeCompare(b.name));

    for (const side of ["A", "B"]) {
      $("series" + side).replaceChildren(
        option("", "Select a saved indicator"),
        ...series.map((s) => option(s.id, `${s.name} (${s.id}) · ${s.units}`))
      );
      chooseConversionMethod(side);
    }

    const defaultA = ids.has("UNRATE") ? "UNRATE" : series[0]?.id;
    const defaultB = ids.has("FEDFUNDS")
      ? "FEDFUNDS"
      : ids.has("CPIAUCSL") && defaultA !== "CPIAUCSL"
        ? "CPIAUCSL"
        : series.find((s) => s.id !== defaultA)?.id;

    if (defaultA && defaultB) {
      $("seriesA").value = defaultA;
      $("seriesB").value = defaultB;
      const infoA = await chooseSeries("A");
      const infoB = await chooseSeries("B");
      if (infoA && infoB) {
        const endIso = [infoA.end, infoB.end].sort()[0];
        const minYear = Math.max(Number(endIso.slice(0, 4)) - 6, Number(infoA.start.slice(0, 4)), Number(infoB.start.slice(0, 4)));
        $("to").value = endIso;
        $("from").value = `${minYear}-01-01`;
        $("baseDate").value = `${minYear}-01-01`;
        await runPairComparison();
        return;
      }
    }

    $("to").value = catalog.today;
    $("from").value = `${Number(catalog.today.slice(0, 4)) - 5}-01-01`;
    $("status").textContent = `${series.length} series with local snapshots ready for bivariate comparison.`;
  } catch (error) {
    showError(error);
  }
})();
