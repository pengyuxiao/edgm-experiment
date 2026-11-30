"""Create fresh stage 3 environment/snapshot and coordinate calibration evidence."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
from edgm_second.environment import PROJECT,inspect_environment,load_config
from edgm_second.active_run import save
from edgm_second.unified_execution import read
from edgm_second.seeds import validate_seed
from edgm_second.source_edit import digest


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out-dir',type=Path,required=True)
    root=parser.parse_args().out_dir.resolve();assert root.is_relative_to(PROJECT)
    root.mkdir(parents=True,exist_ok=True)
    if (root/'environment.json').exists():raise FileExistsError('existing evidence root')
    tracked=[p for p in subprocess.check_output(['git','-C',str(PROJECT.parent),'ls-files','-z'],text=True).split('\0') if p]
    def item(p):
        path=PROJECT.parent/p;return p,digest(path.read_bytes()) if path.is_file() else None
    with ThreadPoolExecutor(max_workers=8) as pool:files=dict(pool.map(item,tracked))
    seeds=read(PROJECT/'evidence/stage2g/selection.json');assert len(seeds)==50
    for a in seeds:assert digest(Path(a['source']).read_bytes())==a['sha256']
    save(root/'before_hashes.json',dict(files=files,seeds={a['source']:a['sha256'] for a in seeds}))
    env=inspect_environment(load_config());save(root/'environment.json',env)
    if not env['ready']:raise ValueError('PINNED_ENVIRONMENT_NOT_READY')
    p=root/'coordinate_probe.c';p.write_text('struct R {int v:1;};\nint f(void){struct R r={0};\n\t/*é中*/ int *p=&r.v;return 0;}\n')
    save(root/'coordinate_probe.json',validate_seed(p,env))
    print('Pinned environment, protected hashes and isolated coordinate calibration saved.')


if __name__=='__main__':main()
