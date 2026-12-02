"""Fresh stable starter rehearsal on the brand's disposable public CI runner.

Synthetic data only. Test-only removal of published ports, an internal
Docker network and Caddy local CA replace host access and public DNS/ACME.
No production deployment.
"""
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import secrets
import stat
import subprocess
import sys
import tarfile
import tempfile
import time

HELPER_PIN = '1d639a6443631ebd319c8dde673fa430a542f27884ad11e92aa039a6cec42148'
if hashlib.sha256(Path(__file__).with_name('stable_restore_smoke.py').read_bytes()).hexdigest() != HELPER_PIN:
    raise SystemExit('starter helper pin mismatch')
import stable_restore_smoke as common


ROOT = Path(__file__).resolve().parents[1]
DOMAIN = 'n8n.qa.invalid'
EMAIL = 'qa@example.invalid'
VERSION = '3.4.2'
N8N = 'docker.n8n.io/n8nio/n8n:3.4.2@sha256:fd276acacc09fa2f43805b7c61d4a98e21274a97f5d007255a254e6adf044221'
PG = common.PG
CADDY = 'caddy:2.11.9-alpine@sha256:fc9cbc100585871d18d4e451cca7021785c90a7006087427ae5ceb3e4efe6424'
LIMIT = common.LIMIT
SOURCE = {
    '.env.example': '2f22b799017ec56d4017f24716b454e616e6b0892133f9286c22bc1d34db6997',
    '.gitignore': '7d54d3329e6477016f4a48fa9b830e6c052e9c7e70d5b08847e07f0bcbdc0a86',
    'Caddyfile': '194c8956b184b59a47a27e1c4239132217df0c9efc1217b0f36c106809403ee0',
    'compose.bootstrap.yaml': 'e4a59e1aa34bab302d1ff0efd0c0ce07731bd266458ac87906a4de7fb14e51ba',
    'compose.yaml': '1debe57b58e75ad1561bdaf44247418a38299005d1feab858293e6ddc4516c1a',
    'configure.py': 'de14c9b69a68a4aed7c4d2cd117637caa616fd8dd5dd15eae88b2d5fd3b2e8a4',
    'init-db.sh': common.INIT_SHA,
    'qa/stable_restore_smoke.py': HELPER_PIN,
}
PATCH = {
    '.env.example': (b'N8N_VERSION=2.48.4', b'N8N_VERSION=3.4.2', 'b0f0b3305b25be6ab21de1948e3025241b685bebd50475923a4fe695c9ffd427'),
    'configure.py': (b"default='2.48.4'", b"default='3.4.2'", '7d0feb77803f8accb7146237fcf013d16f95abaea9461f7c326fc1b580dc0f88'),
}
VOLUMES = ('postgres_data', 'n8n_data', 'caddy_data', 'caddy_config')
BACKUP_VOLUMES = VOLUMES[1:]
need, invoke, digest = common.need, common.invoke, common.digest


def replace_once(raw, old, new):
    need(raw.count(old) == 1, 'starter source change mismatch')
    return raw.replace(old, new)


def candidate_files(root):
    files = {}
    for path, expected in SOURCE.items():
        raw = (root / path).read_bytes()
        if path in PATCH:
            old, new, candidate = PATCH[path]
            if digest(raw) == expected:
                raw = replace_once(raw, old, new)
            need(digest(raw) == candidate, 'candidate source pin mismatch')
        else:
            need(digest(raw) == expected, 'starter source pin mismatch')
        if not path.startswith('qa/'):
            files[path] = raw
    return files


def overrides(restoring=False):
    # Internal-only bridges may not implement host port publishing. Keep all
    # test clients within the task's network; inspect the exact original model.
    n8n_restore = '''    volumes:
      - type: volume
        source: n8n_data
        target: /home/node/.n8n
        volume:
          nocopy: true
''' if restoring else ''
    caddy_restore = '''      - type: volume
        source: caddy_data
        target: /data
        volume:
          nocopy: true
      - type: volume
        source: caddy_config
        target: /config
        volume:
          nocopy: true
''' if restoring else ''
    return f'''services:
  postgres:
    image: {PG}
  n8n:
    image: {N8N}
    ports: !reset []
{n8n_restore}    environment:
      N8N_DIAGNOSTICS_ENABLED: "false"
      N8N_VERSION_NOTIFICATIONS_ENABLED: "false"
      N8N_PERSONALIZATION_ENABLED: "false"
      N8N_TEMPLATES_ENABLED: "false"
  caddy:
    image: {CADDY}
    ports: !reset []
    volumes:
      - ./Caddyfile.lab:/etc/caddy/Caddyfile:ro
{caddy_restore}networks:
  default:
    internal: true
'''


def port_tuples(service):
    return {(str(x.get('host_ip', '')), str(x['published']), int(x['target']), x.get('protocol', 'tcp'))
            for x in service.get('ports', [])}


def validate_model(doc, directory, public, lab, restoring=False):
    services = doc['services']
    need(set(services) == ({'postgres', 'n8n', 'caddy'} if public else {'postgres', 'n8n'}), 'unexpected service model')
    need(set(doc['volumes']) == (set(VOLUMES) if public else {'postgres_data', 'n8n_data'}), 'unexpected volumes')
    need(set(doc['networks']) == {'default'} and bool(doc['networks']['default'].get('internal', False)) == lab, 'unexpected network model')
    for s in services.values():
        need(not s.get('privileged') and not s.get('network_mode') and not s.get('devices') and not s.get('cap_add')
             and set(s.get('networks', {'default': {}})) == {'default'}, 'unexpected service privilege or network')
    pg, n8n = services['postgres'], services['n8n']
    need(not pg.get('ports') and port_tuples(n8n) == (set() if lab else {('127.0.0.1', '5678', 5678, 'tcp')}), 'unexpected database or n8n exposure')
    expected = {'postgres': {('volume', 'postgres_data', '/var/lib/postgresql/data', False), ('bind', str(directory / 'init-db.sh'), '/docker-entrypoint-initdb.d/10-n8n-role.sh', True)},
                'n8n': {('volume', 'n8n_data', '/home/node/.n8n', False)}}
    if public:
        caddy = services['caddy']
        need(port_tuples(caddy) == (set() if lab else {('', str(n), n, 'tcp') for n in (80, 443)}), 'unexpected proxy exposure')
        expected['caddy'] = {('bind', str(directory / ('Caddyfile.lab' if lab else 'Caddyfile')), '/etc/caddy/Caddyfile', True),
                             ('volume', 'caddy_data', '/data', False), ('volume', 'caddy_config', '/config', False)}
    for name, mounts in expected.items():
        actual = {(x['type'], x['source'], x['target'], bool(x.get('read_only', False))) for x in services[name]['volumes']}
        need(actual == mounts and len(services[name]['volumes']) == len(mounts), 'unexpected mount model')
        for mount in services[name]['volumes']:
            if mount['type'] == 'volume':
                need(bool(mount.get('volume', {}).get('nocopy', False)) == (lab and restoring and mount['source'] in BACKUP_VOLUMES), 'unexpected restore volume seeding')
    env = n8n['environment']; url = f'https://{DOMAIN}/' if public else 'http://localhost:15678/'
    need(env['N8N_EDITOR_BASE_URL'] == url and env['N8N_WEBHOOK_URL'] == url
         and env['N8N_PROTOCOL'] == ('https' if public else 'http') and env['N8N_SECURE_COOKIE'] == ('true' if public else 'false')
         and env['N8N_PROXY_HOPS'] == '1' and env['DB_POSTGRESDB_USER'] == 'n8n_app', 'unexpected application environment')
    images = {'postgres': PG if lab else 'postgres:17-alpine', 'n8n': N8N if lab else 'docker.n8n.io/n8nio/n8n:3.4.2'}
    if public:
        images['caddy'] = CADDY if lab else 'caddy:2-alpine'
    need(all(services[k]['image'] == v for k, v in images.items()), 'unexpected image model')


def archive_ok(raw):
    need(0 < len(raw) <= LIMIT, 'backup archive bound')
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as archive:
        entries = archive.getmembers(); names = set(); size = 0
        need(0 < len(entries) <= 2000, 'backup member bound')
        for entry in entries:
            path = PurePosixPath(entry.name)
            need(not path.is_absolute() and '..' not in path.parts and path not in names and (entry.isfile() or entry.isdir()), 'unsafe backup archive member')
            need(entry.size >= 0 and entry.uid >= 0 and entry.gid >= 0, 'invalid backup metadata')
            names.add(path); size += entry.size
        need(size <= LIMIT, 'backup expanded bound')


# Runs inside the exact task-owned n8n container. No redirects, DNS lookup of
# external hosts or disabled certificate validation; HTTPS uses the Caddy
# service on the project's internal network, with the real configured SNI.
HTTP_CLIENT = r"""
const fs = require('node:fs');
const http = require('node:http');
const https = require('node:https');
const q = JSON.parse(fs.readFileSync(0,'utf8'));
const allowed = (q.method === 'POST' && /^\/rest\/(owner\/setup|login)$/.test(q.path)) ||
  (q.method === 'GET' && (/^\/rest\/(login|settings)$/.test(q.path) || /^\/webhook\/lab-[a-f0-9]{16}$/.test(q.path)));
if (!allowed || typeof q.public !== 'boolean') process.exit(2);
const headers = {Host:q.public?'n8n.qa.invalid':'localhost:15678',
  ...(q.body===null?{}:{'Content-Type':'application/json'}),...(q.cookie?{Cookie:q.cookie}:{}),...(q.token?{'X-Smoke-Token':q.token}:{})};
const options = {hostname:q.public?'caddy':'127.0.0.1',port:q.public?443:5678,path:q.path,method:q.method,headers,timeout:10000,
  ...(q.public?{servername:'n8n.qa.invalid',rejectUnauthorized:true,...(q.ca?{ca:q.ca}:{})}:{})};
const client = q.public?https:http;
const req = client.request(options,res=>{
  const chunks=[]; let size=0;
  res.on('data',chunk=>{size+=chunk.length;if(size>262144){res.destroy();process.exit(3);}chunks.push(chunk);});
  res.on('error',()=>process.exit(1));
  res.on('end',()=>{let body=null;try{body=JSON.parse(Buffer.concat(chunks).toString('utf8'))}catch{}
    process.stdout.write(JSON.stringify({status:res.statusCode,body,cookies:res.headers['set-cookie']||[]}));});
});
req.on('timeout',()=>req.destroy());
req.on('error',err=>{
  if(q.public&&!q.ca&&['SELF_SIGNED_CERT_IN_CHAIN','UNABLE_TO_VERIFY_LEAF_SIGNATURE','UNABLE_TO_GET_ISSUER_CERT_LOCALLY','DEPTH_ZERO_SELF_SIGNED_CERT'].includes(err.code)){
    process.stdout.write(JSON.stringify({tls_untrusted:true}));
  }else process.exit(1);
});
if(q.body!==null) req.write(JSON.stringify(q.body));
req.end();
"""


def request(project, public, method, path, body=None, cookie='', token='', ca=None):
    valid = (method, path) in {('POST', '/rest/owner/setup'), ('POST', '/rest/login'), ('GET', '/rest/login'), ('GET', '/rest/settings')}
    if method == 'GET' and path.startswith('/webhook/lab-'):
        suffix = path[len('/webhook/lab-'):]
        valid = len(suffix) == 16 and all(x in '0123456789abcdef' for x in suffix)
    need(valid, 'unexpected local request')
    data = json.dumps({'public': public, 'method': method, 'path': path, 'body': body, 'cookie': cookie,
                       'token': token, 'ca': ca.decode('ascii') if ca else ''}).encode()
    return json.loads(project.compose(public, 'exec', '-T', 'n8n', 'node', '-e', HTTP_CLIENT, data=data, limit=524288))


class Starter:
    def __init__(self, directory, name, files, env_bytes=None):
        self.directory, self.name, self.started = directory, name, False
        directory.mkdir(mode=0o700)
        for path, raw in files.items():
            target = directory / path; target.write_bytes(raw)
            target.chmod(0o755 if path == 'init-db.sh' else 0o644)
        local = replace_once(files['Caddyfile'], b'    email {$ACME_EMAIL}\n', b'    email {$ACME_EMAIL}\n    skip_install_trust\n')
        local = replace_once(local, b'{$N8N_DOMAIN} {\n', b'{$N8N_DOMAIN} {\n    tls internal\n')
        (directory / 'Caddyfile.lab').write_bytes(local)
        restoring = env_bytes is not None
        (directory / 'lab.yaml').write_text(overrides(restoring))
        self.env_path = directory / '.env'
        args = ['python3', str(directory / 'configure.py'), '--domain', DOMAIN, '--email', EMAIL, '--timezone', 'UTC']
        if env_bytes is None:
            invoke(args, 'configure starter')
            original = self.env_path.read_bytes()
            env = {k: os.environ[k] for k in ('PATH', 'HOME') if k in os.environ}
            proc = subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env, timeout=10)
            need(proc.returncode == 1 and self.env_path.read_bytes() == original, 'configure overwrote keys')
        else:
            self.env_path.write_bytes(env_bytes); self.env_path.chmod(0o600)
        need(stat.S_IMODE(self.env_path.stat().st_mode) == 0o600, 'configuration permissions')
        secret_vars = dict(line.split('=', 1) for line in self.env_path.read_text().splitlines())
        need(set(secret_vars) == {'N8N_VERSION', 'N8N_DOMAIN', 'ACME_EMAIL', 'TIMEZONE', 'POSTGRES_ADMIN_PASSWORD', 'N8N_DATABASE_PASSWORD', 'N8N_ENCRYPTION_KEY'}
             and all(secret_vars[k] == v for k, v in {'N8N_VERSION': VERSION, 'N8N_DOMAIN': DOMAIN, 'ACME_EMAIL': EMAIL, 'TIMEZONE': 'UTC'}.items()), 'unexpected generated configuration')
        values = [secret_vars[k] for k in ('POSTGRES_ADMIN_PASSWORD', 'N8N_DATABASE_PASSWORD', 'N8N_ENCRYPTION_KEY')]
        need(len(set(values)) == 3 and all(len(x) == 64 and all(c in '0123456789abcdef' for c in x) for x in values), 'configuration secret contract')
        self.namespace_empty()
        for public in (False, True):
            for lab in (False, True):
                validate_model(json.loads(self.compose(public, 'config', '--format', 'json', lab=lab)), directory, public, lab, restoring)

    def namespace_empty(self):
        labels = f'label=com.docker.compose.project={self.name}'
        need(not invoke(['docker', 'ps', '-aq', '--filter', labels], 'project container check').strip(), 'project container collision')
        volumes = invoke(['docker', 'volume', 'ls', '-q'], 'project volume check').decode().splitlines()
        networks = invoke(['docker', 'network', 'ls', '--format', '{{.Name}}'], 'project network check').decode().splitlines()
        need(not {f'{self.name}_{part}' for part in VOLUMES}.intersection(volumes) and f'{self.name}_default' not in networks, 'project resource collision')
        for kind in ('volume', 'network'):
            need(not invoke(['docker', kind, 'ls', '-q', '--filter', labels], 'project label check').strip(), 'project label collision')

    def compose(self, public, *args, lab=True, data=None, timeout=60, limit=LIMIT):
        cmd = ['docker', 'compose', '-p', self.name, '--project-directory', str(self.directory), '--env-file', str(self.env_path), '-f', str(self.directory / 'compose.yaml')]
        if not public:
            cmd += ['-f', str(self.directory / 'compose.bootstrap.yaml')]
        if lab:
            cmd += ['-f', str(self.directory / 'lab.yaml')]
        if public:
            cmd += ['--profile', 'public']
        return invoke(cmd + list(args), 'starter compose operation', data, timeout, limit)

    def volume(self, part):
        need(part in VOLUMES, 'unknown starter volume')
        name = f'{self.name}_{part}'; info = json.loads(invoke(['docker', 'volume', 'inspect', name], 'starter volume ownership'))
        need(len(info) == 1 and info[0]['Name'] == name and info[0]['Labels'].get('com.docker.compose.project') == self.name
             and info[0]['Labels'].get('com.docker.compose.volume') == part, 'starter volume mismatch')
        return name

    def create(self, public, *services):
        self.started = True
        self.compose(public, 'create', '--no-build', '--pull', 'never', *services)
        for part in VOLUMES if public else ('postgres_data', 'n8n_data'):
            self.volume(part)

    def up(self, public, *services, extra=()):
        self.started = True
        self.compose(public, 'up', '-d', '--wait', '--wait-timeout', '150', '--pull', 'never', '--no-build', *extra, *services, timeout=170)

    def runtime_ports(self, public):
        expected = {'postgres', 'n8n'}
        if public:
            expected.add('caddy')
        actual = self.compose(public, 'ps', '--status', 'running', '--services').decode().splitlines()
        need(set(actual) == set(expected), 'unexpected running services')
        network = json.loads(invoke(['docker', 'network', 'inspect', f'{self.name}_default'], 'starter network ownership'))
        need(len(network) == 1 and network[0]['Internal'] is True and network[0]['Labels'].get('com.docker.compose.project') == self.name, 'starter internal network mismatch')
        ids = {}
        for service in sorted(expected):
            ref = self.compose(public, 'ps', '-q', service).decode().strip()
            need(12 <= len(ref) <= 64 and all(x in '0123456789abcdef' for x in ref), 'invalid container id')
            cid = invoke(['docker', 'inspect', '--format', '{{.Id}}', ref], 'starter container identity').decode().strip()
            need(len(cid) == 64 and cid.startswith(ref), 'unexpected container identity')
            labels = json.loads(invoke(['docker', 'inspect', '--format', '{{json .Config.Labels}}', cid], 'starter container ownership'))
            need(labels.get('com.docker.compose.project') == self.name and labels.get('com.docker.compose.service') == service, 'starter container ownership mismatch')
            actual_ports = json.loads(invoke(['docker', 'inspect', '--format', '{{json .HostConfig.PortBindings}}', cid], 'starter runtime ports')) or {}
            published = json.loads(invoke(['docker', 'inspect', '--format', '{{json .NetworkSettings.Ports}}', cid], 'starter published ports')) or {}
            need(not actual_ports and not any(published.values()), 'unexpected runtime port binding')
            networks = json.loads(invoke(['docker', 'inspect', '--format', '{{json .NetworkSettings.Networks}}', cid], 'starter container networks'))
            name = f'{self.name}_default'
            need(set(networks) == {name} and networks[name]['NetworkID'] == network[0]['Id'], 'unexpected actual container network')
            ids[service] = cid
        return ids

    def sql(self, query):
        return self.compose(True, 'exec', '-T', 'postgres', 'sh', '-ec', 'PGPASSWORD="$N8N_DATABASE_PASSWORD" exec psql -X -qAt -h 127.0.0.1 -U n8n_app -d n8n -v ON_ERROR_STOP=1', data=query.encode())

    def db_copy(self, raw=None):
        command = ('PGPASSWORD="$N8N_DATABASE_PASSWORD" exec pg_dump -Fc --no-owner --no-privileges -h 127.0.0.1 -U n8n_app -d n8n' if raw is None else
                   'PGPASSWORD="$N8N_DATABASE_PASSWORD" exec pg_restore --exit-on-error --no-owner --no-privileges -h 127.0.0.1 -U n8n_app -d n8n')
        return self.compose(True, 'exec', '-T', 'postgres', 'sh', '-ec', command, data=raw)

    def helper(self, part, program, *args, readonly=True, data=None):
        need(part in BACKUP_VOLUMES, 'unexpected archive volume')
        mount = f'type=volume,source={self.volume(part)},target=/data,volume-nocopy' + (',readonly' if readonly else '')
        return invoke(['docker', 'run', '--rm', '-i', '--network', 'none', '--read-only', '--user', '0', '--security-opt', 'no-new-privileges:true',
                       '--mount', mount, '--entrypoint', program, PG, *args], 'starter volume archive operation', data)

    def archive(self, part, raw=None):
        if raw is None:
            data = self.helper(part, 'tar', '-C', '/data', '-cf', '-', '.')
            archive_ok(data)
            if part == 'n8n_data':
                common.validate_archive(data)
            return data
        archive_ok(raw)
        if part == 'n8n_data':
            common.validate_archive(raw)
        need(not self.helper(part, 'ls', '-A', '/data').strip(), f'restore {part} volume not empty')
        return self.helper(part, 'tar', '-C', '/data', '-xpf', '-', readonly=False, data=raw)

    def ca(self):
        for _ in range(30):
            try:
                raw = self.compose(True, 'exec', '-T', 'caddy', 'cat', '/data/caddy/pki/authorities/local/root.crt', limit=16384)
                need(raw.startswith(b'-----BEGIN CERTIFICATE-----'), 'unexpected local CA')
                return raw
            except common.Failed:
                time.sleep(1)
        raise common.Failed('local CA not ready')

    def cleanup(self):
        if self.started:
            self.compose(True, 'down', '-v', '--remove-orphans', timeout=40)
            self.namespace_empty()


def owner_session(project, public, state, ca=None):
    login = request(project, public, 'POST', '/rest/login', {'emailOrLdapLoginId': EMAIL, 'password': state['password']}, ca=ca)
    need(common.owner_id(login, EMAIL) == state['owner'], 'owner identity changed')
    cookies = [x for x in login['cookies'] if x.startswith('n8n-auth=')]
    need(len(cookies) == 1, 'owner cookie missing')
    attrs = {x.strip().lower() for x in cookies[0].split(';')[1:]}
    need('httponly' in attrs and ('secure' in attrs) == public, 'owner cookie attributes')
    cookie = cookies[0].split(';', 1)[0]
    need(common.owner_id(request(project, public, 'GET', '/rest/login', cookie=cookie, ca=ca), EMAIL) == state['owner'], 'owner session failed')
    settings = request(project, public, 'GET', '/rest/settings', cookie=cookie, ca=ca)
    need(settings['status'] == 200 and isinstance(settings['body'], dict), 'application settings unavailable')
    data = settings['body']['data']; expected = f'https://{DOMAIN}' if public else 'http://localhost:15678'
    need(all(isinstance(data.get(k), str) and data[k].rstrip('/') == expected for k in ('urlBaseWebhook', 'urlBaseEditor', 'urlBaseWebhookTest')), 'advertised URL mismatch')


def wait_https(project, ca):
    for _ in range(20):
        try:
            if request(project, True, 'GET', '/rest/settings', ca=ca)['status'] == 200:
                return
        except common.Failed:
            pass
        time.sleep(1)
    raise common.Failed('HTTPS readiness failed')


def inspect_phase(project, name, state, ca):
    version = project.compose(True, 'exec', '-T', 'n8n', 'n8n', '--version', limit=4096).decode().strip().splitlines()
    need(version and version[-1] == VERSION, 'unexpected n8n version')
    owner_session(project, True, state, ca)
    check = json.loads(project.sql("SELECT coalesce(json_agg(json_build_object('id',id,'type',type,'data',data)),'[]'::json) FROM credentials_entity;"))
    need(len(check) == 1 and check[0]['id'] == state['credential'] and check[0]['type'] == 'httpHeaderAuth'
         and isinstance(check[0]['data'], str) and len(check[0]['data']) > 0 and state['token'] not in check[0]['data'], 'stored credential mismatch')
    path = '/webhook/' + state['path']; good = request(project, True, 'GET', path, token=state['token'], ca=ca)
    need(good['status'] == 200 and good['body'] == {'ok': True, 'marker': 'synthetic'}, 'HTTPS webhook mismatch')
    for wrong in ('', 'synthetic-invalid-header'):
        need(request(project, True, 'GET', path, token=wrong, ca=ca)['status'] in (401, 403), 'invalid header accepted')
    marker = project.compose(True, 'exec', '-T', 'n8n', 'node', '-e', "process.stdout.write(require('node:fs').readFileSync('/home/node/.n8n/lab-marker.txt'))", limit=256)
    need(marker == state['marker'].encode(), 'starter application file mismatch')
    need(project.sql("SELECT (NOT rolsuper AND NOT rolcreaterole AND NOT rolcreatedb)::text FROM pg_roles WHERE rolname='n8n_app';").strip() == b'true', 'unexpected application DB privileges')
    print(json.dumps({'phase': name, 'version': VERSION, 'trusted_local_tls': True, 'owner_preserved': True, 'secure_httponly': True,
                      'canonical_urls': True, 'original_credential_works': True, 'unauthorized_denied': 2, 'application_file_preserved': True}), flush=True)


CURRENT_STAGE = 'preflight'


def checkpoint(label):
    global CURRENT_STAGE
    CURRENT_STAGE = label
    print(json.dumps({'checkpoint': label}), flush=True)


def main():
    need(common.allowed_runner(os.environ, sys.platform, os.getuid()), 'manual public GitHub-hosted job required')
    event = Path(os.environ['GITHUB_EVENT_PATH']); need(event.stat().st_size <= 1000000, 'invalid event')
    repo = json.loads(event.read_bytes()).get('repository', {})
    need(repo.get('full_name') == 'motsell/n8n-compose-starter' and repo.get('private') is False, 'public repository required')
    need(invoke(['docker', 'context', 'show'], 'Docker context').strip() == b'default' and
         invoke(['docker', 'context', 'inspect', 'default', '--format', '{{.Endpoints.docker.Host}}'], 'Docker endpoint').strip() == b'unix:///var/run/docker.sock', 'nonlocal Docker context')
    need(not invoke(['docker', 'ps', '-aq'], 'runner container check').strip(), 'runner already contains containers')
    files = candidate_files(ROOT)
    checkpoint('pinned_image_pull')
    for image in (PG, N8N, CADDY):
        invoke(['docker', 'pull', '--platform', 'linux/amd64', image], 'pinned starter image pull', timeout=150)
        need(invoke(['docker', 'image', 'inspect', '--format', '{{.Os}}/{{.Architecture}}', image], 'starter image architecture').strip() == b'linux/amd64', 'unexpected image platform')
    state = {'email': EMAIL, 'password': 'Qa9'+secrets.token_hex(16), 'token': secrets.token_hex(24), 'credential': secrets.token_hex(8),
             'workflow': secrets.token_hex(8), 'path': 'lab-'+secrets.token_hex(8), 'marker': secrets.token_hex(16)}
    tag = 'motsellstarter-'+secrets.token_hex(8)
    with tempfile.TemporaryDirectory(prefix='motsell-full-starter-') as tmp:
        checkpoint('source_model')
        directory = Path(tmp); source = Starter(directory/'source', tag+'-src', files); restored = None
        try:
            checkpoint('bootstrap_create_up')
            source.create(False, 'postgres', 'n8n'); source.up(False, 'postgres', 'n8n'); source.runtime_ports(False)
            checkpoint('bootstrap_owner')
            setup = request(source, False, 'POST', '/rest/owner/setup', {'email': EMAIL, 'firstName': 'Synthetic', 'lastName': 'Fixture', 'password': state['password']})
            state['owner'] = common.owner_id(setup, EMAIL); owner_session(source, False, state)
            source.compose(False, 'exec', '-T', 'n8n', 'node', '-e', "require('node:fs').writeFileSync('/home/node/.n8n/lab-marker.txt',require('node:fs').readFileSync(0),{mode:0o600,flag:'wx'})", data=state['marker'].encode())
            print(json.dumps({'phase': 'private_bootstrap', 'version': VERSION, 'no_published_ports': True, 'owner_created': True, 'canonical_urls': True}), flush=True)
            checkpoint('import_fixture')
            source.compose(False, 'stop', 'n8n')
            fixtures = [('credentials', [{'id': state['credential'], 'name': 'Synthetic header QA', 'type': 'httpHeaderAuth', 'data': {'name': 'X-Smoke-Token', 'value': state['token']}}]),
                        ('workflow', common.workflow_fixture(state['workflow'], state['credential'], state['path']))]
            for kind, fixture in fixtures:
                path = directory/(kind+'.json'); path.write_text(json.dumps(fixture)); path.chmod(0o644)
                try:
                    source.compose(False, 'run', '--rm', '--no-deps', '-T', '--entrypoint', 'n8n', '-v', f'{path}:/tmp/fixture.json:ro', 'n8n', f'import:{kind}', '--input=/tmp/fixture.json', '--userId='+state['owner'])
                finally:
                    path.unlink()
            source.compose(False, 'run', '--rm', '--no-deps', '-T', '--entrypoint', 'n8n', 'n8n', 'publish:workflow', '--id='+state['workflow'])
            checkpoint('public_create_up')
            source.create(True, 'postgres', 'n8n', 'caddy'); source.up(True, 'postgres', 'n8n', 'caddy'); first = source.runtime_ports(True); ca = source.ca(); wait_https(source, ca)
            checkpoint('public_tls')
            need(request(source, True, 'GET', '/rest/settings') == {'tls_untrusted': True}, 'untrusted local CA accepted')
            inspect_phase(source, 'public_https', state, ca)
            checkpoint('backup')
            source.compose(True, 'stop', 'n8n', 'caddy')
            db = source.db_copy(); need(db.startswith(b'PGDMP'), 'invalid PostgreSQL backup')
            archives = {part: source.archive(part) for part in BACKUP_VOLUMES}; env_bytes = source.env_path.read_bytes()
            backup_digest = (digest(db), digest(env_bytes), tuple(digest(archives[p]) for p in BACKUP_VOLUMES))
            print(json.dumps({'backup': 'created', 'database_format': 'custom', 'application_and_caddy_archives': 3, 'private_configuration_preserved': True}), flush=True)
            checkpoint('recreate')
            source.up(True, 'postgres', 'n8n', 'caddy', extra=('--force-recreate',)); again = source.runtime_ports(True)
            need(all(first[k] != again[k] for k in first) and source.ca() == ca, 'recreation or CA continuity failed'); wait_https(source, ca)
            inspect_phase(source, 'recreated_https', state, ca)
            source.compose(True, 'stop', 'n8n', 'caddy', 'postgres')
            checkpoint('restore')
            restored = Starter(directory/'restore', tag+'-dst', files, env_bytes)
            restored.create(True, 'postgres', 'n8n', 'caddy')
            need(all(source.volume(p) != restored.volume(p) for p in VOLUMES), 'restore reused source volume')
            for p in BACKUP_VOLUMES:
                restored.archive(p, archives[p])
            restored.up(True, 'postgres'); restored.db_copy(db); restored.up(True, 'n8n', 'caddy'); restored.runtime_ports(True)
            need(restored.ca() == ca and restored.env_path.read_bytes() == env_bytes, 'restore lost original CA or keys'); wait_https(restored, ca)
            inspect_phase(restored, 'independent_restore_https', state, ca)
            need((digest(db), digest(env_bytes), tuple(digest(archives[p]) for p in BACKUP_VOLUMES)) == backup_digest, 'backup changed')
            need(all(source.volume(p) != restored.volume(p) for p in VOLUMES), 'source volume missing after restore')
        finally:
            try:
                if restored is not None:
                    restored.cleanup()
            finally:
                source.cleanup()
        print(json.dumps({'result': 'PASS', 'cleanup': True, 'scope': 'fresh synthetic starter, internal network and local CA; not actual host port publishing, public DNS/ACME, SSH, VM reboot, performance or production'}), flush=True)


if __name__ == '__main__':
    try:
        need(len(sys.argv) == 1, 'unexpected arguments')
        main()
    except common.Failed as exc:
        print(json.dumps({'failure_stage': CURRENT_STAGE, 'error_class': 'Failed', 'label': str(exc)}), file=sys.stderr); sys.exit(1)
    except Exception as exc:
        names = {'KeyError','TypeError','ValueError','OSError','FileNotFoundError','PermissionError','JSONDecodeError','TimeoutExpired','AttributeError'}
        category = type(exc).__name__ if type(exc).__name__ in names else 'unexpected'
        print(json.dumps({'failure_stage': CURRENT_STAGE, 'error_class': category}), file=sys.stderr); sys.exit(1)
