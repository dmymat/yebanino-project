# Download CC0 assets from Poly Haven (blend + textures, or HDRI) into blender/assets/<id>/
# usage: python -I get_assets.py <id>:<res>[:hdri] ...
import json, os, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
UA = {'User-Agent': 'lokal-render/1.0'}


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120).read()


def save(url, path):
    if os.path.exists(path):
        return 0
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = get(url)
    open(path, 'wb').write(data)
    return len(data)


total = 0
for spec in sys.argv[1:]:
    parts = spec.split(':')
    aid, res = parts[0], parts[1]
    files = json.loads(get(f'https://api.polyhaven.com/files/{aid}'))
    base = os.path.join(HERE, 'assets', aid)
    if len(parts) > 2 and parts[2] == 'hdri':
        f = files['hdri'][res]['hdr']
        n = save(f['url'], os.path.join(base, os.path.basename(f['url'])))
    else:
        b = files['blend'][res]['blend']
        n = save(b['url'], os.path.join(base, os.path.basename(b['url'])))
        for rel, inc in b.get('include', {}).items():
            n += save(inc['url'], os.path.join(base, rel))
    total += n
    print(f'{aid} {res}: {n / 1e6:.1f} MB', flush=True)
print(f'total {total / 1e6:.1f} MB')
