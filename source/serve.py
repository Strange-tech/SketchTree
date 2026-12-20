"""Serve only the V12.5 site and its local drawing media on this computer."""
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit, unquote

ROOT = Path(__file__).resolve().parent


def assets():
    names = {'index.html','compare-12.5.html','index-v12.html',
             'references/Tree-01/preview.png','references/Tree-01/Tree.svg',
             'references/Tree-01/Tree-studio.html',
             'results-v12.5/comparison.mp4','results-v12.5/comparison-100.mp4',
             'results-v12/tree/100/order.mp4','results-v12.5/tree/native.html'}
    for ver in ('12.5','12'):
        rows=json.loads((ROOT/f'results-v{ver}/manifest.json').read_bytes())['items']
        for row in rows:
            if ver=='12.5':
                names.add('results-v12.5/'+row['id']+'/replay-v12.html')
            names.update(row[k] for k in ('input','light','depth','render'))
            for v in row['variants'].values():
                names.update(v[k].split('#')[0] for k in ('svg','preview','replay','motion'))
    return {s for s in names if (ROOT/s).resolve().is_relative_to(ROOT) and (ROOT/s).is_file()}


class Web(SimpleHTTPRequestHandler):
    extensions_map={**SimpleHTTPRequestHandler.extensions_map,
                    '.js':'application/javascript','.svg':'image/svg+xml','.mp4':'video/mp4'}
    def __init__(self,*args,**kwargs):
        super().__init__(*args,directory=str(ROOT),**kwargs)

    def send_head(self):
        address,port=self.server.server_address
        if self.headers.get('Host','').lower() not in (f'{address}:{port}',f'localhost:{port}'):
            self.send_error(403)
            return None
        path=unquote(urlsplit(self.path).path)
        if path=='/favicon.ico':
            self.send_response(204)
            self.end_headers()
            return None
        if path=='/':
            path='/index.html'
        if not path.startswith('/') or path[1:] not in self.server.files:
            self.send_error(404)
            return None
        self.path=path
        return super().send_head()

    def end_headers(self):
        self.send_header('Cache-Control','no-cache')
        self.send_header('X-Content-Type-Options','nosniff')
        super().end_headers()

    def log_message(self,*args):
        pass


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--port',type=int,default=12500)
    args=ap.parse_args()
    with ThreadingHTTPServer(('127.0.0.1',args.port),Web) as server:
        server.files=assets()
        print(f'SketchTree 12.5   http://127.0.0.1:{server.server_port}/',flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
