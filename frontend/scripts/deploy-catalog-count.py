"""Small reversible homepage catalog count hotfix for the current release."""
from pathlib import Path
import subprocess, tempfile, sys
def run(*args, capture=False):
    return subprocess.run(args, check=True, text=True, capture_output=capture)
container, config_path = sys.argv[1:]
root = "/release/frontend/.next-deploy/static/chunks"
needle = b'.slice(0,6).map('
marker = b'editorial-tours'
source = Path('components/tour-ui.tsx')
source_old = source.read_bytes()
source_needle = b'filtered.slice(0, 6).map'
assert source_old.count(source_needle) == 1, "Source marker not unique"
files = run('docker','exec',container,'find',root,'-type','f','-name','*.js',capture=True).stdout.splitlines()
backup = Path(tempfile.mkdtemp(prefix='catalog-count-backup-',dir='/root'))
matches = []
for asset in files:
    # Only chunks with the exact distinctive CSS selector; no broad replacement.
    out = subprocess.run(['docker','exec',container,'grep','-lF','editorial-tours',asset],capture_output=True,text=True)
    if out.returncode == 0:
        stage = backup/Path(asset).name
        run('docker','cp',container+':'+asset,str(stage))
        old = stage.read_bytes()
        start = 0
        while True:
            pos = old.find(marker,start)
            if pos < 0: break
            start = pos + len(marker)
            nearby = old[pos:pos+250]
            if needle in nearby:
                offset = pos + nearby.index(needle)
                if offset not in [m[1] for m in matches if m[0]==asset]:
                    matches.append((asset,offset,stage))
# Restrict to precisely the homepage scripts observed in the public HTML.
active = {'0vubseup2q6jw.js', '3nc79esbiqg5d.js', '2r9ffgd1p0gqz.js'}
matches = [m for m in matches if Path(m[0]).name in active]
assert len(matches) == len(active) and {Path(m[0]).name for m in matches} == active
config = Path(config_path)
conf = config.read_text()
assert conf.count('sub_filter_once off;') == 1
assert not any(n in conf for n in active)
conf_new = conf.replace('sub_filter_once off;','sub_filter_once off;'+''.join('\n        sub_filter "'+n+'" "'+n+'?v=20261231-catalog12";' for n in sorted(active)))
(backup/'tour-ui.tsx').write_bytes(source_old)
(backup/'nginx.conf').write_text(conf)
stages = []
for asset,pos,staged in matches:
    old = staged.read_bytes()
    assert old[pos:pos+len(needle)] == needle
    patched = old[:pos] + old[pos:].replace(needle,b'.slice(0,12).map(',1)
    path = backup/('patched-'+Path(asset).name)
    path.write_bytes(patched)
    stages.append((asset,staged,path))
try:
    for asset,staged,path in stages:
        run('docker','cp',str(path),container+':'+asset)
    source.write_bytes(source_old.replace(source_needle,b'filtered.slice(0, 12).map'))
    config.write_text(conf_new)
    run('nginx','-t')
    run('systemctl','reload','nginx')
except Exception:
    for asset,staged,path in stages:
        run('docker','cp',str(staged),container+':'+asset)
    source.write_bytes(source_old)
    config.write_text(conf)
    run('nginx','-t')
    run('systemctl','reload','nginx')
    raise
print('CATALOG COUNT DEPLOYED',sorted(active),'backup:',backup)
