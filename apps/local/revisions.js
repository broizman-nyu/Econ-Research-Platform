"use strict";

const $ = (id) => document.getElementById(id);
const P = ResearchPresentation;

let report = null;
let currentSvgString = "";

function buildRevisionSvg(rows, earlierVintage, laterVintage, units) {
  const comparable = rows.filter((r) => r.signed_revision !== null);
  if (!comparable.length) {
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 280"><rect width="1100" height="280" fill="white"/><text x="550" y="140" text-anchor="middle" font-family="sans-serif" font-size="15" fill="#64748b">No comparable multi-vintage quarters available.</text></svg>';
  }

  const diffs = comparable.map((r) => Number(r.signed_revision));
  const maxAbs = (Math.max(...diffs.map(Math.abs)) || 1) * 1.18;
  const sparse = diffs.filter(x => x !== 0).length <= 4;
  const width = 1120;
  const height = 340;
  const left = 82;
  const right = 1090;
  const top = 36;
  const bottom = 278;
  const zeroY = top + (bottom - top) / 2;
  const yScale = (val) => zeroY - (val / maxAbs) * ((bottom - top) / 2);
  const slotW = (right - left) / comparable.length;
  const barW = Math.min(34, slotW * 0.68);

  const parts = [
    `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">`,
    `<rect width="${width}" height="${height}" fill="white"/>`,
    `<g font-family="Inter, Segoe UI, Arial, sans-serif">`,
  ];

  for (const frac of [-1, -0.5, 0, 0.5, 1]) {
    const val = (maxAbs / 1.18) * frac;
    const yy = yScale(val);
    const isZero = frac === 0;
    parts.push(
      `<line x1="${left}" x2="${right}" y1="${yy.toFixed(1)}" y2="${yy.toFixed(1)}" stroke="${
        isZero ? "#475569" : "#e2e8f0"
      }" stroke-width="${isZero ? "1.5" : "1"}"/>`
    );
    parts.push(
      `<text x="${left - 10}" y="${(yy + 4).toFixed(1)}" text-anchor="end" font-size="12" fill="#475569">${
        val > 0 ? "+" : ""
      }${val.toFixed(maxAbs < 0.1 ? 4 : maxAbs < 2 ? 2 : 1)}</text>`
    );
  }

  comparable.forEach((row, idx) => {
    const val = Number(row.signed_revision);
    const cx = left + idx * slotW + slotW / 2;
    const bx = cx - barW / 2;
    const yy = yScale(val);
    const barTop = Math.min(zeroY, yy);
    const barH = Math.abs(yy - zeroY);
    const fill = val >= 0 ? "#0f766e" : "#c2410c";
    parts.push(
      `<rect class="rev-bar" data-obs="${row.observation_date}" x="${bx.toFixed(1)}" y="${barTop.toFixed(1)}" width="${barW.toFixed(
        1
      )}" height="${barH.toFixed(4)}" rx="2" fill="${fill}"><title>${row.period}: ${
        row.signed_revision
      } ${units} (${earlierVintage} → ${laterVintage})</title></rect>`
    );

    if (val !== 0 && sparse) {
      const y = val > 0 ? yy - 6 : yy + 14;
      parts.push(`<text x="${cx}" y="${y}" font-size="13" text-anchor="middle" fill="${fill}">${val > 0 ? "+" : ""}${val.toFixed(3)}</text>`);
    }
    const step = comparable.length > 18 ? Math.ceil(comparable.length / 10) : 2;
    if ((idx % step === 0 && (comparable.length-1-idx)*slotW > 65) || idx === comparable.length-1) {
      parts.push(
        `<text x="${cx.toFixed(1)}" y="${bottom + 20}" text-anchor="middle" font-size="11.5" fill="#475569">${
          row.period
        }</text>`
      );
    }
  });

  parts.push(
    `<text x="${left}" y="20" font-size="12" fill="#64748b">Units: ${units} · Teal = upward revision, Rust = downward revision</text>`
  );
  parts.push("</g></svg>");
  return parts.join("\n");
}

function updateRevisionSummary() {
  const comparable = report.rows.filter((r) => r.signed_revision !== null);
  $("kpiVintages").textContent = [report.earlier_vintage, report.later_vintage].map(v=>v.replaceAll("-", "‑")).join(" → ");
  $("kpiComparableCount").textContent = `${comparable.length} of ${report.rows.length} quarters comparable`;

  const values = comparable.map(r => Number(r.signed_revision));
  const changed = values.filter(v => v !== 0);
  const mean = arr => arr.reduce((a,b) => a + b, 0) / arr.length;
  const abs = values.map(Math.abs).sort((a,b) => a - b);
  const median = (abs[Math.floor((abs.length-1)/2)] + abs[Math.floor(abs.length/2)]) / 2;
  $("kpiMeanRev").textContent = values.length ? mean(values).toFixed(3) : "—";
  $("distribution").textContent = !values.length ? "No comparable observations" :
    `${changed.length} revised (${(100*changed.length/values.length).toFixed(1)}%) · ${values.length-changed.length} unchanged · Mean absolute ${mean(abs).toFixed(3)} · Median absolute ${median.toFixed(3)} · Mean signed, revised only ${changed.length ? mean(changed).toFixed(3) : "—"} · Billions of chained 2017 dollars`;
  for (const [id, sign] of [["kpiMaxUp",1],["kpiMaxDown",-1]]) {
    const best = comparable.filter(r => sign * Number(r.signed_revision) > 0)
      .sort((a,b) => sign * (b.signed_revision - a.signed_revision))[0];
    $(id).textContent = best ? (sign > 0 ? "+" : "") + Number(best.signed_revision).toFixed(3) : "—";
    $(id+"Period").textContent = best ? best.period : "None observed";
  }
}

function renderTable() {
  $("thEarlier").textContent = `Vintage ${report.earlier_vintage}`;
  $("thLater").textContent = `Vintage ${report.later_vintage}`;
  const selectedDate = $("period").value;

  $("revisionTableRows").replaceChildren(
    ...[...report.rows].reverse().map((row) => {
      const tr = document.createElement("tr");
      tr.className = "clickable-row";
      if (row.observation_date === selectedDate) {
        tr.classList.add("selected");
      }
      if (row.signed_revision === null) {
        tr.classList.add("missing");
      }
      tr.onclick = () => {
        $("period").value = row.observation_date;
        renderSelectedQuarter();
      };
      const cells = [
        row.period,
        row.earlier_value ?? "—",
        row.later_value ?? "—",
        row.signed_revision ?? "—",
        row.percent_revision !== null && row.percent_revision !== undefined
          ? `${row.percent_revision >= 0 ? "+" : ""}${row.percent_revision.toFixed(3)}%`
          : "—",
        ...[row.earlier_growth, row.later_growth, row.growth_revision_pp].map(v => v == null ? "—" : v.toFixed(3)),
        row.status,
      ];
      cells.forEach((text, idx) => {
        const td = document.createElement("td");
        if (idx >= 1 && idx <= 7) td.className = "num-col";
        if (idx === 3 && row.signed_revision !== null) {
          const v = Number(row.signed_revision);
          if (v > 0) td.classList.add("rev-pos");
          else if (v < 0) td.classList.add("rev-neg");
        }
        td.textContent = text;
        tr.append(td);
      });
      return tr;
    })
  );
}

function renderSelectedQuarter() {
  const row = report.rows.find((item) => item.observation_date === $("period").value);
  if (!row) return;
  $("periodTitle").textContent = `${row.period} Reference Quarter`;
  $("identity").textContent = `${report.source_agency} · FRED/ALFRED · ${report.series_id} · ${report.units} · ${report.frequency} · ${report.seasonal_adjustment}`;
  $("earlierTitle").textContent = `Earlier Vintage (${report.earlier_vintage})`;
  $("laterTitle").textContent = `Later Vintage (${report.later_vintage})`;
  $("earlierValue").textContent =
    row.earlier_value === null || row.earlier_value === "." ? "Unavailable" : row.earlier_value;
  $("laterValue").textContent =
    row.later_value === null || row.later_value === "." ? "Unavailable" : row.later_value;
  $("difference").textContent =
    row.signed_revision === null ? "Unavailable" : `${row.signed_revision} ${report.units}`;
  $("pctDifference").textContent =
    row.percent_revision !== null && row.percent_revision !== undefined
      ? `Relative level revision: ${row.percent_revision >= 0 ? "+" : ""}${row.percent_revision.toFixed(4)}%`
      : "Same observation quarter comparison.";
  $("earlierRetrieval").textContent = `Retrieved (UTC): ${row.earlier_retrieved_at || "unknown"}`;
  $("laterRetrieval").textContent = `Retrieved (UTC): ${row.later_retrieved_at || "unknown"}`;
  const fmt = v => v == null ? "—" : v.toFixed(2) + "%";
  $("growth").textContent = `${row.period}   /   Annualized growth   ${fmt(row.earlier_growth)} → ${fmt(row.later_growth)}   ·   Revision ${row.growth_revision_pp > 0 ? "+" : ""}${row.growth_revision_pp == null ? "—" : row.growth_revision_pp.toFixed(2)+" pp"}`;
  $("status").textContent = `Status: ${row.status}`;
  $("method").textContent = report.method;
  $("publication").textContent = report.publication_note;
  $("source").href = report.source_url;
  $("snapshot").textContent = report.snapshot_id;
  $("earlierHash").textContent = row.earlier_response_sha256 || "unknown";
  $("laterHash").textContent = row.later_response_sha256 || "unknown";

  renderTable();
}

async function loadReport(data) {
  report = data;
  const pairs = data.pairs || [{earlier:data.earlier_vintage, later:data.later_vintage, run_id:""}];
  $("vintagePair").replaceChildren(...pairs.map(p => new Option(p.earlier+" → "+p.later, p.run_id)));
  $("vintagePair").value = data.selected_pair || "";
  $("vintagePair").disabled = pairs.length < 2;
  $("period").replaceChildren(
    ...report.rows.map((row) => {
      const opt = document.createElement("option");
      opt.value = row.observation_date;
      opt.textContent = `${row.period}${row.signed_revision ? ` (${row.signed_revision})` : ""}`;
      return opt;
    })
  );
  const lastComparable = [...report.rows].reverse().find((r) => r.signed_revision !== null) || report.rows.at(-1);
  $("period").value = lastComparable.observation_date;
  $("result").hidden = false;

  updateRevisionSummary();
  drawChart();
}

function drawChart() {
  const growth = $("revisionMeasure").value === "growth";
  $("revisionChart").setAttribute("aria-label",growth ? "Real GDP growth revisions in percentage points" : "Real GDP level revisions in billions of chained 2017 dollars");
  const rows = growth ? report.rows.map(r => ({...r, signed_revision:r.growth_revision_pp})) : report.rows;
  currentSvgString = buildRevisionSvg(rows, report.earlier_vintage, report.later_vintage,
    growth ? "Annualized growth revision (pp)" : report.units);
  $("revisionChart").innerHTML = currentSvgString;
  $("revisionChart")
    .querySelectorAll("rect[data-obs]")
    .forEach((bar) => {
      bar.onclick = () => {
        $("period").value = bar.dataset.obs;
        renderSelectedQuarter();
      };
    });

  $("revSvgBtn").onclick = () =>
    P.downloadBlob(new Blob([P.figure(currentSvgString, report)], { type: "image/svg+xml" }), "GDPC1-vintage-revisions.svg");
  $("revPngBtn").onclick = () => P.exportSvgAsPng(P.figure(currentSvgString, report), "GDPC1-vintage-revisions.png");

  renderSelectedQuarter();
}

$("period").onchange = renderSelectedQuarter;

$("revisionMeasure").onchange = drawChart;
$("vintagePair").onchange = async () => {
  $("vintagePair").disabled = true;
  try {
    const response = await fetch("/api/revisions?pair="+encodeURIComponent($("vintagePair").value));
    if (!response.ok) throw new Error("Could not verify that saved GDP comparison.");
    await loadReport(await response.json());
    $("error").hidden = true;
    $("refreshStatus").textContent = "Saved ALFRED vintages";
  } catch (error) {
    $("vintagePair").value = report.selected_pair;
    $("vintagePair").disabled = false;
    $("error").hidden = false;
    $("error").textContent = error.message;
  }
};

$("refreshRevision").onclick = async () => {
  $("refreshRevision").disabled = true;
  $("error").hidden = true;
  $("refreshStatus").textContent = "Querying live ALFRED GDPC1 vintages…";
  try {
    const catalog = await (await fetch("/api/catalog")).json();
    if (catalog.offline) {
      throw new Error("Offline mode active: live ALFRED retrieval is disabled. Baseline vintage snapshot remains active.");
    }
    const response = await fetch("/api/revisions/refresh", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Research-Token": P.getToken() },
      body: "{}",
    });
    const submitted = await response.json();
    if (!response.ok) throw new Error(submitted.message || "Refresh request failed.");
    for (;;) {
      await new Promise((resolve) => setTimeout(resolve, 200));
      const job = await (await fetch("/api/jobs/" + submitted.job_id)).json();
      if (job.status === "failed") throw new Error(job.message);
      if (job.status === "complete") {
        const current = await fetch("/api/revisions");
        const updated = current.ok ? await current.json() : job.result;
        await loadReport(updated.later_vintage >= job.result.later_vintage ? updated : job.result);
        $("refreshStatus").textContent = `${job.result.refresh_note} Checked ${job.result.refresh_checked_at}.`;
        break;
      }
    }
  } catch (error) {
    $("error").hidden = false;
    $("error").textContent = error.message;
    $("refreshStatus").textContent = "Live refresh unavailable; verified local vintage snapshot remains displayed.";
  } finally {
    $("refreshRevision").disabled = false;
  }
};

(async () => {
  try {
    const response = await fetch("/api/revisions");
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || "Revision snapshot unavailable.");
    await loadReport(data);
  } catch (error) {
    $("error").hidden = false;
    $("error").textContent = error.message;
  }
})();
