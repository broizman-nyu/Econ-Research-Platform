"""Workbook verification utilities ensuring exported .xlsx sheets reconcile 100% with snapshots."""
from __future__ import annotations

from datetime import datetime
import json
import math
from pathlib import Path

from openpyxl import load_workbook

from .excel_export import workbook_text
from .fred import canonical, digest
from .io_safety import validate_safe_xlsx_bytes
from .outputs import chart_svg
from .storage import replay
from .transformation_outputs import preview_svg
from .transformations import chart_rows


def verify_series_export(folder: Path, against: Path | None = None) -> dict:
    """Reopen an exported single-series directory and verify all JSON, CSV, SVG, and XLSX sheets."""
    data = json.loads((folder / "normalized.json").read_bytes())
    run = json.loads((folder / "run.json").read_bytes())
    snapshot_path = folder / run["portable_snapshot"] if "portable_snapshot" in run else Path(run["snapshot_file"])
    snapshot_id, _, rebuilt = replay(snapshot_path)
    assert rebuilt == data, "Saved normalized data differ from raw snapshot replay"
    assert snapshot_id == run["snapshot_id"]
    assert (folder / "preview.svg").read_text(encoding="utf-8") == chart_svg(data), (
        "Chart does not match current validated source data"
    )
    for name, checksum in run["output_sha256"].items():
        assert digest((folder / name).read_bytes()) == checksum, f"Output hash mismatch: {name}"

    filename = f"{data['series_id']}.xlsx"
    transformed = data.get("schema_version") == 3
    native = data.get("schema_version") in (2, 3)
    validate_safe_xlsx_bytes((folder / filename).read_bytes())
    wb = load_workbook(folder / filename, data_only=True)
    formulas = load_workbook(folder / filename, data_only=False)

    expected_sheets = [
        "Chart data",
        "Source observations",
        "Metadata",
        "Available vintages",
        "Methods and run",
    ] + (["Source history", "Derived observations"] if transformed else [])

    current = (
        chart_rows(data)
        if transformed
        else [r for r in data["observations"] if r["vintage_date"] == data["selected_vintages"][-1]]
    )

    def numeric(actual, expected):
        if expected is None:
            assert actual is None, (actual, expected)
        else:
            assert isinstance(actual, (float, int)) and math.isclose(actual, expected, rel_tol=1e-12, abs_tol=1e-9), (
                actual,
                expected,
            )

    if not transformed and current:
        from .statistics_profiles import summaries
        meta = data["metadata"][data["selected_vintages"][-1]]
        metrics = summaries(dict(series_id=data["series_id"], frequency=meta["frequency"],
                                 units=meta["units"], calculation="level", rows=current))
        if metrics:
            expected_sheets.append("Economic summary")
            summary = wb["Economic summary"]
            assert summary.max_row == 4 + len(metrics)
            for index, metric in enumerate(metrics, 5):
                assert summary.cell(index, 1).value == metric["label"]
                numeric(summary.cell(index, 2).value, metric["value"])
                assert summary.cell(index, 3).value == metric["units"]
                assert summary.cell(index, 4).value == metric["note"]
    assert wb.sheetnames == expected_sheets

    for i, row in enumerate(current, 5):
        cells = [wb["Chart data"].cell(i, j).value for j in range(1, 4 if native else 5)]
        assert isinstance(cells[0], datetime) and cells[0].date().isoformat() == row["observation_date"]
        assert cells[1] == row["period" if native else "quarter"]
        numeric(cells[2], row["value"])
        if native:
            assert wb["Chart data"].max_column == 3 + (len(data["analysis"]["transformations"]) if transformed else 0)
            assert formulas["Chart data"].cell(i, 3).data_type != "f"
            if transformed:
                for j, name in enumerate(data["analysis"]["transformations"], 4):
                    assert wb["Chart data"].cell(4, j).value == data["analysis"]["definitions"][name]["label"]
                    numeric(wb["Chart data"].cell(i, j).value, row[name])
                    assert formulas["Chart data"].cell(i, j).data_type != "f"
        else:
            numeric(cells[3], row["qoq_annualized_percent"])
        if not native and i > 5 and row["qoq_annualized_percent"] is not None:
            assert formulas["Chart data"].cell(i, 4).data_type == "f"

    for i, row in enumerate(data["observations"], 5):
        s = wb["Source observations"]
        assert s.cell(i, 1).value.date().isoformat() == row["vintage_date"]
        assert s.cell(i, 2).value.date().isoformat() == row["observation_date"]
        assert s.cell(i, 3).value == row["original_value"]
        numeric(s.cell(i, 4).value, row["value"])
        assert s.cell(i, 5).value == row["units"]
        assert s.cell(i, 6).value.date().isoformat() == row["source_realtime_start"]
        assert s.cell(i, 7).value.date().isoformat() == row["source_realtime_end"]
        assert s.cell(i, 8).value == "UTC: " + row["retrieved_at"]
        assert s.cell(i, 9).value is None
        assert s.cell(i, 10).value == row["response_sha256"]
        assert s.cell(i, 11).value == row["source_url"]

    for row in wb["Metadata"].iter_rows(min_row=5, values_only=True):
        vintage, key, value = row
        expected = data["metadata"][vintage.date().isoformat()][key]
        if isinstance(expected, (dict, list)):
            expected = json.dumps(expected, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        expected = workbook_text(expected)
        assert value == expected, (key, value, expected)

    assert wb["Metadata"].max_row - 4 == sum(len(meta) for meta in data["metadata"].values())
    assert wb["Source observations"].max_row - 4 == len(data["observations"])
    assert wb["Chart data"].max_row - 4 == len(current)

    if transformed:
        assert digest(canonical(data["derived_observations"])) == data["derived_sha256"] == run["derived_sha256"]
        assert json.loads((folder / "derived.json").read_bytes()) == data["derived_observations"]
        history = wb["Source history"]
        assert history.max_row - 4 == len(data["source_observations"])
        for i, row in enumerate(data["source_observations"], 5):
            expected = [
                row["vintage_date"],
                row["observation_date"],
                row["original_value"],
                row["value"],
                row["units"],
                row["source_realtime_start"],
                row["source_realtime_end"],
                workbook_text(row["retrieved_at"]),
                None,
                row["response_sha256"],
                row["source_url"],
            ]
            for j, value in enumerate(expected, 1):
                actual = history.cell(i, j).value
                if j in (1, 2, 6, 7):
                    actual = actual.date().isoformat()
                if j == 4:
                    numeric(actual, value)
                else:
                    assert actual == value, f"Source history field mismatch: {i}/{j}"

        sheet = wb["Derived observations"]
        keys = [c.value for c in sheet[4]]
        assert set(keys) == set(data["derived_observations"][0]), "Derived workbook omits provenance fields"
        assert sheet.max_row - 4 == len(data["derived_observations"])
        for i, row in enumerate(data["derived_observations"], 5):
            for j, key in enumerate(keys, 1):
                actual = sheet.cell(i, j).value
                expected = row[key]
                if key in ("vintage_date", "observation_date", "current_input_date", "lag_input_date") and expected:
                    assert isinstance(actual, datetime)
                    actual = actual.date().isoformat()
                if key == "value":
                    numeric(actual, expected)
                else:
                    assert actual == workbook_text(expected), f"Derived field mismatch: {i}/{key}"

        for name in ["level", *data["analysis"]["transformations"]]:
            assert (folder / f"preview-{name}.svg").read_text(encoding="utf-8") == preview_svg(data, name)

    expected_details = {
        **data["methods"],
        **{k: v for k, v in run.items() if k not in ("output_sha256", "export_seconds")},
    }
    details = list(wb["Methods and run"].iter_rows(min_row=5, values_only=True))
    assert len(details) == len(expected_details)
    assert {key for key, _ in details} == set(expected_details)
    for key, value in details:
        expected = expected_details[key]
        if isinstance(expected, (dict, list)):
            expected = json.dumps(expected, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        assert value == workbook_text(expected), f"Methods/run value mismatch: {key}"

    vintages = list(wb["Available vintages"].iter_rows(min_row=5, values_only=True))
    assert [(d.date().isoformat(), selected) for d, selected in vintages] == [
        (v, v in data["selected_vintages"]) for v in data["available_vintages"]
    ]
    assert all(cell.data_type != "e" for s in wb for row in s for cell in row), "Excel formula error"

    result = {
        "status": "PASS",
        "series_id": data["series_id"],
        "evidence_kind": data["evidence_kind"],
        "snapshot_id": snapshot_id,
        "observations_checked": len(data["observations"]),
        "sheets_checked": len(wb.sheetnames),
        "numeric_dates_original_strings_utc_missingness_formulas_metadata": "PASS",
        "output_hashes": "PASS",
        "raw_snapshot_reconstruction": "PASS",
    }
    if transformed:
        result.update(
            derived_rows_checked=len(data["derived_observations"]),
            source_history_rows_checked=len(data["source_observations"]),
            derived_provenance_units_labels_missingness="PASS",
            transformation_version=data["analysis"]["version"],
        )
    if against:
        for name in (
            "normalized.json",
            "observations.csv",
            "metadata.json",
            "methods.json",
            "available_vintages.csv",
            "preview.svg",
            "preview.html",
        ):
            assert (folder / name).read_bytes() == (against / name).read_bytes(), f"Replay output differs: {name}"
        other = load_workbook(against / filename, data_only=True)
        for name in [s for s in wb.sheetnames if s != "Methods and run"]:
            assert list(wb[name].values) == list(other[name].values), f"Replay workbook values differ: {name}"
        result["replay_data_chart_bytes_and_workbook_values"] = "PASS"
        if transformed:
            for name in [
                "derived.json",
                "derived.csv",
                "source_history.json",
                "source_history.csv",
                "transformations.json",
                "chart_data.csv",
                *[f"preview-{s}.svg" for s in ["level", *data["analysis"]["transformations"]]],
            ]:
                assert (folder / name).read_bytes() == (against / name).read_bytes(), f"Derived replay differs: {name}"
            result["derived_replay_bytes"] = "PASS"
    return result
