import unittest
from econ_research.revisions import growth_revision


class GrowthTests(unittest.TestCase):
    def test_official_gdp(self):
        rows = {"2026-04-01": dict.fromkeys(["earlier_value", "later_value"], "24408.011"),
                "2026-07-01": dict(earlier_value="24611.077", later_value="24665.201")}
        result = growth_revision(rows, "2026-07-01")
        self.assertEqual(round(result["earlier_growth"], 1), 3.4)
        self.assertEqual(round(result["later_growth"], 1), 4.3)
        self.assertAlmostEqual(result["growth_revision_pp"], 0.91231443)

    def test_revised_base_and_missing_quarter(self):
        rows = {"2024-10-01": dict(earlier_value="100", later_value="200"),
                "2025-01-01": dict(earlier_value="101", later_value="202")}
        self.assertEqual(growth_revision(rows, "2025-01-01")["growth_revision_pp"], 0)
        rows.pop("2024-10-01")
        self.assertIsNone(growth_revision(rows, "2025-01-01")["growth_revision_pp"])


class ProfileTests(unittest.TestCase):
    def metrics(self, sid, values):
        from econ_research.statistics_profiles import summaries, registry
        record = registry()[sid]
        return summaries(dict(series_id=sid, frequency=record["frequency"], units=record["units"],
                              calculation="level", rows=[dict(observation_date=k, value=v)
                                                        for k, v in values.items()]))

    def test_all_supported(self):
        from econ_research.statistics_profiles import registry
        self.assertEqual(len(registry()), 215)
        for sid in registry():
            with self.subTest(sid=sid):
                self.assertEqual(len(self.metrics(sid, {"2025-01-01": 0})), 4)

    def test_rate_and_gap(self):
        values = {"2025-01-01": 4.25, "2025-02-01": 4.00}
        self.assertEqual(self.metrics("FEDFUNDS", values)[1]["value"], -25)
        self.assertEqual(self.metrics("UNRATE", values)[1]["value"], -0.25)
        values["2025-04-01"] = 5
        self.assertIsNone(self.metrics("UNRATE", values)[1]["value"])

    def test_growth_and_payrolls(self):
        values = {"2025-01-01": 100, "2025-02-01": 102, "2025-03-01": 103, "2025-04-01": 106}
        self.assertEqual(self.metrics("CES0000000001", values)[2]["value"], 2)
        self.assertAlmostEqual(self.metrics("GDPC1", {"2025-01-01": 100, "2025-04-01": 106})[0]["value"],
                               (1.06**4 - 1)*100)

    def test_basis_points(self):
        from econ_research.series_math import transform_rows
        from econ_research.statistics_profiles import registry
        from econ_research.fred import ResearchError
        rows = [dict(observation_date="2026-01-01", value=3.21, status="observed"),
                dict(observation_date="2026-02-01", value=3.03, status="observed")]
        out, units = transform_rows(rows, "M", "bp_change", metadata=registry()["GS2"])
        self.assertEqual(units, "bp")
        self.assertIsNone(out[0]["value"])
        self.assertAlmostEqual(out[1]["value"], -18)
        with self.assertRaises(ResearchError):
            transform_rows(rows, "M", "bp_change", metadata=registry()["UNRATE"])

    def test_claims_and_growth_gaps(self):
        values = {"2026-01-03": 100, "2026-01-10": 140, "2026-01-17": 80, "2026-01-24": 120}
        self.assertEqual(self.metrics("ICSA", values)[2]["value"], 110)
        del values["2026-01-10"]
        self.assertIsNone(self.metrics("ICSA", values)[2]["value"])
        self.assertIsNone(self.metrics("GDPC1", {"2025-01-01": 0, "2025-04-01": 100})[0]["value"])

    def test_signed_balances_and_published_growth(self):
        data = {"2026-01-01": -30, "2026-02-01": 10}
        self.assertEqual(self.metrics("BOPGSTB", data)[1]["value"], 40)
        growth = self.metrics("BEA_GDP_GROWTH", {"2026-01-01": 1.2, "2026-04-01": 2.2})
        self.assertEqual(growth[1]["units"], "pp")
        self.assertAlmostEqual(growth[1]["value"], 1)


class WorkbookTests(unittest.TestCase):
    def test_chart_axes_and_missing_values(self):
        from io import BytesIO
        from openpyxl import load_workbook
        from econ_research.excel_export import build_comparison_workbook_bytes

        data = dict(comparison_kind="frequency", title="Two scales", units="Mixed", note="Test",
                    series=[dict(series_id="A", axis="primary", units="Jobs"),
                            dict(series_id="B", axis="secondary", units="Percent")],
                    rows=[dict(observation_date=f"2025-0{i}-01", statuses={"A":"observed", "B":"missing" if i==2 else "observed"},
                               values={"A": i, "B": None if i==2 else i})
                          for i in (1, 2, 3)])
        book = load_workbook(BytesIO(build_comparison_workbook_bytes(data)))
        sheet = book["Chart data"]
        self.assertIsNone(sheet["C6"].value)
        chart = sheet._charts[0]
        self.assertEqual(len(chart._charts), 2)
        self.assertEqual(chart.display_blanks, "gap")
        for layer in chart._charts:
            self.assertFalse(layer.y_axis.delete)
            self.assertFalse(layer.series[0].smooth)
            self.assertFalse(layer.y_axis.title.overlay)
