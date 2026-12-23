"""Pure-Python Excel (.xlsx) workbook builder using openpyxl.

Replaces the legacy Node runtime with portable, deterministic, zero-external-binary
spreadsheet generation for single-series runs and multi-series comparisons.
"""
from __future__ import annotations

from datetime import datetime
import io
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zipfile

from openpyxl import Workbook
from openpyxl.chart import LineChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .io_safety import atomic_write_bytes

HEADER_FILL = PatternFill( fill_type="solid", start_color="16324F", end_color="16324F")
ZEBRA_FILL = PatternFill(fill_type="solid", start_color="F8FAFC", end_color="F8FAFC")
HEADER_FONT = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="0F172A")
SUBTITLE_FONT = Font(name="Calibri", size=10, italic=True, color="475569")
BODY_FONT = Font(name="Calibri", size=10, color="0F172A")
THIN_BORDER = Border(bottom=Side(style="thin", color="E2E8F0"))

_ISO_TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T")
_FORMULA_PREFIXES = ("=", "+", "-", "@")


def workbook_text(value):
    """Normalize display strings for Excel cells while preserving exact values in JSON/CSV."""
    if not isinstance(value, str):
        return value
    cleaned = value.replace("\r\n", "\n")
    if _ISO_TIMESTAMP_RE.match(cleaned):
        return f"UTC: {cleaned}"
    return cleaned


def _parse_iso_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(f"{value[:10]}T00:00:00")


def _safe_cell_value(cell, value, *, text_only: bool = False) -> None:
    """Assign a cell value safely without allowing unintended Excel formula evaluation."""
    if value is None:
        cell.value = None
        return
    if isinstance(value, str):
        display = workbook_text(value)
        cell.value = display
        if text_only or display.startswith(_FORMULA_PREFIXES) or re.match(r"^\d{4}-\d{2}-\d{2}", display):
            cell.data_type = "s"
            cell.number_format = "@"
    else:
        cell.value = value


def _build_styled_sheet(
    wb: Workbook,
    name: str,
    title: str,
    subtitle: str,
    headers: list[str],
    rows: list[list],
    widths: list[int],
    *,
    date_columns: set[int] | None = None,
    number_columns: dict[int, str] | None = None,
    text_columns: set[int] | None = None,
    wrap_columns: set[int] | None = None,
    merge_banner_cols: int | None = None,
):
    ws = wb.create_sheet(title=name)
    ws.views.sheetView[0].showGridLines = False
    date_columns = date_columns or set()
    number_columns = number_columns or {}
    text_columns = text_columns or set()
    wrap_columns = wrap_columns or set()

    c1 = ws.cell(row=1, column=1)
    _safe_cell_value(c1, title)
    c1.font = TITLE_FONT

    c2 = ws.cell(row=2, column=1)
    _safe_cell_value(c2, subtitle)
    c2.font = SUBTITLE_FONT

    if merge_banner_cols and merge_banner_cols > 1:
        for r_idx in (1, 2):
            ws.merge_cells(start_row=r_idx, start_column=1, end_row=r_idx, end_column=merge_banner_cols)
            ws.cell(row=r_idx, column=1).alignment = Alignment(wrap_text=True, vertical="center")
            ws.row_dimensions[r_idx].height = 30

    ws.row_dimensions[4].height = 30
    for col_idx, header in enumerate(headers, start=1):
        hc = ws.cell(row=4, column=col_idx)
        _safe_cell_value(hc, header)
        hc.fill = HEADER_FILL
        hc.font = HEADER_FONT
        hc.alignment = Alignment(
            horizontal="right" if (col_idx - 1) in number_columns else "left",
            vertical="center",
            wrap_text=True,
        )

    for row_offset, row_values in enumerate(rows):
        excel_row = 5 + row_offset
        ws.row_dimensions[excel_row].height = 22
        is_even = row_offset % 2 == 1
        for col_zero, raw_val in enumerate(row_values):
            col_idx = col_zero + 1
            cell = ws.cell(row=excel_row, column=col_idx)
            if col_zero in date_columns and isinstance(raw_val, datetime):
                cell.value = raw_val
                cell.number_format = "yyyy-mm-dd"
            elif col_zero in text_columns:
                _safe_cell_value(cell, raw_val, text_only=True)
            else:
                _safe_cell_value(cell, raw_val)
                if col_zero in number_columns and isinstance(raw_val, (int, float)) and not isinstance(raw_val, bool):
                    cell.number_format = number_columns[col_zero]

            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if is_even:
                cell.fill = ZEBRA_FILL
            if col_zero in wrap_columns:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
            elif col_zero in number_columns:
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(vertical="center")

    for col_zero, width in enumerate(widths):
        ws.column_dimensions[get_column_letter(col_zero + 1)].width = width

    if len(rows) > 8:
        ws.freeze_panes = "A5"

    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    return ws


def _inject_cached_formula_values(xlsx_bytes: bytes, sheet_index_1based: int, cached_by_coord: dict[str, float]) -> bytes:
    """Populate cached <v> elements on formula cells so data_only=True readers see evaluated values."""
    if not cached_by_coord:
        return xlsx_bytes
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    ET.register_namespace("", ns)
    target_member = f"xl/worksheets/sheet{sheet_index_1based}.xml"
    src_buf = io.BytesIO(xlsx_bytes)
    dst_buf = io.BytesIO()
    with zipfile.ZipFile(src_buf, "r") as zin, zipfile.ZipFile(dst_buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            raw = zin.read(item.filename)
            if item.filename == target_member:
                root = ET.fromstring(raw)
                for cell_el in root.findall(f".//{{{ns}}}c"):
                    coord = cell_el.attrib.get("r")
                    if coord in cached_by_coord and cached_by_coord[coord] is not None:
                        v_el = cell_el.find(f"{{{ns}}}v")
                        if v_el is None:
                            v_el = ET.SubElement(cell_el, f"{{{ns}}}v")
                        v_el.text = repr(float(cached_by_coord[coord]))
                raw = ET.tostring(root, encoding="utf-8", xml_declaration=True)
            zout.writestr(item, raw)
    return dst_buf.getvalue()


def _finish_book(wb):
    """Preserve the data ranges and formula cache while setting print defaults."""
    for sheet in wb:
        sheet.sheet_view.showGridLines = False
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.sheet_properties.tabColor = "126C74" if sheet.title == "Chart data" else "244863"
        sheet.page_setup.orientation = "landscape"
        sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
        sheet.print_title_rows = "1:4" if sheet.freeze_panes == "A5" else "1:1"
        sheet.oddFooter.left.text = "U.S. Macro Research  |  &A"
        sheet.oddFooter.right.text = "&P / &N"
        if sheet.freeze_panes == "A5":
            sheet.row_dimensions[2].height = 58
            sheet.auto_filter.ref = f"A4:{get_column_letter(sheet.max_column)}{sheet.max_row}"
        for chart in sheet._charts:
            chart.display_blanks = "gap"
            chart.x_axis.tickLblSkip = max(1, (sheet.max_row - 4) // 7)
            chart.x_axis.numFmt = "mmm yy"
            chart.x_axis.title = None
            chart.x_axis.tickLblPos = "low"
            if chart.legend:
                chart.legend.overlay = False
            if chart.title:
                chart.title.overlay = False
            from openpyxl.chart.axis import ChartLines
            from openpyxl.chart.shapes import GraphicalProperties
            from openpyxl.drawing.line import LineProperties
            chart.y_axis.majorGridlines = ChartLines(
                spPr=GraphicalProperties(ln=LineProperties(solidFill="D8E2E8", w=8500)))
            for layer in chart._charts:
                layer.smooth = False
                layer.x_axis.delete = False
                layer.y_axis.delete = False
                if layer.y_axis.title:
                    layer.y_axis.title.overlay = False
                layer.x_axis.auto = False
                layer.x_axis.tickMarkSkip = chart.x_axis.tickLblSkip
                layer.y_axis.tickLblPos = "nextTo"
                layer.y_axis.numFmt = "#,##0.00"
                for series in layer.series:
                    series.smooth = False


def _attach_series_chart(ws, title: str, units: str, row_count: int, value_col_1based: int = 3) -> None:
    """Embed a clean native Excel LineChart beside the data table without altering cell dimensions."""
    if row_count < 2:
        return
    chart = LineChart()
    chart.title = title[:120]
    chart.style = 2
    chart.y_axis.title = units[:60] if units else "Value"
    chart.x_axis.title = "Observation Date"
    chart.width = 20
    chart.height = 11
    chart.legend = None

    data_ref = Reference(ws, min_col=value_col_1based, min_row=4, max_row=4 + row_count)
    cats_ref = Reference(ws, min_col=1, min_row=5, max_row=4 + row_count)
    chart.add_data(data_ref, titles_from_data=True)
    chart.set_categories(cats_ref)
    if chart.series:
        chart.series[0].graphicalProperties.line.solidFill = "145783"
        chart.series[0].graphicalProperties.line.width = 25000
    anchor_col = get_column_letter(ws.max_column + 2)
    ws.add_chart(chart, f"{anchor_col}4")


def build_series_workbook_bytes(data: dict, run: dict, chart_rows: list[dict] | None = None) -> bytes:
    """Build a complete single-series research workbook and return raw .xlsx bytes."""
    wb = Workbook()
    wb.remove(wb.active)

    schema_version = data.get("schema_version", 1)
    is_snapshot_provider = schema_version in (5, 6, 7, 8)
    is_transformed = schema_version == 3
    is_native = schema_version >= 2
    latest_vintage = None if is_snapshot_provider else data["selected_vintages"][-1]

    if data.get("evidence_kind") == "synthetic fixture":
        provenance_label = "Synthetic fixture. Not economic evidence."
    elif is_snapshot_provider:
        provenance_label = f"Official {data['provider']} data; retrieval snapshot, no historical vintage."
    else:
        provenance_label = "Official FRED/ALFRED data."

    current = (
        chart_rows
        if is_transformed and chart_rows is not None
        else [r for r in data["observations"] if r["vintage_date"] == latest_vintage]
    )
    latest_meta = data["metadata"]["snapshot" if is_snapshot_provider else latest_vintage]
    chosen = data["analysis"]["transformations"] if is_transformed else []

    cached_formulas: dict[str, float] = {}

    if is_transformed:
        headers = [
            "Observation date",
            "Period",
            "Native source value",
            *[data["analysis"]["definitions"][k]["label"] for k in chosen],
        ]
        rows = [
            [_parse_iso_datetime(r["observation_date"]), r["period"], r["value"], *[r[k] for k in chosen]]
            for r in current
        ]
        num_cols = {2: "#,##0.000", **{3 + idx: "0.0000" for idx in range(len(chosen))}}
        chart_ws = _build_styled_sheet(
            wb,
            "Chart data",
            f"{latest_meta['title']} ({data['series_id']})",
            f"{provenance_label} Vintage {latest_vintage}. Source: {latest_meta['units']}; {latest_meta['seasonal_adjustment']}. Derived units appear in each column.",
            headers,
            rows,
            [22, 20, 30, *[30 for _ in chosen]],
            date_columns={0},
            number_columns=num_cols,
            merge_banner_cols=len(headers),
        )
        chart_ws.row_dimensions[4].height = 52
        preview = data["analysis"].get("preview")
        preview = preview if preview in chosen else (chosen[0] if chosen else None)
        definition = data["analysis"]["definitions"].get(preview, {})
        column = 4 + chosen.index(preview) if preview else 3
        _attach_series_chart(chart_ws, f"{latest_meta['title']} · {definition.get('label', 'Level')}",
                             definition.get("units", latest_meta["units"]), len(rows), column)
    elif is_native:
        headers = ["Observation date", "Period", "Native source value"]
        rows = [[_parse_iso_datetime(r["observation_date"]), r["period"], r["value"]] for r in current]
        vintage_note = "No provider vintage" if is_snapshot_provider else f"Vintage {latest_vintage}"
        chart_ws = _build_styled_sheet(
            wb,
            "Chart data",
            f"{latest_meta['title']} ({data['series_id']})",
            f"{provenance_label} {vintage_note}. {latest_meta['units']}. {latest_meta['seasonal_adjustment_short']}. {latest_meta['frequency']}. Native values; no transformations.",
            headers,
            rows,
            [22, 20, 32],
            date_columns={0},
            number_columns={2: "#,##0.000"},
            merge_banner_cols=3,
        )
        _attach_series_chart(chart_ws, f"{latest_meta['title']} ({data['series_id']})", latest_meta["units"], len(rows), 3)
    else:
        headers = ["Observation date", "Quarter", "Real GDP level", "QoQ annualized (%)"]
        rows = [
            [_parse_iso_datetime(r["observation_date"]), r["quarter"], r["value"], r["qoq_annualized_percent"]]
            for r in current
        ]
        chart_ws = _build_styled_sheet(
            wb,
            "Chart data",
            "Real gross domestic product (GDPC1)",
            f"{provenance_label} Vintage {latest_vintage}. {data['metadata'][latest_vintage]['units']}. SAAR.",
            headers,
            rows,
            [21, 16, 24, 26],
            date_columns={0},
            number_columns={2: "#,##0.000", 3: "#,##0.000"},
        )
        _attach_series_chart(chart_ws, "Real GDP (GDPC1)", latest_meta["units"], len(rows))
        for idx in range(1, len(current)):
            if current[idx]["qoq_annualized_percent"] is None:
                continue
            excel_row = idx + 5
            coord = f"D{excel_row}"
            chart_ws[coord].value = f'=IF(OR(C{excel_row}="",C{excel_row-1}=""),"",100*((C{excel_row}/C{excel_row-1})^4-1))'
            chart_ws[coord].number_format = "#,##0.000"
            if current[idx]["qoq_annualized_percent"] is not None:
                cached_formulas[coord] = current[idx]["qoq_annualized_percent"]

    # Sheet 2: Source observations
    source_headers = [
        "Vintage date",
        "Observation date",
        "Original value text",
        "Numeric level",
        "Units",
        "Query real-time start",
        "Query real-time end",
        "Retrieved at (UTC)",
        "Publication timestamp",
        "Response SHA256",
        "Source URL",
        *([f"{data['provider']} footnotes", "Status"] if is_snapshot_provider else []),
    ]
    source_rows = [
        [
            _parse_iso_datetime(r["vintage_date"]),
            _parse_iso_datetime(r["observation_date"]),
            r["original_value"],
            r["value"],
            r["units"],
            _parse_iso_datetime(r["source_realtime_start"]),
            _parse_iso_datetime(r["source_realtime_end"]),
            r["retrieved_at"],
            r["publication_timestamp"],
            r["response_sha256"],
            r["source_url"],
            *([json.dumps(r["footnotes"], ensure_ascii=False, separators=(",", ":")), r["status"]] if is_snapshot_provider else []),
        ]
        for r in data["observations"]
    ]
    _build_styled_sheet(
        wb,
        "Source observations",
        "Source observations in retrieval snapshot" if is_snapshot_provider else "Source observations by selected vintage",
        provenance_label,
        source_headers,
        source_rows,
        [18, 20, 22, 20, 36, 22, 22, 36, 24, 66, 50, *([70, 26] if is_snapshot_provider else [])],
        date_columns={0, 1, 5, 6},
        number_columns={3: "#,##0.000"},
        text_columns={2},
    )

    # Sheet 3: Metadata
    meta_rows = []
    for v_key, meta in data["metadata"].items():
        for field_name, field_val in meta.items():
            serialized = (
                json.dumps(field_val, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                if isinstance(field_val, (dict, list))
                else field_val
            )
            meta_rows.append([None if is_snapshot_provider else _parse_iso_datetime(v_key), field_name, serialized])
    _build_styled_sheet(
        wb,
        "Metadata",
        f"Reviewed {data['provider']} metadata" if is_snapshot_provider else "Series metadata by vintage",
        "Unknown publication timestamps remain blank. Reference-year units may change across vintages.",
        ["Vintage date", "Field", "Value"],
        meta_rows,
        [18, 34, 96],
        date_columns={0},
        wrap_columns={2},
    )

    # Sheet 4: Available vintages
    vintage_rows = [[_parse_iso_datetime(v), v in data["selected_vintages"]] for v in data["available_vintages"]]
    vintage_subtitle = (
        (
            "BLS v1 does not provide historical vintage dates. A saved retrieval is a snapshot, not a provider vintage."
            if data.get("provider") == "BLS"
            else data["methods"]["vintages"]
        )
        if is_snapshot_provider
        else f"Through {data['query']['as_of']}. A listed date is not a complete release calendar. {provenance_label}"
    )
    _build_styled_sheet(
        wb,
        "Available vintages",
        "Historical vintages unavailable" if is_snapshot_provider else f"Available {data['series_id']} change dates",
        vintage_subtitle,
        ["Provider vintage date", "Observations saved"],
        vintage_rows,
        [24, 28],
        date_columns={0},
    )

    # Sheet 5: Methods and run
    run_filtered = {k: v for k, v in run.items() if k not in ("output_sha256", "export_seconds")}
    detail_rows = [
        *[
            [k, json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":")) if isinstance(v, (dict, list)) else v]
            for k, v in data["methods"].items()
        ],
        *[
            [k, json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":")) if isinstance(v, (dict, list)) else v]
            for k, v in run_filtered.items()
        ],
    ]
    _build_styled_sheet(
        wb,
        "Methods and run",
        "Methods and research run",
        provenance_label,
        ["Field", "Definition or value"],
        detail_rows,
        [34, 110],
        wrap_columns={1},
    )

    # Sheets 6 & 7: Source history & Derived observations (when schema_version == 3)
    if is_transformed:
        history_rows = [
            [
                _parse_iso_datetime(r["vintage_date"]),
                _parse_iso_datetime(r["observation_date"]),
                r["original_value"],
                r["value"],
                r["units"],
                _parse_iso_datetime(r["source_realtime_start"]),
                _parse_iso_datetime(r["source_realtime_end"]),
                r["retrieved_at"],
                r["publication_timestamp"],
                r["response_sha256"],
                r["source_url"],
            ]
            for r in data["source_observations"]
        ]
        _build_styled_sheet(
            wb,
            "Source history",
            "Unchanged source observations including lead-in history",
            f"Requested output {data['query']['start']} to {data['query']['end']}. Retrieval starts {data['source_query']['start']}. No source values transformed.",
            [
                "Vintage date",
                "Observation date",
                "Original value text",
                "Numeric level",
                "Units",
                "Query real-time start",
                "Query real-time end",
                "Retrieved at (UTC)",
                "Publication timestamp",
                "Response SHA256",
                "Source URL",
            ],
            history_rows,
            [18, 20, 22, 20, 36, 22, 22, 36, 24, 66, 50],
            date_columns={0, 1, 5, 6},
            number_columns={3: "#,##0.000"},
            text_columns={2},
        )

        derived_keys = [
            "vintage_date",
            "observation_date",
            "transformation",
            "value",
            "units",
            "status",
            "lag_input_date",
            "current_original_value",
            "lag_original_value",
            "formula",
            "lag_periods",
            "transformation_version",
            "frequency",
            "seasonal_adjustment",
            "annual_rate_convention",
            "input_units",
            "input_annual_rate_convention",
            "current_response_sha256",
            "lag_response_sha256",
            "current_retrieved_at",
            "lag_retrieved_at",
            "metadata_response_sha256",
            "source_url",
            "methodology_url",
            "value_decimal",
            "series_id",
            "label",
            "period",
            "current_input_date",
        ]
        date_key_indices = {
            idx for idx, key in enumerate(derived_keys)
            if key in {"vintage_date", "observation_date", "lag_input_date", "current_input_date"}
        }
        text_key_indices = {
            idx for idx, key in enumerate(derived_keys)
            if key in {"current_original_value", "lag_original_value", "value_decimal"}
        }
        derived_rows = [
            [
                _parse_iso_datetime(r[k]) if idx in date_key_indices else r[k]
                for idx, k in enumerate(derived_keys)
            ]
            for r in data["derived_observations"]
        ]
        derived_widths = [
            54 if k in ("formula", "label") else 66 if "sha256" in k else 24 if "original" in k else 26
            for k in derived_keys
        ]
        derived_ws = _build_styled_sheet(
            wb,
            "Derived observations",
            "Explicit derived values by vintage and calendar period",
            f"Transformation version {data['analysis']['version']}. Percent changes, annualized rates and percentage-point changes remain distinct.",
            derived_keys,
            derived_rows,
            derived_widths,
            date_columns=date_key_indices,
            number_columns={3: "0.0000"},
            text_columns=text_key_indices,
        )
        derived_ws.row_dimensions[4].height = 42

    if not is_transformed and current:
        from .statistics_profiles import summaries
        stats = summaries(dict(series_id=data["series_id"], frequency=latest_meta.get("frequency", ""),
                               units=latest_meta["units"], calculation="level", rows=current))
        if stats:
            _build_styled_sheet(wb, "Economic summary", latest_meta["title"],
                                f"{provenance_label} Through {stats[0]['as_of']}. "
                                f"{latest_meta.get('source_agency', '')} · {latest_vintage or 'retrieval snapshot'}",
                                ["Statistic", "Value", "Units", "Basis"],
                                [[m[k] for k in ("label", "value", "units", "note")] for m in stats],
                                [28, 20, 44, 36], number_columns={1: "#,##0.000"},
                                wrap_columns={2, 3}, merge_banner_cols=4)

    buf = io.BytesIO()
    _finish_book(wb)
    wb.save(buf)
    return _inject_cached_formula_values(buf.getvalue(), 1, cached_formulas)


def write_series_xlsx(data: dict, run: dict, output: Path, *, chart_rows: list[dict] | None = None) -> None:
    """Write `<SERIES_ID>.xlsx` atomically to `output`."""
    raw_bytes = build_series_workbook_bytes(data, run, chart_rows=chart_rows)
    atomic_write_bytes(output / f"{data['series_id']}.xlsx", raw_bytes)


def build_comparison_workbook_bytes(data: dict) -> bytes:
    """Build a multi-indicator comparison workbook and return raw .xlsx bytes."""
    wb = Workbook()
    wb.remove(wb.active)

    ids = [s["series_id"] for s in data["series"]]
    is_freq = data.get("comparison_kind") == "frequency"
    headers = [
        "Observation date",
        *[f"{s['series_id']} [{s['units']}]" if is_freq else s["series_id"] for s in data["series"]],
    ]
    rows = [
        [_parse_iso_datetime(row["observation_date"]), *[row["values"][sid] for sid in ids]]
        for row in data["rows"]
    ]
    num_cols = {idx + 1: "#,##0.0000" for idx in range(len(ids))}
    chart_ws = _build_styled_sheet(
        wb,
        "Chart data",
        data.get("title", "Indicator comparison"),
        f"{data['units']}. {data['note']}",
        headers,
        rows,
        [22, *[26 for _ in ids]],
        date_columns={0},
        number_columns=num_cols,
        merge_banner_cols=len(headers),
    )

    if len(rows) >= 2 and ids:
        chart = LineChart()
        chart.title = data.get("title", "Indicator Comparison")[:120]
        chart.style = 2
        chart.y_axis.title = (data.get("units") or "Value")[:60]
        chart.x_axis.title = "Observation Date"
        chart.width = 22
        chart.height = 12
        cats_ref = Reference(chart_ws, min_col=1, min_row=5, max_row=4 + len(rows))
        palette = ["145783", "AD4E2A", "126C74", "6D5199", "936A12", "38506A"]
        axes = {series.get("axis", "primary") for series in data["series"]}
        secondary = LineChart() if is_freq and len(axes) > 1 else None
        if secondary:
            secondary.y_axis.axId = 200
            secondary.y_axis.crosses = "max"
            secondary.y_axis.majorGridlines = None
            secondary.display_blanks = "gap"
        for idx, series in enumerate(data["series"]):
            axis = secondary if secondary and series.get("axis") == "secondary" else chart
            if is_freq:
                axis.y_axis.title = series["units"]
            axis.add_data(Reference(chart_ws, min_col=idx+2, min_row=4, max_row=4+len(rows)),
                          titles_from_data=True)
            axis.set_categories(cats_ref)
            line = axis.series[-1].graphicalProperties.line
            line.solidFill = palette[idx % len(palette)]
            line.width = 24000
        if secondary:
            chart += secondary
        chart.legend.position = "b"
        chart_ws.add_chart(chart, f"{get_column_letter(len(headers) + 2)}4")

    if data.get("native_rows"):
        native_ws = wb.create_sheet(title="Native values")
        native_ws.views.sheetView[0].showGridLines = False
        c1 = native_ws.cell(row=1, column=1)
        _safe_cell_value(c1, f"Source-published native values ({data.get('native_units', '')})")
        c1.font = TITLE_FONT
        native_headers = [
            "Observation date",
            *[f"{s['series_id']} [{s.get('original_units', s['units'])}]" if is_freq else s["series_id"] for s in data["series"]],
        ]
        for col_idx, header in enumerate(native_headers, start=1):
            hc = native_ws.cell(row=3, column=col_idx, value=header)
            hc.fill = HEADER_FILL
            hc.font = HEADER_FONT
            native_ws.column_dimensions[get_column_letter(col_idx)].width = 22 if col_idx == 1 else 26
        for row_offset, row in enumerate(data["native_rows"]):
            r_idx = 4 + row_offset
            dc = native_ws.cell(row=r_idx, column=1, value=_parse_iso_datetime(row["observation_date"]))
            dc.number_format = "yyyy-mm-dd"
            dc.font = BODY_FONT
            for s_idx, sid in enumerate(ids, start=2):
                vc = native_ws.cell(row=r_idx, column=s_idx, value=row["values"][sid])
                if isinstance(row["values"][sid], (int, float)):
                    vc.number_format = "#,##0.0000"
                vc.font = BODY_FONT
        native_ws.freeze_panes = "A4"

    meta_ws = wb.create_sheet(title="Series metadata")
    meta_ws.views.sheetView[0].showGridLines = False
    meta_fields = [
        "series_id", "title", "provider", "label", "units", "frequency", "source_frequency",
        "aggregation", "transformation", "axis", "original_units", "transformed_units",
        "indicator_type", "default_aggregation_method", "already_percentage_change",
        "seasonal_adjustment", "annual_rate_convention", "population", "group_scheme",
        "group_label", "group_reference", "vintage", "start", "end", "origin",
        "retrieved_at", "source_agency", "source_url", "methodology_url", "snapshot_id",
    ]
    for col_idx, field_name in enumerate(meta_fields, start=1):
        hc = meta_ws.cell(row=1, column=col_idx, value=field_name)
        hc.fill = HEADER_FILL
        hc.font = HEADER_FONT
        meta_ws.column_dimensions[get_column_letter(col_idx)].width = 52 if "url" in field_name else 27
    for s_offset, s in enumerate(data["series"]):
        r_idx = 2 + s_offset
        for col_idx, f in enumerate(meta_fields, start=1):
            val = (
                "; ".join(str(x) for x in s[f])
                if isinstance(s.get(f), list)
                else (s.get(f) if s.get(f) is not None else "")
            )
            mc = meta_ws.cell(row=r_idx, column=col_idx)
            _safe_cell_value(mc, val)
            mc.font = BODY_FONT
    meta_ws.freeze_panes = "A2"

    if is_freq:
        status_ws = wb.create_sheet(title="Period status")
        status_headers = ["Observation date", *ids]
        for col_idx, header in enumerate(status_headers, start=1):
            hc = status_ws.cell(row=1, column=col_idx, value=header)
            hc.fill = HEADER_FILL
            hc.font = HEADER_FONT
            status_ws.column_dimensions[get_column_letter(col_idx)].width = 24
        for row_offset, row in enumerate(data["rows"]):
            r_idx = 2 + row_offset
            status_ws.cell(row=r_idx, column=1, value=row["observation_date"]).font = BODY_FONT
            for s_idx, sid in enumerate(ids, start=2):
                status_ws.cell(row=r_idx, column=s_idx, value=row["statuses"][sid]).font = BODY_FONT
        status_ws.freeze_panes = "A2"

    buf = io.BytesIO()
    _finish_book(wb)
    wb.save(buf)
    return buf.getvalue()


def write_comparison_xlsx(data: dict, output_file: Path) -> None:
    """Write `comparison.xlsx` atomically to `output_file`."""
    atomic_write_bytes(output_file, build_comparison_workbook_bytes(data))
