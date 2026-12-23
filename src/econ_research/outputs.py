"""Deterministic chart, CSV, JSON, and pure-Python Excel (.xlsx) output generation."""
from __future__ import annotations

import csv
from datetime import date
import html
import io
from pathlib import Path
import time

from .excel_export import workbook_text, write_series_xlsx
from .fred import ResearchError, canonical, digest
from .io_safety import atomic_write_bytes, atomic_write_text

__all__ = [
    "chart_svg",
    "completed_output_bytes",
    "export_outputs",
    "workbook_text",
    "write_xlsx",
]


def chart_svg(data: dict) -> str:
    """Render a deterministic 1200x650 vector chart from normalized observations."""
    if data.get("schema_version") == 3:
        from .transformation_outputs import preview_svg
        return preview_svg(data)

    is_snapshot_provider = data.get("schema_version") in (5, 6, 7, 8)
    vintage = None if is_snapshot_provider else data["selected_vintages"][-1]
    is_native = data.get("schema_version") in (2, 5, 6, 7, 8)
    meta = data["metadata"]["snapshot" if is_snapshot_provider else vintage]
    rows = [r for r in data["observations"] if r["vintage_date"] == vintage]
    values = [r["value"] for r in rows if r["value"] is not None]
    if not values:
        return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 650">'
                '<text x="100" y="260">No observed values in this window</text></svg>')
    low, high = min(values), max(values)
    pad = max((high - low) * 0.12, high * 0.005, 0.01) if is_native else max((high - low) * 0.12, high * 0.005)
    low, high = low - pad, high + pad

    ordinals = [date.fromisoformat(r["observation_date"]).toordinal() for r in rows]
    left, right, top, bottom = 100, 1080, 145, 480
    span_x = max(1, ordinals[-1] - ordinals[0])
    x_pos = lambda idx: left + (ordinals[idx] - ordinals[0]) / span_x * (right - left)
    y_pos = lambda val: bottom - (val - low) / (high - low) * (bottom - top)

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="650" viewBox="0 0 1200 650">',
        '<rect width="1200" height="650" fill="white"/>',
        '<g font-family="Inter, Segoe UI, Arial, sans-serif" fill="#0f172a">',
    ]

    def add_text(px, py, text_val, size: int = 16, color: str = "#0f172a") -> None:
        parts.append(f'<text x="{px}" y="{py}" font-size="{size}" fill="{color}">{html.escape(str(text_val))}</text>')

    chart_title = (
        f"{meta.get('display_name', meta['title'])} ({data['series_id']})"
        if is_native
        else "Real gross domestic product (GDPC1)"
    )
    add_text(40, 42, chart_title, 21 if is_native and len(meta["title"]) > 65 else 26)

    if data.get("evidence_kind") == "synthetic fixture":
        provenance_line = "SYNTHETIC FIXTURE — NOT ECONOMIC EVIDENCE"
    elif is_snapshot_provider:
        provenance_line = f"Official {data['provider']} observations; retrieval snapshot, no historical vintage"
    else:
        provenance_line = "Official FRED/ALFRED observations"
    add_text(40, 72, provenance_line, 17, "#b91c1c" if data.get("evidence_kind") == "synthetic fixture" else "#475569")

    vintage_header = (
        f"Vintage {vintage} · {meta['units']} · {meta['seasonal_adjustment_short']} · {meta['frequency']}"
        if is_native
        else f"Vintage {vintage} · {data['metadata'][vintage]['units']} · SAAR · Quarterly"
    )
    if is_snapshot_provider:
        vintage_header = f"Retrieval snapshot · {meta['units']} · {meta['frequency']} · {meta['seasonal_adjustment']}"
    add_text(40, 101, vintage_header, 16)
    add_text(40, 124, "Level; no transformation. Vertical axis does not start at zero.", 14, "#475569")

    for tick_idx in range(5):
        val = low + (high - low) * tick_idx / 4
        yy = y_pos(val)
        parts.append(f'<line x1="{left}" x2="{right}" y1="{yy}" y2="{yy}" stroke="#e2e8f0"/>')
        if is_native:
            fmt_val = (
                f"{val:,.3f}"
                if high - low < 0.1
                else f"{val:,.2f}"
                if is_snapshot_provider and high - low < 1
                else f"{val:,.1f}"
            )
        else:
            fmt_val = f"{val:,.0f}"
        add_text(15, yy + 5, fmt_val, 14)

    segment: list[str] = []
    for idx, row in enumerate(rows):
        if row["value"] is None:
            if segment:
                parts.append(f'<polyline points="{" ".join(segment)}" fill="none" stroke="#145783" stroke-width="2.75"/>')
                segment = []
            continue
        xx, yy = x_pos(idx), y_pos(row["value"])
        segment.append(f"{xx:.3f},{yy:.3f}")
        parts.append(f'<circle cx="{xx:.3f}" cy="{yy:.3f}" r="3" fill="#145783"/>')
    if segment:
        parts.append(f'<polyline points="{" ".join(segment)}" fill="none" stroke="#145783" stroke-width="2.75"/>')

    tick_indices = (
        sorted({round(j * (len(rows) - 1) / min(5, len(rows) - 1)) for j in range(min(5, len(rows) - 1) + 1)})
        if len(rows) > 1
        else [0]
    )
    period_key = "period" if is_native else "quarter"
    for idx in tick_indices:
        add_text(x_pos(idx) - 27, 505, rows[idx][period_key], 14)

    last_obs = next(r for r in reversed(rows) if r["value"] is not None)
    add_text(40, 542, f"Latest nonmissing observation: {last_obs[period_key]} — {last_obs['value']:,.3f}", 16)
    source_line = (
        f"Source: {meta['source_agency']} via FRED/ALFRED · {meta['source_url']}"
        if is_native
        else "Source: BEA via FRED/ALFRED · https://fred.stlouisfed.org/series/GDPC1"
    )
    if is_snapshot_provider:
        source_line = f"Source: {meta['source_agency']} · {data['provider']} · {data['series_id']}"
    add_text(40, 569, source_line, 14)
    add_text(40, 593, f"Retrieved {last_obs['retrieved_at']} · Publication timestamp unknown", 13)
    add_text(
        40,
        617,
        "Missing values break the line. Preview uses latest selected vintage; CSV/XLSX include every selected vintage.",
        13,
    )
    parts.append("</g></svg>")

    result = "\n".join(parts)
    if is_snapshot_provider:
        result = (
            result.replace("Vintage None", "Retrieval snapshot (no vintage)")
            .replace("via FRED/ALFRED", f"via {data['provider']}")
            .replace(
                "Preview uses latest selected vintage; CSV/XLSX include every selected vintage.",
                "No historical vintage supplied; CSV/XLSX preserve this snapshot.",
            )
        )
    return result


def write_xlsx(data: dict, run: dict, output: Path, render: bool = False) -> None:
    """Write a complete Excel workbook for `data` into `output` using openpyxl."""
    del render  # Preserved parameter signature for CLI/API callers.
    view_rows = None
    if data.get("schema_version") == 3:
        from .transformations import chart_rows
        view_rows = chart_rows(data)
    write_series_xlsx(data, run, output, chart_rows=view_rows)


def completed_output_bytes(path: Path) -> bytes:
    """Bounded read of newly written files that sync/AV software may briefly lock."""
    for attempt in range(4):
        try:
            return path.read_bytes()
        except PermissionError:
            if attempt == 3:
                raise ResearchError(
                    "A completed output is temporarily locked. Retry the selection; existing files are preserved."
                ) from None
            time.sleep(0.1 * (attempt + 1))
    raise ResearchError("Unable to read output artifact.")


def export_outputs(data: dict, run: dict, output: Path, *, xlsx: bool = True, render: bool = False, bundle: dict | None = None) -> dict:
    """Write normalized JSON, CSV, SVG, HTML preview, and Excel workbook into a new output directory."""
    timer = time.perf_counter()
    output.mkdir(parents=True, exist_ok=False)

    if bundle is not None:
        atomic_write_bytes(output / "snapshot.json", canonical(bundle))
        run = {**run, "portable_snapshot": "snapshot.json"}
    elif "snapshot_file" in run:
        atomic_write_bytes(output / "snapshot.json", Path(run["snapshot_file"]).read_bytes())
        run = {**run, "portable_snapshot": "snapshot.json"}

    atomic_write_bytes(output / "normalized.json", canonical(data))

    columns = list(data["observations"][0])
    obs_buf = io.StringIO()
    writer = csv.DictWriter(obs_buf, fieldnames=columns)
    writer.writeheader()
    writer.writerows(data["observations"])
    atomic_write_text(output / "observations.csv", obs_buf.getvalue(), encoding="utf-8-sig")

    atomic_write_bytes(output / "metadata.json", canonical(data["metadata"]))
    atomic_write_bytes(output / "methods.json", canonical(data["methods"]))

    is_snapshot_provider = data.get("schema_version") in (5, 6, 7, 8)
    has_coverage_meta = data.get("schema_version") == 2 and bool(
        next(iter(data["metadata"].values())).get("coverage_version")
    )
    if is_snapshot_provider or has_coverage_meta:
        from .learning import learning_records
        atomic_write_bytes(output / "learning.json", canonical(learning_records(data)))

    if data.get("schema_version") == 3:
        from .learning import learning_records
        from .transformation_outputs import export_derived
        export_derived(data, output)
        atomic_write_bytes(output / "learning.json", canonical(learning_records(data)))

    v_buf = io.StringIO()
    v_writer = csv.writer(v_buf)
    v_writer.writerow(["provider_vintage_date", "observations_in_this_snapshot"])
    v_writer.writerows((v, v in data["selected_vintages"]) for v in data["available_vintages"])
    atomic_write_text(output / "available_vintages.csv", v_buf.getvalue(), encoding="utf-8-sig")

    svg = chart_svg(data)
    atomic_write_text(output / "preview.svg", svg, encoding="utf-8")

    extra_html = ""
    if data.get("schema_version") == 3:
        links = " · ".join(
            f'<a href="preview-{name}.svg">{html.escape(name)}</a>'
            for name in ["level", *data["analysis"]["transformations"]]
        )
        extra_html = (
            '<p><a href="derived.csv">Derived calculations and exact inputs</a> · '
            '<a href="source_history.csv">Source history</a></p>'
            f"<p>{links}</p>"
        )

    atomic_write_text(
        output / "preview.html",
        f'<!doctype html><html lang="en"><meta charset="utf-8"><title>{data["series_id"]} preview</title>'
        "<style>body{margin:24px;font-family:system-ui,sans-serif;background:#f8fafc}svg{max-width:100%;height:auto}</style>"
        + svg
        + '<p><a href="observations.csv">Underlying observations</a> · <a href="metadata.json">Metadata</a></p>'
        + extra_html
        + "</html>",
        encoding="utf-8",
    )

    if xlsx:
        write_xlsx(data, run, output, render=render)

    output_hashes = {p.name: digest(completed_output_bytes(p)) for p in sorted(output.iterdir()) if p.is_file()}
    final_run = {
        **run,
        "output_sha256": output_hashes,
        "export_seconds": round(time.perf_counter() - timer, 6),
    }
    atomic_write_bytes(output / "run.json", canonical(final_run))
    return final_run
