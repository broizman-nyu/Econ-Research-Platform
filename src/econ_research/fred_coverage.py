"""Frozen reviewed native FRED coverage; catalog enablement and verification are separate."""
from re import escape
from .consumer_coverage import PROFILES as CONSUMER_PROFILES
PROFILES = {'ICSA': {'title': 'Initial Claims',
          'frequency': 'Weekly, Ending Saturday',
          'frequency_short': 'W',
          'seasonal_adjustment': 'Seasonally Adjusted',
          'seasonal_adjustment_short': 'SA',
          'units': 'Number',
          'units_pattern': 'Number',
          'scale': 'Number',
          'source_agency': 'U.S. Employment and Training Administration',
          'dataset': 'Unemployment Insurance Weekly Claims Report',
          'geography': 'United States',
          'annual_rate_convention': 'not annualized',
          'category': 'Labor',
          'definition': 'Weekly initial unemployment-insurance claims filed after separation from an '
                        'employer.',
          'meaning': 'Initial claims are requests to determine benefit eligibility, not a count of all '
                     'unemployed people or proof that benefits were paid. A rise can indicate increased job '
                     'loss; coverage is the unemployment-insurance system.',
          'methodology_url': 'https://www.dol.gov/ui/data.pdf',
          'coverage_version': 'A4-1',
          'domain': 'nonnegative',
          'display_name': 'Initial Claims',
          'display_label': 'Original level',
          'caveat': 'Source revisions, seasonal-factor updates and methodology changes can alter history. '
                    'Only the explicitly selected ALFRED vintages are retrieved; the available change-date '
                    'list is not a complete release calendar.',
          'assumptions': ['Weekly, Ending Saturday; seasonally adjusted. Native units: Number. Not '
                          'annualized.',
                          'No growth rate, difference, imputation or frequency conversion is calculated. '
                          'Source-published rates are preserved as levels.',
                          'Observation periods, provider vintage/change dates and retrieval UTC are '
                          'distinct. Original source strings and metadata notes are preserved.'],
          'terms': 'Public Domain: Citation Requested (reviewed official FRED series tag). Credit the '
                   'original publisher and FRED.',
          'weekday': 5},
 'CCSA': {'title': 'Continued Claims (Insured Unemployment)',
          'frequency': 'Weekly, Ending Saturday',
          'frequency_short': 'W',
          'seasonal_adjustment': 'Seasonally Adjusted',
          'seasonal_adjustment_short': 'SA',
          'units': 'Number',
          'units_pattern': 'Number',
          'scale': 'Number',
          'source_agency': 'U.S. Employment and Training Administration',
          'dataset': 'Unemployment Insurance Weekly Claims Report',
          'geography': 'United States',
          'annual_rate_convention': 'not annualized',
          'category': 'Labor',
          'definition': 'Weekly continued claims for unemployment-insurance benefits, also called insured '
                        'unemployment.',
          'meaning': 'This measures people claiming benefits for a week of unemployment after an initial '
                     'claim. It is not all unemployment; continued claims refer to the unemployment week and '
                     'are typically reported with a different lag than initial claims.',
          'methodology_url': 'https://www.dol.gov/ui/data.pdf',
          'coverage_version': 'A4-1',
          'domain': 'nonnegative',
          'display_name': 'Continued Claims (Insured Unemployment)',
          'display_label': 'Original level',
          'caveat': 'Source revisions, seasonal-factor updates and methodology changes can alter history. '
                    'Only the explicitly selected ALFRED vintages are retrieved; the available change-date '
                    'list is not a complete release calendar.',
          'assumptions': ['Weekly, Ending Saturday; seasonally adjusted. Native units: Number. Not '
                          'annualized.',
                          'No growth rate, difference, imputation or frequency conversion is calculated. '
                          'Source-published rates are preserved as levels.',
                          'Observation periods, provider vintage/change dates and retrieval UTC are '
                          'distinct. Original source strings and metadata notes are preserved.'],
          'terms': 'Public Domain: Citation Requested (reviewed official FRED series tag). Credit the '
                   'original publisher and FRED.',
          'weekday': 5},
 'INDPRO': {'title': 'Industrial Production: Total Index',
            'frequency': 'Monthly',
            'frequency_short': 'M',
            'seasonal_adjustment': 'Seasonally Adjusted',
            'seasonal_adjustment_short': 'SA',
            'units': 'Index 2022=100',
            'units_pattern': 'Index\\ 2022=100',
            'scale': 'Index 2022=100',
            'source_agency': 'Board of Governors of the Federal Reserve System (US)',
            'dataset': 'G.17 Industrial Production and Capacity Utilization',
            'geography': 'United States',
            'annual_rate_convention': 'not annualized',
            'category': 'Business and industry',
            'definition': 'An index of real U.S. output in manufacturing, mining, and electric and gas '
                          'utilities.',
            'meaning': 'Industrial production tracks physical output in the industrial sector. An index '
                       'level is neither dollars nor a growth rate; it does not cover the whole economy or '
                       'replace real GDP.',
            'methodology_url': 'https://www.federalreserve.gov/releases/g17/About.htm',
            'coverage_version': 'A4-1',
            'domain': 'positive',
            'display_name': 'Industrial Production: Total Index',
            'display_label': 'Original level',
            'caveat': 'Source revisions, seasonal-factor updates and methodology changes can alter history. '
                      'Only the explicitly selected ALFRED vintages are retrieved; the available change-date '
                      'list is not a complete release calendar.',
            'assumptions': ['Monthly; seasonally adjusted. Native units: Index 2022=100. Not annualized.',
                            'No growth rate, difference, imputation or frequency conversion is calculated. '
                            'Source-published rates are preserved as levels.',
                            'Observation periods, provider vintage/change dates and retrieval UTC are '
                            'distinct. Original source strings and metadata notes are preserved.'],
            'terms': 'Public Domain: Citation Requested (reviewed official FRED series tag). Credit the '
                     'original publisher and FRED.'},
 'TCU': {'title': 'Capacity Utilization: Total Index',
         'frequency': 'Monthly',
         'frequency_short': 'M',
         'seasonal_adjustment': 'Seasonally Adjusted',
         'seasonal_adjustment_short': 'SA',
         'units': 'Percent',
         'units_pattern': 'Percent',
         'scale': 'Percent',
         'source_agency': 'Board of Governors of the Federal Reserve System (US)',
         'dataset': 'G.17 Industrial Production and Capacity Utilization',
         'geography': 'United States',
         'annual_rate_convention': 'not annualized',
         'category': 'Business and industry',
         'definition': 'Source-published industrial output relative to estimated sustainable production '
                       'capacity, expressed in percent.',
         'meaning': 'Capacity utilization is a published ratio, not an app calculation or percent growth '
                    'rate. It describes industrial resource use relative to estimated sustainable capacity; '
                    'it is not the unemployment rate or an economy-wide output gap.',
         'methodology_url': 'https://www.federalreserve.gov/releases/g17/About.htm',
         'coverage_version': 'A4-1',
         'domain': 'nonnegative',
         'display_name': 'Capacity Utilization: Total Index',
         'display_label': 'Source-published rate',
         'caveat': 'Source revisions, seasonal-factor updates and methodology changes can alter history. '
                   'Only the explicitly selected ALFRED vintages are retrieved; the available change-date '
                   'list is not a complete release calendar.',
         'assumptions': ['Monthly; seasonally adjusted. Native units: Percent. Not annualized.',
                         'No growth rate, difference, imputation or frequency conversion is calculated. '
                         'Source-published rates are preserved as levels.',
                         'Observation periods, provider vintage/change dates and retrieval UTC are distinct. '
                         'Original source strings and metadata notes are preserved.'],
         'terms': 'Public Domain: Citation Requested (reviewed official FRED series tag). Credit the '
                  'original publisher and FRED.'}}

PROFILES.update({'FEDFUNDS': {'title': 'Federal Funds Effective Rate',
              'frequency': 'Monthly',
              'frequency_short': 'M',
              'seasonal_adjustment': 'Not Seasonally Adjusted',
              'seasonal_adjustment_short': 'NSA',
              'units': 'Percent',
              'units_pattern': 'Percent',
              'scale': 'Percent',
              'source_agency': 'Board of Governors of the Federal Reserve System (US)',
              'dataset': 'H.15 Selected Interest Rates',
              'geography': 'United States',
              'annual_rate_convention': 'quoted annual interest rate',
              'category': 'Monetary and financial conditions',
              'definition': 'Monthly average of the effective overnight federal funds interest rate.',
              'meaning': 'This source-published average describes the overnight market rate influenced by '
                         'monetary policy. It is not the FOMC target range, a monthly return or an '
                         'app-computed change.',
              'methodology_url': 'https://www.federalreserve.gov/releases/h15/',
              'coverage_version': 'A4-1',
              'domain': 'signed',
              'display_name': 'Effective federal funds rate',
              'display_label': 'Source-published rate',
              'suggested_start': '2024-01-01',
              'caveat': 'Source revisions, seasonal-factor updates, classification and methodology changes '
                        'may affect history. Only explicitly selected ALFRED vintages are retrieved; listed '
                        'change dates are not a complete release calendar.',
              'assumptions': ['Monthly; not seasonally adjusted. Native units: Percent.',
                              'Interest rates are quoted per annum; monthly/weekly frequency describes the '
                              'observation interval. Do not multiply these rates by twelve or fifty-two.',
                              'No app growth, rate difference, spread, imputation or frequency conversion is '
                              'enabled. Observation, vintage and retrieval dates remain separate.'],
              'terms': 'Public Domain: Citation Requested (reviewed official FRED series tag). Credit the '
                       'original publisher and FRED.'},
 'GS2': {'title': 'Market Yield on U.S. Treasury Securities at 2-Year Constant Maturity, Quoted on an '
                  'Investment Basis',
         'frequency': 'Monthly',
         'frequency_short': 'M',
         'seasonal_adjustment': 'Not Seasonally Adjusted',
         'seasonal_adjustment_short': 'NSA',
         'units': 'Percent',
         'units_pattern': 'Percent',
         'scale': 'Percent',
         'source_agency': 'Board of Governors of the Federal Reserve System (US)',
         'dataset': 'H.15 Selected Interest Rates',
         'geography': 'United States',
         'annual_rate_convention': 'quoted annual interest rate',
         'category': 'Monetary and financial conditions',
         'definition': 'Monthly average of business-day U.S. Treasury two-year constant-maturity yields, '
                       'quoted on an investment basis.',
         'meaning': 'This is a source-published annual interest-rate quotation averaged over business days, '
                    'not a two-year holding-period return or a yield observed on one specific bond. No yield '
                    'spread is computed.',
         'methodology_url': 'https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics/treasury-yield-curve-methodology',
         'coverage_version': 'A4-1',
         'domain': 'signed',
         'display_name': 'Two-year Treasury yield',
         'display_label': 'Source-published rate',
         'suggested_start': '2024-01-01',
         'caveat': 'Source revisions, seasonal-factor updates, classification and methodology changes may '
                   'affect history. Only explicitly selected ALFRED vintages are retrieved; listed change '
                   'dates are not a complete release calendar.',
         'assumptions': ['Monthly; not seasonally adjusted. Native units: Percent.',
                         'Interest rates are quoted per annum; monthly/weekly frequency describes the '
                         'observation interval. Do not multiply these rates by twelve or fifty-two.',
                         'No app growth, rate difference, spread, imputation or frequency conversion is '
                         'enabled. Observation, vintage and retrieval dates remain separate.'],
         'terms': 'Public Domain: Citation Requested (reviewed official FRED series tag). Credit the '
                  'original publisher and FRED.'},
 'GS10': {'title': 'Market Yield on U.S. Treasury Securities at 10-Year Constant Maturity, Quoted on an '
                   'Investment Basis',
          'frequency': 'Monthly',
          'frequency_short': 'M',
          'seasonal_adjustment': 'Not Seasonally Adjusted',
          'seasonal_adjustment_short': 'NSA',
          'units': 'Percent',
          'units_pattern': 'Percent',
          'scale': 'Percent',
          'source_agency': 'Board of Governors of the Federal Reserve System (US)',
          'dataset': 'H.15 Selected Interest Rates',
          'geography': 'United States',
          'annual_rate_convention': 'quoted annual interest rate',
          'category': 'Monetary and financial conditions',
          'definition': 'Monthly average of business-day U.S. Treasury ten-year constant-maturity yields, '
                        'quoted on an investment basis.',
          'meaning': 'This source-published annual yield quotation reflects longer-term financing '
                     'conditions. It is not a ten-year realized return; different maturities are not '
                     'interchangeable and no yield spread is computed.',
          'methodology_url': 'https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics/treasury-yield-curve-methodology',
          'coverage_version': 'A4-1',
          'domain': 'signed',
          'display_name': 'Ten-year Treasury yield',
          'display_label': 'Source-published rate',
          'suggested_start': '2024-01-01',
          'caveat': 'Source revisions, seasonal-factor updates, classification and methodology changes may '
                    'affect history. Only explicitly selected ALFRED vintages are retrieved; listed change '
                    'dates are not a complete release calendar.',
          'assumptions': ['Monthly; not seasonally adjusted. Native units: Percent.',
                          'Interest rates are quoted per annum; monthly/weekly frequency describes the '
                          'observation interval. Do not multiply these rates by twelve or fifty-two.',
                          'No app growth, rate difference, spread, imputation or frequency conversion is '
                          'enabled. Observation, vintage and retrieval dates remain separate.'],
          'terms': 'Public Domain: Citation Requested (reviewed official FRED series tag). Credit the '
                   'original publisher and FRED.'},
 'MORTGAGE30US': {'title': '30-Year Fixed Rate Mortgage Average in the United States',
                  'frequency': 'Weekly, Ending Thursday',
                  'frequency_short': 'W',
                  'seasonal_adjustment': 'Not Seasonally Adjusted',
                  'seasonal_adjustment_short': 'NSA',
                  'units': 'Percent',
                  'units_pattern': 'Percent',
                  'scale': 'Percent',
                  'source_agency': 'Freddie Mac',
                  'dataset': 'Primary Mortgage Market Survey',
                  'geography': 'United States',
                  'annual_rate_convention': 'quoted annual interest rate',
                  'category': 'Monetary and financial conditions',
                  'definition': 'Weekly average quoted interest rate for thirty-year fixed-rate U.S. '
                                'mortgages in Freddie Mac PMMS.',
                  'meaning': 'The annual mortgage-rate quotation describes borrowing costs, not home-price '
                             'growth, a weekly return or a guaranteed offer to an individual borrower. Since '
                             'November 17, 2022, the measure uses applications submitted to Freddie Mac; '
                             'earlier methodology and calendar regimes are outside this bounded '
                             'implementation.',
                  'methodology_url': 'https://www.freddiemac.com/research/insight/20221103-freddie-macs-newly-enhanced-mortgage-rate-survey',
                  'coverage_version': 'A4-1',
                  'domain': 'nonnegative',
                  'display_name': '30-year fixed mortgage rate',
                  'display_label': 'Source-published rate',
                  'suggested_start': '2024-01-01',
                  'caveat': 'Source revisions, seasonal-factor updates, classification and methodology '
                            'changes may affect history. Only explicitly selected ALFRED vintages are '
                            'retrieved; listed change dates are not a complete release calendar.',
                  'assumptions': ['Weekly, Ending Thursday; not seasonally adjusted. Native units: Percent.',
                                  'Interest rates are quoted per annum; monthly/weekly frequency describes '
                                  'the observation interval. Do not multiply these rates by twelve or '
                                  'fifty-two.',
                                  'No app growth, rate difference, spread, imputation or frequency '
                                  'conversion is enabled. Observation, vintage and retrieval dates remain '
                                  'separate.',
                                  'Copyrighted: Citation Required, per official FRED tag. Copyright 2016 '
                                  'Freddie Mac; FRED reprints with permission. Retain publisher attribution '
                                  'and source notes. Local educational access does not establish '
                                  'unrestricted redistribution rights.'],
                  'terms': 'Copyrighted: Citation Required, per official FRED tag. Copyright 2016 Freddie '
                           'Mac; FRED reprints with permission. Retain publisher attribution and source '
                           'notes. Local educational access does not establish unrestricted redistribution '
                           'rights.',
                  'weekday': 3,
                  'minimum_reviewed_date': '2022-11-17'},
 'M2SL': {'title': 'M2',
          'frequency': 'Monthly',
          'frequency_short': 'M',
          'seasonal_adjustment': 'Seasonally Adjusted',
          'seasonal_adjustment_short': 'SA',
          'units': 'Billions of Dollars',
          'units_pattern': 'Billions\\ of\\ Dollars',
          'scale': 'Billions of Dollars',
          'source_agency': 'Board of Governors of the Federal Reserve System (US)',
          'dataset': 'H.6 Money Stock Measures',
          'geography': 'United States',
          'annual_rate_convention': 'not annualized',
          'category': 'Monetary and financial conditions',
          'definition': 'Monthly average of the U.S. M2 monetary aggregate, in billions of current dollars.',
          'meaning': 'M2 is a stock measure of money balances: M1 plus small-denomination time deposits and '
                     'retail money-market funds. It is not monthly money creation, income or real purchasing '
                     'power. Definition changes, including the 2020 reclassification of savings deposits '
                     'within M1, matter for historical interpretation.',
          'methodology_url': 'https://www.federalreserve.gov/releases/h6/about.htm',
          'coverage_version': 'A4-1',
          'domain': 'positive',
          'display_name': 'M2 money stock',
          'display_label': 'Original level',
          'suggested_start': '2024-01-01',
          'caveat': 'Source revisions, seasonal-factor updates, classification and methodology changes may '
                    'affect history. Only explicitly selected ALFRED vintages are retrieved; listed change '
                    'dates are not a complete release calendar.',
          'assumptions': ['Monthly; seasonally adjusted. Native units: Billions of Dollars.',
                          'This nominal stock level is not annualized. Do not sum stocks over months or '
                          'interpret nominal balances as real quantities.',
                          'No app growth, rate difference, spread, imputation or frequency conversion is '
                          'enabled. Observation, vintage and retrieval dates remain separate.'],
          'terms': 'Public Domain: Citation Requested (reviewed official FRED series tag). Credit the '
                   'original publisher and FRED.'},
 'BUSLOANS': {'title': 'Commercial and Industrial Loans, All Commercial Banks',
              'frequency': 'Monthly',
              'frequency_short': 'M',
              'seasonal_adjustment': 'Seasonally Adjusted',
              'seasonal_adjustment_short': 'SA',
              'units': 'Billions of U.S. Dollars',
              'units_pattern': 'Billions\\ of\\ U\\.S\\.\\ Dollars',
              'scale': 'Billions of U.S. Dollars',
              'source_agency': 'Board of Governors of the Federal Reserve System (US)',
              'dataset': 'H.8 Assets and Liabilities of Commercial Banks',
              'geography': 'United States',
              'annual_rate_convention': 'not annualized',
              'category': 'Monetary and financial conditions',
              'definition': 'Monthly average level of commercial and industrial loans at U.S. commercial '
                            'banks, in billions of current dollars.',
              'meaning': 'This is an outstanding credit stock, not the flow of new lending or all business '
                         'finance. Published monthly levels are pro rata averages of weekly balances; '
                         'banking coverage, benchmarking and accounting changes can affect comparisons.',
              'methodology_url': 'https://www.federalreserve.gov/releases/h8/about.htm',
              'coverage_version': 'A4-1',
              'domain': 'nonnegative',
              'display_name': 'Commercial and industrial bank loans',
              'display_label': 'Original level',
              'suggested_start': '2024-01-01',
              'caveat': 'Source revisions, seasonal-factor updates, classification and methodology changes '
                        'may affect history. Only explicitly selected ALFRED vintages are retrieved; listed '
                        'change dates are not a complete release calendar.',
              'assumptions': ['Monthly; seasonally adjusted. Native units: Billions of U.S. Dollars.',
                              'This nominal stock level is not annualized. Do not sum stocks over months or '
                              'interpret nominal balances as real quantities.',
                              'No app growth, rate difference, spread, imputation or frequency conversion is '
                              'enabled. Observation, vintage and retrieval dates remain separate.'],
              'terms': 'Public Domain: Citation Requested (reviewed official FRED series tag). Credit the '
                       'original publisher and FRED.'}})

PROFILES['MORTGAGE30US']['weekly_calendar']='PMMS'
PROFILES['MORTGAGE30US']['assumptions'].append('PMMS normally publishes Thursday, moving to Wednesday when a U.S. holiday falls Thursday. Actual source dates are retained; the nominal Thursday frequency label does not imply every recorded date is Thursday. Official schedule: https://www.freddiemac.com/pmms/pmms_archives')

# B10: metadata pinned to official discovery; native source levels/balances only.
PROFILES.update({'GFDEBTN': {'title': 'Federal Debt: Total Public Debt',
             'frequency': 'Quarterly, End of Period',
             'frequency_short': 'Q',
             'seasonal_adjustment': 'Not Seasonally Adjusted',
             'seasonal_adjustment_short': 'NSA',
             'units': 'Millions of Dollars',
             'units_pattern': 'Millions\\ of\\ Dollars',
             'scale': 'Millions of Dollars',
             'source_agency': 'U.S. Department of the Treasury, Fiscal Service',
             'dataset': 'Treasury Bulletin',
             'geography': 'United States',
             'annual_rate_convention': 'not annualized',
             'category': 'Fiscal and international',
             'definition': 'Total federal debt outstanding, including debt held by the public and '
                           'intragovernmental holdings.',
             'meaning': 'This nominal stock is measured at quarter end, although FRED labels the '
                        'quarter with its starting date. It is not quarterly borrowing, spending, debt '
                        'held by the public alone, or a debt-to-GDP ratio. Do not sum stocks across '
                        'quarters.',
             'methodology_url': 'https://fiscaldata.treasury.gov/datasets/debt-to-the-penny/debt-to-the-penny/',
             'coverage_version': 'A4-1',
             'domain': 'positive',
             'display_name': 'Federal debt: total outstanding',
             'display_label': 'Original level',
             'suggested_start': '2024-01-01',
             'caveat': 'Revisions, updated weights, seasonal factors and source methodology can change '
                       'history. Only explicitly selected ALFRED vintage observations are retrieved; '
                       'available change dates are not a complete release calendar.',
             'assumptions': ['Quarterly, End of Period; not seasonally adjusted. Native units: Millions '
                             'of Dollars.',
                             'Native source values only; no app growth, spread, ratio, inflation '
                             'adjustment or frequency conversion. Observation, vintage and retrieval '
                             'dates remain separate.',
                             'This nominal stock is measured at quarter end, although FRED labels the '
                             'quarter with its starting date. It is not quarterly borrowing, spending, '
                             'debt held by the public alone, or a debt-to-GDP ratio. Do not sum stocks '
                             'across quarters.'],
             'terms': 'Public Domain: Citation Requested (reviewed official FRED series tag). Credit '
                      'the original publisher and FRED.'},
 'MTSDS133FMS': {'title': 'Federal Surplus or Deficit [-]',
                 'frequency': 'Monthly',
                 'frequency_short': 'M',
                 'seasonal_adjustment': 'Not Seasonally Adjusted',
                 'seasonal_adjustment_short': 'NSA',
                 'units': 'Millions of Dollars',
                 'units_pattern': 'Millions\\ of\\ Dollars',
                 'scale': 'Millions of Dollars',
                 'source_agency': 'U.S. Department of the Treasury, Fiscal Service',
                 'dataset': 'Monthly Treasury Statement',
                 'geography': 'United States',
                 'annual_rate_convention': 'not annualized',
                 'category': 'Fiscal and international',
                 'definition': 'Monthly federal receipts less outlays, with deficits recorded as '
                               'negative values.',
                 'meaning': 'This nominal modified-cash budget flow covers the actual month, not an '
                            'annualized rate or a fiscal-year cumulative total. Calendar timing and tax '
                            'seasons matter because it is not seasonally adjusted. A deficit is '
                            'distinct from the outstanding debt stock.',
                 'methodology_url': 'https://fiscal.treasury.gov/accounting/monthly-treasury-statement',
                 'coverage_version': 'A4-1',
                 'domain': 'signed',
                 'display_name': 'Federal surplus or deficit',
                 'display_label': 'Source-published balance',
                 'suggested_start': '2024-01-01',
                 'caveat': 'Revisions, updated weights, seasonal factors and source methodology can '
                           'change history. Only explicitly selected ALFRED vintage observations are '
                           'retrieved; available change dates are not a complete release calendar.',
                 'assumptions': ['Monthly; not seasonally adjusted. Native units: Millions of Dollars.',
                                 'Native source values only; no app growth, spread, ratio, inflation '
                                 'adjustment or frequency conversion. Observation, vintage and '
                                 'retrieval dates remain separate.',
                                 'This nominal modified-cash budget flow covers the actual month, not '
                                 'an annualized rate or a fiscal-year cumulative total. Calendar timing '
                                 'and tax seasons matter because it is not seasonally adjusted. A '
                                 'deficit is distinct from the outstanding debt stock.'],
                 'terms': 'Public Domain: Citation Requested (reviewed official FRED series tag). '
                          'Credit the original publisher and FRED.'},
 'BOPGSTB': {'title': 'Trade Balance: Goods and Services, Balance of Payments Basis',
             'frequency': 'Monthly',
             'frequency_short': 'M',
             'seasonal_adjustment': 'Seasonally Adjusted',
             'seasonal_adjustment_short': 'SA',
             'units': 'Millions of Dollars',
             'units_pattern': 'Millions\\ of\\ Dollars',
             'scale': 'Millions of Dollars',
             'source_agency': 'U.S. Bureau of Economic Analysis; U.S. Census Bureau',
             'dataset': 'U.S. International Trade in Goods and Services',
             'geography': 'United States',
             'annual_rate_convention': 'not annualized',
             'category': 'Fiscal and international',
             'definition': 'Monthly exports less imports of goods and services on a balance-of-payments '
                           'basis, in current dollars.',
             'meaning': 'Negative values indicate a trade deficit. This seasonally adjusted monthly '
                        'flow is not annualized or inflation adjusted. Balance-of-payments adjustments '
                        'and service estimates distinguish it from customs goods trade and from '
                        'quarterly real NIPA exports/imports.',
             'methodology_url': 'https://www.census.gov/foreign-trade/Press-Release/current_press_release/explain.pdf',
             'coverage_version': 'A4-1',
             'domain': 'signed',
             'display_name': 'Goods and services trade balance',
             'display_label': 'Source-published balance',
             'suggested_start': '2024-01-01',
             'caveat': 'Revisions, updated weights, seasonal factors and source methodology can change '
                       'history. Only explicitly selected ALFRED vintage observations are retrieved; '
                       'available change dates are not a complete release calendar.',
             'assumptions': ['Monthly; seasonally adjusted. Native units: Millions of Dollars.',
                             'Native source values only; no app growth, spread, ratio, inflation '
                             'adjustment or frequency conversion. Observation, vintage and retrieval '
                             'dates remain separate.',
                             'Negative values indicate a trade deficit. This seasonally adjusted '
                             'monthly flow is not annualized or inflation adjusted. Balance-of-payments '
                             'adjustments and service estimates distinguish it from customs goods trade '
                             'and from quarterly real NIPA exports/imports.'],
             'terms': 'Public Domain: Citation Requested (reviewed official FRED series tag). Credit '
                      'the original publisher and FRED.'},
 'TWEXBGSMTH': {'title': 'Nominal Broad U.S. Dollar Index',
                'frequency': 'Monthly',
                'frequency_short': 'M',
                'seasonal_adjustment': 'Not Seasonally Adjusted',
                'seasonal_adjustment_short': 'NSA',
                'units': 'Index Jan 2006=100',
                'units_pattern': 'Index\\ Jan\\ 2006=100',
                'scale': 'Index Jan 2006=100',
                'source_agency': 'Board of Governors of the Federal Reserve System (US)',
                'dataset': 'G.5 Foreign Exchange Rates',
                'geography': 'United States',
                'annual_rate_convention': 'not annualized',
                'category': 'Fiscal and international',
                'definition': 'Published monthly trade-weighted nominal U.S. dollar index against a '
                              'broad group of major trading partners, January 2006=100.',
                'meaning': 'A higher index indicates a stronger dollar against the weighted currency '
                           'basket. This is an index level, not dollars per foreign currency, a percent '
                           'appreciation, or an inflation-adjusted exchange rate. Monthly values are '
                           'published by the source, not aggregated by this app.',
                'methodology_url': 'https://www.federalreserve.gov/releases/g5/current/default.htm',
                'coverage_version': 'A4-1',
                'domain': 'positive',
                'display_name': 'Nominal broad U.S. dollar index',
                'display_label': 'Original level',
                'suggested_start': '2024-01-01',
                'caveat': 'Revisions, updated weights, seasonal factors and source methodology can '
                          'change history. Only explicitly selected ALFRED vintage observations are '
                          'retrieved; available change dates are not a complete release calendar.',
                'assumptions': ['Monthly; not seasonally adjusted. Native units: Index Jan 2006=100.',
                                'Native source values only; no app growth, spread, ratio, inflation '
                                'adjustment or frequency conversion. Observation, vintage and retrieval '
                                'dates remain separate.',
                                'A higher index indicates a stronger dollar against the weighted '
                                'currency basket. This is an index level, not dollars per foreign '
                                'currency, a percent appreciation, or an inflation-adjusted exchange '
                                'rate. Monthly values are published by the source, not aggregated by '
                                'this app.'],
                'terms': 'Public Domain: Citation Requested (reviewed official FRED series tag). Credit '
                         'the original publisher and FRED.'},
 'USSTHPI': {'title': 'All-Transactions House Price Index for the United States',
             'frequency': 'Quarterly',
             'frequency_short': 'Q',
             'seasonal_adjustment': 'Not Seasonally Adjusted',
             'seasonal_adjustment_short': 'NSA',
             'units': 'Index 1980:Q1=100',
             'units_pattern': 'Index\\ 1980:Q1=100',
             'scale': 'Index 1980:Q1=100',
             'source_agency': 'U.S. Federal Housing Finance Agency',
             'dataset': 'House Price Index',
             'geography': 'United States',
             'annual_rate_convention': 'not annualized',
             'category': 'Housing and construction',
             'definition': 'Quarterly U.S. all-transactions house-price index using sales prices and '
                           'appraisal data, first quarter 1980=100.',
             'meaning': 'The repeat-transactions index uses single-family mortgages purchased or '
                        'securitized by Fannie Mae and Freddie Mac, including refinance appraisals. It '
                        'tracks nominal prices, not the median home value, new-home sales volume, '
                        'construction activity or all U.S. properties. It differs from the '
                        'purchase-only index and is not inflation adjusted.',
             'methodology_url': 'https://www.fhfa.gov/data/hpi',
             'coverage_version': 'A4-1',
             'domain': 'positive',
             'display_name': 'FHFA all-transactions house-price index',
             'display_label': 'Original level',
             'suggested_start': '2024-01-01',
             'caveat': 'Revisions, updated weights, seasonal factors and source methodology can change '
                       'history. Only explicitly selected ALFRED vintage observations are retrieved; '
                       'available change dates are not a complete release calendar.',
             'assumptions': ['Quarterly; not seasonally adjusted. Native units: Index 1980:Q1=100.',
                             'Native source values only; no app growth, spread, ratio, inflation '
                             'adjustment or frequency conversion. Observation, vintage and retrieval '
                             'dates remain separate.',
                             'The repeat-transactions index uses single-family mortgages purchased or '
                             'securitized by Fannie Mae and Freddie Mac, including refinance '
                             'appraisals. It tracks nominal prices, not the median home value, new-home '
                             'sales volume, construction activity or all U.S. properties. It differs '
                             'from the purchase-only index and is not inflation adjusted.'],
             'terms': 'Public Domain: Citation Requested (reviewed official FRED series tag). Credit '
                       'the original publisher and FRED.'}})

# CONSUMER-001: six reviewed BEA/FRB series through the existing native FRED pipeline.
_CONSUMER = {
    'PCEC96': ('Real Personal Consumption Expenditures', 'Monthly', 'M',
               'Billions of Chained 2017 Dollars', 'Seasonally Adjusted Annual Rate', 'SAAR',
               'U.S. Bureau of Economic Analysis', 'NIPA table 2.8.6 / Personal Income and Outlays',
               'Consumers', 'Inflation-adjusted monthly personal consumption expenditures at an annual rate.',
               'Real PCE measures the volume of household and nonprofit consumption. Its monthly value is an annual-rate level, not spending during one month.',
               'https://www.bea.gov/resources/methodologies/nipa-handbook', 'annual rate', 'Original level'),
    'DGDSRX1': ('Real Personal Consumption Expenditures: Goods', 'Monthly', 'M',
                'Billions of Chained 2017 Dollars', 'Seasonally Adjusted Annual Rate', 'SAAR',
                'U.S. Bureau of Economic Analysis', 'NIPA table 2.8.6 / Personal Income and Outlays',
                'Consumers', 'Inflation-adjusted monthly personal consumption expenditures on goods at an annual rate.',
                'Real goods PCE covers durable and nondurable goods. Chained-dollar goods and services components need not add to total real PCE.',
                'https://www.bea.gov/resources/methodologies/nipa-handbook', 'annual rate', 'Original level'),
    'PCESC96': ('Real Personal Consumption Expenditures: Services', 'Monthly', 'M',
                'Billions of Chained 2017 Dollars', 'Seasonally Adjusted Annual Rate', 'SAAR',
                'U.S. Bureau of Economic Analysis', 'NIPA table 2.8.6 / Personal Income and Outlays',
                'Consumers', 'Inflation-adjusted monthly personal consumption expenditures on services at an annual rate.',
                'Real services PCE includes services purchased by or on behalf of households. Chained-dollar components need not add to total real PCE.',
                'https://www.bea.gov/resources/methodologies/nipa-handbook', 'annual rate', 'Original level'),
    'TOTALSL': ('Total Consumer Credit Owned and Securitized', 'Monthly', 'M',
                'Millions of U.S. Dollars', 'Seasonally Adjusted', 'SA',
                'Board of Governors of the Federal Reserve System (US)', 'G.19 Consumer Credit',
                'Consumers', 'Outstanding consumer credit, revolving plus nonrevolving, excluding real-estate-secured loans.',
                'This is a nominal outstanding credit stock, not new borrowing, household net worth, or mortgage debt.',
                'https://www.federalreserve.gov/releases/g19/about.htm', 'not annualized', 'Original level'),
    'REVOLSL': ('Revolving Consumer Credit Owned and Securitized', 'Monthly', 'M',
                'Millions of U.S. Dollars', 'Seasonally Adjusted', 'SA',
                'Board of Governors of the Federal Reserve System (US)', 'G.19 Consumer Credit',
                'Consumers', 'Outstanding revolving consumer credit, including credit cards and other revolving plans.',
                'Credit cards account for most, but not all, revolving credit. This is a nominal stock, not a delinquency rate or monthly flow.',
                'https://www.federalreserve.gov/releases/g19/about.htm', 'not annualized', 'Original level'),
    'TDSP': ('Household Debt Service Payments as a Percent of Disposable Personal Income', 'Quarterly', 'Q',
              'Percent', 'Seasonally Adjusted', 'SA',
              'Board of Governors of the Federal Reserve System (US)', 'Household Debt Service Ratios',
              'Consumers', 'Required mortgage and consumer debt payments relative to disposable personal income.',
              'This source-published quarterly ratio measures payment burden, not debt stock or a percent growth rate. The current credit-bureau methodology is available from 2005; do not splice in the older series.',
              'https://www.federalreserve.gov/releases/DSR/about.htm', 'not annualized', 'Source-published ratio'),
}
for _sid, (_title, _frequency, _short, _units, _adjustment, _adjustment_short,
           _agency, _dataset, _category, _definition, _meaning, _methodology,
           _annual, _label) in _CONSUMER.items():
    PROFILES[_sid] = dict(title=_title, frequency=_frequency, frequency_short=_short,
        units=_units, units_pattern=escape(_units), scale=_units,
        seasonal_adjustment=_adjustment, seasonal_adjustment_short=_adjustment_short,
        source_agency=_agency, dataset=_dataset, geography='United States',
        annual_rate_convention=_annual, category=_category, definition=_definition,
        meaning=_meaning, methodology_url=_methodology, coverage_version='CONSUMER-1',
        domain='positive', display_name=_title, display_label=_label,
        measure_kind='source-published calculation' if _sid == 'TDSP' else 'native level',
        minimum_reviewed_date='2005-01-01' if _sid == 'TDSP' else '2007-01-01' if _sid in ('PCEC96','DGDSRX1','PCESC96') else '1943-01-01' if _sid == 'TOTALSL' else '1968-01-01',
        caveat=('Current DSR methodology begins in 2005 and replaced the prior series in 2024. '
                if _sid == 'TDSP' else 'Source history can be revised. ') +
               'Only explicitly retrieved ALFRED vintage observations are saved; listed change dates are not a release calendar.',
        assumptions=[f'{_frequency}; {_adjustment.lower()}. Native units: {_units}. Annual-rate convention: {_annual}.',
                     'Native source values only; no growth, inflation adjustment, interpolation or frequency conversion.',
                     'Observation period, provider vintage/change date, and retrieval UTC remain distinct. '+_meaning],
        terms='Public Domain: Citation Requested (reviewed official FRED series tag). Credit the original publisher and FRED.')

PROFILES.update(CONSUMER_PROFILES)
from .ce_groups import PROFILES as CE_GROUP_PROFILES
PROFILES.update(CE_GROUP_PROFILES)
from .consumer_exhibits import PROFILES as CONSUMER_EXHIBIT_PROFILES
PROFILES.update(CONSUMER_EXHIBIT_PROFILES)

# BLS JOLTS vacancy rate, kept separate from the direct-BLS openings count.
PROFILES['JTSJOR'] = dict(
    title='Job Openings: Total Nonfarm', display_name='Job Openings: Total Nonfarm',
    frequency='Monthly', frequency_short='M', seasonal_adjustment='Seasonally Adjusted',
    seasonal_adjustment_short='SA', units='Rate', units_pattern='Rate', scale='Rate',
    source_agency='U.S. Bureau of Labor Statistics',
    dataset='Job Openings and Labor Turnover Survey', geography='United States',
    annual_rate_convention='not annualized', category='Labor',
    definition='Total nonfarm job openings on the last business day of the month, expressed as a rate.',
    meaning='The BLS JOLTS job openings rate is openings divided by employment plus openings, multiplied by 100. It is a percentage rate, not the number of openings.',
    methodology_url='https://www.bls.gov/news.release/jolts.t01.htm',
    coverage_version='JOLTS-RATE-1', minimum_reviewed_date='2000-12-01',
    domain='nonnegative', display_label='Source-published rate',
    measure_kind='source-published calculation',
    caveat='Establishment-based total nonfarm rate; source estimates and seasonal factors may be revised. FRED labels the native unit Rate.',
    assumptions=['Monthly; seasonally adjusted. Native FRED unit: Rate (percentage value). Not annualized.',
                 'Original source values and missing periods are retained; no count conversion or local rate calculation.',
                 'Observation month, ALFRED change date, and retrieval time are distinct.'],
    terms='Public Domain: Citation Requested (reviewed FRED series tag). Credit BLS and FRED.')

# Census M3 nominal monthly orders and shipments through FRED/ALFRED.
_M3 = {
    'DGORDER': ("Manufacturers' New Orders: Durable Goods", 'Durable goods orders',
                'Total new orders for manufactured durable goods; orders indicate demand placed with manufacturers, not shipments or realized investment.'),
    'NEWORDER': ("Manufacturers' New Orders: Nondefense Capital Goods Excluding Aircraft",
                 'Core capital goods orders',
                 'New orders for nondefense capital goods excluding aircraft; a proxy for planned business equipment spending, not completed investment.'),
    'ANXAVS': ("Manufacturers' Value of Shipments: Nondefense Capital Goods Excluding Aircraft",
               'Core capital goods shipments',
               'Shipments of nondefense capital goods excluding aircraft; a proxy for current equipment investment, distinct from orders.'),
}
for _sid, (_title, _display, _meaning) in _M3.items():
    PROFILES[_sid] = dict(
        title=_title, display_name=_display, frequency='Monthly', frequency_short='M',
        seasonal_adjustment='Seasonally Adjusted', seasonal_adjustment_short='SA',
        units='Millions of Dollars', units_pattern=escape('Millions of Dollars'),
        scale='Millions of Dollars', source_agency='U.S. Census Bureau',
        dataset="Manufacturers' Shipments, Inventories, and Orders (M3) Survey",
        geography='United States', annual_rate_convention='not annualized',
        category='Business and industry', coverage_version='M3-1', domain='positive',
        measure_kind='native level', display_label='Original nominal dollar level',
        default_start='2019-01-01', default_calculation='mom_pct',
        definition=_meaning+' Native values are nominal, seasonally adjusted millions of dollars.',
        meaning=_meaning+' These nominal series are not inflation-adjusted and do not directly measure AI investment.',
        methodology_url='https://www.census.gov/manufacturing/m3/',
        caveat='M3 estimates and seasonal factors may be revised. Only explicitly selected ALFRED vintages are saved; the vintage list is not a complete release calendar.',
        assumptions=['Monthly, seasonally adjusted. Native units: Millions of Dollars; nominal, not inflation-adjusted.',
                     'Original levels remain available. Month-over-month percent change uses the preceding calendar month and is never written over source values.',
                     'Orders and shipments are distinct measures. Observation month, ALFRED change date, and UTC retrieval timestamp remain separate. Missing periods are not filled.'],
        terms='Public Domain: Citation Requested (reviewed FRED series tag). Credit Census and FRED.')

# BEA's published real nonresidential investment growth rates, retrieved unchanged via FRED.
_INVESTMENT_GROWTH = {
    'A008RL1Q225SBEA': ('Real Gross Private Domestic Investment: Fixed Investment: Nonresidential',
                        'nonresidential fixed investment'),
    'Y033RL1Q225SBEA': ('Real Gross Private Domestic Investment: Fixed Investment: Nonresidential: Equipment',
                        'equipment'),
    'A009RL1Q225SBEA': ('Real Gross Private Domestic Investment: Fixed Investment: Nonresidential: Structures',
                        'structures'),
    'Y001RL1Q225SBEA': ('Real Gross Private Domestic Investment: Fixed Investment: Nonresidential: Intellectual Property Products',
                        'intellectual property products'),
}
for _sid, (_title, _component) in _INVESTMENT_GROWTH.items():
    PROFILES[_sid] = dict(
        title=_title, display_name=('Real nonresidential fixed investment growth' if _sid == 'A008RL1Q225SBEA'
                                    else 'Real nonresidential investment growth: '+_component),
        frequency='Quarterly', frequency_short='Q',
        seasonal_adjustment='Seasonally Adjusted Annual Rate', seasonal_adjustment_short='SAAR',
        units='Percent Change from Preceding Period',
        units_pattern=escape('Percent Change from Preceding Period'),
        scale='percent', source_agency='U.S. Bureau of Economic Analysis',
        dataset='National Income and Product Accounts', geography='United States',
        annual_rate_convention='annualized quarter-over-quarter percent change',
        category='Business and industry', coverage_version='BUSINESS-INVESTMENT-1',
        domain='signed', measure_kind='source-published calculation',
        display_label='BEA-reported annualized quarter-over-quarter growth rate',
        default_start='2019-01-01',
        definition='BEA-published growth from the preceding quarter in real '+_component+', at a seasonally adjusted annual rate.',
        meaning='This is a real investment growth rate, not a dollar amount or AI-specific spending. The app does not calculate another growth rate.',
        methodology_url='https://fred.stlouisfed.org/series/'+_sid,
        caveat='Historical values may be revised. Only explicitly selected ALFRED vintages are saved; vintage change dates are not a complete release calendar.',
        assumptions=['Quarterly; seasonally adjusted annual rate. Native unit: Percent Change from Preceding Period.',
                     'Original BEA-published annualized quarter-over-quarter percent changes are retained; no further growth or annualization is calculated.',
                     'Observation quarter, ALFRED vintage date, and UTC retrieval timestamp remain distinct. Missing source values remain blank.'],
        terms='Public Domain: Citation Requested (reviewed FRED series tag). Credit BEA and FRED.')
