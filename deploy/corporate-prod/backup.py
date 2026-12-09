"""Team Activity logical DR backup: private staging, crypt/S3, read-back, commit marker.

No retention deletion and no interaction with AIO API. Backup payloads stay on
the server/S3. Recovery configuration must already be escrowed off this host.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import time

CONFIG = Path('/etc/team-activity-s3/rclone.conf')
STATE = Path('/var/lib/team-activity-s3-backup')
DISK = Path('/')
STAGING = Path('/opt/team-activity-prod/backup-staging')
PG = 'team-activity-trial-postgres-1'
REMOTE = 'production:daily/'
PG_IMAGE = 'postgres:16-bookworm'
DEPLOYMENT = Path('/opt/team-activity-prod')
ESCROW = Path('/etc/team-activity-s3/recovery-escrow.sha256')
SQLITE_ROOTS = [Path('/var/lib/team-activity-daily-report'), Path('/var/lib/team-activity-analytics/destinations'), Path('/opt/team-activity-prod/analytics/private/session')]
SKIP = {'.venv', 'venv', '.git', '__pycache__', 'node_modules', 'maintenance', 'backups'}


def utc():
    return datetime.now(timezone.utc).isoformat()


def sha256(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        while data := f.read(1024 * 1024):
            h.update(data)
    return h.hexdigest()


class Backup:
    def __init__(self):
        os.umask(0o077)
        STATE.mkdir(mode=0o700, exist_ok=True)
        self.lock = (STATE / 'backup.lock').open('w')
        fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
        self.db = sqlite3.connect(STATE / 'state.sqlite3')
        self.db.execute('CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, started TEXT, updated TEXT, status TEXT, phase TEXT, current_bytes INTEGER DEFAULT 0, error TEXT)')
        self.db.execute('CREATE TABLE IF NOT EXISTS image_sets (id TEXT PRIMARY KEY, remote TEXT, size_bytes INTEGER, sha256 TEXT, verified_at TEXT)')
        self.db.execute('INSERT INTO runs (id,started,updated,status,phase) VALUES (?,?,?,?,?)', (self.run_id, utc(), utc(), 'running', 'preflight'))
        self.db.commit()
        self.work = STAGING / self.run_id
        self.log = (STATE / (self.run_id + '.log')).open('ab', buffering=0)
        self.files = []

    def phase(self, phase, **fields):
        self.db.execute('UPDATE runs SET phase=?,updated=?,current_bytes=? WHERE id=?', (phase, utc(), fields.get('current_bytes', 0), self.run_id))
        self.db.commit()
        print(f'BACKUP_PHASE run={self.run_id} phase={phase}', flush=True)

    def command(self, args, *, output=None, input_file=None):
        with (input_file.open('rb') if input_file else open(os.devnull, 'rb')) as source:
            p = subprocess.run(args, stdin=source, stdout=output if output is not None else subprocess.DEVNULL, stderr=self.log)
        if p.returncode:
            raise RuntimeError(f'Command failed ({args[0]}, status={p.returncode}); see private server log')

    def capture(self, args):
        p = subprocess.run(args, stdout=subprocess.PIPE, stderr=self.log)
        if p.returncode:
            raise RuntimeError(f'Command failed ({args[0]}, status={p.returncode}); see private server log')
        return p.stdout

    def rclone(self, *args):
        return ['rclone', '--config', str(CONFIG), '--contimeout', '15s', '--timeout', '2m', '--retries', '3', '--low-level-retries', '5', '--bwlimit', '12M', '--buffer-size', '8M', '--s3-upload-concurrency', '2', '--s3-chunk-size', '16M', *args]

    def upload(self, path, remote):
        self.phase('upload:' + path.name, current_bytes=path.stat().st_size)
        digest = sha256(path)
        self.command(self.rclone('copyto', str(path), REMOTE + remote))
        self.phase('readback:' + path.name, current_bytes=path.stat().st_size)
        p = subprocess.Popen(self.rclone('cat', REMOTE + remote), stdout=subprocess.PIPE, stderr=self.log)
        h = hashlib.sha256()
        size = 0
        try:
            while data := p.stdout.read(1024 * 1024):
                h.update(data)
                size += len(data)
        finally:
            p.stdout.close()
            rc = p.wait()
        if rc or size != path.stat().st_size or h.hexdigest() != digest:
            raise RuntimeError('S3 read-back mismatch: ' + path.name)
        item = {'name': path.name, 'remote': remote, 'size_bytes': size, 'sha256': digest, 'readback_verified_at': utc()}
        self.files.append(item)
        path.unlink()  # Only this run's newly created, verified staging file.
        return item

    def produce(self, name, args, validator=None, remote=None):
        if Path(name).name != name:
            raise ValueError('Invalid staging filename')
        self.phase('create:' + name)
        path = self.work / name
        if shutil.disk_usage(DISK).free < 4 * 1024**3:
            raise RuntimeError('Backup staging needs at least 4 GiB free on data volume')
        with path.open('xb') as out:
            p = subprocess.Popen(args, stdout=out, stderr=self.log)
            while p.poll() is None:
                self.db.execute('UPDATE runs SET updated=?,current_bytes=? WHERE id=?', (utc(), path.stat().st_size, self.run_id))
                self.db.commit()
                if shutil.disk_usage(DISK).free < 2 * 1024**3:
                    p.terminate()
                    p.wait()
                    raise RuntimeError('Stopped backup before staging exhausted live DB disk')
                time.sleep(2)
            if p.returncode:
                raise RuntimeError(f'Backup producer failed: {name}; see private server log')
            out.flush()
            os.fsync(out.fileno())
        if not path.stat().st_size:
            raise RuntimeError('Empty backup artifact: ' + name)
        if validator:
            self.phase('validate:' + name)
            self.command(validator, input_file=path)
        return self.upload(path, remote or self.run_id + '/' + name)

    def snapshot_sqlite(self):
        folder = self.work / 'sqlite-snapshots'
        folder.mkdir(mode=0o700)
        self.sqlite_excludes = []
        for base in SQLITE_ROOTS:
            if not base.exists():
                continue
            for source in sorted(base.rglob('*')):
                if (not source.is_file() or source.is_symlink()
                        or source.suffix not in ('.sqlite', '.sqlite3', '.db', '.session')
                        or any(part in SKIP for part in source.relative_to(base).parts)):
                    continue
                with source.open('rb') as header:
                    if header.read(16) != b'SQLite format 3\x00':
                        continue
                target = folder / source.relative_to('/')
                target.parent.mkdir(parents=True, exist_ok=True)
                with sqlite3.connect(source.as_uri() + '?mode=ro', uri=True, timeout=30) as src:
                    with sqlite3.connect(target) as dst:
                        src.backup(dst)
                        if dst.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                            raise RuntimeError('SQLite snapshot failed integrity check')
                self.sqlite_excludes.extend(str(source).lstrip('/') + suffix for suffix in ('', '-wal', '-shm', '-journal'))
        return folder

    def image_bundle(self, images):
        image_refs = sorted({ref for i in images for ref in (i.get('RepoTags') or [i['Id']])})
        image_set = hashlib.sha256(json.dumps([(i['Id'], sorted(i.get('RepoTags') or [])) for i in sorted(images, key=lambda i:i['Id'])]).encode()).hexdigest()
        remote = 'images/' + image_set + '-' + self.run_id + '.tar.gz'
        previous = self.db.execute('SELECT remote,size_bytes,sha256,verified_at FROM image_sets WHERE id=?', (image_set,)).fetchone()
        if previous:
            remote = previous[0]
            # Refer only to an already read-back-verified immutable image bundle.
            stat = json.loads(self.capture(self.rclone('lsjson', REMOTE + remote, '--stat')))
            if stat.get('Size') != previous[1]:
                raise RuntimeError('Previously verified image bundle size changed')
            self.files.append({'name':'docker-images.tar.gz','remote':remote,'size_bytes':previous[1],'sha256':previous[2],'readback_verified_at':previous[3],'reused':True})
        else:
            import shlex
            cmd = 'docker image save ' + ' '.join(shlex.quote(i) for i in image_refs) + ' | gzip -1'
            item = self.produce('docker-images.tar.gz', ['nice', '-n', '19', 'bash', '-o', 'pipefail', '-c', cmd], ['tar', '-tzf', '-'], remote=remote)
            self.db.execute('INSERT INTO image_sets VALUES (?,?,?,?,?)', (image_set,remote,item['size_bytes'],item['sha256'],item['readback_verified_at']))
            self.db.commit()

    def run(self):
        try:
            if not CONFIG.is_file() or CONFIG.stat().st_mode & 0o077:
                raise RuntimeError('Missing or non-private S3 configuration')
            if not ESCROW.is_file() or ESCROW.read_text().strip() != sha256(CONFIG):
                raise RuntimeError('Off-host crypt recovery key must be verified first')
            if not DEPLOYMENT.is_dir():
                raise RuntimeError('Deployment is not present')
            STAGING.mkdir(mode=0o700, exist_ok=True)
            self.work.mkdir(mode=0o700)
            databases = self.capture(['docker', 'exec', PG, 'psql', '-X', '-U', 'activity_admin', '-d', 'postgres', '-Atc', 'SELECT datname FROM pg_database WHERE NOT datistemplate AND datallowconn ORDER BY datname']).decode().splitlines()
            if not databases or any(not re.fullmatch(r'[A-Za-z0-9_-]+', name) for name in databases):
                raise RuntimeError('Unexpected database list')
            # An online pg_dump gets a consistent snapshot of its own database.
            # It does not copy live PostgreSQL files or stop ingestion.
            self.produce('postgres-globals.sql', ['docker', 'exec', PG, 'pg_dumpall', '-U', 'activity_admin', '--globals-only'])
            for database in databases:
                self.produce(database + '.dump', ['docker', 'exec', PG, 'nice', '-n', '19', 'pg_dump', '-U', 'activity_admin', '--format=custom', '--compress=1', '--lock-wait-timeout=60s', '--dbname=' + database], ['docker', 'run', '--rm', '--network', 'none', '--cpus', '0.5', '--memory', '256m', '-i', PG_IMAGE, 'pg_restore', '--exit-on-error', '--file=/dev/null'])
            inventory = {}
            for kind, command in [('containers', ['docker','ps','-aq']), ('images', ['docker','image','ls','-q','--no-trunc']), ('volumes', ['docker','volume','ls','-q']), ('networks', ['docker','network','ls','-q'])]:
                if kind == 'containers':
                    command += ['--filter', 'label=com.docker.compose.project=team-activity-prod']
                if kind == 'images':
                    compose = json.loads((DEPLOYMENT / 'compose.private.json').read_text())
                    ids = sorted({service['image'] for service in compose['services'].values()})
                else:
                    ids = sorted(set(self.capture(command).decode().split()))
                inspect = ['docker', 'inspect'] if kind == 'containers' else ['docker', kind[:-1] if kind != 'images' else 'image', 'inspect']
                inventory[kind] = json.loads(self.capture(inspect + ids)) if ids else []
            inventory['created_utc'] = utc()
            p = self.work / 'inventory.json'
            p.write_text(json.dumps(inventory), encoding='utf-8')
            self.upload(p, self.run_id + '/inventory.json')
            snap = self.snapshot_sqlite()
            self.produce('sqlite-snapshots.tar.gz', ['tar', '-czf', '-', '-C', str(snap), '.'], ['tar', '-tzf', '-'])
            shutil.rmtree(snap)  # Exact new run directory, never application state.
            paths = ['home/teamactivity/integration-task-manager', 'home/teamactivity/dest-bot-miniapp',
                     'home/teamactivity/team-activity-daily-report', 'home/teamactivity/ui-state',
                     'home/teamactivity/.config/integration-task-manager', 'home/teamactivity/.config/dest-bot-miniapp',
                     'usr/local/libexec/team-activity',
                     'opt/team-activity-prod/compose.private.json', 'opt/team-activity-prod/Caddyfile',
                     'opt/team-activity-prod/tools', 'etc/team-activity-s3', 'etc/team-activity-access',
                     'etc/team-activity-lead', 'var/lib/team-activity-daily-report',
                     'opt/team-activity-prod/analytics', 'var/lib/team-activity-analytics']
            for pattern in ('team-activity-*.service', 'team-activity-*.timer', 'team-activity-*.target',
                            'team-activity-s3-backup.*'):
                paths.extend(str(p).lstrip('/') for p in Path('/etc/systemd/system').glob(pattern) if p.is_file())
            paths = [p for p in paths if Path('/' + p).exists()]
            exclude = ['--exclude=home/teamactivity/maintenance', '--exclude=home/teamactivity/backups',
                       '--exclude=*/.venv', '--exclude=*/venv', '--exclude=*/node_modules',
                       '--exclude=*/.git', '--exclude=*/__pycache__', '--exclude=*.log',
                       '--exclude=*/.cache', '--exclude=*/logs/*']
            exclude.extend('--exclude=' + path for path in self.sqlite_excludes)
            self.produce('host-files.tar.gz', ['tar', '--acls', '--xattrs', '--numeric-owner',
                *exclude, '-C', '/', '-czf', '-', *paths], ['tar', '-tzf', '-'])
            self.image_bundle(inventory['images'])
            manifest = {'run_id':self.run_id,'source':'task-manager-test/1000', 'deployment_mode':'production' if (DEPLOYMENT / 'ACTIVE').exists() else 'standby','created_utc':utc(),'databases':databases,'pg_version':self.capture(['docker','exec',PG,'postgres','--version']).decode().strip(),'files':list(self.files),'validation':{'all_objects_decrypted_and_sha256_verified':True,'pg_archives_fully_decoded':True,'actual_database_restore_performed':False},'recovery_key_host':'owner PC / Team-Activity-Prod-Recovery-20261203','retention_deletion':False}
            p = self.work / 'manifest.json'
            p.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
            self.upload(p, self.run_id + '/manifest.json')
            p = self.work / 'READY'
            p.write_text('content_verified=' + self.run_id + '\nactual_restore_test=false\n', encoding='utf-8')
            self.upload(p, self.run_id + '/READY')
            self.work.rmdir()
            self.db.execute('UPDATE runs SET status=?,phase=?,updated=?,current_bytes=0 WHERE id=?', ('complete','content_verified',utc(),self.run_id))
            self.db.commit()
            print('S3_BACKUP_CONTENT_VERIFIED run=' + self.run_id, flush=True)
        except Exception as exc:
            self.db.execute('UPDATE runs SET status=?,error=?,updated=? WHERE id=?', ('failed',str(exc),utc(),self.run_id))
            self.db.commit()
            print('S3_BACKUP_FAILED run=' + self.run_id + ' reason=' + str(exc), flush=True)
            raise


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--status', action='store_true')
    args = p.parse_args()
    if args.status:
        with sqlite3.connect('file:' + str(STATE / 'state.sqlite3') + '?mode=ro', uri=True) as db:
            db.row_factory = sqlite3.Row
            row = db.execute('SELECT * FROM runs ORDER BY started DESC LIMIT 1').fetchone()
            print(json.dumps(dict(row) if row else {}, indent=2))
    else:
        Backup().run()


if __name__ == '__main__':
    main()
