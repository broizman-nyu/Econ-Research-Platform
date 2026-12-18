"""Reviewed BLS native profiles; individual evidence is in coverage reports."""
PROFILES = {'CES1000000001': {'title': 'Mining and logging payroll employment (BLS)',
                   'units': 'Thousands of persons',
                   'dataset': 'Current Employment Statistics',
                   'definition': 'Mining and logging payroll jobs in U.S. establishments, including full- '
                                 'and part-time employees paid during the reference pay period.',
                   'meaning': 'Tracks employment in extractive industries and logging. This is a payroll-job '
                              'level, not monthly hiring, unique workers, output or an employment growth '
                              'rate.',
                   'category': 'Labor',
                   'methodology_url': 'https://www.bls.gov/ces/',
                   'metadata_review_url': 'https://data.bls.gov/timeseries/CES1000000001',
                   'metadata_review_date': '2026-09-13',
                   'coverage_version': 'A4-1',
                   'caveat': 'Recent estimates can be preliminary; later reports, benchmarking and '
                             'seasonal-factor updates can revise history. Original footnotes are retained.',
                   'assumptions': ['Monthly, seasonally adjusted; not annualized. Native source units and '
                                   'original values are preserved.',
                                   'Household-survey people and establishment-survey payroll jobs have '
                                   'different concepts and denominators; related provider variants are not '
                                   'independent evidence.',
                                   'Missing values and omitted months remain missing. No local growth, rate '
                                   'difference, imputation or multi-series calculation is enabled.']},
 'CES2000000001': {'title': 'Construction payroll employment (BLS)',
                   'units': 'Thousands of persons',
                   'dataset': 'Current Employment Statistics',
                   'definition': 'Construction payroll jobs in U.S. establishments, including full- and '
                                 'part-time employees paid during the reference pay period.',
                   'meaning': 'Tracks construction labor demand. Payroll employment is a job level; it '
                              'excludes self-employed contractors and is not the number of homes built or '
                              'jobs gained during the month.',
                   'category': 'Labor',
                   'methodology_url': 'https://www.bls.gov/ces/',
                   'metadata_review_url': 'https://data.bls.gov/timeseries/CES2000000001',
                   'metadata_review_date': '2026-09-13',
                   'coverage_version': 'A4-1',
                   'caveat': 'Recent estimates can be preliminary; later reports, benchmarking and '
                             'seasonal-factor updates can revise history. Original footnotes are retained.',
                   'assumptions': ['Monthly, seasonally adjusted; not annualized. Native source units and '
                                   'original values are preserved.',
                                   'Household-survey people and establishment-survey payroll jobs have '
                                   'different concepts and denominators; related provider variants are not '
                                   'independent evidence.',
                                   'Missing values and omitted months remain missing. No local growth, rate '
                                   'difference, imputation or multi-series calculation is enabled.']},
 'CES3000000001': {'title': 'Manufacturing payroll employment (BLS)',
                   'units': 'Thousands of persons',
                   'dataset': 'Current Employment Statistics',
                   'definition': 'Manufacturing payroll jobs in U.S. establishments, including full- and '
                                 'part-time employees paid during the reference pay period.',
                   'meaning': 'Measures manufacturing payroll employment, not industrial output or '
                              'manufacturing productivity. A person holding multiple payroll jobs may be '
                              'counted more than once.',
                   'category': 'Labor',
                   'methodology_url': 'https://www.bls.gov/ces/',
                   'metadata_review_url': 'https://data.bls.gov/timeseries/CES3000000001',
                   'metadata_review_date': '2026-09-13',
                   'coverage_version': 'A4-1',
                   'caveat': 'Recent estimates can be preliminary; later reports, benchmarking and '
                             'seasonal-factor updates can revise history. Original footnotes are retained.',
                   'assumptions': ['Monthly, seasonally adjusted; not annualized. Native source units and '
                                   'original values are preserved.',
                                   'Household-survey people and establishment-survey payroll jobs have '
                                   'different concepts and denominators; related provider variants are not '
                                   'independent evidence.',
                                   'Missing values and omitted months remain missing. No local growth, rate '
                                   'difference, imputation or multi-series calculation is enabled.']},
 'CES6500000001': {'title': 'Private education and health services payroll employment (BLS)',
                   'units': 'Thousands of persons',
                   'dataset': 'Current Employment Statistics',
                   'definition': 'Payroll employment in private education and health services establishments '
                                 'in the United States.',
                   'meaning': 'This sector excludes public-sector education and health jobs. Payroll jobs '
                              'are not a count of unique people or a measure of service quality.',
                   'category': 'Labor',
                   'methodology_url': 'https://www.bls.gov/ces/',
                   'metadata_review_url': 'https://fred.stlouisfed.org/series/USEHS',
                   'metadata_review_date': '2026-09-13',
                   'coverage_version': 'A4-1',
                   'caveat': 'Recent estimates can be preliminary; later reports, benchmarking and '
                             'seasonal-factor updates can revise history. Original footnotes are retained.',
                   'assumptions': ['Monthly, seasonally adjusted; not annualized. Native source units and '
                                   'original values are preserved.',
                                   'Household-survey people and establishment-survey payroll jobs have '
                                   'different concepts and denominators; related provider variants are not '
                                   'independent evidence.',
                                   'Missing values and omitted months remain missing. No local growth, rate '
                                   'difference, imputation or multi-series calculation is enabled.']},
 'CES0500000003': {'title': 'Average hourly earnings, all private employees (BLS)',
                   'units': 'Dollars per hour',
                   'dataset': 'Current Employment Statistics',
                   'definition': 'Average hourly earnings of all employees on private nonfarm payrolls, in '
                                 'current dollars per hour.',
                   'meaning': 'This nominal average reflects pay and changes in the mix of jobs; it is not a '
                              'fixed-worker wage growth measure, median wage or inflation-adjusted pay.',
                   'category': 'Labor',
                   'methodology_url': 'https://www.bls.gov/ces/',
                   'metadata_review_url': 'https://data.bls.gov/timeseries/CES0500000003',
                   'metadata_review_date': '2026-09-13',
                   'coverage_version': 'A4-1',
                   'caveat': 'Recent estimates can be preliminary; later reports, benchmarking and '
                             'seasonal-factor updates can revise history. Original footnotes are retained.',
                   'assumptions': ['Monthly, seasonally adjusted; not annualized. Native source units and '
                                   'original values are preserved.',
                                   'Household-survey people and establishment-survey payroll jobs have '
                                   'different concepts and denominators; related provider variants are not '
                                   'independent evidence.',
                                   'Missing values and omitted months remain missing. No local growth, rate '
                                   'difference, imputation or multi-series calculation is enabled.']},
 'CES0500000002': {'title': 'Average weekly hours, all private employees (BLS)',
                   'units': 'Hours',
                   'dataset': 'Current Employment Statistics',
                   'definition': 'Average weekly paid hours of all employees on private nonfarm payrolls, '
                                 'observed monthly.',
                   'meaning': 'Tracks the length of the average paid workweek. Monthly frequency does not '
                              'make this a total of hours during the month; changes can reflect industry and '
                              'workforce composition.',
                   'category': 'Labor',
                   'methodology_url': 'https://www.bls.gov/ces/',
                   'metadata_review_url': 'https://fred.stlouisfed.org/series/AWHAETP',
                   'metadata_review_date': '2026-09-13',
                   'coverage_version': 'A4-1',
                   'caveat': 'Recent estimates can be preliminary; later reports, benchmarking and '
                             'seasonal-factor updates can revise history. Original footnotes are retained.',
                   'assumptions': ['Monthly, seasonally adjusted; not annualized. Native source units and '
                                   'original values are preserved.',
                                   'Household-survey people and establishment-survey payroll jobs have '
                                   'different concepts and denominators; related provider variants are not '
                                   'independent evidence.',
                                   'Missing values and omitted months remain missing. No local growth, rate '
                                   'difference, imputation or multi-series calculation is enabled.']},
 'LNS11300000': {'title': 'Labor force participation rate (BLS)',
                 'units': 'Percent',
                 'dataset': 'Current Population Survey',
                 'definition': 'Civilian labor force as a percentage of the civilian noninstitutional '
                               'population age 16 and over.',
                 'meaning': 'Includes employed and unemployed people in the numerator. It differs from the '
                            'unemployment rate and can change with participation behavior and population '
                            'composition; this is a percent level, not percent growth.',
                 'category': 'Labor',
                 'methodology_url': 'https://www.bls.gov/cps/definitions.htm',
                 'metadata_review_url': 'https://fred.stlouisfed.org/series/CIVPART',
                 'metadata_review_date': '2026-09-13',
                 'coverage_version': 'A4-1',
                 'caveat': 'Population controls and seasonal factors can revise comparisons; '
                           'population-control changes can create breaks.',
                 'assumptions': ['Monthly, seasonally adjusted; not annualized. Native source units and '
                                 'original values are preserved.',
                                 'Household-survey people and establishment-survey payroll jobs have '
                                 'different concepts and denominators; related provider variants are not '
                                 'independent evidence.',
                                 'Missing values and omitted months remain missing. No local growth, rate '
                                 'difference, imputation or multi-series calculation is enabled.']},
 'LNS12300000': {'title': 'Employment-population ratio (BLS)',
                 'units': 'Percent',
                 'dataset': 'Current Population Survey',
                 'definition': 'Employed people as a percentage of the civilian noninstitutional population '
                               'age 16 and over.',
                 'meaning': 'Unlike the unemployment rate, its denominator includes people outside the labor '
                            'force. It measures household-survey employment, not payroll jobs; age '
                            'composition can affect the ratio.',
                 'category': 'Labor',
                 'methodology_url': 'https://www.bls.gov/cps/definitions.htm',
                 'metadata_review_url': 'https://fred.stlouisfed.org/series/EMRATIO',
                 'metadata_review_date': '2026-09-13',
                 'coverage_version': 'A4-1',
                 'caveat': 'Population controls and seasonal factors can revise comparisons; '
                           'population-control changes can create breaks.',
                 'assumptions': ['Monthly, seasonally adjusted; not annualized. Native source units and '
                                 'original values are preserved.',
                                 'Household-survey people and establishment-survey payroll jobs have '
                                 'different concepts and denominators; related provider variants are not '
                                 'independent evidence.',
                                 'Missing values and omitted months remain missing. No local growth, rate '
                                 'difference, imputation or multi-series calculation is enabled.']},
 'JTS000000000000000JOL': {'title': 'Job openings, total nonfarm (BLS)',
                           'units': 'Level in thousands',
                           'dataset': 'Job Openings and Labor Turnover Survey',
                           'definition': 'Unfilled nonfarm positions on the last business day of the month, '
                                         'available to start within 30 days and subject to external '
                                         'recruiting.',
                           'meaning': 'Job openings are a stock at a point in time, not all vacancies posted '
                                      'during the month or the number of people hired.',
                           'category': 'Labor',
                           'methodology_url': 'https://www.bls.gov/jlt/jltdef.htm',
                           'metadata_review_url': 'https://fred.stlouisfed.org/series/JTSJOL',
                           'metadata_review_date': '2026-09-13',
                           'coverage_version': 'A4-1',
                           'caveat': 'Recent estimates can be preliminary; later reports, benchmarking and '
                                     'seasonal-factor updates can revise history. Original footnotes are '
                                     'retained.',
                           'assumptions': ['Monthly, seasonally adjusted; not annualized. Native source '
                                           'units and original values are preserved.',
                                           'Household-survey people and establishment-survey payroll jobs '
                                           'have different concepts and denominators; related provider '
                                           'variants are not independent evidence.',
                                           'Missing values and omitted months remain missing. No local '
                                           'growth, rate difference, imputation or multi-series calculation '
                                           'is enabled.']},
 'JTS000000000000000HIL': {'title': 'Hires, total nonfarm (BLS)',
                           'units': 'Level in thousands',
                           'dataset': 'Job Openings and Labor Turnover Survey',
                           'definition': 'Additions to nonfarm establishment payrolls during the month, '
                                         'including new hires and rehires.',
                           'meaning': 'Hires are a monthly flow, not net employment growth. Separations '
                                      'occur in the same month, and turnover measures should not be confused '
                                      'with a stock of payroll jobs.',
                           'category': 'Labor',
                           'methodology_url': 'https://www.bls.gov/jlt/jltdef.htm',
                           'metadata_review_url': 'https://fred.stlouisfed.org/series/JTSHIL',
                           'metadata_review_date': '2026-09-13',
                           'coverage_version': 'A4-1',
                           'caveat': 'Recent estimates can be preliminary; later reports, benchmarking and '
                                     'seasonal-factor updates can revise history. Original footnotes are '
                                     'retained.',
                           'assumptions': ['Monthly, seasonally adjusted; not annualized. Native source '
                                           'units and original values are preserved.',
                                           'Household-survey people and establishment-survey payroll jobs '
                                           'have different concepts and denominators; related provider '
                                           'variants are not independent evidence.',
                                           'Missing values and omitted months remain missing. No local '
                                           'growth, rate difference, imputation or multi-series calculation '
                                           'is enabled.']},
 'JTS000000000000000QUL': {'title': 'Quits, total nonfarm (BLS)',
                           'units': 'Level in thousands',
                           'dataset': 'Job Openings and Labor Turnover Survey',
                           'definition': 'Voluntary separations from nonfarm payrolls during the month, '
                                         'excluding retirements and transfers classified as other '
                                         'separations.',
                           'meaning': 'Quits are a monthly flow, not a quit rate or net job loss. They may '
                                      'reflect worker choices but do not alone measure confidence or '
                                      'establish causality.',
                           'category': 'Labor',
                           'methodology_url': 'https://www.bls.gov/jlt/jltdef.htm',
                           'metadata_review_url': 'https://fred.stlouisfed.org/series/JTSQUL',
                           'metadata_review_date': '2026-09-13',
                           'coverage_version': 'A4-1',
                           'caveat': 'Recent estimates can be preliminary; later reports, benchmarking and '
                                     'seasonal-factor updates can revise history. Original footnotes are '
                                     'retained.',
                           'assumptions': ['Monthly, seasonally adjusted; not annualized. Native source '
                                           'units and original values are preserved.',
                                           'Household-survey people and establishment-survey payroll jobs '
                                           'have different concepts and denominators; related provider '
                                           'variants are not independent evidence.',
                                           'Missing values and omitted months remain missing. No local '
                                           'growth, rate difference, imputation or multi-series calculation '
                                           'is enabled.']},
 'JTS000000000000000LDL': {'title': 'Layoffs and discharges, total nonfarm (BLS)',
                           'units': 'Level in thousands',
                           'dataset': 'Job Openings and Labor Turnover Survey',
                           'definition': 'Employer-initiated involuntary separations from nonfarm payrolls '
                                         'during the month.',
                           'meaning': 'This flow includes layoffs and discharges. It is not the stock of '
                                      'unemployed people, a layoff rate or an unemployment-insurance claims '
                                      'count.',
                           'category': 'Labor',
                           'methodology_url': 'https://www.bls.gov/jlt/jltdef.htm',
                           'metadata_review_url': 'https://fred.stlouisfed.org/series/JTSLDL',
                           'metadata_review_date': '2026-09-13',
                           'coverage_version': 'A4-1',
                           'caveat': 'Recent estimates can be preliminary; later reports, benchmarking and '
                                     'seasonal-factor updates can revise history. Original footnotes are '
                                     'retained.',
                           'assumptions': ['Monthly, seasonally adjusted; not annualized. Native source '
                                           'units and original values are preserved.',
                                           'Household-survey people and establishment-survey payroll jobs '
                                           'have different concepts and denominators; related provider '
                                           'variants are not independent evidence.',
                                           'Missing values and omitted months remain missing. No local '
                                           'growth, rate difference, imputation or multi-series calculation '
                                           'is enabled.']}}

# Native BLS price indexes with explicit seasonal adjustment and reference bases.
PROFILES.update({'CUSR0000SA0': {'title': 'Headline CPI-U (BLS)',
                 'units': 'Index 1982-1984=100',
                 'dataset': 'Consumer Price Index',
                 'definition': 'Price index for the overall basket of goods and services purchased by urban '
                               'consumers, U.S. city average.',
                 'meaning': 'This is the headline CPI-U index level, not an inflation rate or dollar amount. '
                            'Related FRED CPIAUCSL represents the same BLS concept; providers are not '
                            'independent corroboration. Existing transformations remain available only on '
                            'the reviewed FRED series.',
                 'category': 'Inflation and prices',
                 'seasonal_adjustment': 'Seasonally Adjusted',
                 'seasonal_adjustment_short': 'SA',
                 'geography': 'U.S. city average',
                 'methodology_url': 'https://www.bls.gov/cpi/questions-and-answers.htm',
                 'metadata_review_url': 'https://fred.stlouisfed.org/series/CPIAUCSL',
                 'metadata_review_date': '2026-09-13',
                 'coverage_version': 'A4-1',
                 'caveat': 'Seasonal-factor updates can revise adjusted CPI history; index reference periods '
                           'and basket weights must be respected.',
                 'assumptions': ['Monthly, seasonally adjusted; not annualized. Preserve the published Index '
                                 '1982-1984=100 reference base.',
                                 'An index level is not a dollar amount or a percent inflation rate. No '
                                 'local growth, rebasing or seasonal adjustment is applied.',
                                 'Missing source values or months remain missing. Provider snapshots '
                                 'preserve retrieved revisions, not historical vintages.']},
 'CUSR0000SA0L1E': {'title': 'Core CPI-U (BLS)',
                    'units': 'Index 1982-1984=100',
                    'dataset': 'Consumer Price Index',
                    'definition': 'CPI-U price index excluding food and energy, U.S. city average.',
                    'meaning': 'Core CPI excludes two volatile categories; it does not measure every '
                               'household cost. This index level is not its month-over-month or '
                               'year-over-year percent change.',
                    'category': 'Inflation and prices',
                    'seasonal_adjustment': 'Seasonally Adjusted',
                    'seasonal_adjustment_short': 'SA',
                    'geography': 'U.S. city average',
                    'methodology_url': 'https://www.bls.gov/cpi/questions-and-answers.htm',
                    'metadata_review_url': 'https://fred.stlouisfed.org/series/CPILFESL',
                    'metadata_review_date': '2026-09-13',
                    'coverage_version': 'A4-1',
                    'caveat': 'Seasonal-factor updates can revise adjusted CPI history; index reference '
                              'periods and basket weights must be respected.',
                    'assumptions': ['Monthly, seasonally adjusted; not annualized. Preserve the published '
                                    'Index 1982-1984=100 reference base.',
                                    'An index level is not a dollar amount or a percent inflation rate. No '
                                    'local growth, rebasing or seasonal adjustment is applied.',
                                    'Missing source values or months remain missing. Provider snapshots '
                                    'preserve retrieved revisions, not historical vintages.']},
 'CUSR0000SAF1': {'title': 'CPI-U food (BLS)',
                  'units': 'Index 1982-1984=100',
                  'dataset': 'Consumer Price Index',
                  'definition': 'CPI-U food price index, including food at home and food away from home, '
                                'U.S. city average.',
                  'meaning': 'Measures consumer food-price levels, not quantities of food purchased or the '
                             'dollar value of food sales.',
                  'category': 'Inflation and prices',
                  'seasonal_adjustment': 'Seasonally Adjusted',
                  'seasonal_adjustment_short': 'SA',
                  'geography': 'U.S. city average',
                  'methodology_url': 'https://www.bls.gov/cpi/questions-and-answers.htm',
                  'metadata_review_url': 'https://fred.stlouisfed.org/series/CPIUFDSL',
                  'metadata_review_date': '2026-09-13',
                  'coverage_version': 'A4-1',
                  'caveat': 'Seasonal-factor updates can revise adjusted CPI history; index reference '
                            'periods and basket weights must be respected.',
                  'assumptions': ['Monthly, seasonally adjusted; not annualized. Preserve the published '
                                  'Index 1982-1984=100 reference base.',
                                  'An index level is not a dollar amount or a percent inflation rate. No '
                                  'local growth, rebasing or seasonal adjustment is applied.',
                                  'Missing source values or months remain missing. Provider snapshots '
                                  'preserve retrieved revisions, not historical vintages.']},
 'CUSR0000SA0E': {'title': 'CPI-U energy (BLS)',
                  'units': 'Index 1982-1984=100',
                  'dataset': 'Consumer Price Index',
                  'definition': 'CPI-U energy price index covering energy commodities and services, U.S. '
                                'city average.',
                  'meaning': 'Energy-price movements can be volatile. This is a consumer price index, not a '
                             'crude-oil price, energy spending total or locally calculated inflation rate.',
                  'category': 'Inflation and prices',
                  'seasonal_adjustment': 'Seasonally Adjusted',
                  'seasonal_adjustment_short': 'SA',
                  'geography': 'U.S. city average',
                  'methodology_url': 'https://www.bls.gov/cpi/questions-and-answers.htm',
                  'metadata_review_url': 'https://fred.stlouisfed.org/series/CPIENGSL',
                  'metadata_review_date': '2026-09-13',
                  'coverage_version': 'A4-1',
                  'caveat': 'Seasonal-factor updates can revise adjusted CPI history; index reference '
                            'periods and basket weights must be respected.',
                  'assumptions': ['Monthly, seasonally adjusted; not annualized. Preserve the published '
                                  'Index 1982-1984=100 reference base.',
                                  'An index level is not a dollar amount or a percent inflation rate. No '
                                  'local growth, rebasing or seasonal adjustment is applied.',
                                  'Missing source values or months remain missing. Provider snapshots '
                                  'preserve retrieved revisions, not historical vintages.']},
 'CUSR0000SAH1': {'title': 'CPI-U shelter (BLS)',
                  'units': 'Index 1982-1984=100',
                  'dataset': 'Consumer Price Index',
                  'definition': 'CPI-U shelter price index, including rent of primary residence and owners '
                                'equivalent rent, U.S. city average.',
                  'meaning': 'Measures shelter-service prices rather than house asset prices. Owners '
                             'equivalent rent is an imputed rental-service concept, not mortgage payments or '
                             'purchase prices.',
                  'category': 'Inflation and prices',
                  'seasonal_adjustment': 'Seasonally Adjusted',
                  'seasonal_adjustment_short': 'SA',
                  'geography': 'U.S. city average',
                  'methodology_url': 'https://www.bls.gov/cpi/questions-and-answers.htm',
                  'metadata_review_url': 'https://fred.stlouisfed.org/series/CUSR0000SAH1',
                  'metadata_review_date': '2026-09-13',
                  'coverage_version': 'A4-1',
                  'caveat': 'Seasonal-factor updates can revise adjusted CPI history; index reference '
                            'periods and basket weights must be respected.',
                  'assumptions': ['Monthly, seasonally adjusted; not annualized. Preserve the published '
                                  'Index 1982-1984=100 reference base.',
                                  'An index level is not a dollar amount or a percent inflation rate. No '
                                  'local growth, rebasing or seasonal adjustment is applied.',
                                  'Missing source values or months remain missing. Provider snapshots '
                                  'preserve retrieved revisions, not historical vintages.']},
 'WPSFD4': {'title': 'PPI final demand (BLS)',
            'units': 'Index Nov 2009=100',
            'dataset': 'Producer Price Index',
            'definition': 'Producer price index for domestically produced goods, services and construction '
                          'sold to final demand.',
            'meaning': 'Measures selling prices received by domestic producers, not consumer purchase prices '
                       'or total sales dollars. Coverage and valuation differ from CPI, so these indexes are '
                       'not interchangeable.',
            'category': 'Inflation and prices',
            'seasonal_adjustment': 'Seasonally Adjusted',
            'seasonal_adjustment_short': 'SA',
            'geography': 'United States',
            'methodology_url': 'https://www.bls.gov/ppi/overview.htm',
            'metadata_review_url': 'https://fred.stlouisfed.org/series/PPIFIS',
            'metadata_review_date': '2026-09-13',
            'coverage_version': 'A4-1',
            'caveat': 'PPI observations are subject to revisions for four months after initial publication; '
                      'source preliminary footnotes are retained.',
            'assumptions': ['Monthly, seasonally adjusted; not annualized. Preserve the published Index Nov '
                            '2009=100 reference base.',
                            'An index level is not a dollar amount or a percent inflation rate. No local '
                            'growth, rebasing or seasonal adjustment is applied.',
                            'Missing source values or months remain missing. Provider snapshots preserve '
                            'retrieved revisions, not historical vintages.']},
 'EIUIR': {'title': 'Import price index, all commodities (BLS)',
           'units': 'Index 2000=100',
           'dataset': 'Import/Export Price Indexes',
           'definition': 'Import price index for all merchandise commodities classified by end use, with '
                         '2000 equal to 100.',
           'meaning': 'Tracks import transaction prices rather than the dollar value or physical volume of '
                      'imports. This merchandise index does not cover all internationally traded services; '
                      'exchange rates and commodity prices can influence it.',
           'category': 'Inflation and prices',
           'seasonal_adjustment': 'Not Seasonally Adjusted',
           'seasonal_adjustment_short': 'NSA',
           'geography': 'United States',
           'methodology_url': 'https://www.bls.gov/mxp/overview.htm',
           'metadata_review_url': 'https://fred.stlouisfed.org/series/IR',
           'metadata_review_date': '2026-09-13',
           'coverage_version': 'A4-1',
           'caveat': 'Import/export price indexes can be revised as additional information arrives. Native '
                     'unadjusted observations and missing periods are retained.',
           'assumptions': ['Monthly, not seasonally adjusted; not annualized. Preserve the published Index '
                           '2000=100 reference base.',
                           'An index level is not a dollar amount or a percent inflation rate. No local '
                           'growth, rebasing or seasonal adjustment is applied.',
                           'Missing source values or months remain missing. Provider snapshots preserve '
                           'retrieved revisions, not historical vintages.']},
 'EIUIQ': {'title': 'Export price index, all commodities (BLS)',
           'units': 'Index 2000=100',
           'dataset': 'Import/Export Price Indexes',
           'definition': 'Export price index for all merchandise commodities classified by end use, with '
                         '2000 equal to 100.',
           'meaning': 'Tracks export transaction prices rather than export sales dollars or quantities. This '
                      'merchandise index is not the price index for all exports of goods and services in the '
                      'national accounts.',
           'category': 'Inflation and prices',
           'seasonal_adjustment': 'Not Seasonally Adjusted',
           'seasonal_adjustment_short': 'NSA',
           'geography': 'United States',
           'methodology_url': 'https://www.bls.gov/mxp/overview.htm',
           'metadata_review_url': 'https://fred.stlouisfed.org/series/IQ',
           'metadata_review_date': '2026-09-13',
           'coverage_version': 'A4-1',
           'caveat': 'Import/export price indexes can be revised as additional information arrives. Native '
                     'unadjusted observations and missing periods are retained.',
           'assumptions': ['Monthly, not seasonally adjusted; not annualized. Preserve the published Index '
                           '2000=100 reference base.',
                           'An index level is not a dollar amount or a percent inflation rate. No local '
                           'growth, rebasing or seasonal adjustment is applied.',
                           'Missing source values or months remain missing. Provider snapshots preserve '
                           'retrieved revisions, not historical vintages.']}})
