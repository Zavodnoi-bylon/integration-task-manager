"""Root-only stdin receiver. Writes an inactive private candidate, never active config."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

ACTIVE_CONFIG = Path('/opt/team-activity-prod/compose.private.json')
SERVICE = 'advertiser-sync'
BASELINE_IMAGE = 'sha256:41ba14f73c658327a21f9ae896bd26a3d2202d5548987f7c4f4f398b8c7d0187'
CANDIDATE_IMAGE = 'sha256:83e71ac4c7e01dece265106c32e920accf5652fb3793a1e4e9126567b6da3cd9'
ORIGIN = 'https://explorer.wisd.me'
MAX_TOKEN_BYTES = 4096
SUCCESS = '{"ok":true,"candidate_prepared":true,"runtime_changed":false}\n'
FAILURE = '{"ok":false,"candidate_prepared":false,"runtime_changed":false}\n'


def credential_from_stdin(raw: bytes) -> str:
    token = raw.removesuffix(b'\n').removesuffix(b'\r')
    if not 32 <= len(token) <= MAX_TOKEN_BYTES or not all(33 <= value <= 126 for value in token):
        raise ValueError('invalid credential')
    return token.decode('ascii')


def prepare_candidate(config: dict, token: str) -> dict:
    source = config['services'][SERVICE]
    if (source['image'] != BASELINE_IMAGE
            or source.get('container_name') != 'integration-task-manager-aio-advertiser-sync-1'
            or source.get('command') != ['python', '-m', 'app.workers.aio_advertisers']):
        raise ValueError('baseline mismatch')
    env = source.get('environment')
    if not isinstance(env, dict) or str(env.get('AIO_ADVERTISER_CONTROLLER_ENABLED', 'false')).lower() not in {'false','0','no','off'}:
        raise ValueError('baseline mismatch')
    candidate = copy.deepcopy(config)
    service = candidate['services'][SERVICE]
    service['image'] = CANDIDATE_IMAGE
    service['environment'].update({
        'AIO_ADVERTISER_CONTROLLER_ENABLED': 'true',
        'AIO_CONTROLLER_BASE_URL': ORIGIN,
        'AIO_CONTROLLER_SERVICE_TOKEN': token,
        'AIO_CONTROLLER_MAX_WAIT_SECONDS': '600',
        # Override any inherited direct key. The old private config is preserved
        # for deliberate rollback; it is never used as an automatic fallback.
        'AIO_TOKEN': '',
    })
    return candidate


def private_file(path: Path) -> None:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError('private regular file required')


def store_candidate(source: Path, target: Path, raw: bytes) -> None:
    token = credential_from_stdin(raw)
    if source == target:
        raise ValueError('inactive candidate required')
    directory = target.parent
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError('private directory required')
    private_file(source)
    if target.exists() or target.is_symlink():
        private_file(target)
    original = source.read_bytes()
    candidate = prepare_candidate(json.loads(original), token)
    descriptor, temporary = tempfile.mkstemp(prefix='.receiver-', dir=directory)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as output:
            os.fchmod(output.fileno(), 0o600)
            json.dump(candidate, output, ensure_ascii=False, indent=2)
            output.write('\n'); output.flush(); os.fsync(output.fileno())
        if source.read_bytes() != original:
            raise ValueError('active configuration changed')
        os.replace(temporary, target)
        parent = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main() -> int:
    os.umask(0o077)
    try:
        if len(sys.argv) != 1 or os.geteuid() != 0:
            raise ValueError('root stdin invocation required')
        directory = Path(__file__).resolve().parent
        raw = sys.stdin.buffer.read(MAX_TOKEN_BYTES + 3)
        store_candidate(ACTIVE_CONFIG, directory/'compose.controller.private.json', raw)
    except Exception:
        sys.stdout.write(FAILURE)
        return 2
    sys.stdout.write(SUCCESS)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
