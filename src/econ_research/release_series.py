"""Reviewed release headline series using the existing immutable FRED/ALFRED pipeline."""
import json
from .resources_path import RESOURCE_ROOT
from pathlib import Path
from re import escape

DEFINITIONS = {
    'OPHNFB': ('BLS', 'Productivity and Costs', 'Labor', 'Real nonfarm business output per hour worked; index level, not quarterly growth.'),
    'ULCNFB': ('BLS', 'Productivity and Costs', 'Labor', 'Nonfarm business labor compensation per unit of output; index level, not a wage level.'),
    'ECIALLCIV': ('BLS', 'Employment Cost Index', 'Labor', 'Civilian-worker total compensation cost index with a fixed employment mix; not dollars per hour.'),
    'BABATOTALSAUS': ('Census', 'Business Formation Statistics', 'Business investment', 'Monthly qualifying employer identification number applications; applications are not realized business formations.'),
    'ECOMPCTSA': ('Census', 'Quarterly Retail E-Commerce Sales', 'Consumers', 'Source-published e-commerce share of retail sales, in percent; not sales growth.'),
    'WHLSLRIMSA': ('Census', 'Monthly Wholesale Trade', 'Business investment', 'End-month merchant wholesale inventories in current dollars; a stock, not monthly sales.'),
    'WHLSLRSMSA': ('Census', 'Monthly Wholesale Trade', 'Business investment', 'Monthly merchant wholesale sales in current dollars; a flow, not inventories.'),
    'IEABC': ('BEA', 'U.S. International Transactions', 'International trade', 'Quarterly current-account receipts less payments, including goods, services and income; negative balances are retained. Not annualized.'),
}
AGENCIES = {'BLS':'U.S. Bureau of Labor Statistics', 'Census':'U.S. Census Bureau', 'BEA':'U.S. Bureau of Economic Analysis'}
METADATA = json.loads((RESOURCE_ROOT/'metadata/RELEASE_SERIES_METADATA.json').read_text())
PROFILES = {}
for sid, (agency, dataset, category, definition) in DEFINITIONS.items():
    meta = METADATA[sid]
    PROFILES[sid] = {k:meta[k] for k in ('title','frequency','frequency_short','units','seasonal_adjustment','seasonal_adjustment_short')}
    PROFILES[sid].update(display_name=meta['title'], definition=definition, meaning=definition,
        source_agency=AGENCIES[agency], dataset=dataset, category=category, geography='United States',
        units_pattern=escape(meta['units']), scale=meta['units'], annual_rate_convention='not annualized',
        measure_kind='source-published calculation' if sid == 'ECOMPCTSA' else 'native level',
        concept_group=sid, methodology_url='https://fred.stlouisfed.org/series/'+sid,
        coverage_version='RELEASE-1', minimum_reviewed_date=meta['observation_start'],
        domain='signed' if sid=='IEABC' else 'nonnegative', display_label='Original source value',
        caveat=definition+' Current revised data may differ from the original release; a future schedule does not guarantee provider availability.',
        assumptions=[definition, 'Preserve native dates, units, seasonal adjustment and missing values.',
                     'Observation, publication, provider vintage and retrieval dates are distinct.'],
        terms='U.S. government source; credit the originating agency and FRED. Official series definitions reviewed 2026-11-18.')

# Matching is by reviewed release name, not dates or guessed series identifiers.
RELEASE_MAP = {
    'Producer Price Index':['WPSFD4'], 'U.S. Import and Export Price Indexes':['EIUIR','EIUIQ'],
    'Real Earnings':['CES0500000013'], 'Productivity and Costs':['OPHNFB','ULCNFB'],
    'Employment Cost Index':['ECIALLCIV'], 'Business Formation Statistics':['BABATOTALSAUS'],
    'Quarterly Retail E-Commerce Report':['ECOMPCTSA'],
    'Monthly Wholesale Trade: Sales and Inventories':['WHLSLRIMSA','WHLSLRSMSA'],
    'U.S. International Trade in Goods and Services':['BOPGSTB'],
    'Usual Weekly Earnings of Wage and Salary Workers':['LEU0252881500Q'],
    'U.S. International Transactions and Investment Position':['IEABC'],
    'Revised Building Permits':['CENSUS_PERMITS'],
    'Job Openings and Labor Turnover Survey':['JTSJOR','JTS000000000000000JOL'],
}
