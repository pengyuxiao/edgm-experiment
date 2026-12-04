"""Confirm the pilot receipts persisted into the full execution dispatch."""
from datetime import datetime
import subprocess

from edgm_second.stage8b import BASE, B, checked_feedback, hashfile, read, verified_plan, write, KIND


def record():
    start = subprocess.check_output(['stat', '-c', '%w', BASE / 'full_execution.log'], text=True).strip()
    seconds, zone = start.rsplit(' ', 1)
    minimum_ns = int(datetime.fromisoformat(seconds + zone).timestamp() * 1_000_000_000)
    plan = verified_plan()
    rows = {r['action_id']: r for r in read(BASE / 'candidate_inventory.json')}
    env = read(B / 'environment.json')
    observations = []
    for identity in plan['action_ids'][:10]:
        folder = BASE / 'execution' / identity
        record = checked_feedback(folder, rows[identity], env, kind=KIND)
        times = {p.name: p.stat().st_mtime_ns for p in folder.iterdir() if p.is_file()}
        assert max(times.values()) < minimum_ns
        observations.append(dict(action_id=identity, receipt_sha256=record['feedback_sha256'],
                                 most_recent_artifact_mtime_ns=max(times.values())))
    write(BASE / 'resume_validation.json', dict(passed=True, pilot_actions=len(observations),
          full_log_created=start, plan_sha256=hashfile(BASE / 'full_exploration_plan.json'),
          unchanged_preexisting_receipts=observations,
          contract='Unified compiler calls bypassed when a completed action receipt exists.'))


if __name__ == '__main__':
    record()
