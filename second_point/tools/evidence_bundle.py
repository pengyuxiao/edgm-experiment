"""Deterministic tar/gzip evidence bundles with byte-exact, non-overwrite restore.

Each bundle has a hash-bound per-file manifest. Old per-file gzip manifests keep
using restore_evidence.py's original path. No source or local evidence is deleted.
"""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path,PurePosixPath
import tarfile

FORMAT='tar-gzip-sha256-v1'


def sha(data):return hashlib.sha256(data).hexdigest()
def encoded(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()


def confined(root,name):
    p=PurePosixPath(name)
    if p.is_absolute() or '..' in p.parts or not p.parts or p.parts[0]!='evidence':raise ValueError('UNSAFE_EVIDENCE_PATH')
    dest=(root/str(p)).resolve()
    if not dest.is_relative_to((root/'evidence').resolve()):raise ValueError('EVIDENCE_PATH_ESCAPE')
    return dest


def member(tar,name,data):
    info=tarfile.TarInfo(name);info.size=len(data);info.mode=0o644;info.mtime=0;info.uid=info.gid=0
    tar.addfile(info,io.BytesIO(data))


def pack(root,experiment,max_bytes=128*1024*1024,*,extra_dirs=()):
    root=Path(root).resolve();experiment=Path(experiment).resolve()
    if not experiment.is_relative_to(root/'evidence'):raise ValueError('EXPERIMENT_OUTSIDE_EVIDENCE')
    mp=experiment/'archive_manifest.json'
    if mp.exists():raise FileExistsError('ARCHIVE_MANIFEST_ALREADY_EXISTS')
    if any(Path(d).name!=d or d in ('','.','..','archives') for d in extra_dirs):
        raise ValueError('EXTRA_DIRECTORY_BASENAME_REQUIRED')
    selected=[]
    for p in sorted(experiment.rglob('*')):
        if not p.is_file() or p.is_symlink():continue
        rel=p.relative_to(experiment)
        if rel.parts[0] in ('candidates','seeds','seed_candidates','initial_predecision_export',*extra_dirs) or (len(rel.parts)==1 and p.stat().st_size>5*1024*1024):selected.append(p)
    parts=[];group=[];size=0
    for p in selected:
        if group and size+p.stat().st_size>max_bytes:parts.append(group);group=[];size=0
        group.append(p);size+=p.stat().st_size
    if group:parts.append(group)
    out=experiment/'archives';out.mkdir(exist_ok=True);index=[]
    for i,paths in enumerate(parts):
        records=[dict(original=p.relative_to(root).as_posix(),original_bytes=p.stat().st_size,original_sha256=sha(p.read_bytes())) for p in paths]
        manifest=encoded(records);dest=out/f'bundle_{i:03}.tar.gz'
        with dest.open('xb') as raw,gzip.GzipFile(filename='',mode='wb',fileobj=raw,mtime=0) as gz,tarfile.open(mode='w|',fileobj=gz,format=tarfile.PAX_FORMAT) as tar:
            member(tar,'MANIFEST.json',manifest)
            for p,item in zip(paths,records):
                data=p.read_bytes()
                if sha(data)!=item['original_sha256']:raise ValueError('SOURCE_CHANGED_DURING_ARCHIVE')
                member(tar,item['original'],data)
        packed=dest.read_bytes();index.append(dict(archive=dest.relative_to(root).as_posix(),archive_bytes=len(packed),archive_sha256=sha(packed),
            member_manifest_sha256=sha(manifest),members=len(records),original_bytes=sum(r['original_bytes'] for r in records)))
        print(json.dumps(dict(bundle=i,members=len(records),packed=len(packed))),flush=True)
    value=dict(format=FORMAT,files=index,no_originals_deleted=True,restore='python3 second_point/tools/restore_evidence.py --manifest '+str(mp.relative_to(root.parent)))
    mp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
    # Ignore only newly bundled local evidence. No historical or user files.
    ignored=[]
    for p in selected:
        rel=p.relative_to(experiment);entry='/'+rel.parts[0]+'/' if len(rel.parts)>1 else '/'+rel.as_posix()
        if entry not in ignored:ignored.append(entry)
    (experiment/'.gitignore').write_text('# Byte-exact local originals retained; restore using archive_manifest.json.\n'+'\n'.join(ignored)+'\n')
    return value


def restore(root,manifest,check=False):
    root=Path(root).resolve()
    if manifest.get('format')!=FORMAT:raise ValueError('BUNDLE_FORMAT')
    for part in manifest['files']:
        archive=confined(root,part['archive'])
        if 'archive_segments' in part:
            chunks=[]
            for segment in part['archive_segments']:
                packed=confined(root,segment['archive']).read_bytes()
                if len(packed)!=segment['bytes'] or sha(packed)!=segment['sha256']:raise ValueError('ARCHIVE_SEGMENT_HASH_OR_SIZE')
                chunks.append(packed)
            data=b''.join(chunks)
        else:data=archive.read_bytes()
        if len(data)!=part['archive_bytes'] or sha(data)!=part['archive_sha256']:raise ValueError('BUNDLE_HASH_OR_SIZE')
        # Verify the entire bundle before creating any file from this bundle.
        with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as tar:
            members=tar.getmembers()
            if not members or members[0].name!='MANIFEST.json' or not members[0].isfile():raise ValueError('BUNDLE_MANIFEST_FIRST')
            raw=tar.extractfile(members[0]).read()
            if sha(raw)!=part['member_manifest_sha256']:raise ValueError('BUNDLE_MEMBER_MANIFEST_HASH')
            records=json.loads(raw)
            if len(records)!=part['members'] or len(members)!=len(records)+1 or len({r['original'] for r in records})!=len(records):raise ValueError('BUNDLE_MEMBER_COUNT_OR_DUPLICATE')
            if sum(r['original_bytes'] for r in records)!=part['original_bytes']:raise ValueError('BUNDLE_ORIGINAL_SIZE')
            for info,item in zip(members[1:],records):
                path=confined(root,item['original'])
                if not info.isfile() or info.name!=item['original']:raise ValueError('BUNDLE_UNEXPECTED_MEMBER')
                content=tar.extractfile(info).read()
                if len(content)!=item['original_bytes'] or sha(content)!=item['original_sha256']:raise ValueError('BUNDLE_MEMBER_BYTES')
                if path.exists() and (not path.is_file() or path.read_bytes()!=content):raise ValueError('EXISTING_EVIDENCE_DIFFERS')
            if not check:
                for info,item in zip(members[1:],records):
                    path=confined(root,item['original'])
                    if path.exists():continue
                    path.parent.mkdir(parents=True,exist_ok=True)
                    with path.open('xb') as stream:stream.write(tar.extractfile(info).read())
        print(f'verified {part["members"]} members: {part["archive"]}',flush=True)



def segment(root,experiment,segment_bytes=2*1024*1024):
    """Split packed bytes for transport; originals and their hashes stay intact."""
    root=Path(root).resolve();experiment=Path(experiment).resolve()
    if segment_bytes<1:raise ValueError('SEGMENT_SIZE')
    mp=experiment/'archive_manifest.json';manifest=json.loads(mp.read_text())
    if manifest.get('format')!=FORMAT or any('archive_segments' in p for p in manifest['files']):raise ValueError('ALREADY_SEGMENTED_OR_WRONG_FORMAT')
    before=mp.read_bytes();backup=experiment/'archive_manifest_before_segments.json'
    with backup.open('xb') as stream:stream.write(before)
    directory=experiment/'archives/segments';directory.mkdir(exist_ok=True)
    for i,part in enumerate(manifest['files']):
        data=confined(root,part['archive']).read_bytes()
        if sha(data)!=part['archive_sha256'] or len(data)!=part['archive_bytes']:raise ValueError('ORIGINAL_ARCHIVE_CHANGED')
        chunks=[]
        for j,start in enumerate(range(0,len(data),segment_bytes)):
            payload=data[start:start+segment_bytes];path=directory/f'bundle_{i:03}_{j:03}.part'
            with path.open('xb') as stream:stream.write(payload)
            chunks.append(dict(archive=path.relative_to(root).as_posix(),bytes=len(payload),sha256=sha(payload)))
        part['archive_segments']=chunks
    manifest['segmentation']=dict(segment_bytes=segment_bytes,before_manifest=backup.relative_to(root).as_posix(),before_manifest_sha256=sha(before),original_archive_bytes_preserved=True)
    mp.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    with (experiment/'.gitignore').open('a') as stream:stream.write('/archives/bundle_*.tar.gz\n**/.writer.lock\n')
    return manifest


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--experiment',type=Path,required=True);p.add_argument('--segment-existing',action='store_true')
    p.add_argument('--include-dir',action='append',default=[])
    a=p.parse_args()
    root=Path(__file__).resolve().parents[1]
    if a.segment_existing:
        if a.include_dir:p.error('--include-dir only applies when packing')
        segment(root,a.experiment)
    else:
        pack(root,a.experiment,extra_dirs=a.include_dir)
