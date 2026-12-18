"""Reviewed New York Fed Household Debt and Credit workbook columns.

The saved source workbook is the replay authority. Page 12 is a balance-based
90+ day delinquency share, not a transition into delinquency.
"""
from __future__ import annotations

import base64
from copy import deepcopy
from datetime import datetime
from io import BytesIO
from pathlib import Path
import re
import urllib.request
import urllib.error
import time

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from .fred import ResearchError, digest, immutable_write, iso_date, utc_now, NoRedirect
from .transformations import period_dates

URL = 'https://www.newyorkfed.org/medialibrary/interactives/householdcredit/data/xls/hhd_c_report_2026q2.xlsx'
TERMS = 'https://www.newyorkfed.org/privacy/termsofuse'
SHEETS = {
    'BALANCE': ('Page 3 Data', 'Total Debt Balance and Its Composition', 'Trillions of $'),
    'DELINQUENT90': ('Page 12 Data', 'Percent of Balance 90+ Days Delinquent by Loan Type', 'Percent'),
}
COLUMNS = {
    'MORTGAGE': (2, 'Mortgage', 'MORTGAGE'), 'HELOC': (3, 'HE Revolving', 'HELOC'),
    'AUTO': (4, 'Auto Loan', 'AUTO'), 'CARD': (5, 'Credit Card', 'CC'),
    'STUDENT': (6, 'Student Loan', 'STUDENT LOAN'),
    'OTHER': (7, 'Other', 'OTHER'), 'TOTAL': (8, 'Total', 'ALL'),
}
PROFILES = {}
for kind, (sheet, title, units) in SHEETS.items():
    for name, (col, balance_header, delinquency_header) in COLUMNS.items():
        sid = f'NYFED_HHDC_{name}_{kind}'
        label = {'CARD':'Credit card', 'HELOC':'Home equity revolving credit', 'TOTAL':'All debt'}.get(name, name.title())
        PROFILES[sid] = dict(title=f'{label} '+('balance' if kind=='BALANCE' else 'balance 90+ days delinquent'),
            definition=(f'{label} outstanding balance, part of New York Fed Consumer Credit Panel / Equifax total debt.' if kind=='BALANCE' else
                        f'Percentage of outstanding {label.lower()} balance 90 or more days delinquent; a stock share, not a flow into delinquency.'),
            units=units, frequency='Quarterly', seasonal_adjustment='Not Seasonally Adjusted',
            annual_rate_convention='not annualized', source_agency='New York Fed Consumer Credit Panel / Equifax',
            source_url=URL, methodology_url='https://www.newyorkfed.org/microeconomics/hhdc.html',
            category='Household debt', meaning='The source-published loan balance or delinquent balance share.',
            caveat='Consumer Credit Panel / Equifax credit-report population and definitions; source estimates can be revised. The report workbook is a retrieval snapshot, not a historical vintage.',
            assumptions=['Quarterly source values, unchanged. No seasonal adjustment, imputation, summation or local percentage calculation.',
                         'New York Fed Consumer Credit Panel / Equifax. Source attribution is required for copied or modified content.'],
            coverage_version='consumer-exhibit-1', sheet=sheet, sheet_title=title, column=col,
            column_header=balance_header if kind=='BALANCE' else delinquency_header,
            concept_group='nyfed_debt_balance' if kind=='BALANCE' else 'nyfed_90plus_delinquency',
            population='Consumers with U.S. credit reports in the New York Fed Consumer Credit Panel / Equifax',
            group_scheme='Debt type', group_label=label, group_reference='New York Fed Household Debt and Credit',
            dataset='Household Debt and Credit', terms_url=TERMS)


def validate_query(sid, start, end):
    if sid not in PROFILES: raise ResearchError('Unsupported New York Fed workbook column')
    iso_date(start); iso_date(end)
    if start > end or not re.fullmatch(r'\d{4}-(01|04|07|10)-01', start):
        raise ResearchError('Use an ordered quarterly range beginning at a quarter start')


def fetch(sid, start, end, data_dir: Path, *, transport=None):
    validate_query(sid,start,end)
    request=urllib.request.Request(URL,headers={'User-Agent':'MacroResearchApp/1.0'})
    for attempt in range(3):
        try:
            if transport is None:
                with urllib.request.build_opener(NoRedirect()).open(request,timeout=40) as response:
                    raw=response.read(8_000_001)
            else: raw=transport(request)
            break
        except urllib.error.HTTPError as exc:
            retry=exc.code==429 or exc.code>=500
            exc.close()
            if not retry or attempt==2:raise ResearchError('New York Fed workbook HTTP request failed') from None
        except (urllib.error.URLError,TimeoutError,OSError):
            if attempt==2:raise ResearchError('New York Fed workbook network request failed after three attempts') from None
        time.sleep(2**attempt)
    if not isinstance(raw,bytes) or len(raw)>8_000_000:raise ResearchError('New York Fed source workbook exceeds supported size')
    stamp=utc_now();sha=digest(raw)
    payload=dict(schema_version=8,provider='NY Fed',series_id=sid,evidence_kind='live API',created_at=stamp,
        query=dict(start=start,end=end,as_of=None),profile=deepcopy(PROFILES[sid]),
        response=dict(request=dict(base_url=URL,method='GET',parameters={}),retrieved_at=stamp,
                      sha256=sha,body_base64=base64.b64encode(raw).decode()))
    normalize(payload)
    immutable_write(data_dir/'raw'/f'{sha}.xlsx',raw)
    return payload


def normalize(payload):
    try:
        sid=payload['series_id'];q=payload['query'];validate_query(sid,q['start'],q['end'])
        p=PROFILES[sid];e=payload['response']
        if payload['provider']!='NY Fed' or payload['profile']!=p or e['request']!=dict(base_url=URL,method='GET',parameters={}):
            raise ResearchError('New York Fed saved source/profile mismatch')
        raw=base64.b64decode(e['body_base64'],validate=True)
        if digest(raw)!=e['sha256'] or len(raw)>8_000_000:raise ResearchError('New York Fed source hash mismatch')
        if datetime.fromisoformat(e['retrieved_at']).tzinfo is None:raise ResearchError('Retrieval time needs timezone')
        book=load_workbook(BytesIO(raw),read_only=True,data_only=True)
        sheet=book[p['sheet']]
        if str(sheet['A1'].value).strip()!=p['sheet_title'] or sheet['A2'].value!=SHEETS['BALANCE' if sid.endswith('BALANCE') else 'DELINQUENT90'][2]:
            raise ResearchError('New York Fed source sheet title or units changed')
        if sheet.cell(4,p['column']).value!=p['column_header']:
            raise ResearchError('New York Fed debt-type column changed')
        rows={}
        for row in sheet.iter_rows(min_row=5,values_only=True):
            period=row[0]
            if period is None:break
            if not isinstance(period,str) or not re.fullmatch(r'\d{2}:Q[1-4]',period):raise ResearchError('Unexpected New York Fed period')
            year=2000+int(period[:2]);month=1+3*(int(period[-1])-1);day=f'{year}-{month:02d}-01'
            if day in rows:raise ResearchError('Duplicate New York Fed quarter')
            original=row[p['column']-1]
            if original is not None and (not isinstance(original,(int,float)) or isinstance(original,bool) or original<0 or
                                         (p['units']=='Percent' and original>100)):
                raise ResearchError('Invalid New York Fed numeric cell')
            rows[day]=dict(series_id=sid,observation_date=day,period=f'{year}Q{period[-1]}',
                value=None if original is None else float(original),original_value=None if original is None else str(original),
                missing=original is None,status='missing_source_value' if original is None else 'ok',
                units=p['units'],frequency='Quarterly',seasonal_adjustment=p['seasonal_adjustment'],
                annual_rate_convention=p['annual_rate_convention'],vintage_date=None,publication_timestamp=None,
                source_realtime_start=None,source_realtime_end=None,retrieved_at=e['retrieved_at'],
                response_sha256=e['sha256'],source_url=URL,footnotes=[],source_fields=dict(sheet=p['sheet'],cell=f'{get_column_letter(p["column"])}{5+len(rows)}',source_period=period))
        if not rows:raise ResearchError('New York Fed workbook has no observations')
        for day in period_dates(min(rows),max(rows),'Q'):
            if day not in rows:rows[day]={**next(iter(rows.values())),'observation_date':day,'period':day[:4]+'Q'+str((int(day[5:7])-1)//3+1),'value':None,'original_value':None,'missing':True,'status':'missing_source_period','source_fields':None}
        view=payload.get('view',q);validate_query(sid,view['start'],view['end'])
        if not q['start']<=view['start']<=view['end']<=q['end']:raise ResearchError('Dates exceed saved workbook range')
        selected=[rows[d] for d in sorted(rows) if view['start']<=d<=view['end']]
        if not selected or not any(r['value'] is not None for r in selected):raise ResearchError('No usable New York Fed values in selected range')
        meta={**p,'series_id':sid,'frequency_short':'Q','seasonal_adjustment_short':'NSA',
              'retrieval_provider':'NY Fed','metadata_origin':'Reviewed New York Fed HHDC report workbook sheet, header, units and debt-type column; source bytes preserved.',
              'metadata_response_sha256':e['sha256'],'publication_timestamp':None,'geography':'United States'}
        return dict(schema_version=8,provider='NY Fed',series_id=sid,evidence_kind=payload['evidence_kind'],
            query={**q,**view},metadata={'snapshot':meta},observations=selected,selected_vintages=[],available_vintages=[],
            methods=dict(level='Unchanged workbook cell; no calculation.',vintages='Current report workbook saved as a retrieval snapshot; no historical vintage selector.',
                metadata=meta['metadata_origin'],missingness='Blank and omitted quarters remain null; no interpolation.',
                revisions=p['caveat'],publication='Quarter and retrieval time are distinct; exact source publication time unknown.',
                attribution='New York Fed Consumer Credit Panel / Equifax. Modifications and source must be identified.'))
    except ResearchError:raise
    except (KeyError,ValueError,TypeError,IndexError,AttributeError,EOFError):
        raise ResearchError('New York Fed workbook failed identity, date, value or metadata validation') from None
