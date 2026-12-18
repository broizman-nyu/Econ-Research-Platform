"""Reviewed BLS Consumer Expenditure annual income-quintile series on FRED."""
from re import escape

GROUPS = (
    ('All consumer units', '01', None),
    ('Lowest 20 Percent (1st to 20th Percentile)', '02', 'lowest 20%'),
    ('Second 20 Percent (21st to 40th Percentile)', '03', 'second 20%'),
    ('Third 20 Percent (41st to 60th Percentile)', '04', 'third 20%'),
    ('Fourth 20 Percent (61st to 80th Percentile)', '05', 'fourth 20%'),
    ('Highest 20 Percent (81st to 100th Percentile)', '06', 'highest 20%'),
)
MEASURES = (
    ('CXUINCBEFTXLB01', 'Income Before Taxes: Income Before Taxes', 'CE mean annual before-tax income', '2024-01-01'),
    ('CXUINCAFTTXLB01', 'Income After Taxes: Income After Taxes', 'CE mean annual after-tax income', '2023-01-01'),
    ('CXUTOTALEXPLB01', 'Expenditures: Total Average Annual Expenditures', 'CE mean annual total expenditure', '2024-01-01'),
)

PROFILES = {}
for prefix, title, concept, latest in MEASURES:
    for group, code, short_label in GROUPS:
        sid = prefix + code + 'M'
        published_title = title + (': All Consumer Units' if code == '01' else
            ' by Quintiles of Income Before Taxes: ' + group)
        definition = f'{concept} per consumer unit, for {group.lower()}.'
        caveat = ('BLS ranks complete income-reporting consumer units by their before-tax income in each '
            'period; quintile dollar cutoffs and membership change over time. Consumer units are not '
            'individuals or Census households. Survey estimates have sampling error. After-tax income '
            'is not BEA disposable personal income; expenditure is not BEA PCE. Source values are nominal.')
        PROFILES[sid] = dict(
            title=published_title, display_name=published_title, definition=definition,
            meaning=caveat, caveat=caveat, dataset='Consumer Expenditure Surveys',
            source_agency='U.S. Bureau of Labor Statistics', geography='United States',
            category='Consumers', frequency='Annual', frequency_short='A',
            seasonal_adjustment='Not Seasonally Adjusted', seasonal_adjustment_short='NSA',
            units='U.S. Dollars', units_pattern=escape('U.S. Dollars'), scale='U.S. Dollars',
            annual_rate_convention='annual flow', display_label='Original level',
            measure_kind='native level', methodology_url='https://www.bls.gov/cex/csxgloss.htm',
            coverage_version='CE-1', minimum_reviewed_date='1984-01-01',
            domain='signed' if prefix.startswith('CXUINC') else 'nonnegative',
            population='BLS Consumer Expenditure consumer units',
            group_scheme='annual before-tax income quintile of complete income reporters',
            group_label=short_label or 'all consumer units', group_code=code,
            group_reference='consumer unit; annual source-published income thresholds',
            concept_group=concept, latest_reviewed_observation=latest,
            assumptions=['Annual, not seasonally adjusted, nominal U.S. dollars per consumer unit.',
                'Quintile boundaries are re-ranked each year; each annual estimate uses published source definitions.',
                'Missing periods remain null. Native values, source metadata and selected ALFRED vintages are retained.'],
            terms='Public Domain: Citation Requested (official FRED series tag). Credit BLS and FRED.')
