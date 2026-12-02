import contextlib
import copy
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import stable_restore_smoke as smoke


VALID_ENV = {
    'GITHUB_ACTIONS': 'true', 'GITHUB_REPOSITORY': 'motsell/n8n-compose-starter',
    'GITHUB_EVENT_NAME': 'workflow_dispatch', 'GITHUB_REF': 'refs/heads/main',
    'RUNNER_ENVIRONMENT': 'github-hosted', 'RUNNER_OS': 'Linux', 'RUNNER_ARCH': 'X64',
    'GITHUB_ACTOR': 'motsell', 'GITHUB_TRIGGERING_ACTOR': 'motsell', 'GITHUB_RUN_ATTEMPT': '1',
    'GITHUB_RUN_ID': '12345',
}
INIT = Path('/tmp/synthetic-init.sh')
KEYS = {'admin': 'synthetic-admin', 'db': 'synthetic-db', 'encryption': 'synthetic-key'}


def tar(entries):
    value = io.BytesIO()
    with tarfile.open(fileobj=value, mode='w') as archive:
        for name, kind, data in entries:
            member = tarfile.TarInfo(name); member.type = kind
            if kind == tarfile.REGTYPE:
                member.size = len(data); archive.addfile(member, io.BytesIO(data))
            else:
                member.linkname = 'other' if kind == tarfile.SYMTYPE else ''
                archive.addfile(member)
    return value.getvalue()


class Contracts(unittest.TestCase):
    def test_only_brand_manual_public_runner(self):
        self.assertTrue(smoke.allowed_runner(VALID_ENV, 'linux', 1001))
        for key in VALID_ENV:
            wrong = dict(VALID_ENV); wrong.pop(key)
            self.assertFalse(smoke.allowed_runner(wrong, 'linux', 1001), key)
        for overrides in ({'DOCKER_HOST': 'tcp://example.invalid'}, {'COMPOSE_FILE': 'other.yml'},
                          {'RUNNER_ENVIRONMENT': 'self-hosted'}, {'GITHUB_RUN_ATTEMPT': '2'}):
            self.assertFalse(smoke.allowed_runner({**VALID_ENV, **overrides}, 'linux', 1001))
        self.assertFalse(smoke.allowed_runner(VALID_ENV, 'darwin', 1001))
        self.assertFalse(smoke.allowed_runner(VALID_ENV, 'linux', 0))

    def test_compose_is_internal_fixed_and_no_public_ports(self):
        good = smoke.fixture_document(smoke.ORIGIN, INIT, KEYS)
        smoke.validate_compose(good, smoke.ORIGIN, INIT)
        for mutate in (
            lambda d: d['services']['n8n'].update(ports=['0.0.0.0:5678:5678']),
            lambda d: d['services']['n8n'].update(privileged=True),
            lambda d: d['services']['postgres'].update(network_mode='host'),
            lambda d: d['services']['n8n'].update(networks={'external': {}}),
            lambda d: d['networks']['default'].update(internal=False),
            lambda d: d['services']['postgres']['volumes'][1].update(read_only=False),
            lambda d: d['services']['n8n']['volumes'][0].update(source='foreign'),
            lambda d: d['services']['n8n'].update(image='n8nio/n8n:latest'),
        ):
            bad = copy.deepcopy(good); mutate(bad)
            with self.assertRaises(smoke.Failed):
                smoke.validate_compose(bad, smoke.ORIGIN, INIT)

    def test_archive_only_expected_members(self):
        entry = ('./lab-marker.txt', tarfile.REGTYPE, b'synthetic')
        smoke.validate_archive(tar([('.', tarfile.DIRTYPE, b''), entry]))
        for bad in ([("../escape", tarfile.REGTYPE, b'x'), entry],
                    [("/absolute", tarfile.REGTYPE, b'x'), entry],
                    [('link', tarfile.SYMTYPE, b''), entry], [entry, entry],
                    [('different/lab-marker.txt', tarfile.REGTYPE, b'x')]):
            with self.assertRaises(smoke.Failed):
                smoke.validate_archive(tar(bad))

    def test_workflow_is_header_authenticated_local_static_reply(self):
        fixture = smoke.workflow_fixture('workflow-id', 'credential-id', 'lab-0123456789abcdef')
        a, b = fixture['nodes']
        self.assertFalse(fixture['active']); self.assertEqual(a['parameters']['authentication'], 'headerAuth')
        self.assertEqual(a['credentials']['httpHeaderAuth']['id'], 'credential-id')
        self.assertEqual(json.loads(b['parameters']['responseBody']), {'ok': True, 'marker': 'synthetic'})

    def test_owner_response_rejects_wrong_role(self):
        response = {'status': 200, 'body': {'data': {'id': '12345678-1234-1234-1234-123456789abc', 'email': 'qa@example.invalid', 'role': 'global:owner'}}}
        self.assertEqual(smoke.owner_id(response, 'qa@example.invalid'), response['body']['data']['id'])
        response['body']['data']['role'] = 'global:member'
        with self.assertRaises(smoke.Failed):
            smoke.owner_id(response, 'qa@example.invalid')

    def test_subprocess_environment_allowlist(self):
        with patch.dict(smoke.os.environ, {'PATH': '/usr/bin', 'GITHUB_TOKEN': 'not-a-real-token'}, clear=True):
            with patch.object(smoke.subprocess, 'run') as run:
                run.return_value.returncode = 0; run.return_value.stdout = b'ok'
                self.assertEqual(smoke.invoke(['fixed'], 'failure'), b'ok')
                self.assertNotIn('GITHUB_TOKEN', run.call_args.kwargs['env'])

    def test_project_rejects_preexisting_unlabelled_exact_names(self):
        for outputs in ([b'', b'', b'', b'lab_db\n', b'bridge\n'],
                        [b'', b'', b'', b'unrelated\n', b'lab_default\n']):
            with tempfile.TemporaryDirectory() as directory:
                with patch.object(smoke, 'invoke', side_effect=outputs):
                    with self.assertRaisesRegex(smoke.Failed, 'project name collision'):
                        smoke.Project(Path(directory) / 'project', 'lab', KEYS, INIT)
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(smoke, 'invoke', side_effect=[b'', b'', b'', b'unrelated\n', b'bridge\n']):
                self.assertFalse(smoke.Project(Path(directory) / 'project', 'lab', KEYS, INIT).started)


STATE = {'email': 'qa@example.invalid', 'password': 'SyntheticPassword9', 'token': 'test-secret',
         'owner': '12345678-1234-1234-1234-123456789abc', 'credential': 'cred', 'path': 'lab-0123456789abcdef',
         'marker': 'marker'}


class FakeProject:
    def __init__(self, fault=''):
        self.fault = fault

    def compose(self, *args, **kwargs):
        if args[-1] == '--version':
            return b'2.49.9\n'
        return b'invalid' if self.fault == 'marker' else b'marker'

    def sql(self, statement):
        return json.dumps([{'id': 'cred', 'type': 'httpHeaderAuth',
                            'data': STATE['token'] if self.fault == 'plaintext' else 'encrypted-but-synthetic'}]).encode()

    def http(self, method, path, body=None, cookie='', token=''):
        if path == '/rest/login':
            owner = '22222222-2222-2222-2222-222222222222' if self.fault == 'owner' else STATE['owner']
            return {'status': 200, 'body': {'data': {'id': owner, 'email': STATE['email'], 'role': 'global:owner'}},
                    'cookies': ['n8n-auth=synthetic-session; Path=/']}
        if token == STATE['token'] or self.fault == 'unauthorized':
            return {'status': 200, 'body': {'ok': True, 'marker': 'synthetic'}}
        return {'status': 403, 'body': {}}


class Phase(unittest.TestCase):
    def test_phase_checks_same_owner_credential_and_negative_requests(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            smoke.phase(FakeProject(), 'origin', '2.49.9', STATE)
        result = json.loads(output.getvalue())
        self.assertEqual(result['unauthorized_denied'], 2)
        self.assertNotIn(STATE['token'], output.getvalue())

    def test_phase_refuses_incomplete_or_unsafe_result(self):
        for fault in ('owner', 'plaintext', 'unauthorized', 'marker'):
            with self.assertRaises(smoke.Failed), contextlib.redirect_stdout(io.StringIO()):
                smoke.phase(FakeProject(fault), 'origin', '2.49.9', STATE)


if __name__ == '__main__':
    unittest.main()
