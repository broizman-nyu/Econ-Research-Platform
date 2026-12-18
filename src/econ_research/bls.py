"""BLS v1 native monthly observations; retrieval snapshots are not historical vintages."""
from copy import deepcopy
from datetime import datetime
from decimal import Decimal, InvalidOperation
import base64
import calendar
import json
import math
from pathlib import Path
import re
import time
import urllib.request
import urllib.error

from .fred import ResearchError, canonical, digest, immutable_write, iso_date, utc_now, NoRedirect
from .transformations import period_dates

API = 'https://api.bls.gov/publicAPI/v1/timeseries/data/'
PROFILES = {
 'LNS14000000': dict(title='Unemployment rate (BLS)', units='Percent', dataset='Current Population Survey',
  definition='Unemployed people as a percentage of the civilian labor force age 16 and older (U-3). People outside the labor force are excluded.',
  methodology_url='https://www.bls.gov/cps/definitions.htm',
  meaning='A higher rate means a larger share of the labor force is unemployed. It is a percentage level, not a percentage-point change. The survey estimate alone does not establish statistical significance.',
  caveat='Population controls and seasonal factors can revise comparisons. This is the source counterpart of FRED UNRATE, not independent corroborating evidence.'),
 'CES0000000001': dict(title='Total nonfarm payroll employment (BLS)', units='Thousands of persons', dataset='Current Employment Statistics',
  definition='All employees on nonfarm payrolls in the United States, seasonally adjusted. Establishment payroll jobs are counted; a person with multiple jobs can be counted more than once.',
  methodology_url='https://www.bls.gov/ces/',
  meaning='The level measures payroll employment in thousands. It is not the monthly job gain, not household-survey employment and not a count of unique employed people.',
  caveat='Recent estimates may be preliminary and revised; annual benchmarking and seasonal-factor updates can revise history. Footnotes are retained. No payroll-growth calculation is enabled.'),
}


from .bls_coverage import PROFILES as COVERAGE_PROFILES
PROFILES.update(COVERAGE_PROFILES)
from .bls_consumer import PROFILES as CONSUMER_PROFILES
PROFILES.update(CONSUMER_PROFILES)

def validate_query(sid, start, end):
    if sid not in PROFILES:
        raise ResearchError('Unsupported BLS series; select a reviewed indicator')
    iso_date(start); iso_date(end)
    if start > end or not start.endswith('-01'):
        raise ResearchError('Use an ordered date range starting on the first day of a month')
    if int(end[:4])-int(start[:4])+1 > 10:
        raise ResearchError('BLS unregistered API requests are limited to ten calendar years')


def fetch(sid, start, end, data_dir: Path, *, transport=None, sleeper=time.sleep):
    validate_query(sid,start,end)
    parameters=dict(seriesid=[sid],startyear=start[:4],endyear=end[:4])
    request=urllib.request.Request(API,data=canonical(parameters),headers={'Content-Type':'application/json'})
    opener=urllib.request.build_opener(NoRedirect())
    for attempt in range(3):
        try:
            if transport:
                raw=transport(request)
            else:
                with opener.open(request,timeout=30) as response:
                    raw=response.read(8_000_001)
            if len(raw)>8_000_000: raise ResearchError('BLS response exceeds the supported size')
            break
        except urllib.error.HTTPError as exc:
            retry=exc.code==429 or exc.code>=500
            exc.close()
            if not retry or attempt==2: raise ResearchError('BLS HTTP request failed; try again later') from None
        except (urllib.error.URLError,TimeoutError,OSError):
            if attempt==2: raise ResearchError('BLS network request failed after three bounded attempts') from None
        sleeper(2**attempt)
    stamp=utc_now()
    entry=dict(request=dict(base_url=API,method='POST',parameters=parameters),retrieved_at=stamp,
               sha256=digest(raw),body_base64=base64.b64encode(raw).decode())
    payload=dict(schema_version=5,provider='BLS',series_id=sid,evidence_kind='live API',created_at=stamp,
                 query=dict(start=start,end=end,as_of=None),profile=deepcopy(PROFILES[sid]),response=entry)
    normalize(payload)
    immutable_write(data_dir/'raw'/f"{entry['sha256']}.json",raw)
    immutable_write(data_dir/'cache'/f"bls-{digest(canonical(entry))}.json",canonical(entry))
    return payload


def normalize(payload):
    """Pure parsing/replay; metadata is a frozen official-page review, not invented API fields."""
    try:
        sid=payload['series_id'];query=payload['query'];validate_query(sid,query['start'],query['end'])
        if payload['provider']!='BLS' or payload['profile']!=PROFILES[sid]:
            raise ResearchError('BLS profile/version mismatch')
        e=payload['response'];raw=base64.b64decode(e['body_base64'],validate=True)
        if digest(raw)!=e['sha256']:raise ResearchError('BLS raw response hash mismatch')
        if datetime.fromisoformat(e['retrieved_at']).tzinfo is None:raise ResearchError('BLS retrieval time needs timezone')
        expected=dict(base_url=API,method='POST',parameters=dict(seriesid=[sid],startyear=query['start'][:4],endyear=query['end'][:4]))
        if e['request']!=expected:raise ResearchError('BLS saved request mismatch')
        obj=json.loads(raw)
        messages=obj.get('message',[])
        allowed=['Unable to get Catalog Data for series '+sid] if sid in COVERAGE_PROFILES and sid.startswith('JTS') else []
        if obj.get('status')!='REQUEST_SUCCEEDED' or not isinstance(messages,list) or any(m not in allowed for m in messages):
            raise ResearchError('BLS returned an error or warning; no incomplete result is accepted')
        results=obj['Results'];results=results[0] if isinstance(results,list) and len(results)==1 else results
        series=results['series']
        if len(series)!=1 or series[0]['seriesID']!=sid:raise ResearchError('BLS returned a different series')
        profile=payload['profile']
        meta=dict(profile,series_id=sid,frequency='Monthly',frequency_short='M',seasonal_adjustment=profile.get('seasonal_adjustment','Seasonally Adjusted'),
                  seasonal_adjustment_short=profile.get('seasonal_adjustment_short','SA'),annual_rate_convention='not annualized',geography=profile.get('geography','United States'),
                  source_agency='U.S. Bureau of Labor Statistics',retrieval_provider='BLS',
                  source_url='https://data.bls.gov/timeseries/'+sid,publication_timestamp=None,
                  metadata_origin='Official BLS series page and methodology review, 2026-09-11; v1 API does not supply units/adjustment metadata',
                  metadata_response_sha256=None)
        if profile.get('coverage_version'):
            meta['metadata_origin']='Official BLS/FRED source identity, units and methodology review, 2026-09-13; BLS v1 has no units/adjustment catalog. Review URL and date are frozen; API data identity is checked.'
            meta['api_messages']=messages
        rows={};excluded=[]
        for source in series[0]['data']:
            period=source['period'];year=source['year']
            if not re.fullmatch(r'\d{4}',year):raise ResearchError('Invalid BLS year')
            if period=='M13':excluded.append(source);continue
            if not re.fullmatch(r'M(0[1-9]|1[0-2])',period):raise ResearchError('Unexpected nonmonthly BLS period')
            month=int(period[1:]);day=f'{year}-{month:02d}-01';iso_date(day)
            if not query['start'][:4]<=year<=query['end'][:4]:raise ResearchError('BLS returned an out-of-request year')
            if source.get('periodName')!=calendar.month_name[month]:raise ResearchError('BLS month label mismatch')
            if day in rows:raise ResearchError('Duplicate BLS observation period')
            original=source['value']
            if not isinstance(original,str):raise ResearchError('BLS source value must be a string')
            missing=original in ('-','--','.', '(NA)','NA','')
            if profile.get('coverage_version') and not missing and not re.fullmatch(r'(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?',original):raise ResearchError('Invalid BLS numeric format')
            numeric=None if missing else Decimal(original.replace(',',''))
            if numeric is not None and (not numeric.is_finite() or not math.isfinite(float(numeric)) or numeric<0 or ((sid=='LNS14000000' or (profile.get('coverage_version') and profile['units']=='Percent')) and numeric>100)):
                raise ResearchError('Invalid BLS native value')
            rows[day]=dict(series_id=sid,observation_date=day,period=day[:7],value=float(numeric) if numeric is not None else None,
                 original_value=original,missing=missing,status='missing_source_value' if missing else 'ok',
                 units=meta['units'],frequency='Monthly',seasonal_adjustment=meta['seasonal_adjustment'],
                 annual_rate_convention='not annualized',vintage_date=None,publication_timestamp=None,
                 source_realtime_start=None,source_realtime_end=None,retrieved_at=e['retrieved_at'],
                 response_sha256=e['sha256'],source_url=meta['source_url'],footnotes=source.get('footnotes',[]))
        if not rows:raise ResearchError('BLS returned no monthly observations')
        # Omitted interior months are explicit null rows, not silently bridged or invented source values.
        for day in period_dates(min(rows),max(rows),'M'):
            if day not in rows:
                exemplar=next(iter(rows.values()))
                rows[day]={**exemplar,'observation_date':day,'period':day[:7],'original_value':None,
                           'value':None,'missing':True,'status':'missing_source_period','footnotes':[]}
        view=payload.get('view',query)
        if not query['start']<=view['start']<=view['end']<=query['end']:
            raise ResearchError('Dates exceed the BLS saved snapshot; no online fallback')
        validate_query(sid,view['start'],view['end'])
        selected=[rows[d] for d in sorted(rows) if view['start']<=d<=view['end']]
        if not selected or not any(x['value'] is not None for x in selected):raise ResearchError('No usable BLS observations in selected range')
        return dict(schema_version=5,provider='BLS',series_id=sid,evidence_kind=payload['evidence_kind'],
                    query={**query,**view},metadata={'snapshot':meta},observations=selected,selected_vintages=[],available_vintages=[],
                    excluded_annual_averages=excluded,methods=dict(level='Unchanged native source levels; no transformations.',
                      vintages='BLS v1 provides current revised observations, not an ALFRED-style historical-vintage selector. Saved runs preserve retrieval snapshots only.',
                      metadata=meta['metadata_origin'],missingness='Missing markers and omitted interior months remain null; annual averages M13 are excluded and retained separately.',
                      revisions=profile['caveat'],publication='Publication and vintage dates are unknown/null. Retrieval time is not a vintage.'))
    except ResearchError:
        raise
    except (KeyError,TypeError,ValueError,InvalidOperation,IndexError):
        raise ResearchError('BLS response or snapshot failed identity, calendar, value or metadata validation') from None
