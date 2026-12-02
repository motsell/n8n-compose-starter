import copy
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch

import full_starter_smoke as smoke


def tar(entries):
    result = io.BytesIO()
    with tarfile.open(fileobj=result, mode='w') as out:
        for name, kind, data in entries:
            item = tarfile.TarInfo(name); item.type = kind
            if kind == tarfile.REGTYPE:
                item.size = len(data); out.addfile(item, io.BytesIO(data))
            else:
                item.linkname = 'other' if kind == tarfile.SYMTYPE else ''
                out.addfile(item)
    return result.getvalue()


class Candidate(unittest.TestCase):
    def test_exact_candidate_or_published_stable_files(self):
        candidate = smoke.candidate_files(smoke.ROOT)
        self.assertEqual(set(candidate), set(smoke.SOURCE)-{'qa/stable_restore_smoke.py'})
        changed = {name for name, data in candidate.items() if data != (smoke.ROOT/name).read_bytes()}
        self.assertEqual(changed, {name for name in smoke.PATCH if smoke.digest((smoke.ROOT/name).read_bytes()) == smoke.SOURCE[name]})
        self.assertEqual(candidate['.env.example'].count(b'N8N_VERSION=3.4.2'), 1)
        self.assertEqual(candidate['configure.py'].count(b"default='3.4.2'"), 1)
        with tempfile.TemporaryDirectory(prefix='starter-stable-source-') as tmp:
            root = Path(tmp)
            for name, raw in candidate.items():
                (root/name).write_bytes(raw)
            (root/'qa').mkdir()
            (root/'qa/stable_restore_smoke.py').write_bytes((smoke.ROOT/'qa/stable_restore_smoke.py').read_bytes())
            self.assertEqual(smoke.candidate_files(root), candidate)
            (root/'configure.py').write_bytes(candidate['configure.py'] + b'\n')
            with self.assertRaises(smoke.common.Failed):
                smoke.candidate_files(root)

    def test_replace_refuses_missing_or_duplicate_anchor(self):
        for raw in (b'absent', b'original original'):
            with self.assertRaises(smoke.common.Failed):
                smoke.replace_once(raw, b'original', b'replacement')

    def test_actual_resolved_models_and_denial_cases(self):
        with tempfile.TemporaryDirectory(prefix='starter-model-') as tmp:
            directory = Path(tmp)/'source'
            with patch.object(smoke.Starter, 'namespace_empty', lambda self: None):
                # Only configure.py and `docker compose config`, no Docker daemon operations.
                project = smoke.Starter(directory, 'motsellstarter-synthetic', smoke.candidate_files(smoke.ROOT))
            model = json.loads(project.compose(True, 'config', '--format', 'json'))
            smoke.validate_model(model, directory, True, True)
            for mutate in (
                lambda d: d['services']['n8n'].update(privileged=True),
                lambda d: d['services']['postgres'].update(ports=[{'target': 5432, 'published':'5432'}]),
                lambda d: d['services']['caddy'].update(ports=[{'target':443,'published':'443','host_ip':'0.0.0.0'}]),
                lambda d: d['services']['caddy']['volumes'][0].update(source='/unrelated'),
                lambda d: d['services']['n8n']['environment'].update(N8N_WEBHOOK_URL='https://wrong.invalid/'),
                lambda d: d['networks']['default'].update(internal=False),
                lambda d: d['volumes'].update(foreign={}),
                lambda d: d['services']['n8n'].update(image='untrusted:latest'),
            ):
                changed = copy.deepcopy(model); mutate(changed)
                with self.assertRaises(smoke.common.Failed):
                    smoke.validate_model(changed, directory, True, True)

    def test_backup_paths_restricted(self):
        ordinary = ('./file', tarfile.REGTYPE, b'synthetic')
        smoke.archive_ok(tar([('.', tarfile.DIRTYPE, b''), ordinary]))
        for bad in ([('../escape',tarfile.REGTYPE,b'x')], [('/absolute',tarfile.REGTYPE,b'x')],
                    [('symlink',tarfile.SYMTYPE,b'')], [ordinary, ordinary]):
            with self.assertRaises(smoke.common.Failed):
                smoke.archive_ok(tar(bad))

    def test_restore_model_disables_image_seeding_without_changing_source(self):
        with tempfile.TemporaryDirectory(prefix='starter-restore-model-') as tmp:
            files = smoke.candidate_files(smoke.ROOT)
            with patch.object(smoke.Starter, 'namespace_empty', lambda self: None):
                source = smoke.Starter(Path(tmp)/'source', 'starter-src', files)
                restored = smoke.Starter(Path(tmp)/'restore', 'starter-dst', files, source.env_path.read_bytes())
            model = json.loads(restored.compose(True, 'config', '--format', 'json'))
            smoke.validate_model(model, restored.directory, True, True, True)
            for service in model['services'].values():
                for mount in service['volumes']:
                    if mount['type'] != 'volume':
                        continue
                    self.assertEqual(bool(mount.get('volume', {}).get('nocopy')), mount['source'] in smoke.BACKUP_VOLUMES)
            for service in model['services'].values():
                for mount in service['volumes']:
                    if mount['type'] == 'volume' and mount['source'] in smoke.BACKUP_VOLUMES:
                        mount['volume']['nocopy'] = False
                        with self.assertRaises(smoke.common.Failed):
                            smoke.validate_model(model, restored.directory, True, True, True)
                        mount['volume']['nocopy'] = True

    def test_helper_does_not_seed_or_overwrite_a_nonempty_restore_volume(self):
        project = object.__new__(smoke.Starter)
        with patch.object(project, 'volume', return_value='starter-dst_caddy_data'), patch.object(smoke, 'invoke', return_value=b'') as execute:
            project.helper('caddy_data', 'ls', '-A', '/data')
            self.assertIn('type=volume,source=starter-dst_caddy_data,target=/data,volume-nocopy,readonly', execute.call_args.args[0])
        ordinary = tar([('.', tarfile.DIRTYPE, b''), ('./file', tarfile.REGTYPE, b'synthetic')])
        with patch.object(project, 'helper', return_value=b'existing\n') as helper:
            with self.assertRaisesRegex(smoke.common.Failed, 'restore caddy_data volume not empty'):
                project.archive('caddy_data', ordinary)
            helper.assert_called_once_with('caddy_data', 'ls', '-A', '/data')

    def test_local_requests_reject_arbitrary_paths(self):
        project = Mock()
        for method,path in (('GET','https://external.invalid/'), ('POST','/webhook/lab-0123456789abcdef'),
                            ('GET','/webhook/lab-../../anything'), ('GET','/rest/settings?external=1')):
            with self.assertRaises(smoke.common.Failed):
                smoke.request(project, True, method, path)
        project.compose.assert_not_called()

    def test_local_client_fixed_destination_and_synthetic_tls_ca(self):
        project = Mock(); project.compose.return_value = b'{"status":200,"body":{},"cookies":[]}'
        self.assertEqual(smoke.request(project, True, 'GET', '/rest/settings', ca=b'synthetic-ca')['status'], 200)
        args = project.compose.call_args.args; payload = json.loads(project.compose.call_args.kwargs['data'])
        self.assertEqual(args[:6], (True,'exec','-T','n8n','node','-e'))
        self.assertEqual(payload['ca'], 'synthetic-ca')
        self.assertIn("hostname:q.public?'caddy':'127.0.0.1'", args[6])
        self.assertIn('rejectUnauthorized:true', args[6])


class Owner(unittest.TestCase):
    def test_owner_cookie_and_urls(self):
        state = {'owner':'12345678-1234-1234-1234-123456789abc','password':'synthetic'}
        identity = {'status':200,'body':{'data':{'id':state['owner'],'role':'global:owner','email':smoke.EMAIL}},
                    'cookies':['n8n-auth=synthetic-session; Path=/; HttpOnly; Secure']}
        url = f'https://{smoke.DOMAIN}/'
        settings = {'status':200,'body':{'data':{k:url for k in ('urlBaseWebhook','urlBaseEditor','urlBaseWebhookTest')}},'cookies':[]}
        with patch.object(smoke, 'request', side_effect=[identity, identity, settings]):
            smoke.owner_session(Mock(), True, state, b'synthetic-ca')
        for cookie in ('n8n-auth=synthetic-session; Path=/; HttpOnly', 'n8n-auth=synthetic-session; Path=/; Secure'):
            bad = {**identity,'cookies':[cookie]}
            with patch.object(smoke, 'request', return_value=bad):
                with self.assertRaises(smoke.common.Failed):
                    smoke.owner_session(Mock(), True, state, b'synthetic-ca')
        bad = copy.deepcopy(settings);bad['body']['data']['urlBaseWebhook']='https://n8n.qa.invalid:5678/'
        with patch.object(smoke, 'request', side_effect=[identity, identity, bad]):
            with self.assertRaises(smoke.common.Failed):
                smoke.owner_session(Mock(), True, state, b'synthetic-ca')


if __name__ == '__main__':
    unittest.main()
