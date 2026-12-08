# Copy a finished panorama into docs/renders/ and register it in rooms.json (fixed tour order).
# usage: python blender/publish_render.py <point id>
import json, os, shutil, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(HERE, '..', 'docs', 'renders')
ORDER = [('parter_vitalnia', 'Вітальня'), ('parter_kuhnya', 'Кухня'), ('parter_wc', 'Туалет'),
         ('poddasze_spalnia', 'Спальня (вар. 1)'), ('poddasze_dytyacha', 'Дитяча (вар. 1)'),
         ('poddasze_spalnia_v2', 'Спальня (вар. 2)'), ('poddasze_dytyacha_v2', 'Дитяча (вар. 2)'), ('poddasze_kabinet', 'Кабінет'),
         ('poddasze_vanna', 'Ванна')]
pid = sys.argv[1]
os.makedirs(os.path.join(DOCS, 'img'), exist_ok=True)
shutil.copyfile(os.path.join(HERE, 'pano', pid + '.jpg'), os.path.join(DOCS, 'img', pid + '.jpg'))
path = os.path.join(DOCS, 'rooms.json')
have = {r['id']: r for r in json.load(open(path, encoding='utf-8'))} if os.path.exists(path) else {}
have[pid] = {'id': pid, 'name': dict(ORDER)[pid], 'img': f'img/{pid}.jpg', 'v': int(time.time())}
rooms = [dict(have[i], name=n) for i, n in ORDER if i in have]
json.dump(rooms, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('published', pid, '->', [r['id'] for r in rooms])
