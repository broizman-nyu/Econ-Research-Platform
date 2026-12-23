"""Static NBER recession chronology for optional date-chart context."""
from __future__ import annotations

from datetime import date
import json
from .resources_path import RESOURCE_ROOT
from pathlib import Path


CHRONOLOGY = json.loads((RESOURCE_ROOT / 'metadata' / 'US_RECESSIONS.json').read_text(encoding='utf-8'))


def _month_number(text: str) -> int:
    year, month = map(int, text.split('-'))
    return year * 12 + month - 1


def _month_start(number: int) -> date:
    return date(number // 12, number % 12 + 1, 1)


def _quarter_number(text: str) -> int:
    return int(text[:4]) * 4 + int(text[-1]) - 1


def _quarter_start(number: int) -> date:
    return date(number // 4, number % 4 * 3 + 1, 1)


def _midpoint(first: date, second: date) -> float:
    return (first.toordinal() + second.toordinal()) / 2


def period_in_recession(day: str, frequency: str) -> bool:
    observed = date.fromisoformat(day)
    if frequency.startswith('Quarterly'):
        period = observed.year * 4 + (observed.month - 1) // 3
        return any(_quarter_number(peak) < period <= _quarter_number(trough)
                   for _, _, peak, trough in CHRONOLOGY['periods'])
    month = observed.year * 12 + observed.month - 1
    return any(_month_number(peak) < month <= _month_number(trough)
               for peak, trough, _, _ in CHRONOLOGY['periods'])


def recession_bands(start: str, end: str, frequency: str) -> list[dict]:
    """Midpoint boundaries center monthly/quarterly bands on native period dates."""
    low, high = date.fromisoformat(start).toordinal(), date.fromisoformat(end).toordinal()
    bands = []
    quarterly = frequency.startswith('Quarterly')
    for peak_month, trough_month, peak_quarter, trough_quarter in CHRONOLOGY['periods']:
        if quarterly:
            first = _quarter_number(peak_quarter) + 1
            last = _quarter_number(trough_quarter)
            left = _midpoint(_quarter_start(first - 1), _quarter_start(first))
            right = _midpoint(_quarter_start(last), _quarter_start(last + 1))
            label = f'{peak_quarter} peak; {trough_quarter} trough'
        elif frequency.startswith('Monthly'):
            first = _month_number(peak_month) + 1
            last = _month_number(trough_month)
            left = _midpoint(_month_start(first - 1), _month_start(first))
            right = _midpoint(_month_start(last), _month_start(last + 1))
            label = f'{peak_month} peak; {trough_month} trough'
        else:  # Weekly observations use their actual date against the monthly calendar.
            left = _month_start(_month_number(peak_month) + 1).toordinal()
            right = _month_start(_month_number(trough_month) + 1).toordinal()
            label = f'{peak_month} peak; {trough_month} trough (weekly date)'
        if left <= high and right >= low:
            bands.append(dict(start_ordinal=left, end_ordinal=right, label=label))
    return bands


def chart_context(rows: list[dict], series: list[dict]) -> dict:
    frequencies = {next((kind for kind in ('Monthly', 'Quarterly', 'Weekly')
                         if item['frequency'].startswith(kind)), None) for item in series}
    if len(frequencies) != 1 or None in frequencies:
        return dict(status='unavailable', reason='One shared chart has mixed native frequencies; recession overlay is unavailable for that chart.',
                    bands=[], shaded_observation_dates=[])
    frequency = frequencies.pop()
    ids = {item['series_id'] for item in series}
    actual_dates = [row['observation_date'] for row in rows if ids.intersection(row['present'])]
    return dict(status='available', frequency=frequency,
                bands=recession_bands(rows[0]['observation_date'], rows[-1]['observation_date'], frequency),
                shaded_observation_dates=[day for day in actual_dates if period_in_recession(day, frequency)])


def context_metadata() -> dict:
    return {key: CHRONOLOGY[key] for key in ('source', 'source_url', 'method_url', 'source_updated', 'checked_date',
                                             'coverage', 'monthly_convention', 'quarterly_convention')} | {
        'meaning': 'Historical NBER recession shading provides context for observation dates. It is not a real-time signal, forecast, or evidence that any plotted observation caused a recession.',
        'assumptions': [
            'Monthly shading starts after the NBER peak month and includes the trough month.',
            'Quarterly shading uses the separately dated NBER peak and trough quarters; it starts after the peak quarter and includes the trough quarter. A quarterly point represents its full quarter even when dated at quarter start.',
            'Weekly observations are located by their actual saved date against the monthly chronology; no weekly recession chronology or source-date shift is inferred.',
            'The chronology is a static source check, not an as-of historical signal. Economic observations, vintages, values and missingness are unchanged.',
        ],
    }
