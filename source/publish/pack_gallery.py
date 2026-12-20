"""Package the public SketchTree gallery, without the local experiment archives.

Use together with pack_3d.py. Both exporters write different files in the same
destination. Drawing playback, SVG download and both 3D players reuse each
tree's four compressed ink records. Run render_previews.cjs after packing the
3D records to populate the gallery's muted video previews.
"""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
import struct
import subprocess


def web_image(data):
    """Keep image samples and display characteristics; omit EXIF and text."""
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        out = bytearray(data[:8])
        pos = 8
        while pos < len(data):
            size = struct.unpack_from('>I', data, pos)[0]
            chunk = data[pos+4:pos+8]
            next_pos = pos+12+size
            if next_pos > len(data):
                raise ValueError('Invalid PNG chunk')
            if chunk in {b'IHDR', b'IDAT', b'PLTE', b'IEND', b'tRNS', b'sRGB',
                         b'gAMA', b'cHRM', b'pHYs', b'iCCP', b'sBIT', b'bKGD'}:
                out += data[pos:next_pos]
            pos = next_pos
            if chunk == b'IEND':
                return bytes(out)
        raise ValueError('PNG stream truncated')
    if data.startswith(b'\xff\xd8'):
        out = bytearray(data[:2])
        pos = 2
        # All inputs use the standard JPEG orientation.
        while pos < len(data) and data[pos] == 0xff:
            start = pos
            while data[pos] == 0xff:
                pos += 1
            code = data[pos]
            pos += 1
            if code == 0xda:
                end = data.rindex(b'\xff\xd9')
                out += data[start:end+2]
                return bytes(out)
            length = struct.unpack_from('>H',data,pos)[0]
            if length < 2 or pos+length > len(data):
                raise ValueError('Invalid JPEG marker')
            if (code != 0xfe and not 0xe0 <= code <= 0xef) or code in {0xe0,0xee} or (
                    code == 0xe2 and data[pos+2:].startswith(b'ICC_PROFILE\x00')):
                out += data[start:pos+length]
            pos += length
        raise ValueError('Invalid JPEG stream')
    raise ValueError('Expected JPEG or PNG')


def edit(html, before, after):
    if html.count(before) != 1:
        raise ValueError('Unexpected template near '+before[:70])
    return html.replace(before, after, 1)


def template(html):
    html=edit(html, '</style>', '</style>\n<script src="gallery-data.js"></script>')
    if re.search(r'(?i)(?:[a-z]:[\\/]+Users[\\/]|file:///|localhost:|127\.0\.0\.1)',html):
        raise ValueError('Local URL in exported page')
    return html


def animated_gallery(html):
    """Add lightweight, viewport-aware animation to the public gallery only."""
    folder = Path(__file__).parent
    html=edit(html,'id="compareTab">Methods</a></nav>',
              'id="compareTab">Methods</a><a href="freehand/">Freehand</a></nav>')
    js = (folder/'gallery_loops.js').read_text(encoding='utf8').strip()
    css = (folder/'gallery_loops.css').read_text(encoding='utf8').strip()
    html=html.replace('.open img{', '.open img,.open video{')
    html=edit(html,'</style>',css+'\n</style>')
    html=edit(html,'<div class="limits" id="galleryCaps" role="group" aria-label="Gallery stroke count"></div></div>',
              '''<div class="limits" id="galleryCaps" role="group" aria-label="Gallery stroke count"></div>
   <button type="button" class="smallbtn" id="galleryToggle" aria-controls="grid">
    <svg viewBox="0 0 20 20" aria-hidden="true"><path/></svg><span>Pause</span>
   </button>
  </div>''')
    html=edit(html,'Open a photo and sketch to zoom in, or compare all four stroke counts.',
              'Each sketch follows the light in its photo. Open a pair to zoom in.')
    html=edit(html,"const requested=items.findIndex",js+"\nconst requested=items.findIndex")
    # Keep the lighter 1,000-stroke start for Drawing and Methods until a
    # visitor picks a stroke count explicitly. Respect incoming deep links.
    html=edit(html,"const query=new URLSearchParams(location.search);",
              """const query=new URLSearchParams(location.search);
let hasStrokeChoice=caps.includes(query.get('budget'));""")
    html=edit(html,"if(k!=='all')selected=k;","if(k!=='all'){selected=k;hasStrokeChoice=true}")
    html=edit(html,"b.onclick=()=>change(specimen,k);","b.onclick=()=>{hasStrokeChoice=true;change(specimen,k)};")
    html=edit(html," for(const [id,link] of [['gallery','allTab']",
              """ if(!hasStrokeChoice)selected=show==='gallery'?'unlimited':'1000';
 for(const [id,link] of [['gallery','allTab']""")
    html=edit(html,"""    const r=variant(i),img=card.querySelector('.open img:last-child');
    if(img.getAttribute('src')!==r.preview)img.src=r.preview;""",
              """    const r=variant(i);
    galleryLoops.setPreview(card.querySelector('.open'),r);""")
    return edit(html,"   op.append(photo(r.input,r.name+' photo'),photo(r.preview,r.name+' sketch'));",
               """   op.append(photo(r.input,r.name+' photo'));
   galleryLoops.setPreview(op,r);""")


def gallery(html):
    html=template(html)
    # Rewrite only the embedded records, keeping the original English layout.
    marker='const {items,base,refs}='
    start=html.index(marker)+len(marker)
    data,end=json.JSONDecoder().raw_decode(html,start)
    for item in data['items']:
        for cap,v in item['variants'].items():
            v['clip']=v['preview'].rsplit('/',1)[0]+'/drawing.mp4'
            v['motion']='results-v12.5/'+item['id']+'/3d/ink-'+cap+'.bin'
            v['svg']='svg.html?tree='+item['id']+'&budget='+cap+'&version=12.5'
    html=html[:start]+json.dumps(data,separators=(',',':'),ensure_ascii=True).replace('<',r'\u003c')+html[end:]
    html=edit(html,"token=0,source=null,total=0","token=0,total=0")
    html=edit(html,"window.SketchTreeMotion=d=>{\n if(Number(document.currentScript?.dataset.load)!==token)return;",
              "function displayMotion(d){")
    html=edit(html,""" if(source)source.remove();
 source=node('script');source.src=row.motion;source.dataset.load=++token;
 source.onerror=e=>{if(e.target===source)fail()};document.body.append(source)""",""" const request=++token;
 SketchFiles.motion(row.id,selected).then(d=>{
   if(request===token)displayMotion(d);
 }).catch(err=>{if(request===token){console.error(err);fail()}});""")
    html=edit(html,'     img.src=src\n','     SketchFiles.magnify(img,src)\n')
    html=edit(html,'Open the SVG for the finished drawing','Download the SVG for the finished drawing')
    return animated_gallery(html)


def comparison(html):
    html=template(html)
    html=edit(html,"el.querySelector('.svg').href=source+cap+'/front.svg';",
              "el.querySelector('.svg').href=SketchFiles.link(tree.id,cap,side==='left');")
    html=edit(html,'stageBtns=[], script, version=0','stageBtns=[], version=0')
    html=edit(html,'resetZoom();if(script)script.remove();','resetZoom();')
    html=edit(html,""" script=document.createElement('script');
 script.src='results-v12.5/'+encodeURIComponent(tree.id)+'/'+cap+'/motion.js';
 script.onerror=e=>{if(e.target===script)error('Could not load the strokes. Check the local drawing files.')};
 document.body.appendChild(script);""",""" const request=version;
 SketchFiles.motion(tree.id,cap).then(d=>{
  if(request===version)window.SketchTreeMotion(d)
 }).catch(err=>{if(request===version){console.error(err);error('Could not load the strokes. Please retry.')}});""")
    return html.replace('Check motion.js for this stroke limit.', 'Check the drawing data for this stroke count.')


# Context menus and modified clicks can open the link as a document instead of
# directly downloading. The dedicated page supports both zoom and Save As.
EXPORT_PAGE = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SketchTree · SVG</title>
<style>
body{margin:0;color:#113d32;background:#f3f5f0;font:16px/1.5 'Segoe UI',sans-serif}
header{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;padding:14px 4%;background:white;border-bottom:1px solid #d4dfd6}
a{font-weight:600;color:inherit;text-decoration:none}#save{background:#08634f;color:white;padding:8px 14px;border-radius:6px}
img{display:block;margin:18px auto;max-width:95vw;max-height:84vh;cursor:zoom-in}
img.large{max-width:none;max-height:none;cursor:zoom-out}
</style></head>
<body>
<header><a href="index.html">SketchTree</a><span id="status" role="status">Preparing SVG…</span><a id="save" hidden>Download SVG</a></header>
<img id="drawing" alt="">
<script src="gallery-data.js"></script><script>
const statusText=document.getElementById('status'),img=document.getElementById('drawing'),save=document.getElementById('save');
SketchFiles.exportFile(location.href).then(f=>{
  save.href=img.src=URL.createObjectURL(f.blob);save.download=f.name;save.hidden=false;
  statusText.textContent=img.alt=f.name;img.onclick=()=>img.classList.toggle('large');
}).catch(()=>{statusText.textContent='Could not open this drawing. Please return to the gallery.'});
</script></body></html>
"""


def build(root,out):
    if root.resolve()==out.resolve():
        raise ValueError('Use a separate output directory')
    docs=out.resolve()
    site=root/'results-v12.5'
    info=json.loads((site/'manifest.json').read_bytes())
    assets={'results-v12.5/comparison.mp4','results-v12.5/comparison-100.mp4',
            'results-v12.5/tree/native.html','references/Tree-01/Tree.svg',
            'references/Tree-01/preview.png'}
    for row in info['items']:
        assets.update(row[k] for k in ('input','render','light','depth'))
        for cap in info['budgets']:
            assets.add(row['variants'][cap]['preview'])
    written=0
    def put(name,data):
        nonlocal written
        dest=docs/name
        if not dest.resolve().is_relative_to(docs):
            raise ValueError('Invalid output name')
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(data)
        written+=len(data)
    for name in sorted(assets):
        path=root/name
        if not path.resolve().is_relative_to(root.resolve()):
            raise ValueError('Invalid source name')
        data=path.read_bytes()
        if path.suffix.lower() in {'.png','.jpeg','.jpg'}:
            data=web_image(data)
        put(name,data)
    put('gallery-data.js',Path(__file__).with_name('gallery_data.js').read_bytes())
    put('svg.html',EXPORT_PAGE.encode('utf8'))
    put('index.html',gallery((root/'index.html').read_text(encoding='utf8')).encode('utf8'))
    put('compare-12.5.html',comparison((root/'compare-12.5.html').read_text(encoding='utf8')).encode('utf8'))
    studio=Path(__file__).resolve().parents[1]/'freehand'
    subprocess.run(['node',str(studio/'publish.mjs'),str(docs/'freehand')],check=True)
    print('Gallery, comparison, exports and media:',len(info['items']),'trees,',written,'bytes')


if __name__=='__main__':
    p=ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    build(a.root,a.out)
