"""Reviewed BEA NIPA native indicator profiles."""
PROFILES = {'BEA_NGDP': {'title': 'Nominal gross domestic product (direct BEA)',
              'line': '1',
              'series_code': 'A191RC',
              'line_description': 'Gross domestic product',
              'category': 'Growth and national accounts',
              'definition': 'Current-price value of final goods and services produced within the United '
                            'States.',
              'meaning': 'Nominal GDP includes both price and quantity changes. It is a production flow at '
                         'an annual rate, not real growth or a stock of wealth.',
              'table_name': 'T10105',
              'table_description': 'Table 1.1.5. Gross Domestic Product (A) (Q)',
              'metric_name': 'Current Dollars',
              'cl_unit': 'Level',
              'unit_multiplier': '6',
              'units': 'Millions of current dollars',
              'frequency_short': 'Q',
              'frequency': 'Quarterly',
              'seasonal_adjustment': 'Seasonally Adjusted Annual Rate',
              'annual_rate_convention': 'annual rate',
              'source_url': 'https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&1921=survey&1903=5',
              'title_unit_marker': '[Billions of dollars]',
              'coverage_version': 'A4-1',
              'methodology_url': 'https://www.bea.gov/resources/methodologies/nipa-handbook',
              'caveat': 'BEA advance, second, third and annual/comprehensive updates can revise history. '
                        'This is a current-revised retrieval snapshot, not a historical vintage.',
              'measure_kind': 'native level',
              'assumptions': ['Quarterly and seasonally adjusted. Source annual-rate conventions are '
                              'preserved; this is not a realized full-year total or forecast.',
                              'Current-dollar values are nominal and not adjusted for inflation. They are '
                              'spending flows, not asset stocks.',
                              'Chained-dollar real components generally cannot be added. Use BEA-published '
                              'contributions rather than constructing shares from chained-dollar levels.']},
 'BEA_NPCE': {'title': 'Nominal personal consumption expenditures (direct BEA)',
              'line': '2',
              'series_code': 'DPCERC',
              'line_description': 'Personal consumption expenditures',
              'category': 'Consumers',
              'definition': 'Current-price goods and services purchased by or on behalf of households and '
                            'nonprofit institutions serving households.',
              'meaning': 'Consumer spending includes price changes as well as volume changes. It is a flow, '
                         'including imputed spending and third-party purchases, not household wealth.',
              'table_name': 'T10105',
              'table_description': 'Table 1.1.5. Gross Domestic Product (A) (Q)',
              'metric_name': 'Current Dollars',
              'cl_unit': 'Level',
              'unit_multiplier': '6',
              'units': 'Millions of current dollars',
              'frequency_short': 'Q',
              'frequency': 'Quarterly',
              'seasonal_adjustment': 'Seasonally Adjusted Annual Rate',
              'annual_rate_convention': 'annual rate',
              'source_url': 'https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&1921=survey&1903=5',
              'title_unit_marker': '[Billions of dollars]',
              'coverage_version': 'A4-1',
              'methodology_url': 'https://www.bea.gov/resources/methodologies/nipa-handbook',
              'caveat': 'BEA advance, second, third and annual/comprehensive updates can revise history. '
                        'This is a current-revised retrieval snapshot, not a historical vintage.',
              'measure_kind': 'native level',
              'assumptions': ['Quarterly and seasonally adjusted. Source annual-rate conventions are '
                              'preserved; this is not a realized full-year total or forecast.',
                              'Current-dollar values are nominal and not adjusted for inflation. They are '
                              'spending flows, not asset stocks.',
                              'Chained-dollar real components generally cannot be added. Use BEA-published '
                              'contributions rather than constructing shares from chained-dollar levels.']},
 'BEA_NGPDI': {'title': 'Nominal gross private domestic investment (direct BEA)',
               'line': '7',
               'series_code': 'A006RC',
               'line_description': 'Gross private domestic investment',
               'category': 'Growth and national accounts',
               'definition': 'Current-price private domestic fixed investment plus change in private '
                             'inventories.',
               'meaning': 'This flow purchases productive fixed assets and changes inventories, not '
                          'financial assets. Gross investment does not subtract depreciation; nominal '
                          'changes include inflation.',
               'table_name': 'T10105',
               'table_description': 'Table 1.1.5. Gross Domestic Product (A) (Q)',
               'metric_name': 'Current Dollars',
               'cl_unit': 'Level',
               'unit_multiplier': '6',
               'units': 'Millions of current dollars',
               'frequency_short': 'Q',
               'frequency': 'Quarterly',
               'seasonal_adjustment': 'Seasonally Adjusted Annual Rate',
               'annual_rate_convention': 'annual rate',
               'source_url': 'https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&1921=survey&1903=5',
               'title_unit_marker': '[Billions of dollars]',
               'coverage_version': 'A4-1',
               'methodology_url': 'https://www.bea.gov/resources/methodologies/nipa-handbook',
               'caveat': 'BEA advance, second, third and annual/comprehensive updates can revise history. '
                         'This is a current-revised retrieval snapshot, not a historical vintage.',
               'measure_kind': 'native level',
               'assumptions': ['Quarterly and seasonally adjusted. Source annual-rate conventions are '
                               'preserved; this is not a realized full-year total or forecast.',
                               'Current-dollar values are nominal and not adjusted for inflation. They are '
                               'spending flows, not asset stocks.',
                               'Chained-dollar real components generally cannot be added. Use BEA-published '
                               'contributions rather than constructing shares from chained-dollar levels.']},
 'BEA_NGOV': {'title': 'Nominal government consumption and investment (direct BEA)',
              'line': '22',
              'series_code': 'A822RC',
              'line_description': 'Government consumption expenditures and gross investment',
              'category': 'Growth and national accounts',
              'definition': 'Current-price government consumption expenditures and gross investment.',
              'meaning': 'Government purchases contribute to GDP; transfer payments are excluded. This is a '
                         'flow at current prices, not government debt or total budget outlays.',
              'table_name': 'T10105',
              'table_description': 'Table 1.1.5. Gross Domestic Product (A) (Q)',
              'metric_name': 'Current Dollars',
              'cl_unit': 'Level',
              'unit_multiplier': '6',
              'units': 'Millions of current dollars',
              'frequency_short': 'Q',
              'frequency': 'Quarterly',
              'seasonal_adjustment': 'Seasonally Adjusted Annual Rate',
              'annual_rate_convention': 'annual rate',
              'source_url': 'https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&1921=survey&1903=5',
              'title_unit_marker': '[Billions of dollars]',
              'coverage_version': 'A4-1',
              'methodology_url': 'https://www.bea.gov/resources/methodologies/nipa-handbook',
              'caveat': 'BEA advance, second, third and annual/comprehensive updates can revise history. '
                        'This is a current-revised retrieval snapshot, not a historical vintage.',
              'measure_kind': 'native level',
              'assumptions': ['Quarterly and seasonally adjusted. Source annual-rate conventions are '
                              'preserved; this is not a realized full-year total or forecast.',
                              'Current-dollar values are nominal and not adjusted for inflation. They are '
                              'spending flows, not asset stocks.',
                              'Chained-dollar real components generally cannot be added. Use BEA-published '
                              'contributions rather than constructing shares from chained-dollar levels.']},
 'BEA_NEXPORTS': {'title': 'Nominal exports of goods and services (direct BEA)',
                  'line': '16',
                  'series_code': 'B020RC',
                  'line_description': 'Exports',
                  'category': 'Fiscal and international',
                  'definition': 'Current-price goods and services supplied by U.S. residents to '
                                'nonresidents.',
                  'meaning': 'Exports are a gross external-demand flow; they are not net exports. Values '
                             'reflect both prices and quantities.',
                  'table_name': 'T10105',
                  'table_description': 'Table 1.1.5. Gross Domestic Product (A) (Q)',
                  'metric_name': 'Current Dollars',
                  'cl_unit': 'Level',
                  'unit_multiplier': '6',
                  'units': 'Millions of current dollars',
                  'frequency_short': 'Q',
                  'frequency': 'Quarterly',
                  'seasonal_adjustment': 'Seasonally Adjusted Annual Rate',
                  'annual_rate_convention': 'annual rate',
                  'source_url': 'https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&1921=survey&1903=5',
                  'title_unit_marker': '[Billions of dollars]',
                  'coverage_version': 'A4-1',
                  'methodology_url': 'https://www.bea.gov/resources/methodologies/nipa-handbook',
                  'caveat': 'BEA advance, second, third and annual/comprehensive updates can revise history. '
                            'This is a current-revised retrieval snapshot, not a historical vintage.',
                  'measure_kind': 'native level',
                  'assumptions': ['Quarterly and seasonally adjusted. Source annual-rate conventions are '
                                  'preserved; this is not a realized full-year total or forecast.',
                                  'Current-dollar values are nominal and not adjusted for inflation. They '
                                  'are spending flows, not asset stocks.',
                                  'Chained-dollar real components generally cannot be added. Use '
                                  'BEA-published contributions rather than constructing shares from '
                                  'chained-dollar levels.']},
 'BEA_NIMPORTS': {'title': 'Nominal imports of goods and services (direct BEA)',
                  'line': '19',
                  'series_code': 'B021RC',
                  'line_description': 'Imports',
                  'category': 'Fiscal and international',
                  'definition': 'Current-price goods and services purchased by U.S. residents from '
                                'nonresidents.',
                  'meaning': 'Imports remove foreign production from domestic spending when computing GDP; '
                             'nominal imports are not a measure of trade volumes alone.',
                  'table_name': 'T10105',
                  'table_description': 'Table 1.1.5. Gross Domestic Product (A) (Q)',
                  'metric_name': 'Current Dollars',
                  'cl_unit': 'Level',
                  'unit_multiplier': '6',
                  'units': 'Millions of current dollars',
                  'frequency_short': 'Q',
                  'frequency': 'Quarterly',
                  'seasonal_adjustment': 'Seasonally Adjusted Annual Rate',
                  'annual_rate_convention': 'annual rate',
                  'source_url': 'https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&1921=survey&1903=5',
                  'title_unit_marker': '[Billions of dollars]',
                  'coverage_version': 'A4-1',
                  'methodology_url': 'https://www.bea.gov/resources/methodologies/nipa-handbook',
                  'caveat': 'BEA advance, second, third and annual/comprehensive updates can revise history. '
                            'This is a current-revised retrieval snapshot, not a historical vintage.',
                  'measure_kind': 'native level',
                  'assumptions': ['Quarterly and seasonally adjusted. Source annual-rate conventions are '
                                  'preserved; this is not a realized full-year total or forecast.',
                                  'Current-dollar values are nominal and not adjusted for inflation. They '
                                  'are spending flows, not asset stocks.',
                                  'Chained-dollar real components generally cannot be added. Use '
                                  'BEA-published contributions rather than constructing shares from '
                                  'chained-dollar levels.']},
 'BEA_GDP_GROWTH': {'title': 'Real GDP growth (BEA published annualized rate) (direct BEA)',
                    'line': '1',
                    'series_code': 'A191RL',
                    'line_description': 'Gross domestic product',
                    'category': 'Growth and national accounts',
                    'definition': 'BEA-published percent change from the preceding quarter in real gross '
                                  'domestic product, at an annual rate.',
                    'meaning': 'A negative value means real output contracted from the preceding quarter. '
                               'The annualized rate compounds the quarterly pace for four quarters; it is '
                               'not year-over-year growth or a forecast. BEA uses underlying quantity '
                               'indexes, so this may differ from app growth computed using rounded GDP '
                               'levels.',
                    'table_name': 'T10101',
                    'table_description': 'Table 1.1.1. Percent Change From Preceding Period in Real Gross '
                                         'Domestic Product (A) (Q)',
                    'metric_name': 'Fisher Quantity Index',
                    'cl_unit': 'Percent change, annual rate',
                    'unit_multiplier': '0',
                    'units': 'Percent at annual rate',
                    'frequency_short': 'Q',
                    'frequency': 'Quarterly',
                    'seasonal_adjustment': 'Seasonally Adjusted Annual Rate',
                    'annual_rate_convention': 'annual rate',
                    'source_url': 'https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&1921=survey&1903=1',
                    'title_unit_marker': '[Percent]',
                    'coverage_version': 'A4-1',
                    'methodology_url': 'https://www.bea.gov/resources/methodologies/nipa-handbook',
                    'caveat': 'BEA advance, second, third and annual/comprehensive updates can revise '
                              'history. This is a current-revised retrieval snapshot, not a historical '
                              'vintage.',
                    'measure_kind': 'source-published calculation',
                    'assumptions': ['Quarterly and seasonally adjusted. Source annual-rate conventions are '
                                    'preserved; this is not a realized full-year total or forecast.',
                                    'BEA published this rate or contribution; the app does not recalculate '
                                    'it. Percent growth and percentage-point contributions are different '
                                    'measures.',
                                    'Chained-dollar real components generally cannot be added. Use '
                                    'BEA-published contributions rather than constructing shares from '
                                    'chained-dollar levels.']},
 'BEA_PCE_CONTRIB': {'title': 'Consumption contribution to real GDP growth (direct BEA)',
                     'line': '2',
                     'series_code': 'DPCERY',
                     'line_description': 'Personal consumption expenditures',
                     'category': 'Growth and national accounts',
                     'definition': 'BEA-published contribution of personal consumption expenditures to '
                                   'annualized real GDP growth, in percentage points.',
                     'meaning': 'Measures how much consumer spending contributed to overall GDP growth, not '
                                'the percent growth of consumption itself. This published contribution must '
                                'not be computed by adding chained-dollar component levels.',
                     'table_name': 'T10102',
                     'table_description': 'Table 1.1.2. Contributions to Percent Change in Real Gross '
                                          'Domestic Product (A) (Q)',
                     'metric_name': 'Quantity Contributions',
                     'cl_unit': 'Level',
                     'unit_multiplier': '0',
                     'units': 'Percentage points at annual rate',
                     'frequency_short': 'Q',
                     'frequency': 'Quarterly',
                     'seasonal_adjustment': 'Seasonally Adjusted Annual Rate',
                     'annual_rate_convention': 'annual rate',
                     'source_url': 'https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&1921=survey&1903=2',
                     'title_unit_marker': 'Contributions to Percent Change in Real Gross Domestic Product',
                     'coverage_version': 'A4-1',
                     'methodology_url': 'https://www.bea.gov/resources/methodologies/nipa-handbook',
                     'caveat': 'BEA advance, second, third and annual/comprehensive updates can revise '
                               'history. This is a current-revised retrieval snapshot, not a historical '
                               'vintage.',
                     'measure_kind': 'source-published calculation',
                     'assumptions': ['Quarterly and seasonally adjusted. Source annual-rate conventions are '
                                     'preserved; this is not a realized full-year total or forecast.',
                                     'BEA published this rate or contribution; the app does not recalculate '
                                     'it. Percent growth and percentage-point contributions are different '
                                     'measures.',
                                     'Chained-dollar real components generally cannot be added. Use '
                                     'BEA-published contributions rather than constructing shares from '
                                     'chained-dollar levels.']},
 'BEA_GPDI_CONTRIB': {'title': 'Investment contribution to real GDP growth (direct BEA)',
                      'line': '7',
                      'series_code': 'A006RY',
                      'line_description': 'Gross private domestic investment',
                      'category': 'Growth and national accounts',
                      'definition': 'BEA-published contribution of gross private domestic investment to '
                                    'annualized real GDP growth, in percentage points.',
                      'meaning': 'Includes fixed investment and changes in inventories. It is a contribution '
                                 'to GDP growth, not investment growth, financial-asset returns or a GDP '
                                 'share.',
                      'table_name': 'T10102',
                      'table_description': 'Table 1.1.2. Contributions to Percent Change in Real Gross '
                                           'Domestic Product (A) (Q)',
                      'metric_name': 'Quantity Contributions',
                      'cl_unit': 'Level',
                      'unit_multiplier': '0',
                      'units': 'Percentage points at annual rate',
                      'frequency_short': 'Q',
                      'frequency': 'Quarterly',
                      'seasonal_adjustment': 'Seasonally Adjusted Annual Rate',
                      'annual_rate_convention': 'annual rate',
                      'source_url': 'https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&1921=survey&1903=2',
                      'title_unit_marker': 'Contributions to Percent Change in Real Gross Domestic Product',
                      'coverage_version': 'A4-1',
                      'methodology_url': 'https://www.bea.gov/resources/methodologies/nipa-handbook',
                      'caveat': 'BEA advance, second, third and annual/comprehensive updates can revise '
                                'history. This is a current-revised retrieval snapshot, not a historical '
                                'vintage.',
                      'measure_kind': 'source-published calculation',
                      'assumptions': ['Quarterly and seasonally adjusted. Source annual-rate conventions are '
                                      'preserved; this is not a realized full-year total or forecast.',
                                      'BEA published this rate or contribution; the app does not recalculate '
                                      'it. Percent growth and percentage-point contributions are different '
                                      'measures.',
                                      'Chained-dollar real components generally cannot be added. Use '
                                      'BEA-published contributions rather than constructing shares from '
                                      'chained-dollar levels.']},
 'BEA_GOV_CONTRIB': {'title': 'Government contribution to real GDP growth (direct BEA)',
                     'line': '22',
                     'series_code': 'A822RY',
                     'line_description': 'Government consumption expenditures and gross investment',
                     'category': 'Growth and national accounts',
                     'definition': 'BEA-published contribution of government consumption and gross '
                                   'investment to annualized real GDP growth, in percentage points.',
                     'meaning': 'Shows government purchases contribution to GDP growth, excluding transfers. '
                                'It is not a fiscal multiplier or a causal estimate.',
                     'table_name': 'T10102',
                     'table_description': 'Table 1.1.2. Contributions to Percent Change in Real Gross '
                                          'Domestic Product (A) (Q)',
                     'metric_name': 'Quantity Contributions',
                     'cl_unit': 'Level',
                     'unit_multiplier': '0',
                     'units': 'Percentage points at annual rate',
                     'frequency_short': 'Q',
                     'frequency': 'Quarterly',
                     'seasonal_adjustment': 'Seasonally Adjusted Annual Rate',
                     'annual_rate_convention': 'annual rate',
                     'source_url': 'https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&1921=survey&1903=2',
                     'title_unit_marker': 'Contributions to Percent Change in Real Gross Domestic Product',
                     'coverage_version': 'A4-1',
                     'methodology_url': 'https://www.bea.gov/resources/methodologies/nipa-handbook',
                     'caveat': 'BEA advance, second, third and annual/comprehensive updates can revise '
                               'history. This is a current-revised retrieval snapshot, not a historical '
                               'vintage.',
                     'measure_kind': 'source-published calculation',
                     'assumptions': ['Quarterly and seasonally adjusted. Source annual-rate conventions are '
                                     'preserved; this is not a realized full-year total or forecast.',
                                     'BEA published this rate or contribution; the app does not recalculate '
                                     'it. Percent growth and percentage-point contributions are different '
                                     'measures.',
                                     'Chained-dollar real components generally cannot be added. Use '
                                     'BEA-published contributions rather than constructing shares from '
                                     'chained-dollar levels.']},
 'BEA_NETEXPORT_CONTRIB': {'title': 'Net exports contribution to real GDP growth (direct BEA)',
                           'line': '15',
                           'series_code': 'A019RY',
                           'line_description': 'Net exports of goods and services',
                           'category': 'Fiscal and international',
                           'definition': 'BEA-published contribution of net exports of goods and services to '
                                         'annualized real GDP growth, in percentage points.',
                           'meaning': 'Exports and imports contribute with different accounting signs. A '
                                      'positive net-export contribution can result from falling imports; it '
                                      'does not alone establish stronger economic demand.',
                           'table_name': 'T10102',
                           'table_description': 'Table 1.1.2. Contributions to Percent Change in Real Gross '
                                                'Domestic Product (A) (Q)',
                           'metric_name': 'Quantity Contributions',
                           'cl_unit': 'Level',
                           'unit_multiplier': '0',
                           'units': 'Percentage points at annual rate',
                           'frequency_short': 'Q',
                           'frequency': 'Quarterly',
                           'seasonal_adjustment': 'Seasonally Adjusted Annual Rate',
                           'annual_rate_convention': 'annual rate',
                           'source_url': 'https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&1921=survey&1903=2',
                           'title_unit_marker': 'Contributions to Percent Change in Real Gross Domestic '
                                                'Product',
                           'coverage_version': 'A4-1',
                           'methodology_url': 'https://www.bea.gov/resources/methodologies/nipa-handbook',
                           'caveat': 'BEA advance, second, third and annual/comprehensive updates can revise '
                                     'history. This is a current-revised retrieval snapshot, not a '
                                     'historical vintage.',
                           'measure_kind': 'source-published calculation',
                           'assumptions': ['Quarterly and seasonally adjusted. Source annual-rate '
                                           'conventions are preserved; this is not a realized full-year '
                                           'total or forecast.',
                                           'BEA published this rate or contribution; the app does not '
                                           'recalculate it. Percent growth and percentage-point '
                                           'contributions are different measures.',
                                           'Chained-dollar real components generally cannot be added. Use '
                                           'BEA-published contributions rather than constructing shares from '
                                           'chained-dollar levels.']}}

# Monthly BEA NIPA identities and units.
PROFILES.update({'BEA_PI': {'title': 'Personal income (direct BEA)',
            'line': '1',
            'series_code': 'A065RC',
            'line_description': 'Personal income',
            'category': 'Consumers',
            'definition': 'Income received by persons from labor, ownership of assets, business activity and '
                          'transfers, less contributions for government social insurance.',
            'meaning': 'Income is a flow, not wealth, and excludes capital gains. Nominal income can rise '
                       'because of prices as well as greater purchasing power.',
            'table_name': 'T20600',
            'table_description': 'Table 2.6. Personal Income and Its Disposition, Monthly (M)',
            'metric_name': 'Current Dollars',
            'cl_unit': 'Level',
            'unit_multiplier': '6',
            'units': 'Millions of current dollars',
            'frequency_short': 'M',
            'frequency': 'Monthly',
            'seasonal_adjustment': 'Seasonally Adjusted Annual Rate',
            'seasonal_adjustment_short': 'SAAR',
            'annual_rate_convention': 'annual rate',
            'source_url': 'https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&1921=survey&1903=76',
            'title_unit_marker': '[Billions of dollars; months are seasonally adjusted at annual rates]',
            'coverage_version': 'A4-1',
            'methodology_url': 'https://www.bea.gov/resources/methodologies/nipa-handbook',
            'caveat': 'BEA monthly, annual and comprehensive updates can revise history. This is a '
                      'current-revised retrieval snapshot, not a historical vintage.',
            'measure_kind': 'native level',
            'assumptions': ['Monthly and seasonally adjusted. The source annual-rate convention expresses '
                            'the monthly flow at a yearly pace; it is not actual monthly spending or a '
                            'forecast.',
                            'Original source scale and values are unchanged. Nominal dollar measures include '
                            'price changes.',
                            'Source revision and seasonal-factor changes can alter past observations. '
                            'Missing values remain missing; no imputation or cross-provider '
                            'reconciliation.']},
 'BEA_DPI': {'title': 'Disposable personal income (direct BEA)',
             'line': '27',
             'series_code': 'A067RC',
             'line_description': 'Equals: Disposable personal income',
             'category': 'Consumers',
             'definition': 'Personal income remaining after personal current taxes, at current prices.',
             'meaning': 'Disposable income is available for spending and saving. It is a nominal flow at an '
                        'annual rate, not household cash balances or inflation-adjusted purchasing power.',
             'table_name': 'T20600',
             'table_description': 'Table 2.6. Personal Income and Its Disposition, Monthly (M)',
             'metric_name': 'Current Dollars',
             'cl_unit': 'Level',
             'unit_multiplier': '6',
             'units': 'Millions of current dollars',
             'frequency_short': 'M',
             'frequency': 'Monthly',
             'seasonal_adjustment': 'Seasonally Adjusted Annual Rate',
             'seasonal_adjustment_short': 'SAAR',
             'annual_rate_convention': 'annual rate',
             'source_url': 'https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&1921=survey&1903=76',
             'title_unit_marker': '[Billions of dollars; months are seasonally adjusted at annual rates]',
             'coverage_version': 'A4-1',
             'methodology_url': 'https://www.bea.gov/resources/methodologies/nipa-handbook',
             'caveat': 'BEA monthly, annual and comprehensive updates can revise history. This is a '
                       'current-revised retrieval snapshot, not a historical vintage.',
             'measure_kind': 'native level',
             'assumptions': ['Monthly and seasonally adjusted. The source annual-rate convention expresses '
                             'the monthly flow at a yearly pace; it is not actual monthly spending or a '
                             'forecast.',
                             'Original source scale and values are unchanged. Nominal dollar measures '
                             'include price changes.',
                             'Source revision and seasonal-factor changes can alter past observations. '
                             'Missing values remain missing; no imputation or cross-provider '
                             'reconciliation.']},
 'BEA_PCE_MONTHLY': {'title': 'Personal consumption expenditures, monthly (direct BEA)',
                     'line': '29',
                     'series_code': 'DPCERC',
                     'line_description': 'Personal consumption expenditures',
                     'category': 'Consumers',
                     'definition': 'Current-price goods and services purchased by or on behalf of households '
                                   'and nonprofit institutions serving households.',
                     'meaning': 'Consumer spending includes imputed services and purchases made on behalf of '
                                'households. This monthly series is annualized and nominal; it is not actual '
                                'dollars spent during the month.',
                     'table_name': 'T20600',
                     'table_description': 'Table 2.6. Personal Income and Its Disposition, Monthly (M)',
                     'metric_name': 'Current Dollars',
                     'cl_unit': 'Level',
                     'unit_multiplier': '6',
                     'units': 'Millions of current dollars',
                     'frequency_short': 'M',
                     'frequency': 'Monthly',
                     'seasonal_adjustment': 'Seasonally Adjusted Annual Rate',
                     'seasonal_adjustment_short': 'SAAR',
                     'annual_rate_convention': 'annual rate',
                     'source_url': 'https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&1921=survey&1903=76',
                     'title_unit_marker': '[Billions of dollars; months are seasonally adjusted at annual '
                                          'rates]',
                     'coverage_version': 'A4-1',
                     'methodology_url': 'https://www.bea.gov/resources/methodologies/nipa-handbook',
                     'caveat': 'BEA monthly, annual and comprehensive updates can revise history. This is a '
                               'current-revised retrieval snapshot, not a historical vintage.',
                     'measure_kind': 'native level',
                     'assumptions': ['Monthly and seasonally adjusted. The source annual-rate convention '
                                     'expresses the monthly flow at a yearly pace; it is not actual monthly '
                                     'spending or a forecast.',
                                     'Original source scale and values are unchanged. Nominal dollar '
                                     'measures include price changes.',
                                     'Source revision and seasonal-factor changes can alter past '
                                     'observations. Missing values remain missing; no imputation or '
                                     'cross-provider reconciliation.']},
 'BEA_SAVING_RATE': {'title': 'Personal saving rate (direct BEA)',
                     'line': '35',
                     'series_code': 'A072RC',
                     'line_description': 'Personal saving as a percentage of disposable personal income',
                     'category': 'Consumers',
                     'definition': 'Personal saving as a percentage of disposable personal income, as '
                                   'published by BEA.',
                     'meaning': 'Saving equals disposable personal income less personal outlays. A 5 percent '
                                'saving rate means saving is five percent of disposable income, not that '
                                'income grew five percent. The aggregate is not a typical household saving '
                                'rate; saving and outlays include accounting adjustments.',
                     'table_name': 'T20600',
                     'table_description': 'Table 2.6. Personal Income and Its Disposition, Monthly (M)',
                     'metric_name': 'Ratio',
                     'cl_unit': 'Level',
                     'unit_multiplier': '0',
                     'units': 'Percent of disposable personal income',
                     'frequency_short': 'M',
                     'frequency': 'Monthly',
                     'seasonal_adjustment': 'Seasonally Adjusted',
                     'seasonal_adjustment_short': 'SA',
                     'annual_rate_convention': 'not annualized',
                     'source_url': 'https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&1921=survey&1903=76',
                     'title_unit_marker': '[Billions of dollars; months are seasonally adjusted at annual '
                                          'rates]',
                     'coverage_version': 'A4-1',
                     'methodology_url': 'https://www.bea.gov/resources/methodologies/nipa-handbook',
                     'caveat': 'BEA monthly, annual and comprehensive updates can revise history. This is a '
                               'current-revised retrieval snapshot, not a historical vintage.',
                     'measure_kind': 'source-published calculation',
                     'assumptions': ['Monthly and seasonally adjusted. This index or ratio is not '
                                     'annualized. No annual-rate scaling or local growth calculation is '
                                     'applied.',
                                     'Original source scale and values are unchanged. An index or ratio is '
                                     'not a currency amount. Percent levels and percentage-point changes are '
                                     'different.',
                                     'Source revision and seasonal-factor changes can alter past '
                                     'observations. Missing values remain missing; no imputation or '
                                     'cross-provider reconciliation.']},
 'BEA_REAL_DPI': {'title': 'Real disposable personal income (direct BEA)',
                  'line': '37',
                  'series_code': 'A067RX',
                  'line_description': 'Total, Billions of chained (2017) dollars',
                  'category': 'Consumers',
                  'definition': 'Disposable personal income adjusted by the PCE price index and expressed in '
                                'chained 2017 dollars.',
                  'meaning': 'Tracks purchasing power of after-tax personal income. This is a monthly income '
                             'flow at an annual rate, not real household wealth or an income distribution '
                             'measure.',
                  'table_name': 'T20600',
                  'table_description': 'Table 2.6. Personal Income and Its Disposition, Monthly (M)',
                  'metric_name': 'Chained Dollars',
                  'cl_unit': 'Level',
                  'unit_multiplier': '6',
                  'units': 'Millions of chained (2017) dollars',
                  'frequency_short': 'M',
                  'frequency': 'Monthly',
                  'seasonal_adjustment': 'Seasonally Adjusted Annual Rate',
                  'seasonal_adjustment_short': 'SAAR',
                  'annual_rate_convention': 'annual rate',
                  'source_url': 'https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&1921=survey&1903=76',
                  'title_unit_marker': '[Billions of dollars; months are seasonally adjusted at annual '
                                       'rates]',
                  'coverage_version': 'A4-1',
                  'methodology_url': 'https://www.bea.gov/resources/methodologies/nipa-handbook',
                  'caveat': 'BEA monthly, annual and comprehensive updates can revise history. This is a '
                            'current-revised retrieval snapshot, not a historical vintage.',
                  'measure_kind': 'native level',
                  'assumptions': ['Monthly and seasonally adjusted. The source annual-rate convention '
                                  'expresses the monthly flow at a yearly pace; it is not actual monthly '
                                  'spending or a forecast.',
                                  'Original source scale and values are unchanged. Real purchasing power '
                                  'uses the PCE price index; it is not interchangeable with CPI-deflated '
                                  'income.',
                                  'Source revision and seasonal-factor changes can alter past observations. '
                                  'Missing values remain missing; no imputation or cross-provider '
                                  'reconciliation.']},
 'BEA_PCE_PRICE': {'title': 'PCE price index (direct BEA)',
                   'line': '1',
                   'series_code': 'DPCERG',
                   'line_description': 'Personal consumption expenditures (PCE)',
                   'category': 'Inflation',
                   'definition': 'Chain-type price index for personal consumption expenditures, including '
                                 'purchases by or on behalf of households and nonprofits, with 2017 equal to '
                                 '100.',
                   'meaning': 'The index measures the price level of consumption, not an inflation rate or a '
                              'dollar amount. Changing expenditure weights and coverage distinguish it from '
                              'CPI; the two indexes are not interchangeable.',
                   'table_name': 'T20804',
                   'table_description': 'Table 2.8.4. Price Indexes for Personal Consumption Expenditures by '
                                        'Major Type of Product, Monthly (M)',
                   'metric_name': 'Fisher Price Index',
                   'cl_unit': 'Level',
                   'unit_multiplier': '0',
                   'units': 'Index 2017=100',
                   'frequency_short': 'M',
                   'frequency': 'Monthly',
                   'seasonal_adjustment': 'Seasonally Adjusted',
                   'seasonal_adjustment_short': 'SA',
                   'annual_rate_convention': 'not annualized',
                   'source_url': 'https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&1921=survey&1903=81',
                   'title_unit_marker': '[Index numbers, 2017=100; seasonally adjusted]',
                   'coverage_version': 'A4-1',
                   'methodology_url': 'https://www.bea.gov/resources/methodologies/nipa-handbook',
                   'caveat': 'BEA monthly, annual and comprehensive updates can revise history. This is a '
                             'current-revised retrieval snapshot, not a historical vintage.',
                   'measure_kind': 'native level',
                   'assumptions': ['Monthly and seasonally adjusted. This index or ratio is not annualized. '
                                   'No annual-rate scaling or local growth calculation is applied.',
                                   'Original source scale and values are unchanged. An index or ratio is not '
                                   'a currency amount. Percent levels and percentage-point changes are '
                                   'different.',
                                   'Source revision and seasonal-factor changes can alter past observations. '
                                   'Missing values remain missing; no imputation or cross-provider '
                                   'reconciliation.']},
 'BEA_CORE_PCE_PRICE': {'title': 'Core PCE price index (direct BEA)',
                        'line': '25',
                        'series_code': 'DPCCRG',
                        'line_description': 'PCE excluding food and energy',
                        'category': 'Inflation',
                        'definition': 'PCE chain-type price index excluding food and energy, with 2017 equal '
                                      'to 100.',
                        'meaning': 'Excluding volatile food and energy can help examine persistent price '
                                   'movements; it does not represent every household cost. This is a price '
                                   'index level, not its percent change or a monetary amount.',
                        'table_name': 'T20804',
                        'table_description': 'Table 2.8.4. Price Indexes for Personal Consumption '
                                             'Expenditures by Major Type of Product, Monthly (M)',
                        'metric_name': 'Fisher Price Index',
                        'cl_unit': 'Level',
                        'unit_multiplier': '0',
                        'units': 'Index 2017=100',
                        'frequency_short': 'M',
                        'frequency': 'Monthly',
                        'seasonal_adjustment': 'Seasonally Adjusted',
                        'seasonal_adjustment_short': 'SA',
                        'annual_rate_convention': 'not annualized',
                        'source_url': 'https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&1921=survey&1903=81',
                        'title_unit_marker': '[Index numbers, 2017=100; seasonally adjusted]',
                        'coverage_version': 'A4-1',
                        'methodology_url': 'https://www.bea.gov/resources/methodologies/nipa-handbook',
                        'caveat': 'BEA monthly, annual and comprehensive updates can revise history. This is '
                                  'a current-revised retrieval snapshot, not a historical vintage.',
                        'measure_kind': 'native level',
                        'assumptions': ['Monthly and seasonally adjusted. This index or ratio is not '
                                        'annualized. No annual-rate scaling or local growth calculation is '
                                        'applied.',
                                        'Original source scale and values are unchanged. An index or ratio '
                                        'is not a currency amount. Percent levels and percentage-point '
                                        'changes are different.',
                                        'Source revision and seasonal-factor changes can alter past '
                                        'observations. Missing values remain missing; no imputation or '
                                        'cross-provider reconciliation.']}})
