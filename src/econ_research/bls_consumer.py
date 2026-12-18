"""Reviewed direct BLS measures of underemployment and real hourly earnings."""

PROFILES = {
    'LNS13327709': dict(
        title='U-6 labor underutilization rate (BLS)', units='Percent',
        dataset='Current Population Survey', category='Labor',
        definition='Unemployed people plus people marginally attached to the labor force plus people working part time for economic reasons, divided by the civilian labor force plus marginally attached people.',
        meaning='A broad labor underutilization rate. It is a percent level with a broader numerator and denominator than the U-3 unemployment rate.',
        methodology_url='https://www.bls.gov/cps/definitions.htm',
        metadata_review_url='https://www.bls.gov/bls/errata/cps-seasonally-adjusted-labor-force-and-unemployment-data-corrected-on-january-10-2024.htm',
        metadata_review_date='2026-10-10', coverage_version='CONSUMER-2',
        caveat='Population controls and seasonal factors can revise estimates. BLS v1 returns current revised snapshots, not historical vintages.',
        assumptions=['Monthly, seasonally adjusted, percent; native source level.',
                     'U-6 is not the U-3 unemployment rate or a percentage-point change.',
                     'Missing months remain null and no local calculation is applied.']),
    'CES0500000013': dict(
        title='Real average hourly earnings of all private employees (BLS)',
        units='1982-1984 dollars per hour', dataset='Current Employment Statistics',
        category='Labor',
        definition='Average hourly earnings for all employees on private nonfarm payrolls, deflated by CPI-U to constant 1982-1984 dollars.',
        meaning='BLS-published CPI-U-adjusted average hourly earnings. It reflects changes in the mix of jobs and workers; it is not median pay or an app-calculated deflation of the nominal series.',
        methodology_url='https://www.bls.gov/news.release/realer.htm',
        metadata_review_url='https://www.bls.gov/bls/cesbook_stores_correction.htm',
        metadata_review_date='2026-10-10', coverage_version='CONSUMER-2',
        caveat='Both payroll earnings and CPI-U revisions can affect this published real-earnings series. BLS v1 preserves retrieval snapshots, not historical vintages.',
        assumptions=['Monthly, seasonally adjusted, 1982-1984 dollars per hour.',
                     'This is a source-published real earnings level, not nominal wages or a fixed-worker pay measure.',
                     'Missing months remain null and no local calculation is applied.']),
}
