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
assert len(matches) == 1, f"Unique homepage list not identified: {[(x[0],x[1]) for x in matches]}"
asset, pos, staged = matches[0]
old = staged.read_bytes()
config = Path(config_path)
conf = config.read_text()
assert conf.count('sub_filter_once off;') == 1 and Path(asset).name not in conf
config_new = conf.replace('sub_filter_once off;','sub_filter_once off;\n        sub_filter "'+Path(asset).name+'" "'+Path(asset).name+'?v=20261231-catalog12";')
patched = old[:pos] + old[pos:].replace(needle,b'.slice(0,12).map(',1)
(backup/'tour-ui.tsx').write_bytes(source_old)
(backup/'nginx.conf').write_text(conf)
(backup/'patched.js').write_bytes(patched)
try:
    run('docker','cp',str(backup/'patched.js'),container+':'+asset)
    source.write_bytes(source_old.replace(source_needle,b'filtered.slice(0, 12).map'))
    config.write_text(config_new)
    run('nginx','-t')
    run('systemctl','reload','nginx')
except Exception:
    run('docker','cp',str(staged),container+':'+asset)
    source.write_bytes(source_old)
    config.write_text(conf)
    run('nginx','-t')
    run('systemctl','reload','nginx')
    raise
print('CATALOG COUNT DEPLOYED',Path(asset).name,'backup:',backup)
