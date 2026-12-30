"""Deploy a verified CSS-only hotfix with a rollback backup.
Run only on the authorized deployment host, from the frontend directory.
Usage: python3 deploy_catalog_css.py CONTAINER NGINX_CONFIG UPSTREAM ASSET_PREFIX
"""
from pathlib import Path
import tempfile, subprocess, sys
def run(*args, capture=False):
    return subprocess.run(args, check=True, text=True, capture_output=capture)
container, config_path, upstream, prefix = sys.argv[1:]
css = Path("/tmp/jkb-v2.css").read_bytes()
assert css.startswith(b"\n/* Compact tour catalog;") and b".detail-cover img" in css
source = Path("app/globals.css")
config = Path(config_path)
old_source, old_config = source.read_bytes(), config.read_text()
needle = "proxy_pass http://" + upstream + ";"
assert old_config.count(needle) == 1, "Unexpected nginx configuration"
assets = run("docker", "exec", container, "find", "/release/frontend/.next-deploy/static/chunks", "-type", "f", "-name", prefix+"*.css", capture=True).stdout.splitlines()
assert len(assets) == 1, "Cannot identify a unique CSS asset"
asset = assets[0]
name = Path(asset).name
assert name not in old_config, "CSS already rewritten in nginx; inspect before modifying"
replacement = needle + '\n        proxy_set_header Accept-Encoding "";\n        sub_filter_once off;\n        sub_filter_types text/x-component;\n        sub_filter "' + name + '" "' + name + '?v=20261230-compact-v2";'
assert "Compact tour catalog;" not in old_source.decode(), "Source already patched"
backup = Path(tempfile.mkdtemp(prefix="catalog-css-backup-",dir="/root"))
(backup/"globals.css").write_bytes(old_source)
(backup/"nginx.conf").write_text(old_config)
run("docker","cp",container+":"+asset,str(backup/"live.css"))
(backup/"new.css").write_bytes((backup/"live.css").read_bytes()+css)
changed_live = False
changed_source = False
changed_config = False
try:
    changed_live = True
    run("docker","cp",str(backup/"new.css"),container+":"+asset)
    changed_source = True
    source.write_bytes(old_source+css)
    changed_config = True
    config.write_text(old_config.replace(needle,replacement))
    run("nginx","-t")
    run("systemctl","reload","nginx")
except Exception:
    if changed_live:
        run("docker","cp",str(backup/"live.css"),container+":"+asset)
    if changed_source:
        source.write_bytes(old_source)
    if changed_config:
        config.write_text(old_config)
        run("nginx","-t")
        run("systemctl","reload","nginx")
    raise
print("CATALOG CSS DEPLOYED", name, "backup:",backup)
