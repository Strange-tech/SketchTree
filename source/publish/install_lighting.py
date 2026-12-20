"""Install the relit data into an existing static gallery without changing the 3D meshes."""
import argparse
import gzip
import json
from pathlib import Path
import shutil
from pack_gallery import web_image


def install(stage, docs, models):
    page=docs/'index.html'
    html=page.read_text(encoding='utf8')
    key='const {items,base,refs}='
    at=html.index(key)+len(key)
    data,end=json.JSONDecoder().raw_decode(html,at)
    tasks=[]
    for item in data['items']:
        name=item['id']
        pack=stage/'web/results-v12.5'/name
        scene=stage/'results-v10'/name
        stats=json.loads((stage/'results-v12.5'/name/'finish.json').read_bytes())
        tasks.extend([(models/name/'front.png', docs/item['render']),
                      (scene/'front-light.png', docs/item['light'])])
        main=docs/'results-v12.5'/name
        if not (main/'3d/model.bin').is_file():
            raise ValueError(f'Missing shared 3D mesh for {name}')
        for cap,v in item['variants'].items():
            timeline=pack/'3d'/('ink-'+cap+'.bin')
            with gzip.open(timeline,'rt',encoding='utf8') as stream:
                doc=json.load(stream)
            if doc['lighting']['type']!='PHOTO_FIELD':
                raise ValueError('Uncorrected lighting '+str(timeline))
            for metric,source in (('clusters','clusters'),('strokes','draws'),('erasures','erases')):
                if stats[cap][metric]!=doc[source]:
                    raise ValueError('Mismatched statistics '+name)
                v[metric]=doc[source]
            for f in [timeline,pack/'3d'/('v12-'+cap+'.bin'),pack/cap/'preview.png',pack/cap/'drawing.mp4']:
                tasks.append((f,main/f.relative_to(pack)))
    for original,dest in tasks:
        if not dest.resolve().is_relative_to(docs) or not original.is_file() or original.stat().st_size==0:
            raise ValueError(f'Invalid asset: {original} -> {dest}')
    for original,dest in tasks:
        dest.parent.mkdir(parents=True,exist_ok=True)
        if dest.suffix=='.png':
            dest.write_bytes(web_image(original.read_bytes()))
        else:
            shutil.copyfile(original,dest)
    content=json.dumps(data,separators=(',',':'),ensure_ascii=True,allow_nan=False).replace('<',r'\u003c')
    page.write_bytes((html[:at]+content+html[end:]).encode('utf8'))
    print('Installed',len(tasks),'assets for',len(data['items']),'trees')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--docs',type=Path,required=True)
    p.add_argument('--models',type=Path,required=True)
    args=p.parse_args()
    install(args.root.resolve(),args.docs.resolve(),args.models.resolve())
