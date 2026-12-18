"""Synthetic learning tests; real-data/browser acceptance is recorded separately."""
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from econ_research.fred import ResearchError
from econ_research.learning import explain, learning_records, display_number, series_definition
from econ_research.transformations import calculate, definitions


def record(sid, name, current='110', lagged='100'):
    spec = definitions(sid)[name]
    value, status = calculate(current, lagged, spec)
    return dict(series_id=sid, transformation=name, transformation_version=spec['version'],
                formula=spec['formula'], lag_periods=spec['lag_periods'], units=spec['units'],
                current_original_value=current, lag_original_value=lagged,
                current_input_date='2025-01-01', lag_input_date='2024-01-01',
                observation_date='2025-01-01', vintage_date='2025-03-01',
                input_units='Percent' if sid=='UNRATE' else 'Index' if sid=='CPIAUCSL' else 'Billions of Chained 2017 Dollars',
                frequency=spec['frequency'], seasonal_adjustment=spec['seasonal_adjustment'],
                status=status, value=float(value) if value is not None else None,
                value_decimal=value, source_url='https://fred.stlouisfed.org/series/'+sid)


class LearningTests(unittest.TestCase):
    def test_seven_independently_known_results_and_original_inputs(self):
        for sid in ('GDPC1','CPIAUCSL','UNRATE'):
            for name in definitions(sid):
                row=record(sid,name);before=deepcopy(row);out=explain(row)
                expected=10 if sid=='UNRATE' or name!='qoq_annualized_pct' else Fraction(4641,100)
                self.assertAlmostEqual(float(out['result_decimal']),float(expected),places=10)
                self.assertEqual(row,before)
                self.assertIn('(110)',out['substituted_arithmetic'])
                self.assertIn('(100)',out['substituted_arithmetic'])
                self.assertEqual(out['inputs'][1]['date'],row['lag_input_date'])
                self.assertEqual(out['vintage'],row['vintage_date'])

    def test_mismatched_saved_result_and_formula_rejected(self):
        for key,value in [('value',999),('value_decimal','999'),('formula','invented')]:
            row=record('GDPC1','qoq_pct');row[key]=value
            with self.assertRaises(ResearchError):explain(row)

    def test_engine_is_called_instead_of_independent_ui_calculation(self):
        row=record('UNRATE','mom_pp','4.4','4.3')
        with patch('econ_research.learning.calculate',wraps=calculate) as engine:
            explain(row);engine.assert_called_once()

    def test_missing_and_invalid_inputs_explain_specific_rule(self):
        for x,y,status in [('.', '100','missing_current_value'),('110','.','missing_lag_value'),
                           ('110','0','invalid_denominator'),('110','-1','invalid_denominator'),
                           ('NaN','100','invalid_input')]:
            out=explain(record('CPIAUCSL','mom_pct',x,y))
            self.assertEqual(out['status'],status);self.assertIsNone(out['result_display'])
            self.assertIsNone(out['substituted_arithmetic']);self.assertTrue(out['unavailable_reason'])

    def test_calendar_missing_and_insufficient_history_status_not_overridden(self):
        for status in ('missing_current_period','missing_lag_period','insufficient_history','input_definition_mismatch'):
            row=record('CPIAUCSL','yoy_pct');row.update(status=status,value=None,value_decimal=None)
            with patch('econ_research.learning.calculate',side_effect=AssertionError('must not override derive status')):
                out=explain(row)
            self.assertIn('2024-01-01' if status!='missing_current_period' else '2025-01-01',out['unavailable_reason'])

    def test_zero_negative_changes_and_half_even_display(self):
        self.assertEqual(explain(record('UNRATE','mom_pp','4.3','4.3'))['result_display'],'0.000000')
        self.assertEqual(explain(record('UNRATE','mom_pp','4.3','4.4'))['result_display'],'-0.100000')
        self.assertEqual(display_number('1.2345665'),'1.234566')
        self.assertEqual(display_number('-0.0000001'),'0.000000')

    def test_vintage_and_observation_are_not_substituted(self):
        a=record('UNRATE','yoy_pp','4.4','4.3');b=deepcopy(a)
        b['vintage_date']='2025-04-01';b['observation_date']=b['current_input_date']='2025-02-01'
        out=learning_records({'derived_observations':[a,b]})
        self.assertNotEqual(out[0]['vintage'],out[1]['vintage'])
        self.assertNotEqual(out[0]['observation_date'],out[1]['observation_date'])
        self.assertEqual(learning_records({}),[])

    def test_definitions_units_and_required_caveats(self):
        for sid in ('GDPC1','CPIAUCSL','UNRATE'):
            self.assertTrue(series_definition(sid)['definition']);self.assertTrue(series_definition(sid)['category'])
        self.assertIn('not percent growth',explain(record('UNRATE','mom_pp'))['economic_meaning'])
        self.assertIn('not realized year-over-year',explain(record('GDPC1','qoq_annualized_pct'))['economic_meaning'])
        cpi=explain(record('CPIAUCSL','yoy_pct'))
        self.assertIn('seasonally adjusted CPI',cpi['economic_meaning']);self.assertEqual(len(cpi['links']),3)


if __name__=='__main__':unittest.main()
