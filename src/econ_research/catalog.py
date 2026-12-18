"""Extensible discovery inventory; connector allowlists, not catalog membership, enable analysis."""
import json
from pathlib import Path
from .native import PROFILES as FRED
from .bls import PROFILES as BLS
from .bea import PROFILES as BEA
from .census import PROFILES as CENSUS
from .nyfed import PROFILES as NYFED
from .learning import series_definition
from .transformations import definitions


def indicators():
    root=Path(__file__).resolve().parents[2]
    registry={r['identifier']:r for r in json.loads((root/'metadata/SERIES_REGISTRY.json').read_bytes())['records']}
    entries=json.loads((root/'metadata/INDICATOR_CATALOG.json').read_bytes())['entries']
    result=[]
    for entry in entries:
        sid,provider=entry['id'],entry['provider']
        supported=(provider=='FRED' and sid in FRED) or (provider=='BLS' and sid in BLS) or (provider=='BEA' and sid in BEA) or (provider=='Census' and sid in CENSUS) or (provider=='NY Fed' and sid in NYFED)
        row={**entry,'analysis_supported':supported,'calculations':[dict(id='level',label='Original level')] if supported else []}
        if provider=='FRED' and sid in FRED:
            profile=FRED[sid]
            row.update(series_definition(sid),name=profile.get('display_name',profile['title']),units=profile.get('units',registry.get(sid,{}).get('units')),frequency=profile['frequency'],
                       seasonal_adjustment=profile['seasonal_adjustment'],methodology_url='https://fred.stlouisfed.org/series/'+sid)
            if profile.get('suggested_start'):row['suggested_start']=profile['suggested_start']
            if profile.get('default_start'):row['default_start']=profile['default_start']
            if profile.get('default_calculation'):row['default_calculation']=profile['default_calculation']
            if profile.get('minimum_reviewed_date'):row['minimum_reviewed_date']=profile['minimum_reviewed_date']
            if profile.get('display_label'):row['calculations'][0]['label']=profile['display_label']
            row['calculations'] += [dict(id=k,label=v['label']) for k,v in definitions(sid).items()]
        elif provider=='BLS' and sid in BLS:
            profile=BLS[sid]
            row.update(name=profile['title'],definition=profile['definition'],category=profile.get('category','Labor'),units=profile['units'],
                       frequency='Monthly',seasonal_adjustment=profile.get('seasonal_adjustment','Seasonally Adjusted'),methodology_url=profile['methodology_url'])
        elif provider=='BEA' and sid in BEA:
            profile=BEA[sid]
            row.update(source_id='NIPA/'+profile.get('table_name','T10106')+'/'+profile['line']+'/'+profile['series_code'],aliases=[profile['series_code'],profile.get('table_name','T10106'),'NIPA'])
            row.update(name=profile['title'],definition=profile['definition'],category=profile['category'],units=profile['units'],
                       frequency=profile.get('frequency','Quarterly'),seasonal_adjustment=profile.get('seasonal_adjustment','Seasonally Adjusted Annual Rate'),methodology_url=profile['methodology_url'])
        elif provider=='Census' and sid in CENSUS:
            profile=CENSUS[sid]
            row.update(source_id=profile.get('program','RESCONST').lower()+'/'+profile['category_code']+'/'+profile.get('data_type_code','TOTAL')+'/US/'+profile.get('seasonal_adjustment_short','SAAR'),aliases=[profile['category_code'],profile.get('data_type_code','TOTAL'),profile.get('program','RESCONST').lower(),profile['category']])
            row.update(name=profile['title'],definition=profile['definition'],category=profile['category'],units=profile['units'],
                       frequency='Monthly',seasonal_adjustment=profile.get('seasonal_adjustment','Seasonally Adjusted Annual Rate'),methodology_url=profile['methodology_url'])
        elif provider=='NY Fed' and sid in NYFED:
            profile=NYFED[sid]
            row.update(name=profile['title'],definition=profile['definition'],category=profile['category'],units=profile['units'],
                       frequency=profile['frequency'],seasonal_adjustment=profile['seasonal_adjustment'],methodology_url=profile['methodology_url'])
        if supported and provider=='BEA' and BEA[sid].get('measure_kind')=='source-published calculation':
            row['calculations']=[dict(id='level',label='Source-published calculation')]
        if supported:
            row.setdefault('source_id',sid)
            for field in ('native_frequency','supported_api_frequencies','display_frequency','original_units','transformed_units','annualization_status','indicator_type','default_aggregation_method','already_percentage_change','source_table','source_series_identifier','observation_calendar'):
                if field in registry.get(sid,{}):row[field]=registry[sid][field]
            row['source_agency']=profile.get('source_agency',{'BLS':'U.S. Bureau of Labor Statistics','BEA':'U.S. Bureau of Economic Analysis','Census':'U.S. Census Bureau / HUD'}.get(provider,registry.get(sid,{}).get('source_agency','')))
        row['category']={'Inflation':'Inflation and prices','Housing and construction':'Housing and Construction'}.get(row['category'],row['category'])
        if entry.get('concept_group'):
            row['aliases']=list(dict.fromkeys(row.get('aliases',[])+[entry['concept_group']]))
        row['capability']='Retrieval and analysis supported' if supported else entry.get('support_note','Catalog only - retrieval and analysis not implemented')
        result.append(row)
    if len({r['id'] for r in result})!=len(result):raise ValueError('Duplicate catalog identity')
    # Keep related provider variants adjacent, preserving the first group position.
    grouped=[];seen=set()
    for row in result:
        key=row.get("concept_group",row["id"])
        if key in seen:continue
        seen.add(key);grouped.extend(x for x in result if x.get("concept_group",x["id"])==key)
    return grouped
