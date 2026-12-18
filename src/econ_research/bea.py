"""Bounded direct BEA NIPA client. Authentication exists only in transport memory."""
import base64
from copy import deepcopy
from datetime import datetime
from decimal import Decimal, InvalidOperation
import json
import math
import os
from pathlib import Path
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from .fred import ResearchError, canonical, digest, immutable_write, iso_date, utc_now, NoRedirect

API = 'https://apps.bea.gov/api/data/'
GUIDE = 'https://apps.bea.gov/api/_pdf/bea_web_service_api_user_guide.pdf'
REDACTION = 'BEA credential echo redacted before persistence; sha256 hashes saved UTF-8 bytes, wire_sha256 hashes original response. Source results otherwise unchanged.'
_lock = threading.Lock()
_last_request = 0.0
_blocked_until = 0.0


def load_key(env_file=None):
    key = os.environ.get('BEA_API_KEY', '').strip()
    if not key and env_file is not None:
        from .io_safety import check_env_permissions
        check_env_permissions(env_file)
        try:
            lines = Path(env_file).read_text(encoding='utf-8-sig').splitlines()
        except OSError:
            raise ResearchError('Cannot read project .env for BEA_API_KEY.') from None
        matches = [s.split('=', 1)[1].strip().strip('\"\'') for s in lines if s.strip().startswith('BEA_API_KEY=')]
        if len(matches) > 1:
            raise ResearchError('Duplicate BEA_API_KEY entries in project .env.')
        key = matches[0] if matches else ''
    if not key:
        raise ResearchError('BEA_API_KEY is missing. Configure it in the server environment or project .env, then retry fresh retrieval.')
    if not re.fullmatch(r'[A-Za-z0-9-]{36}', key):
        raise ResearchError('BEA_API_KEY must be the 36-character key issued by BEA.')
    return key


def api_result(raw):
    try:
        obj = json.loads(raw)['BEAAPI']
        result = obj['Results']
        if isinstance(result, list) and len(result) == 1:
            result = result[0]
        error = result.get('Error') or obj.get('Error')
        if error:
            code = str(error.get('APIErrorCode', error.get('ErrorCode', '')))
            if code in ('1','3','4'):
                raise ResearchError('BEA authentication or request validation failed. Check key activation and supported parameters; no credential details are logged.')
            if code in ('7','8','9'):
                raise ResearchError('BEA request quota reached. Wait at least 60 seconds before another fresh retrieval.')
            raise ResearchError('BEA returned an API error, despite a successful HTTP response. The selection may be unavailable; no partial result was accepted.')
        return result
    except ResearchError:
        raise
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ResearchError('BEA returned an invalid response; no response body or URL is logged.') from None


def request(parameters, key, data_dir, *, transport=None, sleeper=time.sleep):
    """Serial, capped requests with bounded retries; never return/save credential-bearing bytes."""
    global _last_request, _blocked_until
    if any(k.lower() in ('userid','api_key','bea_api_key') for k in parameters):
        raise ResearchError('Credentials must not be part of saved BEA parameters.')
    parameters = {**parameters, 'ResultFormat':'JSON'}
    req = urllib.request.Request(API+'?'+urllib.parse.urlencode({**parameters,'UserID':key}),headers={'Accept':'application/json'})
    opener = urllib.request.build_opener(NoRedirect())
    with _lock:
        if not transport and time.monotonic() < _blocked_until:
            raise ResearchError('BEA is in a provider-requested cooldown. Wait before another fresh retrieval; saved data remain available.')
        for attempt in range(3):
            # A maximum 8 MB response at >=6.1-second spacing stays below 100 MB/minute.
            if not transport:
                sleeper(max(0,6.1-(time.monotonic()-_last_request)))
            _last_request = time.monotonic()
            try:
                if transport:
                    raw = transport(req)
                else:
                    with opener.open(req,timeout=45) as response:
                        raw = response.read(8_000_001)
                if len(raw)>8_000_000:
                    raise ResearchError('BEA response exceeds 8 MB. Choose a shorter date range.')
                try:
                    api_result(raw)
                except ResearchError as exc:
                    if 'quota' in str(exc):_blocked_until=time.monotonic()+60
                    raise
                break
            except urllib.error.HTTPError as exc:
                status=exc.code
                retry_after=exc.headers.get('Retry-After','60') if exc.headers else '60'
                exc.close()
                if status==429:
                    # No immediate retry; retain longer provider timeouts across app requests.
                    try:wait=max(60,int(retry_after))
                    except (ValueError,TypeError):wait=60
                    _blocked_until=time.monotonic()+wait
                    raise ResearchError(f'BEA is throttling requests. Wait at least {wait} seconds, then retry.') from None
                if status<500 or attempt==2:
                    raise ResearchError('BEA HTTP request failed. Check access/key activation or retry later; request URLs are private.') from None
            except (urllib.error.URLError, TimeoutError, OSError):
                if attempt==2:
                    raise ResearchError('BEA network request failed after three bounded attempts. Saved data remain available.') from None
            sleeper(2**attempt)
    # Preserve byte representation except literal/JSON-escaped credential occurrences.
    safe=raw
    variants={key,key.lower(),key.upper(),urllib.parse.quote(key),json.dumps(key)[1:-1]}
    for secret in sorted(variants,key=len,reverse=True):
        safe=safe.replace(secret.encode(),b'[REDACTED]')
    obj=json.loads(safe)
    for p in obj.get('BEAAPI',{}).get('Request',{}).get('RequestParam',[]):
        if p.get('ParameterName','').upper()=='USERID' and p.get('ParameterValue')!='[REDACTED]':
            raise ResearchError('BEA credential echo could not be safely redacted; response was not saved.')
    entry=dict(request=dict(base_url=API,method='GET',parameters=parameters),retrieved_at=utc_now(),
               sha256=digest(safe),wire_sha256=digest(raw),redaction=REDACTION,body_base64=base64.b64encode(safe).decode())
    immutable_write(Path(data_dir)/'raw'/f"{entry['sha256']}.json",safe)
    immutable_write(Path(data_dir)/'cache'/f"bea-{digest(canonical(entry))}.json",canonical(entry))
    return entry


def decode(entry):
    raw=base64.b64decode(entry['body_base64'],validate=True)
    if digest(raw)!=entry['sha256'] or entry['redaction']!=REDACTION:
        raise ResearchError('BEA saved response hash or redaction policy mismatch.')
    if datetime.fromisoformat(entry['retrieved_at']).tzinfo is None:
        raise ResearchError('BEA retrieval timestamp requires a timezone.')
    if entry['request']['base_url']!=API or entry['request']['method']!='GET':
        raise ResearchError('BEA saved endpoint mismatch.')
    if any(k.lower()=='userid' for k in entry['request']['parameters']):
        raise ResearchError('BEA saved request includes forbidden authentication parameters.')
    for p in json.loads(raw)['BEAAPI'].get('Request',{}).get('RequestParam',[]):
        if p.get('ParameterName','').upper()=='USERID' and p.get('ParameterValue')!='[REDACTED]':
            raise ResearchError('BEA saved response contains an unredacted authentication echo.')
    return api_result(raw)


TABLE = 'T10106'
TABLE_DESCRIPTION = 'Table 1.1.6. Real Gross Domestic Product, Chained Dollars (A) (Q)'
HANDBOOK = 'https://www.bea.gov/resources/methodologies/nipa-handbook'
CHAINED = 'https://www.bea.gov/help/glossary/chained-dollar-estimates'
ANNUAL = 'https://www.bea.gov/help/faq/121'
SOURCE = 'https://apps.bea.gov/iTable/?reqid=19&step=3&isuri=1&1921=survey&1903=6'
PROFILES = {
 'BEA_GDP':dict(title='Real gross domestic product (direct BEA)',line='1',series_code='A191RX',line_description='Gross domestic product',category='Growth and national accounts',
   definition='Inflation-adjusted value of final goods and services produced within the United States, measured in chained dollars.',
   meaning='Real GDP measures domestic production adjusted for price changes. This is a level of output at an annual rate, not a growth rate or a measure of household welfare. Related FRED GDPC1 reflects the same BEA concept; it is not independent evidence.'),
 'BEA_PCE':dict(title='Real personal consumption expenditures (direct BEA)',line='2',series_code='DPCERX',line_description='Personal consumption expenditures',category='Consumers',
   definition='Inflation-adjusted goods and services purchased by or on behalf of U.S. resident households and nonprofit institutions serving households.',
   meaning='Real PCE measures the volume of consumer spending, including spending on behalf of households. This is a chained-dollar spending level, not the PCE price index or its inflation rate.'),
 'BEA_GPDI':dict(title='Real gross private domestic investment (direct BEA)',line='7',series_code='A006RX',line_description='Gross private domestic investment',category='Growth and national accounts',
   definition='Inflation-adjusted private domestic fixed investment, including residential and nonresidential investment, plus change in private inventories.',
   meaning='This national-accounts measure concerns productive fixed assets and inventories, not purchases of financial assets such as stocks and bonds. Gross means depreciation has not been deducted. Inventory changes can be negative; this is a flow at an annual rate, not a capital stock.'),
}

# Official NIPA T10106 identifiers verified against BEA parameter tables.
PROFILES.update({'BEA_GOV': {'title': 'Real government consumption and investment (direct BEA)',
             'line': '22',
             'series_code': 'A822RX',
             'line_description': 'Government consumption expenditures and gross investment',
             'category': 'Growth and national accounts',
             'definition': 'Inflation-adjusted government consumption expenditures and gross investment at '
                           'federal, state and local levels.',
             'meaning': 'Measures government production and investment demand, excluding transfer payments '
                        'such as Social Security. Transfers are not government purchases in GDP.'},
 'BEA_EXPORTS': {'title': 'Real exports of goods and services (direct BEA)',
                 'line': '16',
                 'series_code': 'A020RX',
                 'line_description': 'Exports',
                 'category': 'Fiscal and international',
                 'definition': 'Inflation-adjusted goods and services supplied by U.S. residents to '
                               'nonresidents.',
                 'meaning': 'Exports contribute to domestic production demand. This is a gross trade flow, '
                            'not a trade balance.'},
 'BEA_IMPORTS': {'title': 'Real imports of goods and services (direct BEA)',
                 'line': '19',
                 'series_code': 'A021RX',
                 'line_description': 'Imports',
                 'category': 'Fiscal and international',
                 'definition': 'Inflation-adjusted goods and services purchased by U.S. residents from '
                               'nonresidents.',
                 'meaning': 'Imports are subtracted in GDP accounting to remove foreign production already '
                            'included in domestic spending; higher imports alone do not establish weaker '
                            'domestic demand.'},
 'BEA_DURABLES': {'title': 'Real consumer spending on durable goods (direct BEA)',
                  'line': '4',
                  'series_code': 'DDURRX',
                  'line_description': 'Durable goods',
                  'category': 'Consumers',
                  'definition': 'Inflation-adjusted household purchases of goods with an average useful life '
                                'of at least three years.',
                  'meaning': 'Tracks consumer spending on long-lived goods such as vehicles and appliances; '
                             'it is a spending flow, not the stock of durable goods.'},
 'BEA_NONDURABLES': {'title': 'Real consumer spending on nondurable goods (direct BEA)',
                     'line': '5',
                     'series_code': 'DNDGRX',
                     'line_description': 'Nondurable goods',
                     'category': 'Consumers',
                     'definition': 'Inflation-adjusted household purchases of goods with an average useful '
                                   'life of less than three years.',
                     'meaning': 'Tracks purchases of goods such as food and clothing. Price adjustment '
                                'separates changes in purchasing volume from changes in prices.'},
 'BEA_SERVICES': {'title': 'Real consumer spending on services (direct BEA)',
                  'line': '6',
                  'series_code': 'DSERRX',
                  'line_description': 'Services',
                  'category': 'Consumers',
                  'definition': 'Inflation-adjusted services purchased by or on behalf of households and '
                                'nonprofit institutions serving households.',
                  'meaning': 'Includes services such as housing and health care, including imputed services '
                             'and purchases made on behalf of households; it is not limited to household '
                             'cash payments.'},
 'BEA_NONRES': {'title': 'Real private nonresidential fixed investment (direct BEA)',
                'line': '9',
                'series_code': 'A008RX',
                'line_description': 'Nonresidential',
                'category': 'Growth and national accounts',
                'definition': 'Inflation-adjusted private investment in nonresidential structures, equipment '
                              'and intellectual property products.',
                'meaning': 'Measures additions to productive fixed assets, not purchases of financial '
                           'assets. Gross investment includes replacement of depreciated assets; it is a '
                           'flow rather than a capital stock.'},
 'BEA_RESIDENTIAL': {'title': 'Real private residential fixed investment (direct BEA)',
                     'line': '13',
                     'series_code': 'A011RX',
                     'line_description': 'Residential',
                     'category': 'Housing and Construction',
                     'definition': 'Inflation-adjusted private residential fixed investment, including new '
                                   'housing construction, improvements and ownership-transfer costs.',
                     'meaning': 'Measures residential investment spending, not house prices, home sales '
                                'counts or purchases of financial assets. Gross investment does not deduct '
                                'depreciation.'}})

for _p in PROFILES.values():
    _p.update(methodology_url=HANDBOOK,units='Millions of chained (2017) dollars',
              caveat='BEA advance, second, third and annual/comprehensive updates can revise history. The connector preserves a retrieval snapshot; it does not establish real-time historical availability.')


from .bea_coverage import PROFILES as COVERAGE_PROFILES
PROFILES.update(COVERAGE_PROFILES)
from .bea_frequency_profiles import PROFILES as FREQUENCY_PROFILES
PROFILES.update(FREQUENCY_PROFILES)


def selected_profile(sid,frequency=None):
    equivalent={'BEA_PCE_PRICE':'BEA_PCE_PRICE_QUARTERLY','BEA_CORE_PCE_PRICE':'BEA_CORE_PCE_PRICE_QUARTERLY'}
    if sid in equivalent and frequency in ('Q','A'):
        return PROFILES[equivalent[sid]]
    return PROFILES[sid]

def supported_frequencies(sid):
    p=PROFILES[sid]
    frequencies=re.findall(r'\(([MQA])\)',p.get('table_description',TABLE_DESCRIPTION))
    if sid in ('BEA_PCE_PRICE','BEA_CORE_PCE_PRICE'):frequencies=['M','Q','A']
    return frequencies


def validate_query(sid,start,end,frequency=None):
    from .native import period_index
    if sid not in PROFILES:raise ResearchError('Select a reviewed direct BEA indicator.')
    freq=frequency or PROFILES[sid].get('frequency_short','Q')
    if freq not in supported_frequencies(sid):raise ResearchError('This NIPA table does not support the selected native frequency.')
    iso_date(start);iso_date(end);period_index(start,freq)
    if start>end:raise ResearchError('Start date must be on or before end date.')
    if int(end[:4])-int(start[:4])+1>10:raise ResearchError('This bounded BEA connector supports at most ten inclusive calendar years per request.')


def data_parameters(start,end,sid=None,frequency=None):
    profile=selected_profile(sid,frequency) if sid else {}
    return dict(Method='GetData',DatasetName='NIPA',TableName=profile.get('table_name',TABLE),Frequency=frequency or profile.get('frequency_short','Q'),
                Year=','.join(str(y) for y in range(int(start[:4]),int(end[:4])+1)),ShowMillions='Y')


def fetch(sid,start,end,data_dir,*,key=None,env_file=None,transport=None,sleeper=time.sleep,frequency=None,batch=None):
    validate_query(sid,start,end,frequency)
    key=key or load_key(env_file)
    def get(params):
        # NIPA returns a complete table. Share identical redacted envelopes only within one sync.
        ident = tuple(sorted(params.items()))
        if batch is not None and ident in batch:
            return batch[ident]
        entry = request(params,key,data_dir,transport=transport,sleeper=sleeper)
        if batch is not None:
            batch[ident] = entry
        return entry

    entries={}
    for name,params in [('parameters',dict(Method='GetParameterList',DatasetName='NIPA')),
                        ('tables',dict(Method='GetParameterValues',DatasetName='NIPA',ParameterName='TableName'))]:
        entries[name]=get(params)
    e=get(data_parameters(start,end,sid,frequency))
    payload=dict(schema_version=6,provider='BEA',series_id=sid,evidence_kind='live API',created_at=e['retrieved_at'],
                 query=dict(start=start,end=end,as_of=None),profile=deepcopy(PROFILES[sid]),metadata_responses=entries,response=e)
    if frequency:payload.update(native_frequency=frequency,native_frequency_version=2)
    normalize(payload)
    return payload


def normalize(payload):
    """Deterministic frozen metadata, native quarterly values and source footnotes only."""
    from .transformations import period_dates
    try:
        if payload.get('native_frequency_version',1) not in (1,2):raise ResearchError('Unsupported native-frequency snapshot version.')
        sid=payload['series_id'];q=payload['query'];validate_query(sid,q['start'],q['end'],payload.get('native_frequency'))
        if payload['provider']!='BEA' or payload['profile']!=PROFILES[sid] or payload['evidence_kind'] not in ('live API','synthetic fixture'):
            raise ResearchError('BEA identity/profile or evidence classification mismatch.')
        p=selected_profile(sid,payload.get('native_frequency'));table_name=p.get('table_name',TABLE);freq=payload.get('native_frequency',p.get('frequency_short','Q'));frequency={'M':'Monthly','Q':'Quarterly','A':'Annual'}[freq];annual=p.get('annual_rate_convention','annual rate');source_url=p.get('source_url',SOURCE);entries=payload['metadata_responses'];e=payload['response']
        for name,params in [('parameters',dict(Method='GetParameterList',DatasetName='NIPA')),
                            ('tables',dict(Method='GetParameterValues',DatasetName='NIPA',ParameterName='TableName'))]:
            if entries[name]['request']['parameters']!={**params,'ResultFormat':'JSON'}:
                raise ResearchError('BEA metadata request mismatch.')
        parameters=decode(entries['parameters'])['Parameter']
        names={x['ParameterName'] for x in parameters}
        if not {'Frequency','TableName','Year','ShowMillions'}<=names:
            raise ResearchError('BEA NIPA parameter contract changed; review official metadata.')
        tables=decode(entries['tables'])['ParamValue']
        table=[x for x in tables if x.get('TableName')==table_name]
        if len(table)!=1 or table[0]['Description']!=p.get('table_description',TABLE_DESCRIPTION):
            raise ResearchError('BEA real GDP table metadata mismatch.')
        if e['request']['parameters']!={**data_parameters(q['start'],q['end'],sid,freq),'ResultFormat':'JSON'}:
            raise ResearchError('BEA request does not preserve the reviewed quarterly native selection.')
        result=decode(e)
        notes=result['Notes'];note_map={x['NoteRef']:x['NoteText'] for x in notes}
        if len(note_map)!=len(notes):raise ResearchError('Duplicate BEA note identifiers.')
        title=note_map[table_name]
        match=re.search(r'Billions of chained \((\d{4})\) dollars',title)
        if p.get('coverage_version') and p['title_unit_marker'] not in title:raise ResearchError('BEA table unit definition changed.')
        if not p.get('coverage_version') and (not match or match[1]!='2017'):raise ResearchError('BEA chained-dollar reference year changed; review metadata before use.')
        source=[x for x in result['Data'] if str(x['LineNumber'])==p['line']]
        if not source:raise ResearchError('BEA returned no observations for this indicator and period.')
        mult=source[0]['UNIT_MULT']
        if mult not in ((p['unit_multiplier'],) if p.get('coverage_version') else ('6','9')):raise ResearchError('Unreviewed BEA unit multiplier.')
        units=p['units'] if p.get('coverage_version') else ('Millions' if mult=='6' else 'Billions')+' of chained (2017) dollars'
        meta=dict(p,series_id=sid,dataset='NIPA',table_name=table_name,table_title=table[0]['Description'],
                  units=units,unit_multiplier=mult,metric_name=p.get('metric_name','Chained Dollars'),cl_unit=p.get('cl_unit','Level'),
                  frequency=frequency,frequency_short=freq,seasonal_adjustment=p.get('seasonal_adjustment','Seasonally Adjusted Annual Rate'),
                  seasonal_adjustment_short=p.get('seasonal_adjustment_short','SAAR'),annual_rate_convention=annual,geography='United States',
                  source_agency='U.S. Bureau of Economic Analysis',retrieval_provider='BEA',source_url=source_url,
                  publication_timestamp=None,source_production_time=result.get('UTCProductionTime'),
                  table_notes=notes,dimensions=result.get('Dimensions',[]),parameter_metadata=parameters,
                  metadata_origin='Authenticated NIPA parameter/table/row metadata plus official Table 1.1.6 seasonal-adjustment convention; reviewed 2026-09-13.',
                  metadata_response_sha256={k:v['sha256'] for k,v in entries.items()},
                  unit_interpretation='Row UNIT_MULT determines numeric scale. Preserve DataValue unchanged; table-title units are also retained and may differ when ShowMillions is used.')
        if p.get('coverage_version'):
            meta['metadata_origin']='Authenticated NIPA parameter/table/row metadata and official table conventions; reviewed 2026-09-13.'
        if payload.get('native_frequency'):
            from .series_math import measurement_metadata
            meta.update(measurement_metadata(meta),display_frequency=frequency,supported_api_frequencies=supported_frequencies(sid))
            meta['native_frequency']=frequency
            if payload.get('native_frequency_version')==2:
                meta['metadata_origin']='Authenticated BEA NIPA parameter, table and row metadata for this native-frequency retrieval; source response hashes retained.'
            if freq=='A':
                meta.update(seasonal_adjustment='Not applicable (annual)' if payload.get('native_frequency_version')==2 else 'Not Seasonally Adjusted',seasonal_adjustment_short='Annual' if payload.get('native_frequency_version')==2 else 'NSA',annual_rate_convention='annual observation; not annualized')
                annual=meta['annual_rate_convention']
                meta['annualization_status']=annual
                if p.get('cl_unit','').startswith('Percent change'):
                    units='Percent change from preceding year'
                    meta.update(units=units,original_units=units)
                elif payload.get('native_frequency_version')==2 and units=='Percentage points at annual rate':
                    units='Percentage points (annual contribution)'
                    meta.update(units=units,original_units=units)
                if payload.get('native_frequency_version')==2:
                    meta['assumptions']=['Native BEA annual observations; quarterly annual-rate conventions do not apply.','Annual growth compares the preceding annual level; no local growth or annualization is applied.','Current revised retrieval snapshot, not a historical vintage.']
        rows={}
        for x in source:
            if any(x[k]!=v for k,v in dict(TableName=table_name,SeriesCode=p['series_code'],LineDescription=p['line_description'],METRIC_NAME=p.get('metric_name','Chained Dollars'),CL_UNIT=p.get('cl_unit','Level'),UNIT_MULT=mult).items()):
                raise ResearchError('BEA row identity, units or metric mismatch.')
            m=re.fullmatch(r'(\d{4})Q([1-4])' if freq=='Q' else r'(\d{4})' if freq=='A' else r'(\d{4})M(0[1-9]|1[0-2])',x['TimePeriod'])
            if not m:raise ResearchError('BEA returned an unexpected observation frequency.')
            day=f"{m[1]}-{(1 if freq=='A' else (int(m[2])-1)*3+1 if freq=='Q' else int(m[2])):02d}-01";iso_date(day)
            if not q['start'][:4]<=m[1]<=q['end'][:4]:raise ResearchError('BEA returned an out-of-request year.')
            if day in rows:raise ResearchError('Duplicate BEA observation period.')
            original=x['DataValue']
            if not isinstance(original,str):raise ResearchError('BEA original value must be text.')
            missing=original.strip() in ('','---','--','-','...','(NA)','NA','(D)','(L)','(NM)')
            if not missing and not re.fullmatch(r'-?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?',original):
                raise ResearchError('Invalid BEA numeric format; source text preserved in raw response.')
            number=None if missing else Decimal(original.replace(',',''))
            if number is not None and (not number.is_finite() or not math.isfinite(float(number))):raise ResearchError('Nonfinite BEA value.')
            refs=[n.strip() for n in x.get('NoteRef','').split(',') if n.strip()]
            if any(n not in note_map for n in refs):raise ResearchError('BEA observation refers to an unavailable footnote.')
            footnotes=[dict(code=n,text=note_map[n]) for n in refs]
            rows[day]=dict(series_id=sid,observation_date=day,period=x['TimePeriod'],value=None if missing else float(number),
              original_value=original,missing=missing,status='missing_source_value' if missing else 'ok',units=units,frequency=frequency,
              seasonal_adjustment=meta['seasonal_adjustment'],annual_rate_convention=annual,vintage_date=None,publication_timestamp=None,
              source_realtime_start=None,source_realtime_end=None,retrieved_at=e['retrieved_at'],response_sha256=e['sha256'],source_url=source_url,
              footnotes=footnotes,source_fields=deepcopy(x))
        for day in period_dates(min(rows),max(rows),freq):
            if day not in rows:
                rows[day]={**next(iter(rows.values())),'observation_date':day,'period':(f'{day[:4]}Q{(int(day[5:7])-1)//3+1}' if freq=='Q' else day[:4] if freq=='A' else day[:4]+'M'+day[5:7]),
                    'value':None,'original_value':None,'missing':True,'status':'missing_source_period','footnotes':[],'source_fields':None}
        view=payload.get('view',q);validate_query(sid,view['start'],view['end'],freq)
        if not q['start']<=view['start']<=view['end']<=q['end']:raise ResearchError('Dates exceed this BEA saved snapshot; explicitly fetch a new range.')
        selected=[rows[d] for d in sorted(rows) if view['start']<=d<=view['end']]
        if not selected or not any(r['value'] is not None for r in selected):raise ResearchError('No usable BEA observations in this date range. Periods may be unavailable or unpublished.')
        return dict(schema_version=6,provider='BEA',series_id=sid,evidence_kind=payload['evidence_kind'],query={**q,**view},
          metadata={'snapshot':meta},observations=selected,selected_vintages=[],available_vintages=[],methods=dict(
            level='Unchanged BEA DataValue and native UNIT_MULT scale. No growth, rescaling or cross-provider reconciliation.',
            vintages='NIPA GetData has no historical-vintage/as-of parameter in verified metadata. These are current revised observations saved as a retrieval snapshot, not ALFRED vintages.',
            metadata=meta['metadata_origin'],missingness=('Missing markers and omitted interior months remain null. Leading/trailing unpublished months are not fabricated.' if freq=='M' else 'Missing markers and omitted interior quarters remain null. Leading/trailing unpublished quarters are not fabricated.'),
            revisions=p['caveat'],publication=('Observation month, API UTCProductionTime, table LastRevised note and retrieval timestamp are distinct. None is used as a historical vintage; exact publication timestamp remains unknown.' if freq=='M' else 'Observation quarter, API UTCProductionTime, table LastRevised note and retrieval timestamp are distinct. None is used as a historical vintage; exact publication timestamp remains unknown.'),
            units=meta['unit_interpretation'],redaction=REDACTION))
    except ResearchError:raise
    except (KeyError,ValueError,TypeError,InvalidOperation,IndexError,AttributeError):
        raise ResearchError('BEA response or snapshot failed identity, calendar, metadata or value validation.') from None
