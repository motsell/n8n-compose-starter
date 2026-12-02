import copy
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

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
    def test_exact_candidate_changes_two_files(self):
        candidate = smoke.candidate_files(smoke.ROOT)
        self.assertEqual(set(candidate), set(smoke.SOURCE)-{'qa/stable_restore_smoke.py'})
        changed = {name for name, data in candidate.items() if data != (smoke.ROOT/name).read_bytes()}
        self.assertEqual(changed, {'.env.example', 'configure.py'})
        self.assertEqual(candidate['.env.example'].count(b'N8N_VERSION=3.4.2'), 1)
        self.assertEqual(candidate['configure.py'].count(b"default='3.4.2'"), 1)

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
                lambda d: d['services']['caddy']['ports'][0].update(host_ip='0.0.0.0'),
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

    def test_local_requests_reject_arbitrary_paths(self):
        with patch.object(smoke.socket, 'create_connection') as connect:
            for method,path in (('GET','https://external.invalid/'), ('POST','/webhook/lab-0123456789abcdef'),
                                ('GET','/webhook/lab-../../anything'), ('GET','/rest/settings?external=1')):
                with self.assertRaises(smoke.common.Failed):
                    smoke.request(True, method, path)
            connect.assert_not_called()


class Owner(unittest.TestCase):
    def test_owner_cookie_and_urls(self):
        state = {'owner':'12345678-1234-1234-1234-123456789abc','password':'synthetic'}
        identity = {'status':200,'body':{'data':{'id':state['owner'],'role':'global:owner','email':smoke.EMAIL}},
                    'cookies':['n8n-auth=synthetic-session; Path=/; HttpOnly; Secure']}
        url = f'https://{smoke.DOMAIN}/'
        settings = {'status':200,'body':{'data':{k:url for k in ('urlBaseWebhook','urlBaseEditor','urlBaseWebhookTest')}},'cookies':[]}
        with patch.object(smoke, 'request', side_effect=[identity, identity, settings]):
            smoke.owner_session(True, state, b'synthetic-ca')
        for cookie in ('n8n-auth=synthetic-session; Path=/; HttpOnly', 'n8n-auth=synthetic-session; Path=/; Secure'):
            bad = {**identity,'cookies':[cookie]}
            with patch.object(smoke, 'request', return_value=bad):
                with self.assertRaises(smoke.common.Failed):
                    smoke.owner_session(True, state, b'synthetic-ca')
        bad = copy.deepcopy(settings);bad['body']['data']['urlBaseWebhook']='https://n8n.qa.invalid:5678/'
        with patch.object(smoke, 'request', side_effect=[identity, identity, bad]):
            with self.assertRaises(smoke.common.Failed):
                smoke.owner_session(True, state, b'synthetic-ca')


if __name__ == '__main__':
    unittest.main()
