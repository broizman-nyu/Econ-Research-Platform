"""Reviewed public FRED series for reusable consumer and distribution analysis.

The identity manifest records metadata verified against FRED's series endpoint on
2026-10-13. Runtime metadata must still match the frozen title, units, frequency,
and seasonal adjustment; source observations are never transformed on retrieval.
"""
import json
from .resources_path import RESOURCE_ROOT
from pathlib import Path
from re import escape

MANIFEST = RESOURCE_ROOT / 'metadata/CONSUMER_EXHIBIT_FRED.json'
RECORDS = json.loads(MANIFEST.read_text(encoding='utf-8'))['records']
PROFILES = {}

for record in RECORDS:
    sid = record['id']
    dfa = sid.startswith('WFRB')
    earnings = sid.startswith('LEU')
    cps = sid.startswith(('LNU', 'LNS')) or sid == 'UNRATENSA'
    category = 'Consumers' if dfa or sid.startswith(('PCE', 'TERMC')) else 'Labor'
    source = ('Board of Governors of the Federal Reserve System (US)' if dfa or sid.startswith('TERMC')
              else 'U.S. Bureau of Economic Analysis' if sid.startswith('PCE')
              else 'U.S. Bureau of Labor Statistics')
    dataset = ('Distributional Financial Accounts' if dfa else 'G.19 Consumer Credit' if sid.startswith('TERMC')
               else 'Personal Income and Outlays' if sid.startswith('PCE')
               else 'Current Population Survey (Household Survey)')
    caveat = ('DFA quarterly household allocations combine Financial Accounts totals with triennial SCF distribution data; estimates are revised, interpolated, or projected.' if dfa else
              'CPS estimates describe individuals, not households; Hispanic ethnicity can overlap race groups.' if cps else
              'Quarterly earnings cutoffs describe full-time wage and salary workers, not household-income groups; nominal dollars are not inflation adjusted.' if earnings else
              'This rate covers all commercial-bank credit-card accounts, not only accounts assessed interest.' if sid.startswith('TERMC') else
              'This BEA price index is a level; inflation requires an explicit percent-change calculation.')
    methodology = ('https://www.federalreserve.gov/releases/z1/dataviz/dfa/' if dfa else
                   'https://www.federalreserve.gov/releases/g19/about.htm' if sid.startswith('TERMC') else
                   'https://www.bea.gov/resources/methodologies/nipa-handbook' if sid.startswith('PCE') else
                   'https://www.bls.gov/cps/cpswktabs.htm' if earnings else
                   'https://www.bls.gov/cps/definitions.htm')
    annual = 'quoted annual interest rate' if sid.startswith('TERMC') else 'not annualized'
    profile = dict(title=record['title'], display_name=record['title'],
                   definition=record['title'] + '. ' + caveat, meaning=caveat, caveat=caveat,
                   source_agency=source, dataset=dataset, geography='United States', category=category,
                   frequency=record['frequency'], frequency_short=record['frequency_short'],
                   seasonal_adjustment=record['seasonal_adjustment'],
                   seasonal_adjustment_short=record['seasonal_adjustment_short'],
                   units=record['units'], units_pattern=escape(record['units']), scale=record['units'],
                   annual_rate_convention=annual, display_label='Original level', measure_kind='native level',
                   methodology_url=methodology, coverage_version='CONSUMER-EXHIBITS-1',
                   minimum_reviewed_date=record['observation_start'], domain='signed' if dfa else 'nonnegative',
                   concept_group=record['concept'],
                   assumptions=[f"{record['frequency']}; {record['seasonal_adjustment'].lower()}; {record['units']}.",
                                'Original values and missing periods are retained; retrieval dates are not publication dates.', caveat],
                   terms='Public Domain: Citation Requested on reviewed FRED series page; credit the original publisher and FRED.')
    for field in ('population', 'group_scheme', 'group_label', 'group_reference'):
        if record[field] is not None:
            profile[field] = record[field]
    PROFILES[sid] = profile
