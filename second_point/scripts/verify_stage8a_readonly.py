from pathlib import Path
import sys
from edgm_second.stage8a import BASE, ROOT, hashfile, read, write
from concurrent.futures import ThreadPoolExecutor

repo = ROOT.parent
def measured(item):
    name, before = item
    path = Path(name) if Path(name).is_absolute() else repo / name
    observed = hashfile(path) if path.is_file() else None
    return name, before, observed

before = read(BASE / 'before_hashes.json')
protected = read(BASE / 'environment_snapshot.json')['protected_toolchain']
with ThreadPoolExecutor(8) as pool:
    differences = [dict(path=n, before=b, after=a) for n,b,a in pool.map(measured, (before | protected).items()) if b != a]
inventory = read(BASE / 'internal_edgm_inventory.json')
edgm_ok = all(hashfile(row['source']) == row['sha256'] for row in inventory if row['source_present'] and row['sha256'])
write(BASE / 'readonly_check.json', dict(passed=not differences and edgm_ok, tracked_count=len(before),
      preexisting_tracked_deletions=sorted(p for p,v in before.items() if v is None),
      runtime_and_toolchain_paths=len(protected), changed=differences, edgm_sources_verified=edgm_ok,
      reserve_seed_executions=0, llm_calls=0, baseline=read(BASE / 'environment_snapshot.json')['commit']))
if differences or not edgm_ok:
    sys.exit('read-only verification failed')
