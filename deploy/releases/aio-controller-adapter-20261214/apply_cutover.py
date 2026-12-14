"""Operator-only, service-scoped cutover; secrets never leave the VM."""
import copy
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

SERVICE = 'advertiser-sync'
CONTAINER = 'integration-task-manager-aio-advertiser-sync-1'
BASELINE = 'sha256:41ba14f73c658327a21f9ae896bd26a3d2202d5548987f7c4f4f398b8c7d0187'
IMAGE = 'sha256:b8347c58eb263424ee4dcb8468314c2d15bf865440d35195d03ffb76ca6d359b'
ROOT = Path('/opt/team-activity-prod/changes/aio-controller-advertiser-cutover-20261214')
ACTIVE = Path('/opt/team-activity-prod/compose.private.json')
CHANGED_ENV = frozenset({'AIO_ADVERTISER_CONTROLLER_ENABLED', 'AIO_CONTROLLER_BASE_URL',
                         'AIO_CONTROLLER_SERVICE_TOKEN', 'AIO_CONTROLLER_MAX_WAIT_SECONDS', 'AIO_TOKEN'})


def merged_config(current, baseline, candidate):
    old = baseline['services'][SERVICE]
    new = candidate['services'][SERVICE]
    if current['services'][SERVICE] != old or old['image'] != BASELINE or new['image'] != IMAGE:
        raise ValueError('service baseline drift')
    # Only image and the documented transport settings may differ.
    expected = copy.deepcopy(old)
    expected['image'] = IMAGE
    for key in CHANGED_ENV:
        expected['environment'][key] = new['environment'][key]
    if expected != new:
        raise ValueError('unexpected service change')
    env = new['environment']
    if (env['AIO_ADVERTISER_CONTROLLER_ENABLED'] != 'true' or env['AIO_TOKEN'] != ''
            or env['AIO_CONTROLLER_BASE_URL'] != 'https://explorer.wisd.me'
            or env['AIO_CONTROLLER_MAX_WAIT_SECONDS'] != '600'
            or not isinstance(env['AIO_CONTROLLER_SERVICE_TOKEN'], str)
            or len(env['AIO_CONTROLLER_SERVICE_TOKEN']) < 32):
        raise ValueError('invalid controller configuration')
    result = copy.deepcopy(current)
    result['services'][SERVICE] = copy.deepcopy(new)
    return result


def restored_config(current, applied, previous):
    if current['services'][SERVICE] != applied['services'][SERVICE]:
        raise ValueError('rollback service drift')
    result = copy.deepcopy(current)
    result['services'][SERVICE] = copy.deepcopy(previous['services'][SERVICE])
    return result


def private_file(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077:
        raise ValueError('private regular file required')


def atomic_config(path, config, expected):
    private_file(path)
    fd, temporary = tempfile.mkstemp(prefix='.aio-cutover-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as output:
            os.fchmod(output.fileno(), 0o600)
            json.dump(config, output, ensure_ascii=False, indent=2)
            output.write('\n'); output.flush(); os.fsync(output.fileno())
        if path.read_bytes() != expected:
            raise ValueError('active config changed concurrently')
        os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def run(command, log, timeout=60):
    return subprocess.check_output(command, stderr=log, timeout=timeout, text=True)


def containers(log):
    names = run(['docker', 'ps', '-aq'], log).split()
    values = json.loads(run(['docker', 'inspect', *names], log))
    return {v['Name'].lstrip('/'): v for v in values}


def snapshot(values):
    return {name: {'id': v['Id'], 'image': v['Image'], 'started_at': v['State']['StartedAt'],
                   'status': v['State']['Status'], 'restarts': v['RestartCount']}
            for name, v in values.items()}


def recreate(log):
    run(['docker', 'compose', '-f', str(ACTIVE), 'up', '-d', '--no-deps', '--no-build', SERVICE], log, 90)


def apply():
    if os.geteuid() != 0 or len(sys.argv) != 1:
        raise ValueError('root operator invocation required')
    os.umask(0o077)
    with (ROOT/'apply.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if (ROOT/'APPLIED.json').exists():
            raise ValueError('cutover already applied; inspect receipt')
        for path in (ACTIVE, ROOT/'compose.before.private.json', ROOT/'compose.controller.private.json',
                     ROOT/'preflight-link.private.json'):
            private_file(path)
        raw = ACTIVE.read_bytes()
        previous = json.loads(raw)
        candidate_raw = (ROOT/'compose.controller.private.json').read_bytes()
        candidate = json.loads(candidate_raw)
        link = json.loads((ROOT/'preflight-link.private.json').read_text())
        if link['candidate_sha256'] != hashlib.sha256(candidate_raw).hexdigest():
            raise ValueError('preflight candidate drift')
        verified = json.loads((ROOT/'PREFLIGHT_VERIFIED.json').read_text())
        checked_at = datetime.fromisoformat(verified['verified_at'])
        if not verified['passed'] or (datetime.now(timezone.utc)-checked_at).total_seconds() > 3600:
            raise ValueError('fresh preflight required')
        target = merged_config(previous, json.loads((ROOT/'compose.before.private.json').read_text()), candidate)
        # Fresh checkpoint preserves any unrelated changes since preparation.
        backup = ROOT/'compose.preapply.private.json'
        with backup.open('x') as output:
            output.write(raw.decode('utf-8'))
        with (ROOT/'apply.private.log').open('xb') as log:
            before = containers(log)
            worker = before[CONTAINER]
            if worker['Image'] != BASELINE or not worker['State']['Running']:
                raise ValueError('running worker baseline drift')
            (ROOT/'containers.preapply.private.json').write_text(json.dumps(snapshot(before)))
            # Candidate must resolve before it replaces active configuration.
            run(['docker', 'compose', '--profile', '*', '-f', str(ROOT/'compose.controller.private.json'),
                 'config', '--quiet'], log)
            atomic_config(ACTIVE, target, raw)
            installed = ACTIVE.read_bytes()
            try:
                resolved = json.loads(run(['docker', 'compose', '--profile', '*', '-f', str(ACTIVE),
                                          'config', '--format', 'json'], log))['services'][SERVICE]
                env = resolved['environment']
                if (resolved['image'] != IMAGE or env['AIO_TOKEN'] != ''
                        or env['AIO_CONTROLLER_SERVICE_TOKEN'] != candidate['services'][SERVICE]['environment']['AIO_CONTROLLER_SERVICE_TOKEN']):
                    raise ValueError('resolved configuration drift')
                recreate(log)
                time.sleep(5)
                after = containers(log)
                live = after[CONTAINER]
                runtime_env = dict(value.split('=', 1) for value in live['Config']['Env'])
                if (live['Image'] != IMAGE or not live['State']['Running'] or live['RestartCount'] != 0
                        or runtime_env.get('AIO_ADVERTISER_CONTROLLER_ENABLED') != 'true'
                        or runtime_env.get('AIO_TOKEN') != '' or ACTIVE.read_bytes() != installed):
                    raise ValueError('runtime verification failed')
                other_before = {k:v for k,v in snapshot(before).items() if k != CONTAINER}
                other_after = {k:v for k,v in snapshot(after).items() if k != CONTAINER}
                if other_before != other_after:
                    raise ValueError('unrelated container changed')
            except Exception:
                # Restore only this service, rebasing on any unrelated config edits.
                current_raw = ACTIVE.read_bytes()
                restored = restored_config(json.loads(current_raw), target, previous)
                atomic_config(ACTIVE, restored, current_raw)
                recreate(log)
                (ROOT/'ROLLED_BACK.json').write_text(json.dumps({'rolled_back': True, 'service': SERVICE}))
                raise
            receipt = {'applied': True, 'service': SERVICE, 'worker_image': IMAGE,
                       'worker_running': True, 'worker_restarts': 0, 'controller_enabled': True,
                       'direct_aio_token_blank': True, 'other_containers_unchanged': len(other_before),
                       'started_at': live['State']['StartedAt'], 'applied_at': datetime.now(timezone.utc).isoformat(),
                       'schema_changes': 0, 'telegram_requests_from_verification': 0}
            (ROOT/'APPLIED.json').write_text(json.dumps(receipt, indent=2))
            print(json.dumps(receipt))


if __name__ == '__main__':
    try:
        apply()
    except Exception:
        print('{"applied":false,"error":"cutover_failed_inspect_private_receipt"}')
        raise SystemExit(2)
