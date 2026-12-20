"""Index completed 12.5 samples without modifying any V12 metadata."""
from pathlib import Path
from hashlib import sha256
import json

def make_manifest(root):
    out = root/'results-v12.5'
    src = root/'results-v12/manifest.json'
    original = json.loads(src.read_bytes())
    result = dict(version=12.5,source=src.relative_to(root).as_posix(),budgets=original['budgets'],
                  comparison=['SketchTree 12','SketchTree 12.5'],items=[])
    for row in original['items']:
        home = out/row['id']
        if not all((home/b/'front.svg').is_file() for b in original['budgets']):
            continue
        item = dict(row,version=12.5,method='SketchTree 12.5',variants={},
                    note='Outline the tree, establish shading, then add details in neighboring clusters.')
        for cap in original['budgets']:
            old = row['variants'][cap]
            variant = {k:old[k] for k in ('strokes','erasures','max_strokes','clusters','reduction','projection_error')}
            for k in ('svg','events','preview','motion','replay'):
                variant[k] = old[k].replace('results-v12/', 'results-v12.5/',1)
            variant['sha256'] = sha256((root/variant['svg']).read_bytes()).hexdigest()
            variant['baseline'] = {k:old[k] for k in ('svg','events','replay','preview')}
            item['variants'][cap] = variant
        for k in ('svg','preview','events','replay'):
            item[k] = item['variants']['unlimited'][k]
        result['items'].append(item)
    (out/'manifest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    return result

if __name__=='__main__':
    import sys
    make_manifest(Path(sys.argv[1]))
