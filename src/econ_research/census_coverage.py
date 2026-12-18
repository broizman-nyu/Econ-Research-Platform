"""Reviewed official EITS dimensions for a bounded national consumer/business core."""
PROFILES={}
def add(sid,title,program,cat,catdesc,dt,dtdesc,category,definition,meaning,method,annual=False):
    units='Thousands of Units' if program=='RESSALES' else 'Millions of Dollars'
    rate='annual rate' if annual else 'not annualized'
    adjustment='Seasonally Adjusted Annual Rate' if annual else 'Seasonally Adjusted'
    PROFILES[sid]=dict(title=title+' (direct Census)',program=program,category_code=cat,category_description=catdesc,data_type_code=dt,data_type_description=dtdesc,
      unit_code='K' if program=='RESSALES' else 'MLN$',units=units,geography_description='United States' if program=='RESSALES' else 'U.S. Total',
      category=category,definition=definition,meaning=meaning,methodology_url=method,source_url='https://www.census.gov/econ/currentdata/?programCode='+program,
      source_agency='U.S. Census Bureau / HUD' if program=='RESSALES' else 'U.S. Census Bureau',seasonal_adjustment=adjustment,seasonal_adjustment_short='SAAR' if annual else 'SA',annual_rate_convention=rate,
      coverage_version='A4-1',caveat='Preliminary estimates, late reporting, annual revisions and seasonal-factor changes can revise history. Source notes and missing codes are preserved; observation-level preliminary/revised flags are unavailable in this API.',
      assumptions=['Monthly; '+adjustment.lower()+'; '+rate+'. '+('The annualized pace is not the actual monthly total, a forecast or a growth rate. No additional scaling is applied.' if annual else 'The source measure is not multiplied by twelve.'),
        ('Units count new single-family houses, not dollars or all existing-home transactions.' if program=='RESSALES' else 'Nominal current-dollar values are not inflation-adjusted quantities. Prices and activity can both affect changes.'),
        'Seasonal adjustment does not remove all volatility. The app neither imputes missing values nor combines periods, dimensions or providers.'])
add('CENSUS_NEW_HOME_SALES','New single-family home sales','RESSALES','ASOLD','Annual Rate for New Single-family Houses Sold','TOTAL','All Houses','Housing and Construction',
 'New privately owned single-family houses sold in the United States, at a seasonally adjusted annual pace.',
 'Sales are recorded when a sales contract is signed or a deposit accepted, including homes not yet started. They measure transactions rather than permits, starts or completions and exclude existing-home resales.',
 'https://www.census.gov/construction/soc/definitions.html',True)
add('CENSUS_CONSTRUCTION','Total construction spending','VIP','AXXXX','Annual Rate for Total Construction','T','Total Construction','Housing and Construction',
 'Value of construction put in place across U.S. private and public construction, at a seasonally adjusted annual rate.',
 'This flow measures construction work installed during the period, including new structures and qualifying improvements. It is not the total value of contracts, land purchases or ordinary maintenance.',
 'https://www.census.gov/construction/c30/definitions.html',True)
for sid,title,cat,desc,definition in [
 ('CENSUS_RETAIL','Retail and food services sales','44X72','44X72: Retail Trade and Food Services','Monthly sales of U.S. retail trade and food services establishments.'),
 ('CENSUS_RETAIL_AUTO','Motor vehicle and parts dealer sales','441','441: Motor Vehicle and Parts Dealers','Monthly sales by U.S. motor vehicle and parts dealers.'),
 ('CENSUS_RETAIL_NONSTORE','Nonstore retailer sales','454','454: Nonstore Retailers','Monthly sales by U.S. establishments classified as nonstore retailers; not all online sales by every industry.')]:
 add(sid,title,'MRTS',cat,desc,'SM','Sales - Monthly','Consumers',definition,
  'Sales are a monthly nominal spending flow, not an inventory stock, volume index or comprehensive personal consumption measure. Industry classification follows the reviewed Census retail program; published history can be restated after benchmarks.',
  'https://www.census.gov/retail/mrts/how_surveys_are_collected.html')
for sid,title,dt,desc,definition,meaning in [
 ('CENSUS_BUSINESS_SALES','Total business sales','SM','Sales - Monthly','Monthly sales across U.S. manufacturing and merchant wholesale and retail trade.','This is a nominal monthly flow across production and distribution stages, not GDP value added. Summing stages can include transactions in the same goods.'),
 ('CENSUS_BUSINESS_INVENTORIES','Total business inventories','IM','Inventories - Monthly','End-of-month inventory stocks across U.S. manufacturing and merchant wholesale and retail trade.','Inventories are goods held at period end, valued under source accounting conventions. This stock is not monthly inventory investment or sales; it must not be summed across months.')]:
 add(sid,title,'MTIS','TOTBUS','Total Business',dt,desc,'Business and industry',definition,meaning,'https://www.census.gov/mtis/definitions.html')
for sid,title,cat,desc,dt,dtdesc in [
 ('CENSUS_DURABLE_ORDERS','Durable goods new orders','MDM','Durable Goods','NO','New Orders'),
 ('CENSUS_MANUFACTURING_ORDERS','Manufacturing new orders','MTM','Total Manufacturing','NO','New Orders'),
 ('CENSUS_MANUFACTURING_SHIPMENTS','Manufacturing shipments','MTM','Total Manufacturing','VS','Value of Shipments')]:
 orders=dt=='NO'
 add(sid,title,'M3',cat,desc,dt,dtdesc,'Business and industry',
  ('Monthly new orders net of cancellations received by U.S. '+desc.lower()+' establishments.' if orders else 'Monthly value of products shipped by U.S. manufacturing establishments.'),
  ('Orders represent documented commitments for delivery, not current production or shipment. Timing and large contracts can make the series volatile; immediate-delivery industries are handled under the source survey methodology.' if orders else 'Shipments measure products sold at source selling-value conventions. They are a nominal flow, not physical output or manufacturing value added.'),
  'https://www.census.gov/manufacturing/m3/definitions/index.html')
