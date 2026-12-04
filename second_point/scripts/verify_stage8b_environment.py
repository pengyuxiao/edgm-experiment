"""Capture and verify baseline paths without mutating historical evidence."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys

from edgm_second.environment import inspect_environment, load_config
from edgm_second.stage8b import BASE, B, ROOT, hashfile, frozen, read, write


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT.parent)


def hashes(paths):
    def measure(name):
        path = ROOT.parent / name
        return name, hashfile(path) if path.is_file() else None
    with ThreadPoolExecutor(5) as pool:
        return dict(pool.map(measure, paths))


def snapshot():
    current = inspect_environment(load_config())
    old = read(B / 'environment.json')
    for compiler in ('gcc', 'clang'):
        now, then = current['compilers'][compiler], old['compilers'][compiler]
        assert now['status'] == 'ok' and now['path'] == then['path']
    assert current['runtime'] == old['runtime']
    assert '18.1.3' in str(current['libclang'])
    previous = read(ROOT / 'evidence/stage8a/environment_snapshot.json')['protected_toolchain']
    assert hashes(previous) == previous
    paths = [p for p in git('ls-files', '-z').decode().split('\0') if p]
    for group in read(B / 'seed_pool_partition.json')['groups'].values():
        for seed in group:
            paths.append(seed['source'])
    executable = str(Path(sys.executable).resolve())
    paths.extend([*previous, executable])
    frozen(BASE / 'before_hashes.json', hashes(paths))
    sensitive_evidence = ('candidate_pool.json', 'enabled_mr_registry.json', 'feature_schema.json',
                          'feature_vectors.jsonl', 'archive_manifest.json', 'seed_pool_partition.json')
    baseline = git('rev-parse', 'HEAD').decode().strip()
    if baseline != '9f22a4d2982430f822f6952836ca3d9b52fcef00':
        raise ValueError('BASELINE_CHANGED')
    frozen(BASE / 'environment_snapshot.json', dict(commit=baseline,
        worktree=git('status', '--short').decode().splitlines(), environment=current,
        python_executable=executable, python_version=sys.version, python_sha256=hashfile(executable),
        stage7b_hashes={n: hashfile(B / n) for n in sensitive_evidence}, protected_toolchain=previous))


def verify():
    before = read(BASE / 'before_hashes.json')
    actual = hashes(before)
    changed = [p for p, sha in before.items() if actual[p] != sha]
    write(BASE / 'readonly_check.json', dict(passed=not changed, paths_checked=len(before), changed=changed,
                                           absent_at_baseline=[p for p, sha in before.items() if sha is None]))
    if changed:
        raise ValueError('PROTECTED_PATH_CHANGED')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('phase', choices=['snapshot', 'verify'])
    {'snapshot': snapshot, 'verify': verify}[parser.parse_args().phase]()
