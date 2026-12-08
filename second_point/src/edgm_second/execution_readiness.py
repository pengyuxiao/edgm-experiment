"""Versioned eligibility and exact, source-bound offline diagnostic replay."""
import json
from dataclasses import dataclass
from pathlib import Path

from .diagnostic_comparison import compare
from .diagnostic_parser import VERSIONS, byte_location, parse
from .source_edit import digest

FLAGS = ('-std=c11', '-fsyntax-only', '-w')
REGIMES = ('historical_v1', 'native_mr05_frozen', 'local_rule_v1', 'formal_new_action')


def capabilities(registry, historical_counts, status_rows, local_rules, fixture_ids, native_count):
    """Describe each strategy without promoting local proof to executability."""
    results = {}
    ids = {f'MR{i:02}' for i in range(1, 61)}
    entries = registry['entries']
    if (len(entries) != 60 or len(status_rows) != 60 or set(status_rows) != ids
            or {e['number'] for e in entries} != ids):
        raise ValueError('STRATEGY_INVENTORY_MISMATCH')
    if not set(fixture_ids) <= set(local_rules) <= ids:
        raise ValueError('RULE_EVIDENCE_MISMATCH')
    for entry in entries:
        mr = entry['number']
        count = historical_counts.get(mr, 0)
        native = native_count if mr == 'MR05' else 0
        results[mr] = dict(mr=mr, name=status_rows[mr]['名称'],
                           historical_implementation=True, historical_registry_id=entry['internal_id'],
                           registry_enabled=entry['enabled'], historical_verified_actions=count,
                           public_analysis_reference=status_rows[mr]['复用接口'],
                           local_rule=local_rules.get(mr), compiled_fixture=mr in fixture_ids,
                           native_edit_verified_actions=native,
                           native_oracle_verified_actions=native, native_engineering_observations=native,
                           historical_oracle_route=bool(entry['enabled'] and count),
                           protocols={
                               'historical_v1': 'ACTION_PREFLIGHT_REQUIRED' if entry['enabled'] and count
                               else 'INELIGIBLE',
                               'native_mr05_frozen': 'FROZEN_REPLAY_ONLY' if native else 'INELIGIBLE',
                               'local_rule_v1': 'LOCAL_ONLY' if mr in local_rules else 'UNAVAILABLE',
                               'formal_new_action': 'INELIGIBLE_UNTIL_ACTION_CERTIFICATE'},
                           historical_reason=entry['reason'])
    return results


@dataclass(frozen=True)
class VerifiedHistoricalAction:
    action_id: str
    mr: str
    source_sha256: str
    oracle_sha256: str
    variant_sha256: str


def verify_historical_action(record, witness, oracle_bytes, barrier, admission, seed, registry):
    """Require ledger, admitted P0, and a successful version-specific witness replay."""
    if json.loads(oracle_bytes) != witness:
        raise ValueError('ORACLE_BYTES_WITNESS_MISMATCH')
    hashes = dict(s_file=witness['s_sha256'], p0_file=witness['p0_sha256'],
                  p1_file=witness['p1_sha256'])
    oracle_hash = digest(oracle_bytes)
    entry = next((e for e in registry.config['entries']
                  if e['number'] == record['mr'] and e['enabled']), None)
    checks = admission.get('checks') or {}
    if (entry is None or witness['mr_id'] != entry['internal_id']
            or record['seed_id'] != seed['seed_id']
            or witness['s_file'] != seed['source'] or hashes['s_file'] != seed['sha256']
            or hashes['p1_file'] != record['p1_sha256']
            or oracle_hash != record['oracle_sha256'] or oracle_hash != barrier['oracle_sha256']
            or barrier.get('persisted_before_P1_compilation') is not True
            or barrier.get('replay') is not True or admission.get('status') != 'valid'
            or admission.get('sha256') != hashes['p0_file']
            or set(checks) != {'gcc', 'clang'}
            or any(c['returncode'] != 0 or c['status'] != 'ok' for c in checks.values())
            or any(digest(Path(witness[key]).read_bytes()) != expected for key, expected in hashes.items())
            or not registry.replay(witness)):
        raise ValueError('HISTORICAL_PREFLIGHT_UNPROVED')
    return VerifiedHistoricalAction(record['action_id'], record['mr'], hashes['s_file'],
                                    oracle_hash, hashes['p1_file'])


def qualify_for_execution(capability, regime, *, verified_action=None):
    """Capability eligibility is necessary; a versioned action must also verify."""
    if regime not in REGIMES:
        raise ValueError('UNKNOWN_EXECUTION_REGIME')
    state = capability['protocols'][regime]
    if state != 'ACTION_PREFLIGHT_REQUIRED':
        return dict(executable=False, state=state)
    if not isinstance(verified_action, VerifiedHistoricalAction) or verified_action.mr != capability['mr']:
        return dict(executable=False, state='ACTION_EVIDENCE_INCOMPLETE')
    return dict(executable=True, state='ACTION_VERIFIED_WITHIN_HISTORICAL_PROFILE',
                action_id=verified_action.action_id)


def check_command(process, executable, path, *, runtime=None):
    """Permit only the recorded syntax-only invocation and exact input file."""
    wanted = [str(executable), *FLAGS]
    if runtime is not None:
        wanted.extend(('-I', str(runtime)))
    wanted.append(str(path))
    if process.get('command') != wanted:
        raise ValueError('RECEIPT_COMMAND_MISMATCH')


def check_view(view, path, source):
    seen = set()
    for target in view['targets']:
        if target['target_id'] in seen or not target['anchors']:
            raise ValueError('TARGET_IDENTITY_INVALID')
        seen.add(target['target_id'])
        expression = target['expression']
        start, end = expression['start_offset'], expression['end_offset']
        if not 0 <= start < end <= len(source):
            raise ValueError('TARGET_RANGE_INVALID')
        for anchor in target['anchors']:
            offset, status = byte_location(source, anchor['line'], anchor['column'], 'utf8-byte-column')
            if (anchor['file'] != str(path) or status != 'EXACT' or offset != anchor['offset']
                    or not start <= offset < end):
                raise ValueError('ORACLE_ANCHOR_NOT_SOURCE_BOUND')


def replay_observation(*, source_path, source_sha256, oracle, process, compiler,
                       executable, reference, runtime=None, rule_set='stage7a-c11-v1',
                       semantic_context=None, identifiers=None):
    """Transport raw captured diagnostics through the unchanged strict comparator."""
    path = Path(source_path).resolve()
    source = path.read_bytes()
    if digest(source) != source_sha256:
        raise ValueError('REPLAY_SOURCE_HASH_MISMATCH')
    check_command(process, executable, path, runtime=runtime)
    if oracle is None:
        raise ValueError('INDEPENDENT_ORACLE_REQUIRED')
    check_view(oracle, path, source)
    parsed = parse(process, compiler, VERSIONS[compiler], reference, {str(path): source},
                   identifiers=identifiers, rule_set=rule_set, semantic_context=semantic_context)
    strict = compare(oracle, parsed)
    errors = [d for d in parsed['diagnostics'] if d['severity'] in {'error', 'fatal error'}]
    acceptance = (process['status'] == 'ok' and process['returncode'] == 0 and not errors)
    manual_review = bool(strict['anomaly_types']) or (not oracle['targets'] and not acceptance)
    return dict(schema='stage10-offline-evidence-v1', source_sha256=source_sha256,
                parsed=parsed, strict=strict, positive_production_eligible=False,
                acceptance=acceptance, requires_review=manual_review)
