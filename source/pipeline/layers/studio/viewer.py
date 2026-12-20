"""Pack one Blender mesh and switchable stroke budgets for offline playback."""
from argparse import ArgumentParser
from base64 import b64encode
from html import escape
from pathlib import Path
import gzip
import json

HERE=Path(__file__).resolve().parent


def encode(data):
    return b64encode(gzip.compress(data, compresslevel=3, mtime=0)).decode('ascii')


def load_record(folder, limit=None, source=None):
    doc=json.loads((folder/'front.json').read_bytes())
    events=doc['events']
    expected=12.5
    if doc.get('version')!=expected or doc['view']!='front' or not 0<=doc['structure']<=doc['mass']<=len(events):
        raise ValueError(f'Expected V{expected} front record in {folder}')
    draws=sum(e['kind']=='draw' for e in events)
    erases=sum(e['kind']=='erase' for e in events)
    if (draws,erases)!=(doc['draws'],doc['erases']) or not draws or draws+erases!=len(events):
        raise ValueError(f'Event totals disagree in {folder}')
    if limit is not None and draws>limit:
        raise ValueError(f'Budget {limit} exceeded by {draws-limit} strokes in {folder}')
    if source is not None:
        for key in ('focus','lighting','camera','span'):
            if not doc.get(key) and key in source: doc[key]=source[key]
        if doc['camera']!=source['camera'] or abs(doc['span']-source['span'])>1e-5:
            raise ValueError(f'Unexpected camera in {folder}')
    if not doc.get('focus') and (folder/'record.json').is_file():
        doc['focus']=json.loads((folder/'record.json').read_bytes()).get('focus')
    doc['max_strokes']=limit
    layers=doc['layers']
    if [part['id'] for part in layers]!=['outline','tone','detail']:
        raise ValueError(f'Unexpected layers in {folder}')
    cursor=pen=0
    for part in layers:
        part['label'] = {'outline':'Outline','tone':'Shading','detail':'Details'}[part['id']]
        segment=events[part['start']:part['end']]
        if (cursor,pen)!=(part['start'],part['drawStart']) or any(e['layer']!=part['id'] for e in segment):
            raise ValueError(f'Incorrect layer at {cursor} in {folder}')
        pen+=sum(e['kind']=='draw' for e in segment)
        cursor+=len(segment)
        if (cursor,pen)!=(part['end'],part['drawEnd']):
            raise ValueError(f'Incorrect layer boundary at {cursor} in {folder}')
    if cursor!=len(events) or layers[0]['end']<doc['mass']:
        raise ValueError(f'Incomplete layers in {folder}')
    cursor=doc['mass']
    seen=set()
    for g in doc.get('groups',[]):
        key=(g['layer'],g['cluster'])
        if key in seen or g['start']!=cursor or g['end']<=cursor:
            raise ValueError(f'Broken visit order at {cursor} in {folder}')
        seen.add(key)
        if any((e['layer'],e['cluster'])!=key for e in events[cursor:g['end']]):
            raise ValueError(f'Unrelated strokes within cluster {g["cluster"]} in {folder}')
        cursor=g['end']
        # Reconstruct the selected visit from its events in the player. A
        # cluster may recur in three layers, with different strokes each time.
        g.pop('full',None)
        g.pop('form',None)
    if cursor!=len(events): raise ValueError(f"Incomplete itinerary in {folder}")
    return doc


def blob(key,doc):
    data=encode(json.dumps(doc,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf8'))
    return f'<script type="application/octet-stream" id="ink-{key}">{data}</script>'


def build(out:Path,base:Path,title=None):
    out,base=Path(out),Path(base)
    original=load_record(out/"unlimited")
    index=base/'front-ids.png'
    if index.is_file():
        original['indexImage']='data:image/png;base64,'+b64encode(index.read_bytes()).decode('ascii')
    sources=[blob('unlimited',original)]
    metadata={key:original[key] for key in ('focus','lighting','camera','span') if key in original}
    del original
    budgets=sorted(int(p.name) for p in out.iterdir() if p.is_dir() and p.name.isdecimal() and int(p.name)>0
                   and p.name==str(int(p.name)) and (p/'front.json').is_file())
    for count in budgets:
        sources.append(blob(count,load_record(out/str(count),count,metadata)))
    options=[(str(n),f'{n:,}') for n in budgets]+[('unlimited','Unlimited')]
    buttons=''.join(f'<button data-budget="{k}" aria-pressed="false">{label}</button>' for k,label in options)
    page=(HERE/'view.html').read_text(encoding='utf8')
    for name in ('model','view'):
        page=page.replace('__'+name.upper()+'_JS__',(HERE/(name+'.js')).read_text(encoding='utf8'))
    page=page.replace('__NAME__',escape(title or out.name)).replace('__BUTTONS__',buttons)
    page=page.replace('__SESSIONS__','\n'.join(sources))
    page=page.replace('__SCENE__',encode((base/'tree.glb').read_bytes()))
    dest=out/'replay.html'
    dest.write_text(page,encoding='utf8')
    return dest


if __name__=='__main__':
    cli=ArgumentParser(description='Build the SketchTree 12.5 layered 3D replay.')
    cli.add_argument('--data',type=Path,required=True,help='V12.5 sample with subfolders for each stroke limit')
    cli.add_argument('--base',type=Path,required=True,help='Matching V10 folder containing tree.glb and front.json')
    cli.add_argument('--title',help='Sample name')
    args=cli.parse_args()
    print(build(args.data,args.base,args.title))
