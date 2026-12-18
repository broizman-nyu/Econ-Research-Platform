"""Reusable transformed chart and table exports. Source arrays are never modified."""
import csv
import html
import textwrap
from datetime import date
from pathlib import Path

from .fred import canonical
from .io_safety import atomic_write_bytes, atomic_write_text
from .transformations import chart_rows


def preview_svg(data: dict, selection: str | None = None, vintage: str | None = None) -> str:
    selection=selection or data['analysis']['preview']
    vintage=vintage or data['selected_vintages'][-1]
    rows=chart_rows(data,vintage)
    meta=data['metadata'][vintage]
    is_level=selection=='level'
    spec=None if is_level else data['analysis']['definitions'][selection]
    units=meta['units'] if is_level else spec['units']
    label='Native source level; no transformation' if is_level else spec['label']
    formula='No transformation' if is_level else f"{spec['formula']}; lag = {spec['lag_periods']} native periods; version {spec['version']}"
    values=[r['value' if is_level else selection] for r in rows]
    valid=[v for v in values if v is not None]
    parts=['<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="760" viewBox="0 0 1200 760">',
           '<rect width="1200" height="760" fill="white"/><g font-family="Arial, sans-serif" fill="#172536">']
    def text(x,y,value,size=15,color='#172536'):
        parts.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}">{html.escape(str(value))}</text>')
    for i,line in enumerate(textwrap.wrap(f"{meta['title']} ({data['series_id']})",width=94)):
        text(40,32+24*i,line,22)
    text(40,86,label,20)
    text(40,113,f"{units} | {meta['frequency']} | {meta['seasonal_adjustment']} | Vintage {vintage}",16)
    text(40,138,'SYNTHETIC FIXTURE — NOT ECONOMIC EVIDENCE' if data['evidence_kind']=='synthetic fixture'
         else 'Calculated from official FRED/ALFRED source observations' if not is_level else 'Official FRED/ALFRED source observations',14)
    left,right,top,bottom=105,1100,180,475
    ordinals=[date.fromisoformat(r['observation_date']).toordinal() for r in rows]
    x=lambda i:left+(ordinals[i]-ordinals[0])/max(1,ordinals[-1]-ordinals[0])*(right-left)
    if valid:
        low,high=min(valid),max(valid)
        pad=max((high-low)*.12,abs(high)*.005,.01)
        low,high=low-pad,high+pad
        y=lambda v:bottom-(v-low)/(high-low)*(bottom-top)
        for i in range(5):
            v=low+(high-low)*i/4
            yy=y(v)
            parts.append(f'<line x1="{left}" x2="{right}" y1="{yy:.3f}" y2="{yy:.3f}" stroke="#dce2e9"/>')
            text(8,yy+5,f'{v:,.3f}' if high-low<.1 else f'{v:,.2f}',13)
        if low<0<high:
            parts.append(f'<line x1="{left}" x2="{right}" y1="{y(0):.3f}" y2="{y(0):.3f}" stroke="#8493a5"/>')
        segment=[]
        def flush():
            if segment:
                parts.append('<polyline points="'+' '.join(segment)+'" fill="none" stroke="#245a92" stroke-width="3"/>')
                segment.clear()
        for i,v in enumerate(values):
            if v is None:
                flush()
            else:
                xx,yy=x(i),y(v)
                segment.append(f'{xx:.3f},{yy:.3f}')
                parts.append(f'<circle cx="{xx:.3f}" cy="{yy:.3f}" r="2.5" fill="#245a92"/>')
        flush()
        last=max(i for i,v in enumerate(values) if v is not None)
        text(40,537,f"Latest nonmissing: {rows[last]['period']} = {values[last]:,.4f} {units}",16)
    else:
        text(250,315,'No computable values in this range; see derived status and input history.',17)
    for i in sorted({round(j*(len(rows)-1)/5) for j in range(6)}):
        text(x(i)-28,503,rows[i]['period'],13)
    text(40,566,formula,14)
    text(40,591,f"Source: {meta['source_agency']} via FRED/ALFRED | {meta['source_url']}",13)
    text(40,616,f"Requested output: {data['query']['start']} to {data['query']['end']}; input history starts {data['source_query']['start']}",13)
    text(40,641,f"Retrieved {meta['metadata_retrieved_at']} | Exact publication timestamp unknown",13)
    text(40,666,'Missing inputs leave gaps. Exact calendar endpoints, one vintage; no filling or cross-vintage comparisons.',13)
    text(40,691,'CPI changes use seasonally adjusted CPI, including YoY; they may differ from the usual unadjusted headline.' if data['series_id']=='CPIAUCSL'
         else 'Annualized GDP growth compounds one quarterly change for four quarters; it is not a forecast.' if data['series_id']=='GDPC1'
         else 'An unemployment-rate difference is measured in percentage points; it does not establish statistical significance.' if data['series_id'] in ('UNRATE','LNS14000000','LNS13327709')
         else 'Transformations reflect the native units, seasonal adjustment, and exact observation calendar of the selected source series.',13)
    text(40,716,'Vertical axis is scaled to the displayed values. Underlying source and derived tables are exported separately.',13)
    parts.append('</g></svg>')
    return '\n'.join(parts)


def write_table(path: Path, rows: list[dict]) -> None:
    import io
    buf = io.StringIO()
    if rows:
        writer=csv.DictWriter(buf,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    atomic_write_text(path, buf.getvalue(), encoding='utf-8-sig')


def export_derived(data: dict, output: Path) -> None:
    atomic_write_bytes(output/'derived.json', canonical(data['derived_observations']))
    atomic_write_bytes(output/'transformations.json', canonical(data['analysis']))
    write_table(output/'derived.csv',data['derived_observations'])
    write_table(output/'source_history.csv',data['source_observations'])
    atomic_write_bytes(output/'source_history.json', canonical(data['source_observations']))
    write_table(output/'chart_data.csv',chart_rows(data))
    for selection in ['level',*data['analysis']['transformations']]:
        atomic_write_text(output/f'preview-{selection}.svg', preview_svg(data,selection), encoding='utf-8')
