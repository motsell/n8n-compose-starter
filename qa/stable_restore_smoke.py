"""Manual public CI rehearsal with synthetic data on a disposable GitHub VM.

No published ports, external integrations, real accounts or uploaded artifacts.
This is a PostgreSQL + n8n lab, not a full Caddy/starter/performance test.
"""
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import secrets
import subprocess
import sys
import tarfile
import tempfile
import uuid


ORIGIN = 'n8nio/n8n:2.49.9@sha256:928aece384343f401b41254deb749773ac0eae50a2b9cbd54b130833746d0894'
TARGET = 'n8nio/n8n:3.4.2@sha256:fd276acacc09fa2f43805b7c61d4a98e21274a97f5d007255a254e6adf044221'
PG = 'postgres:17-alpine@sha256:e80acae3f1109e8e4533618b594918936f2858c63afc7204c4773148a673add8'
INIT_SHA = '93b8b467fe2d10bec03dfc8c92e30dc2357ae11ea910ee9cdf131837d752b1a6'
LIMIT = 64 * 1024 * 1024
ROOT = Path(__file__).resolve().parents[1]
DATA = '/home/node/.n8n'


class Failed(Exception):
    pass


def need(condition, label):
    if not condition:
        raise Failed(label)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def allowed_runner(env, platform, uid):
    expected = {'GITHUB_ACTIONS': 'true', 'GITHUB_REPOSITORY': 'motsell/n8n-compose-starter',
                'GITHUB_EVENT_NAME': 'workflow_dispatch', 'GITHUB_REF': 'refs/heads/main',
                'RUNNER_ENVIRONMENT': 'github-hosted', 'RUNNER_OS': 'Linux', 'RUNNER_ARCH': 'X64',
                'GITHUB_ACTOR': 'motsell', 'GITHUB_TRIGGERING_ACTOR': 'motsell', 'GITHUB_RUN_ATTEMPT': '1'}
    return (platform.startswith('linux') and uid != 0 and all(env.get(k) == v for k, v in expected.items())
            and env.get('GITHUB_RUN_ID', '').isdigit()
            and not any(k.startswith(('DOCKER_', 'COMPOSE_')) for k in env))


def invoke(args, label, data=None, timeout=60, limit=LIMIT):
    # Do not carry a CI token or unrelated environment variables into children.
    env = {k: os.environ[k] for k in ('PATH', 'HOME') if k in os.environ}
    env['LC_ALL'] = 'C.UTF-8'
    try:
        result = subprocess.run(args, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                timeout=timeout, env=env, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise Failed(label) from None
    need(result.returncode == 0 and len(result.stdout) <= limit, label)
    return result.stdout


def fixture_document(image, init_path, keys):
    need(image in (ORIGIN, TARGET), 'unexpected image')
    return {'services': {
        'postgres': {'image': PG, 'environment': {'POSTGRES_DB': 'n8n', 'POSTGRES_USER': 'postgres',
             'POSTGRES_PASSWORD': keys['admin'], 'N8N_DATABASE_PASSWORD': keys['db']},
            'volumes': [{'type': 'volume', 'source': 'db', 'target': '/var/lib/postgresql/data'},
                        {'type': 'bind', 'source': str(init_path), 'target': '/docker-entrypoint-initdb.d/10-n8n-role.sh', 'read_only': True}],
            'healthcheck': {'test': ['CMD-SHELL', 'pg_isready -h 127.0.0.1 -U postgres -d n8n'],
                            'interval': '3s', 'timeout': '5s', 'retries': 30}},
        'n8n': {'image': image, 'init': True, 'depends_on': {'postgres': {'condition': 'service_healthy'}},
            'environment': {'DB_TYPE': 'postgresdb', 'DB_POSTGRESDB_HOST': 'postgres', 'DB_POSTGRESDB_PORT': '5432',
                'DB_POSTGRESDB_DATABASE': 'n8n', 'DB_POSTGRESDB_USER': 'n8n_app', 'DB_POSTGRESDB_PASSWORD': keys['db'],
                'N8N_ENCRYPTION_KEY': keys['encryption'], 'N8N_HOST': 'localhost', 'N8N_PORT': '5678',
                'N8N_PROTOCOL': 'http', 'N8N_EDITOR_BASE_URL': 'http://localhost:5678/', 'WEBHOOK_URL': 'http://localhost:5678/',
                'N8N_SECURE_COOKIE': 'false', 'N8N_ENFORCE_SETTINGS_FILE_PERMISSIONS': 'true',
                'N8N_DIAGNOSTICS_ENABLED': 'false', 'N8N_VERSION_NOTIFICATIONS_ENABLED': 'false',
                'N8N_PERSONALIZATION_ENABLED': 'false', 'N8N_TEMPLATES_ENABLED': 'false',
                'EXECUTIONS_DATA_PRUNE': 'false', 'EXECUTIONS_DATA_SAVE_ON_SUCCESS': 'all', 'GENERIC_TIMEZONE': 'UTC', 'TZ': 'UTC'},
            'volumes': [{'type': 'volume', 'source': 'app', 'target': DATA, 'volume': {'nocopy': True}}],
            'healthcheck': {'test': ['CMD', 'node', '-e', "fetch('http://127.0.0.1:5678/healthz/readiness').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"],
                            'interval': '5s', 'timeout': '5s', 'retries': 30, 'start_period': '20s'}}},
        'volumes': {'db': {}, 'app': {}}, 'networks': {'default': {'internal': True}}}


def validate_compose(document, image, init_path):
    services = document['services']
    need(set(services) == {'postgres', 'n8n'} and services['postgres']['image'] == PG and
         services['n8n']['image'] == image, 'unexpected resolved services')
    need(set(document['networks']) == {'default'} and document['networks']['default']['internal'] is True,
         'network is not internal')
    need(set(document['volumes']) == {'db', 'app'} and all(not s.get('ports') and not s.get('privileged') and
         not s.get('network_mode') and not s.get('devices') and not s.get('cap_add') and not s.get('extra_hosts')
         for s in services.values()), 'unexpected exposure')
    for service in services.values():
        need(set(service.get('networks', {'default': {}})) == {'default'}, 'unexpected service network')
    pg_mounts = services['postgres']['volumes']; app_mounts = services['n8n']['volumes']
    need(len(pg_mounts) == 2 and len(app_mounts) == 1, 'unexpected mounts')
    need(any(v['type'] == 'volume' and v['source'] == 'db' and v['target'] == '/var/lib/postgresql/data' for v in pg_mounts)
         and any(v['type'] == 'bind' and v['source'] == str(init_path) and v['target'] == '/docker-entrypoint-initdb.d/10-n8n-role.sh' and v.get('read_only') is True for v in pg_mounts)
         and app_mounts[0]['type'] == 'volume' and app_mounts[0]['source'] == 'app' and app_mounts[0]['target'] == DATA,
         'unexpected resolved mount')


def validate_archive(raw):
    need(0 < len(raw) <= LIMIT, 'application archive bound')
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as archive:
        entries = archive.getmembers()
        need(0 < len(entries) <= 2000, 'application archive member bound')
        total = 0; seen = set()
        for entry in entries:
            path = PurePosixPath(entry.name)
            need(not path.is_absolute() and '..' not in path.parts and (entry.isfile() or entry.isdir()),
                 'unsafe application archive member')
            need(path not in seen, 'duplicate application archive member'); seen.add(path)
            need(entry.size >= 0 and entry.uid >= 0 and entry.gid >= 0, 'invalid archive metadata')
            total += entry.size
        need(total <= LIMIT, 'application archive expanded bound')
        need(any(PurePosixPath(x.name) == PurePosixPath('lab-marker.txt') and x.isfile() for x in entries), 'marker missing from archive')


def workflow_fixture(workflow_id, credential_id, path):
    return {'id': workflow_id, 'name': 'Synthetic restore smoke', 'active': False,
      'nodes': [
        {'id': str(uuid.uuid4()), 'name': 'Local webhook', 'type': 'n8n-nodes-base.webhook', 'typeVersion': 2.2,
         'position': [0, 0], 'webhookId': str(uuid.uuid4()),
         'parameters': {'httpMethod': 'GET', 'path': path, 'authentication': 'headerAuth', 'responseMode': 'responseNode', 'options': {}},
         'credentials': {'httpHeaderAuth': {'id': credential_id, 'name': 'Synthetic header QA'}}},
        {'id': str(uuid.uuid4()), 'name': 'Local reply', 'type': 'n8n-nodes-base.respondToWebhook', 'typeVersion': 1.5,
         'position': [200, 0], 'parameters': {'respondWith': 'json', 'responseBody': '{"ok":true,"marker":"synthetic"}', 'options': {}}}],
      'connections': {'Local webhook': {'main': [[{'node': 'Local reply', 'type': 'main', 'index': 0}]]}},
      'settings': {'executionOrder': 'v1', 'saveDataSuccessExecution': 'all'}}


# This client runs inside the task-owned n8n container. All requests are fixed
# to its own loopback, and cookies/responses stay inside the parent test process.
LOCAL_HTTP = r"""
const fs = require('node:fs');
(async () => {
  const q = JSON.parse(fs.readFileSync(0,'utf8'));
  if (!['GET','POST'].includes(q.method) || !(/^\/rest\/(owner\/setup|login)$/.test(q.path)||/^\/webhook\/lab-[a-f0-9]{16}$/.test(q.path))) process.exit(2);
  const r = await fetch('http://127.0.0.1:5678'+q.path, {method:q.method, redirect:'error', signal:AbortSignal.timeout(10000),
    headers:{...(q.body===null?{}:{'content-type':'application/json'}),...(q.cookie?{cookie:q.cookie}:{}),...(q.token?{'x-smoke-token':q.token}:{})},
    ...(q.body===null?{}:{body:JSON.stringify(q.body)})});
  const text=await r.text(); if(Buffer.byteLength(text)>262144) process.exit(3);
  let body=null; try{body=JSON.parse(text)}catch{}
  process.stdout.write(JSON.stringify({status:r.status,body,cookies:r.headers.getSetCookie()}));
})().catch(()=>process.exit(1));
"""


class Project:
    def __init__(self, directory, name, keys, init_path):
        self.directory, self.name, self.keys, self.init_path = directory, name, keys, init_path
        self.directory.mkdir(mode=0o700)
        self.config = directory / 'compose.json'
        self.started = False
        for kind in ('container', 'volume', 'network'):
            if kind == 'container':
                cmd = ['docker', 'ps', '-aq', '--filter', f'label=com.docker.compose.project={name}']
            else:
                cmd = ['docker', kind, 'ls', '-q', '--filter', f'label=com.docker.compose.project={name}']
            need(not invoke(cmd, 'project namespace check').strip(), 'project namespace collision')
        # Also exclude names that already exist without Compose project labels.
        volumes = invoke(['docker', 'volume', 'ls', '-q'], 'volume namespace check').decode().splitlines()
        networks = invoke(['docker', 'network', 'ls', '--format', '{{.Name}}'], 'network namespace check').decode().splitlines()
        need(not {f'{name}_db', f'{name}_app'}.intersection(volumes)
             and f'{name}_default' not in networks, 'project name collision')

    def compose(self, *args, data=None, timeout=60, limit=LIMIT):
        return invoke(['docker', 'compose', '-p', self.name, '-f', str(self.config), *args],
                      'compose operation failed', data, timeout, limit)

    def configure(self, image):
        self.config.write_text(json.dumps(fixture_document(image, self.init_path, self.keys)), encoding='utf-8')
        self.config.chmod(0o600)
        validate_compose(json.loads(self.compose('config', '--format', 'json')), image, self.init_path)

    def up(self, *services, extra=()):
        self.started = True
        self.compose('up', '-d', '--wait', '--wait-timeout', '150', '--pull', 'never', '--no-build', *extra, *services, timeout=170)

    def volume(self, part):
        need(part in ('db', 'app'), 'unknown volume')
        name = f'{self.name}_{part}'
        info = json.loads(invoke(['docker', 'volume', 'inspect', name], 'volume ownership check'))
        need(len(info) == 1 and info[0]['Name'] == name and info[0]['Labels'].get('com.docker.compose.project') == self.name
             and info[0]['Labels'].get('com.docker.compose.volume') == part, 'volume ownership mismatch')
        return name

    def app_helper(self, program, *args, readonly=True, data=None):
        volume = self.volume('app')
        mount = f'type=volume,source={volume},target=/data' + (',readonly' if readonly else '')
        return invoke(['docker', 'run', '--rm', '-i', '--network', 'none', '--read-only', '--user', '0',
                       '--security-opt', 'no-new-privileges:true', '--mount', mount, '--entrypoint', program, PG, *args],
                      'application volume operation', data)

    def prepare_app(self):
        self.started = True
        self.compose('create', '--no-build', 'n8n')
        self.volume('db')
        need(not self.app_helper('ls', '-A', '/data').strip(), 'fresh application volume not empty')
        self.app_helper('chown', '1000:1000', '/data', readonly=False)
        self.app_helper('chmod', '0700', '/data', readonly=False)

    def tar(self, raw=None):
        if raw is None:
            return self.app_helper('tar', '-C', '/data', '-cf', '-', '.')
        validate_archive(raw)
        need(not self.app_helper('ls', '-A', '/data').strip(), 'restore application volume not empty')
        return self.app_helper('tar', '-C', '/data', '-xpf', '-', readonly=False, data=raw)

    def http(self, method, path, body=None, cookie='', token=''):
        return json.loads(self.compose('exec', '-T', 'n8n', 'node', '-e', LOCAL_HTTP,
                         data=json.dumps({'method': method, 'path': path, 'body': body, 'cookie': cookie, 'token': token}).encode(), limit=524288))

    def sql(self, sql):
        return self.compose('exec', '-T', 'postgres', 'sh', '-ec',
            'PGPASSWORD="$N8N_DATABASE_PASSWORD" exec psql -X -qAt -h 127.0.0.1 -U n8n_app -d n8n -v ON_ERROR_STOP=1', data=sql.encode())

    def db_copy(self, raw=None):
        command = ('PGPASSWORD="$N8N_DATABASE_PASSWORD" exec pg_dump -Fc --no-owner --no-privileges -h 127.0.0.1 -U n8n_app -d n8n'
                   if raw is None else 'PGPASSWORD="$N8N_DATABASE_PASSWORD" exec pg_restore --exit-on-error --no-owner --no-privileges -h 127.0.0.1 -U n8n_app -d n8n')
        return self.compose('exec', '-T', 'postgres', 'sh', '-ec', command, data=raw)

    def cleanup(self):
        if self.started:
            # Unique initially empty scope; these are only this test's resources.
            self.compose('down', '-v', '--remove-orphans', timeout=40)


def owner_id(response, email):
    need(response['status'] == 200 and isinstance(response['body'], dict), 'owner request failed')
    data = response['body'].get('data', {})
    need(data.get('email') == email and data.get('role') == 'global:owner', 'owner identity mismatch')
    try:
        return str(uuid.UUID(data['id']))
    except (ValueError, KeyError, TypeError):
        raise Failed('invalid owner id') from None


def phase(project, name, version, state):
    output = project.compose('exec', '-T', 'n8n', 'n8n', '--version', limit=2048).decode().strip().splitlines()
    need(output and output[-1] == version, 'unexpected n8n runtime version')
    login = project.http('POST', '/rest/login', {'emailOrLdapLoginId': state['email'], 'password': state['password']})
    need(owner_id(login, state['email']) == state['owner'], 'owner changed after recovery')
    cookies = [c.split(';', 1)[0] for c in login['cookies'] if c.startswith('n8n-auth=')]
    need(len(cookies) == 1 and owner_id(project.http('GET', '/rest/login', cookie=cookies[0]), state['email']) == state['owner'], 'owner session mismatch')
    encrypted = json.loads(project.sql("SELECT coalesce(json_agg(json_build_object('id',id,'type',type,'data',data)),'[]'::json) FROM credentials_entity;"))
    need(len(encrypted) == 1 and encrypted[0]['id'] == state['credential'] and encrypted[0]['type'] == 'httpHeaderAuth'
         and isinstance(encrypted[0]['data'], str) and len(encrypted[0]['data']) > 0 and state['token'] not in encrypted[0]['data'], 'stored credential check failed')
    path = '/webhook/' + state['path']
    authorized = project.http('GET', path, token=state['token'])
    need(authorized['status'] == 200 and authorized['body'] == {'ok': True, 'marker': 'synthetic'}, 'authorized webhook failed')
    for wrong in ('', 'synthetic-invalid-header'):
        need(project.http('GET', path, token=wrong)['status'] in (401, 403), 'invalid header accepted')
    marker = project.compose('exec', '-T', 'n8n', 'node', '-e', "process.stdout.write(require('node:fs').readFileSync('/home/node/.n8n/lab-marker.txt'))", limit=256)
    need(marker == state['marker'].encode(), 'application marker mismatch')
    print(json.dumps({'phase': name, 'version': version, 'owner_preserved': True, 'encrypted_credential_works': True,
                      'unauthorized_denied': 2, 'application_marker_preserved': True}), flush=True)


def main():
    need(allowed_runner(os.environ, sys.platform, os.getuid()), 'manual public GitHub-hosted job required')
    event_path = Path(os.environ['GITHUB_EVENT_PATH'])
    need(event_path.stat().st_size <= 1000000, 'invalid GitHub event size')
    event = json.loads(event_path.read_bytes()); repo = event.get('repository', {})
    need(repo.get('full_name') == 'motsell/n8n-compose-starter' and repo.get('private') is False, 'public repository required')
    need(invoke(['docker', 'context', 'show'], 'Docker context check').strip() == b'default', 'unexpected Docker context')
    need(invoke(['docker', 'context', 'inspect', 'default', '--format', '{{.Endpoints.docker.Host}}'], 'Docker endpoint check').strip() == b'unix:///var/run/docker.sock', 'nonlocal Docker endpoint')
    need(not invoke(['docker', 'ps', '-aq'], 'runner container check').strip(), 'runner already contains containers')
    init = (ROOT / 'init-db.sh').read_bytes()
    need(digest(init) == INIT_SHA, 'starter database initializer changed')
    for image in (ORIGIN, TARGET, PG):
        invoke(['docker', 'pull', '--platform', 'linux/amd64', image], 'pinned image pull', timeout=150)
        need(invoke(['docker', 'image', 'inspect', '--format', '{{.Os}}/{{.Architecture}}', image], 'pinned image metadata').strip() == b'linux/amd64', 'unexpected image platform')
    for image in (ORIGIN, TARGET):
        for flag in ('-u', '-g'):
            need(invoke(['docker', 'run', '--rm', '--network', 'none', '--read-only', '--entrypoint', 'id', image, flag], 'image user check').strip() == b'1000', 'unexpected n8n image user')
    keys = {name: secrets.token_hex(24) for name in ('admin', 'db', 'encryption')}
    state = {'email': 'qa@example.invalid', 'password': 'Qa9'+secrets.token_hex(16), 'token': secrets.token_hex(24),
             'credential': secrets.token_hex(8), 'workflow': secrets.token_hex(8), 'path': 'lab-'+secrets.token_hex(8), 'marker': secrets.token_hex(16)}
    tag = 'motsellqa-'+secrets.token_hex(8)
    with tempfile.TemporaryDirectory(prefix='motsell-stable-smoke-') as tmp:
        directory = Path(tmp)
        init_path = directory / 'init-db.sh'; init_path.write_bytes(init); init_path.chmod(0o755)
        source = Project(directory / 'source', tag+'-src', keys, init_path)
        restored = Project(directory / 'restore', tag+'-dst', keys, init_path)
        try:
            source.configure(ORIGIN); source.prepare_app(); source.up('postgres', 'n8n')
            setup = source.http('POST', '/rest/owner/setup', {'email': state['email'], 'firstName': 'Synthetic', 'lastName': 'Fixture', 'password': state['password']})
            state['owner'] = owner_id(setup, state['email'])
            source.compose('exec', '-T', 'n8n', 'node', '-e', "require('node:fs').writeFileSync('/home/node/.n8n/lab-marker.txt',require('node:fs').readFileSync(0),{mode:0o600,flag:'wx'})", data=state['marker'].encode())
            source.compose('stop', 'n8n')
            fixtures = [('credentials', [{'id': state['credential'], 'name': 'Synthetic header QA', 'type': 'httpHeaderAuth', 'data': {'name': 'X-Smoke-Token', 'value': state['token']}}]),
                        ('workflow', workflow_fixture(state['workflow'], state['credential'], state['path']))]
            for kind, fixture in fixtures:
                file = directory / (kind+'.json'); file.write_text(json.dumps(fixture)); file.chmod(0o644)
                source.compose('run', '--rm', '--no-deps', '-T', '--entrypoint', 'n8n', '-v', f'{file}:/tmp/fixture.json:ro', 'n8n',
                               f'import:{kind}', '--input=/tmp/fixture.json', '--userId='+state['owner'])
                file.unlink()
            source.compose('run', '--rm', '--no-deps', '-T', '--entrypoint', 'n8n', 'n8n', 'publish:workflow', '--id='+state['workflow'])
            source.up('n8n', extra=('--no-deps',)); phase(source, 'origin', '2.49.9', state)
            source.compose('stop', 'n8n'); db = source.db_copy(); archive = source.tar(); validate_archive(archive)
            need(db.startswith(b'PGDMP') and len(db) <= LIMIT, 'invalid PostgreSQL dump')
            backup_hash = (digest(db), digest(archive)); print(json.dumps({'backup': 'created', 'database_format': 'custom', 'application_archive_validated': True}), flush=True)
            source.configure(TARGET); source.up('postgres', 'n8n'); phase(source, 'upgrade', '3.4.2', state)
            source.up('n8n', extra=('--no-deps', '--force-recreate')); phase(source, 'restart', '3.4.2', state)
            source.compose('stop', 'n8n', 'postgres')
            restored.configure(ORIGIN); restored.prepare_app(); restored.up('postgres')
            need(source.volume('app') != restored.volume('app') and source.volume('db') != restored.volume('db'), 'restore reused source volumes')
            need((digest(db), digest(archive)) == backup_hash, 'original backup changed')
            restored.db_copy(db); restored.tar(archive); restored.up('n8n', extra=('--no-deps',)); phase(restored, 'independent_restore', '2.49.9', state)
            need((digest(db), digest(archive)) == backup_hash, 'original backup changed during restore')
        finally:
            try:
                restored.cleanup()
            finally:
                source.cleanup()
        print(json.dumps({'result': 'PASS', 'cleanup': True, 'scope': 'synthetic owner, credential, webhook and application-volume marker; not Caddy, historic binary data migration or capacity'}), flush=True)


if __name__ == '__main__':
    try:
        need(len(sys.argv) == 1, 'unexpected arguments')
        main()
    except Failed as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
    except Exception:
        print('Synthetic smoke failed; details suppressed.', file=sys.stderr)
        sys.exit(1)
