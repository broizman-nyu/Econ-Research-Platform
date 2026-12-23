"""Configurable comparisons from completed immutable selections."""
from copy import deepcopy
from datetime import date
import html

from .comparison import COLORS
from .fred import ResearchError
from .series_math import convert_frequency, transform_rows, measurement_metadata, frequency_code, FREQUENCIES
import json
from .resources_path import RESOURCE_ROOT
from pathlib import Path


def configured_comparison(results, options, common_frequency='native', partial_periods=False):
    if not isinstance(options,list) or any(not isinstance(o,dict) for o in options) or not 1 <= len(results) <= 6 or len(options)!=len(results):
        raise ResearchError('Choose one to six indicators and independent options for each.')
    if not isinstance(partial_periods,bool):raise ResearchError('Partial-period selection must be true or false.')
    if len({r['series_id'] for r in results}) != len(results): raise ResearchError('Choose each indicator once.')
    series=[]; dates=set(); lookups={}
    registry={r['identifier']:r for r in json.loads((RESOURCE_ROOT/'metadata/SERIES_REGISTRY.json').read_bytes())['records']}
    for result, option in zip(results, options):
        if result.get('calculation','level')!='level':
            raise ResearchError('Start with Original level; conversion must precede transformation.')
        meta={**registry.get(result['series_id'],{}),**result.get('details',{}).get('metadata',{}),**{k:result[k] for k in ('units','frequency','annual_rate_convention') if k in result}}
        # Registry owns reviewed economic classification. Older snapshots may have
        # no classification, or a conservative unit-only "unknown" fallback.
        for field in ('indicator_type','default_aggregation_method','already_percentage_change','observation_calendar'):
            if field in registry.get(result['series_id'],{}):meta[field]=registry[result['series_id']][field]
        meta.update({k:result[k] for k in ('indicator_type','default_aggregation_method','already_percentage_change') if k in result})
        meta['identifier'] = result['series_id']
        source=frequency_code(result['frequency'])
        requested=option.get('source_frequency',source)
        if frequency_code(requested)!=source:
            raise ResearchError('Source frequency differs from this saved selection. Retrieve or reopen the requested native frequency first.')
        target=source if common_frequency=='native' else frequency_code(common_frequency)
        rows=convert_frequency(result['rows'],source,target,option.get('aggregation','automatic'),metadata=meta,partial_periods=partial_periods)
        transformation=option.get('transformation','level')
        rows,units=transform_rows(rows,target,transformation,metadata=meta,window=option.get('window',3),base_period=option.get('base_period'))
        # Display scaling is explicit and dimensional; arbitrary relabeling is rejected.
        display=option.get('display_units','original')
        factor=1
        if display!='original':
            if transformation not in ('level','change','rolling_average','rolling_std'):
                raise ResearchError('Display scaling applies only to dimensional levels and differences.')
            if display=='billions' and units.startswith('Millions'): units=units.replace('Millions','Billions',1);factor=.001
            elif display=='millions' and units.startswith('Billions'): units=units.replace('Billions','Millions',1);factor=1000
            else: raise ResearchError('The requested display units are incompatible with this series.')
        for row in rows:
            if row['value'] is not None: row['value']*=factor
        axis=option.get('axis','primary')
        if axis not in ('primary','secondary'): raise ResearchError('Choose primary or secondary Y-axis.')
        if any(s['axis']==axis and s['units']!=units for s in series):
            raise ResearchError('Series sharing a Y-axis must have matching display units. Use the secondary axis or compatible transformations.')
        sid=result['series_id'];lookups[sid]={r['observation_date']:r for r in rows};dates.update(lookups[sid])
        series.append({**{k:v for k,v in result.items() if k not in ('rows','svg','learning','downloads','details')},
                       **measurement_metadata(meta),'source_frequency':FREQUENCIES[source],'frequency':FREQUENCIES[target],
                       'display_frequency':FREQUENCIES[target],'transformation':transformation,'units':units,'transformed_units':units,
                       'axis':axis,'aggregation':rows[0].get('aggregation_method','native') if rows else 'native','options':deepcopy(option),
                       'snapshot_id':result['details']['snapshot_id'],'color':COLORS[len(series)]})
        if transformation in ('pct_change','mom_pct','qoq_pct','yoy_pct','mom_annualized_pct','qoq_annualized_pct','pp_change','bp_change','index','log'):
            convention=('annualized monthly growth' if transformation=='mom_annualized_pct' else 'annualized quarterly growth' if transformation=='qoq_annualized_pct' else 'not annualized')
            series[-1].update(input_annualization_status=series[-1]['annualization_status'],annualization_status=convention,annual_rate_convention=convention)
    rows=[]
    for day in sorted(dates):
        rows.append(dict(observation_date=day, values={s['series_id']:lookups[s['series_id']].get(day,{}).get('value') for s in series},
                         statuses={s['series_id']:lookups[s['series_id']].get(day,{}).get('status','no observation for this period') for s in series},
                         preliminary={s['series_id']:lookups[s['series_id']].get(day,{}).get('preliminary',False) for s in series},
                         present=[s['series_id'] for s in series if day in lookups[s['series_id']]]))
    if not any(v is not None for r in rows for v in r['values'].values()): raise ResearchError('No usable observations after conversion and transformation.')
    native={r['series_id']:{row['observation_date']:row['value'] for row in r['rows']} for r in results}
    native_dates=sorted({day for values in native.values() for day in values})
    return dict(title='Frequency and transformation comparison',comparison_kind='frequency',view='configured',
                units='Per-series units and selected axes',series=series,rows=rows,common_frequency=common_frequency,
                native_units='Per-series original units',native_rows=[dict(observation_date=day,values={sid:values.get(day) for sid,values in native.items()}) for day in native_dates],
                partial_periods=partial_periods,note='Calendar conversion precedes transformation. Incomplete periods stay missing unless explicitly enabled and marked preliminary. Rolling standard deviation uses n−1. No interpolation. Source snapshots and vintages are preserved.')


def configured_svg(data):
    rows,series=data['rows'],data['series']; first=date.fromisoformat(rows[0]['observation_date']).toordinal();last=date.fromisoformat(rows[-1]['observation_date']).toordinal()
    out=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 650" role="img" aria-label="Frequency comparison"><rect width="1200" height="650" fill="white"/><g font-family="Arial" fill="#172536">']
    def label(x,y,text,size=14,color='#172536'): out.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}">{html.escape(str(text))}</text>')
    label(30,32,data['title'],22); label(30,58,'Common frequency: '+data['common_frequency']+' | conversion before transformation')
    scales={}
    for axis in ('primary','secondary'):
        members=[s for s in series if s['axis']==axis]
        values=[r['values'][s['series_id']] for r in rows for s in members if r['values'][s['series_id']] is not None]
        if not values: continue
        lo,hi=min(values),max(values);pad=max((hi-lo)*.1,abs(hi)*.005,.01);lo-=pad;hi+=pad
        scales[axis]=(lo,hi)
        if lo < 0 < hi and axis == "primary":
            zero = 440 + lo / (hi-lo)*320
            out.append(f'<line x1="108" x2="1085" y1="{zero}" y2="{zero}" stroke="#718394"/>')
        label(15 if axis=='primary' else 850,82,axis+': '+members[0]['units'])
        for i in range(5):
            value=lo+(hi-lo)*i/4;y=440-i*320/4
            label(8 if axis=='primary' else 1092,y+4,f'{value:,.3f}',12)
            if axis=='primary':out.append(f'<line x1="108" x2="1085" y1="{y}" y2="{y}" stroke="#e4e8ed"/>')
    for n,s in enumerate(series):
        if s['axis'] not in scales: continue
        lo,hi=scales[s['axis']];segment=[]
        def flush():
            if segment: out.append(f'<polyline points="{" ".join(segment)}" stroke="{s["color"]}" stroke-width="2.5" fill="none"/>');segment.clear()
        for r in rows:
            if s['series_id'] not in r['present']:
                if data["common_frequency"] != "native":
                    flush()
                continue
            value=r['values'][s['series_id']]
            if value is None: flush();continue
            x=108+(date.fromisoformat(r['observation_date']).toordinal()-first)/max(last-first,1)*977;y=440-(value-lo)/(hi-lo)*320
            segment.append(f'{x:.2f},{y:.2f}')
            preliminary=r['preliminary'][s['series_id']]
            title=f'{s["series_id"]} {r["observation_date"]}: {value} {s["units"]}; {r["statuses"][s["series_id"]]}'
            out.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{5 if preliminary else 3}" fill="{"white" if preliminary else s["color"]}" stroke="{s["color"]}"><title>{html.escape(title)}</title></circle>')
        flush()
        out.append(f'<line x1="108" x2="123" y1="{490+n*23}" y2="{490+n*23}" stroke="{s["color"]}" stroke-width="3"/>')
        transform = s["transformation"].replace("_", " ")
        label(130, 495+n*23, f'{s["series_id"]} · {transform} · {s["units"]} · {s["axis"]}', 15, s["color"])
    for i in range(6):
        if first == last and i:
            break
        tick = date.fromordinal(first + round((last-first) * i / 5))
        label(88+i*195, 468, tick.isoformat()[:7] if last-first > 365 else tick.isoformat(), 13)
    if len(scales) > 1:
        label(375,82,"Independent axes · compare timing, not heights",14)
    out.append('</g></svg>');return '\n'.join(out)
