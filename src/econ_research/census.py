"""Direct Census NRC API: two explicit monthly national SAAR dimensions, native only."""
import base64
import csv
from copy import deepcopy
from datetime import datetime
from decimal import Decimal, InvalidOperation
import io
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
import zipfile

from .fred import ResearchError, NoRedirect, canonical, digest, immutable_write, iso_date, utc_now

API='https://api.census.gov/data/timeseries/eits/resconst'
BULK='https://www.census.gov/econ_getzippedfile/'
SOURCE='https://www.census.gov/econ/currentdata/?programCode=RESCONST'
METHOD='https://www.census.gov/construction/nrc/methodology.html'
FOOTNOTES='https://www.census.gov/construction/nrc/cidr_foot_nrc.html'
DEFINITIONS='https://www.census.gov/construction/bps/definitions.html'
SOC='https://www.census.gov/construction/soc/definitions.html'
FIELDS='cell_value,time_slot_id,time_slot_date,time_slot_name,error_data,category_code,data_type_code,seasonally_adj,geo_level_code,program_code'
PROFILES={
 'CENSUS_PERMITS':dict(title='Housing units authorized by building permits (direct Census)',category_code='APERMITS',category_description='Annual Rate for Housing Units Authorized in Permit-Issuing Places',
   definition='New privately owned housing units authorized by building or zoning permits in U.S. permit-issuing places, including all structure sizes.',
   meaning='Permits indicate authorization for potential construction, not that work has begun or a home has been completed. They can signal future residential activity, but projects can be delayed or canceled. Coverage is permit-issuing places, not construction in areas without permit requirements.'),
 'CENSUS_STARTS':dict(title='Housing units started (direct Census)',category_code='ASTARTS',category_description='Annual Rate for Housing Units Started',
   definition='New privately owned housing units whose construction has begun in the United States, including permit and nonpermit areas and all structure sizes.',
   meaning='A start occurs when excavation begins for footings or foundations. All units in a multifamily building count as started at that point. Starts measure construction activity beginning, not completed housing supply or home sales; monthly estimates can be volatile and have sampling error.'),
}
for _p in PROFILES.values():
    _p.update(category='Housing and Construction',units='Thousands of Units',methodology_url=METHOD,
      caveat='Preliminary estimates, late reports, annual benchmarking and seasonal-factor updates can revise history. Permits and starts can have different revision dates; the API does not return observation-level preliminary/revised flags or historical vintages.')
# Additional reviewed RESCONST dimensions; original two profiles remain byte-stable.
for _stage,_cat,_desc,_verb in [
 ('PERMITS','APERMITS','Annual Rate for Housing Units Authorized in Permit-Issuing Places','authorized by permits'),
 ('STARTS','ASTARTS','Annual Rate for Housing Units Started','started'),
 ('COMPLETIONS','ACOMPLETIONS','Annual Rate for Housing Units Completed','completed')]:
    for _suffix,_dt,_label,_dt_desc in [('','TOTAL','all structure sizes','Total Units'),('_SINGLE','SINGLE','single-family','Single-family Units'),('_MULTI5','MULTI','buildings with five or more units','Units in Buildings with 5 Units or More')]:
        _sid='CENSUS_'+_stage+_suffix
        if _sid in PROFILES:continue
        _meaning=PROFILES['CENSUS_'+_stage]['meaning'] if _stage!='COMPLETIONS' else 'Completions represent finished housing supply. Census counts finished flooring or earlier occupancy; in buildings with two or more units, all units count when at least half are occupied or available for occupancy. This is different from authorizations, construction starts and home sales.'
        _scope='Five-or-more-unit structures exclude buildings with two to four units; this is not all multifamily housing.' if _dt=='MULTI' else ('Single-family classification follows Census structural criteria, including qualifying attached units; it is not a count of households.' if _dt=='SINGLE' else 'Total includes single-family and multifamily housing units, not a count of buildings.')
        PROFILES[_sid]=dict(title=f'Housing units {_verb}, {_label} (direct Census)',category_code=_cat,category_description=_desc,data_type_code=_dt,data_type_description=_dt_desc,
          definition=f'New privately owned U.S. housing units {_verb}, {_label}, reported at a seasonally adjusted annual rate.',meaning=_meaning+' '+_scope,
          category='Housing and Construction',units='Thousands of Units',methodology_url=METHOD,coverage_version='A4-1',
          structure_scope=_scope,caveat='Preliminary estimates, late reports, benchmarking and seasonal-factor updates can revise history. Observation-level revision flags and historical vintages are unavailable in this API.')
from .census_coverage import PROFILES as COVERAGE_PROFILES
PROFILES.update(COVERAGE_PROFILES)
ENDPOINTS={API.rsplit('/',1)[0]+'/'+p.lower() for p in ['RESCONST','RESSALES','VIP','MRTS','MTIS','M3']}
def endpoint(p):return API.rsplit('/',1)[0]+'/'+p.get('program','RESCONST').lower()
def allowed(base):return base==BULK or base in ENDPOINTS or base in {e+'/variables.json' for e in ENDPOINTS}
_lock=threading.Lock()
_last=0.0
_blocked=0.0


def load_key(env_file=None):
    key=os.environ.get('CENSUS_API_KEY','').strip()
    if not key and env_file is not None:
        from .io_safety import check_env_permissions
        check_env_permissions(env_file)
        try:lines=Path(env_file).read_text(encoding='utf-8-sig').splitlines()
        except OSError:raise ResearchError('Cannot read project .env for CENSUS_API_KEY.') from None
        matches=[s.split('=',1)[1].strip().strip('\"\'') for s in lines if s.strip().startswith('CENSUS_API_KEY=')]
        if len(matches)>1:raise ResearchError('Duplicate CENSUS_API_KEY entries in project .env.')
        key=matches[0] if matches else ''
    if not key:raise ResearchError('CENSUS_API_KEY is missing. Configure the activated Census key in the server environment or project .env, then retry fresh retrieval.')
    if not re.fullmatch(r'[A-Za-z0-9-]{20,100}',key):raise ResearchError('CENSUS_API_KEY format is invalid. Check the locally configured activated key.')
    return key


def api_rows(raw):
    try:
        obj=json.loads(raw)
        if not isinstance(obj,list) or not obj:raise ValueError()
        header=obj[0]
        if not isinstance(header,list) or not all(isinstance(x,str) for x in header) or len(set(header))!=len(header):raise ValueError()
        if set(header)!=set(FIELDS.split(',')+['time','us']):raise ValueError()
        if any(not isinstance(r,list) or len(r)!=len(header) for r in obj[1:]):raise ValueError()
        return [dict(zip(header,r)) for r in obj[1:]]
    except (ValueError,TypeError):
        raise ResearchError('Census returned an API error or unexpected response format. Check access/key activation and supported selection; URLs and response errors are private.') from None


def request(base,parameters,data_dir,*,key=None,transport=None,sleeper=time.sleep):
    """Allowlisted endpoints, no redirects, private errors, immutable original safe bodies."""
    global _last,_blocked
    if not allowed(base):raise ResearchError('Unsupported Census endpoint.')
    if any(k.lower() in ('key','api_key','census_api_key') for k in parameters):raise ResearchError('Credentials cannot be saved in Census request parameters.')
    params={**parameters,**({'key':key} if key else {})}
    req=urllib.request.Request(base+('?' +urllib.parse.urlencode(params) if params else ''),headers={'User-Agent':'LocalEconomicResearch/1.0','Accept':'*/*'})
    with _lock:
        if not transport and time.monotonic()<_blocked:raise ResearchError('Census requested a cooldown. Wait before fresh retrieval; saved data remain available.')
        for attempt in range(3):
            if not transport:sleeper(max(0,1.1-(time.monotonic()-_last)))
            _last=time.monotonic()
            try:
                if transport:raw=transport(req)
                else:
                    with urllib.request.build_opener(NoRedirect()).open(req,timeout=45) as response:
                        if response.status==204:raise ResearchError('No Census observations available for this period.')
                        raw=response.read(4_000_001)
                if len(raw)>4_000_000:raise ResearchError('Census response exceeds this connector limit; use a shorter selection.')
                # No response or URL containing credentials is ever persisted, even on HTTP 200.
                if key and any(s.encode() in raw for s in {key,urllib.parse.quote(key),json.dumps(key)[1:-1]}):
                    raise ResearchError('Census returned an authentication echo; no response was saved.')
                if base in ENDPOINTS:api_rows(raw)
                elif base.endswith('variables.json'):
                    if not isinstance(json.loads(raw).get('variables'),dict):raise ValueError()
                else:bulk_sections(raw,parameters.get('programCode','RESCONST'))
                break
            except urllib.error.HTTPError as exc:
                status=exc.code;retry=exc.headers.get('Retry-After','60') if exc.headers else '60';exc.close()
                if status==429:
                    try:delay=max(60,int(retry))
                    except (ValueError,TypeError):delay=60
                    _blocked=time.monotonic()+delay
                    raise ResearchError(f'Census request limit reached. Wait at least {delay} seconds before retrying.') from None
                if status<500 or attempt==2:raise ResearchError('Census HTTP request failed. Check key activation/access or retry later. Request URLs are private.') from None
            except (urllib.error.URLError,TimeoutError,OSError):
                if attempt==2:raise ResearchError('Census network request failed after three bounded attempts. Open saved data or retry later.') from None
            except ResearchError:raise
            except (ValueError,AttributeError):raise ResearchError('Census metadata response was not valid; no data accepted.') from None
            sleeper(2**attempt)
    entry=dict(request=dict(base_url=base,method='GET',parameters=parameters),retrieved_at=utc_now(),sha256=digest(raw),body_base64=base64.b64encode(raw).decode())
    immutable_write(Path(data_dir)/'raw'/entry['sha256'],raw)
    immutable_write(Path(data_dir)/'cache'/('census-'+digest(canonical(entry))+'.json'),canonical(entry))
    return entry


def decode(entry):
    raw=base64.b64decode(entry['body_base64'],validate=True)
    if digest(raw)!=entry['sha256']:raise ResearchError('Census saved response hash mismatch.')
    if datetime.fromisoformat(entry['retrieved_at']).tzinfo is None:raise ResearchError('Census retrieval timestamp requires a timezone.')
    req=entry['request']
    if not allowed(req['base_url']) or req['method']!='GET' or any(k.lower() in ('key','api_key','census_api_key') for k in req['parameters']):
        raise ResearchError('Census saved request violates endpoint or credential policy.')
    return raw


def bulk_sections(raw,program='RESCONST'):
    """Read the documented CSV sections in memory; never extract archive paths."""
    try:
        if program not in ('RESCONST','RESSALES','VIP','MRTS','MTIS','M3'):raise ValueError()
        member=program+'-mf.csv'
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if z.getinfo(member).file_size>(16_000_000 if program=='M3' else 10_000_000) or z.getinfo('/README').file_size>100_000:raise ValueError()
            text=z.read(member).decode('utf-8-sig');readme=z.read('/README').decode('utf-8-sig')
        titles=('CATEGORIES','DATA TYPES','ERROR TYPES','GEO LEVELS','TIME PERIODS','NOTES','DATA UPDATED ON','DATA')
        sections={};current=None
        for line in text.splitlines():
            if line in titles:
                if line in sections:raise ValueError()
                current=line;sections[current]=[]
            elif line.strip() and current:sections[current].append(line)
        if set(sections)!=(set(titles)-({'ERROR TYPES'} if program=='M3' else set())):raise ValueError()
        parsed={k:list(csv.DictReader(v)) for k,v in sections.items() if k not in ('NOTES','DATA UPDATED ON')}
        parsed.update(notes='\n'.join(sections['NOTES']),updated='\n'.join(sections['DATA UPDATED ON']),readme=readme)
        return parsed
    except (ValueError,KeyError,UnicodeError,zipfile.BadZipFile):raise ResearchError('Census official bulk metadata format changed; review before analysis.') from None


def validate_query(sid,start,end):
    from .native import period_index
    if sid not in PROFILES:raise ResearchError('Select a reviewed Census indicator.')
    iso_date(start);iso_date(end);period_index(start,'M')
    if start>end:raise ResearchError('Start date must be on or before end date.')
    if start<'1959-01-01' or int(end[:4])-int(start[:4])+1>10:raise ResearchError('Select dates since 1959 and at most ten inclusive calendar years.')


def parameters(sid,start,end):
    return {'get':','.join(k for k in FIELDS.split(',') if k not in ('geo_level_code','category_code','data_type_code','seasonally_adj','error_data')),'time':f'from {start[:7]} to {end[:7]}','for':'us:*','geo_level_code':'US',
            'category_code':PROFILES[sid]['category_code'],'data_type_code':PROFILES[sid].get('data_type_code','TOTAL'),'seasonally_adj':'yes','error_data':'no'}


def fetch(sid,start,end,data_dir,*,key=None,env_file=None,transport=None,sleeper=time.sleep,batch=None):
    validate_query(sid,start,end);key=key or load_key(env_file)
    options=dict(transport=transport,sleeper=sleeper)
    p=PROFILES[sid];api=endpoint(p);program=p.get('program','RESCONST')
    if batch is None:
        batch = {}
    if program not in batch:
        batch[program] = {'variables':request(api+'/variables.json',{},data_dir,**options),
                          'bulk':request(BULK,{'programCode':program},data_dir,**options)}
    metadata = batch[program]
    entry=request(api,parameters(sid,start,end),data_dir,key=key,**options)
    payload=dict(schema_version=7,provider='Census',series_id=sid,evidence_kind='live API',created_at=entry['retrieved_at'],
                 query=dict(start=start,end=end,as_of=None),profile=deepcopy(PROFILES[sid]),metadata_responses=metadata,response=entry)
    normalize(payload);return payload


def normalize(payload):
    from .transformations import period_dates
    try:
        sid=payload['series_id'];q=payload['query'];validate_query(sid,q['start'],q['end']);p=payload['profile']
        if payload['provider']!='Census' or p!=PROFILES[sid] or payload['evidence_kind'] not in ('live API','synthetic fixture'):raise ResearchError('Census identity/profile or evidence mismatch.')
        entries=payload['metadata_responses'];e=payload['response'];api=endpoint(p);program=p.get('program','RESCONST');source_url=p.get('source_url',SOURCE)
        for name,base,params in [('variables',api+'/variables.json',{}),('bulk',BULK,{'programCode':program})]:
            if entries[name]['request']!=dict(base_url=base,method='GET',parameters=params):raise ResearchError('Census metadata request mismatch.')
        variables=json.loads(decode(entries['variables']))['variables']
        if not set(FIELDS.split(',')+['time','for'])<=set(variables):raise ResearchError('Census API variable contract changed.')
        bulk=bulk_sections(decode(entries['bulk']),program)
        def one(group,key,value):
            matches=[r for r in bulk[group] if r[key]==value]
            if len(matches)!=1:raise ResearchError('Census dimension metadata missing or duplicated.')
            return matches[0]
        cat=one('CATEGORIES','cat_code',p['category_code']);dt=one('DATA TYPES','dt_code',p.get('data_type_code','TOTAL'));geo=one('GEO LEVELS','geo_code','US')
        if cat['cat_desc']!=p['category_description'] or dt['dt_desc']!=p.get('data_type_description','Total Units') or dt['dt_unit']!=p.get('unit_code','K') or geo['geo_desc']!=p.get('geography_description','United States') or not re.search(re.escape(p.get('unit_code','K'))+r'\s+'+re.escape(p['units']),bulk['readme']):raise ResearchError('Census category, units or geography metadata changed.')
        if e['request']!=dict(base_url=api,method='GET',parameters=parameters(sid,q['start'],q['end'])):raise ResearchError('Census request does not preserve the reviewed dimensions.')
        source=api_rows(decode(e));rows={}
        meta=dict(p,series_id=sid,dataset='timeseries/eits/'+program.lower(),data_type_code=p.get('data_type_code','TOTAL'),unit_code=p.get('unit_code','K'),
            geo_level_code='US',geography='United States',frequency='Monthly',frequency_short='M',seasonal_adjustment=p.get('seasonal_adjustment','Seasonally Adjusted Annual Rate'),seasonal_adjustment_short=p.get('seasonal_adjustment_short','SAAR'),annual_rate_convention=p.get('annual_rate_convention','annual rate'),
            source_agency=p.get('source_agency','U.S. Census Bureau / HUD'),retrieval_provider='Census',source_url=source_url,publication_timestamp=None,
            dimension_metadata=dict(category=cat,measure=dt,geography=geo),variable_metadata=variables,
            source_notes=bulk['notes'],bulk_updated_on=bulk['updated'],revision_flag_availability='No observation-level preliminary/revised flags or footnotes in the documented API response; unknown, not inferred from retrieval time.',
            metadata_origin='Census official RESCONST bulk codebook/README and API variables, frozen with this response. Codebook units K; annual-rate category and seasonally_adj=yes are independently selected.',
            metadata_response_sha256={k:v['sha256'] for k,v in entries.items()})
        if p.get('program'):
            meta['metadata_origin']='Census official '+program+' bulk codebook/README and API variables frozen with this response; units, category, measure, geography and adjustment independently validated.'
        for x in source:
            dims={'category_code':p['category_code'],'data_type_code':p.get('data_type_code','TOTAL'),'seasonally_adj':'yes','error_data':'no','geo_level_code':'US','program_code':program,'us':'1','time_slot_id':'0'}
            if any(x[k]!=v for k,v in dims.items()):raise ResearchError('Unexpected Census dimension combination; no mixed data accepted.')
            if not re.fullmatch(r'\d{4}-\d{2}',x['time']):raise ResearchError('Invalid Census monthly observation period.')
            day=x['time']+'-01';iso_date(day)
            if not q['start']<=day<=q['end']:raise ResearchError('Census returned an out-of-request period.')
            if x['time_slot_date']!=day+' 00:00:00.0' or x['time_slot_name']!=datetime.fromisoformat(day).strftime('%b%Y'):raise ResearchError('Census observation-period fields disagree.')
            if day in rows:raise ResearchError('Duplicate Census observation period.')
            original=x['cell_value'];missing=original is None or original in ('','NA','N/A','(NA)','(S)','(D)','(X)','N','D','S','X','-','--','---','.')
            if not missing and (not isinstance(original,str) or not re.fullmatch(r'(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?',original)):raise ResearchError('Unrecognized Census numeric value or missing marker; review preserved source response.')
            number=None if missing else Decimal(original.replace(',',''))
            if number is not None and (not number.is_finite() or not math.isfinite(float(number))):raise ResearchError('Nonfinite Census value.')
            rows[day]=dict(series_id=sid,observation_date=day,period=x['time'],value=None if missing else float(number),original_value=original,
              missing=missing,status='missing_source_value' if missing else 'ok',units=p['units'],frequency='Monthly',seasonal_adjustment=meta['seasonal_adjustment'],annual_rate_convention=meta['annual_rate_convention'],vintage_date=None,publication_timestamp=None,
              source_realtime_start=None,source_realtime_end=None,retrieved_at=e['retrieved_at'],response_sha256=e['sha256'],source_url=source_url,footnotes=[],revision_flag=None,source_fields=deepcopy(x))
        if not rows:raise ResearchError('No Census observations available for this period.')
        for day in period_dates(min(rows),max(rows),'M'):
            if day not in rows:rows[day]={**next(iter(rows.values())),'observation_date':day,'period':day[:7],'value':None,'original_value':None,'missing':True,'status':'missing_source_period','source_fields':None}
        view=payload.get('view',q);validate_query(sid,view['start'],view['end'])
        if not q['start']<=view['start']<=view['end']<=q['end']:raise ResearchError('Dates exceed this Census saved snapshot; explicitly fetch a new range.')
        selected=[rows[d] for d in sorted(rows) if view['start']<=d<=view['end']]
        if not selected or not any(r['value'] is not None for r in selected):raise ResearchError('No usable Census observations in this date range. Periods may be unavailable or unpublished.')
        return dict(schema_version=7,provider='Census',series_id=sid,evidence_kind=payload['evidence_kind'],query={**q,**view},metadata={'snapshot':meta},observations=selected,selected_vintages=[],available_vintages=[],methods=dict(
          level=('Unchanged Census cell_value in '+p['units']+', monthly, '+meta['seasonal_adjustment']+'. No rescaling or local calculation.') if p.get('program') else 'Unchanged Census cell_value, thousands of units, monthly SAAR. No rescaling, growth or frequency conversion.',
          vintages=('Current revised Census observations saved as a retrieval snapshot. No historical-vintage/as-of parameter or vintage-date list in the documented '+program+' API.') if p.get('program') else 'Current revised Census observations saved as a retrieval snapshot. No historical-vintage/as-of parameter or vintage-date list in the documented NRC API.',
          revisions=p['caveat'],metadata=meta['metadata_origin'],missingness='Explicit missing/suppressed codes and omitted interior months remain null with original text retained. Unknown tokens fail validation; no leading/trailing unpublished months fabricated.',
          publication='Observation month, bulk update text and retrieval UTC are distinct. Publication timestamp and observation revision flag remain unknown; bulk metadata and API are separate requests, not an atomic vintage.',
          dimensions=(p['category_code']+'; '+p['data_type_code']+'; '+p.get('unit_code','K')+' from codebook; US/us:1; seasonally_adj=yes; error_data=no; time_slot_id=0. Every returned row must match.') if p.get('coverage_version') else 'APERMITS or ASTARTS; TOTAL; K from codebook; US/us:1; seasonally_adj=yes; error_data=no; time_slot_id=0. Every returned row must match.'))
    except ResearchError:raise
    except (KeyError,ValueError,TypeError,InvalidOperation,IndexError,AttributeError):raise ResearchError('Census snapshot failed identity, dimension, calendar, metadata or value validation.') from None
