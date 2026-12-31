import asyncio
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from pydantic import ValidationError
from starlette.requests import Request
from hwencoderx import app, auth, session

ROOT = Path(__file__).parents[1]
CARD = 'pci:0000:01:00.0'


class AccessTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.engine = Mock()
        self.engine.alive.return_value = True
        self.sessions = session.SessionStore()
        state = {'admins': auth.AdminStore(Path(directory.name) / 'admins.json', 'initial-password'),
                 'sessions': self.sessions, 'limiter': session.LoginLimiter(), 'engine': self.engine}
        for name, value in state.items():
            setattr(app.app.state, name, value)
            self.addCleanup(delattr, app.app.state, name)

    def request(self, method, path, body=None, signed_in=False, **headers):
        """Send raw headers, which HTTP clients would correct or refuse."""
        headers = {'host': 'localhost:8098', 'content-type': 'application/json', **headers}
        if signed_in:
            headers['cookie'] = f'{session.COOKIE}={self.sessions.create("admin")}'
        scope = {'type': 'http', 'asgi': {'version': '3.0'}, 'http_version': '1.1', 'method': method, 'path': path,
                 'raw_path': path.encode(), 'query_string': b'', 'root_path': '', 'scheme': 'http', 'client': ('127.0.0.1', 1),
                 'server': ('127.0.0.1', 8098), 'headers': [(k.encode(), v.encode()) for k, v in headers.items()]}
        messages = []
        async def receive():
            return {'type': 'http.request', 'body': json.dumps(body).encode() if body is not None else b'', 'more_body': False}
        async def send(message):
            messages.append(message)
        asyncio.run(app.app(scope, receive, send))
        content = b''.join(message.get('body', b'') for message in messages[1:])
        cookies = b' '.join(value for name, value in messages[0]['headers'] if name == b'set-cookie')
        return messages[0]['status'], json.loads(content), cookies

    def test_the_host_header_cannot_skip_the_sign_in(self):
        self.assertEqual(self.request('GET', '/api/state')[0], 401)
        for host in ('localhost/login?', 'a/x?', 'a#', 'a@b', 'a\\b', '[::1'):
            with self.subTest(host=host):
                self.assertEqual(self.request('POST', '/api/queue/cancel', host=host)[0], 400)
        self.engine.cancel_queued.assert_not_called()
        for host in ('localhost', '192.168.1.5:8098', '[fd00::1]:8098', 'media-server.lan'):
            self.assertEqual(self.request('POST', '/api/queue/cancel', host=host)[0], 401)

    def test_access_is_decided_by_the_routed_path(self):
        request = Request({'type': 'http', 'method': 'GET', 'path': '/api/state', 'query_string': b'', 'scheme': 'http',
                           'server': ('localhost', 80), 'headers': [], 'app': app.app})
        request._url = SimpleNamespace(path='/', scheme='http')
        response = asyncio.run(app.access(request, Mock(side_effect=AssertionError('not signed in'))))
        self.assertEqual(response.status_code, 401)

    def test_origin_is_checked_and_a_malformed_one_is_refused(self):
        self.assertEqual(self.request('POST', '/api/queue/pause', signed_in=True, origin='http://[::1')[0], 400)
        self.assertEqual(self.request('POST', '/api/queue/pause', signed_in=True, origin='http://other')[0], 403)
        self.assertEqual(self.request('POST', '/api/queue/pause', signed_in=True, origin='http://localhost:8098')[0], 200)

    def test_health_needs_no_sign_in_and_follows_the_engine(self):
        self.assertEqual(self.request('GET', '/api/health')[:2], (200, {'ok': True}))
        self.engine.alive.return_value = False
        self.assertEqual(self.request('GET', '/api/health')[:2], (503, {'ok': False}))

    def test_queue_and_card_actions(self):
        self.engine.cancel_queued.return_value = 3
        self.engine.retry_failed.return_value = 2
        self.engine.restore_cancelled.return_value = 4
        self.engine.enable_gpu.return_value = [CARD]
        for path, expected in (('pause', {'paused': True}), ('resume', {'paused': False}),
                               ('cancel', {'cancelled': 3}), ('retry', {'retried': 2}),
                               ('restore', {'restored': 4})):
            self.assertEqual(self.request('POST', '/api/queue/' + path, signed_in=True)[:2], (200, expected))
        self.assertEqual(self.request('PUT', '/api/gpu/enabled', {'gpu_id': CARD, 'enabled': False}, signed_in=True)[:2],
                         (200, {'disabled_gpus': [CARD]}))
        self.engine.enable_gpu.assert_called_once_with(CARD, False)
        for body in ({'gpu_id': 'auto', 'enabled': False}, {'gpu_id': CARD}):
            self.assertEqual(self.request('PUT', '/api/gpu/enabled', body, signed_in=True)[0], 422)

    def test_settings_can_be_saved_after_enabling_the_automatic_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            for name in ('input', 'output'):
                (base / name).mkdir()
            engine = app.Engine(base / 'config', base / 'input', base / 'output')
            self.addCleanup(engine.db.close)
            engine.gpu = {'ready': True, 'backends': [], 'error': ''}
            app.app.state.engine = engine
            self.assertEqual(self.request('PUT', '/api/automatic', {'automatic': True}, True)[0], 200)
            settings = self.request('GET', '/api/state', signed_in=True)[1]['settings']
            status, saved, _ = self.request('PUT', '/api/settings', {**settings, 'max_parallel': 3}, True)
            self.assertEqual((status, saved.get('max_parallel'), saved.get('automatic')), (200, 3, True))
            self.assertEqual(self.request('PUT', '/api/settings', saved, True)[0], 200)
            self.assertEqual(engine.settings['_catalog_language'], 'es-ES')

    def test_the_session_cookie_is_secure_behind_a_declared_https_proxy(self):
        body = {'name': 'admin', 'password': 'initial-password'}
        for value, secure in (('', False), ('0', False), ('1', True), ('true', True)):
            with self.subTest(value=value), patch.dict(os.environ, {'HWENCODERX_SECURE_COOKIES': value}):
                status, _, cookies = self.request('POST', '/api/login', body)
                self.assertEqual(status, 200)
                self.assertEqual(b'Secure' in cookies, secure)

    def test_card_selection_and_parallel_limit(self):
        settings = app.Settings()
        self.assertEqual((settings.max_parallel, settings.gpu, settings.gpus), (0, 'auto', []))
        settings = app.Settings(gpu=CARD)
        self.assertEqual((settings.gpu, settings.gpus), (CARD, [CARD]))
        settings = app.Settings(gpus=[CARD, 'cuda:1', CARD], max_parallel=16)
        self.assertEqual((settings.gpu, settings.gpus), ('auto', [CARD, 'cuda:1']))
        for values in ({'gpus': ['auto']}, {'gpus': ['x']}, {'gpus': [f'cuda:{n}' for n in range(17)]},
                       {'max_parallel': -1}, {'max_parallel': 17}):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                app.Settings(**values)


class ContainerTests(unittest.TestCase):
    def test_the_image_stops_with_open_connections_and_checks_the_engine(self):
        lines = (ROOT / 'Dockerfile').read_text().splitlines()
        command = json.loads(next(line for line in lines if line.startswith('CMD '))[4:])
        self.assertLess(int(command[command.index('--timeout-graceful-shutdown') + 1]), 10)
        self.assertIn('/api/health', next(line for line in lines if line.startswith('HEALTHCHECK ')))
        self.assertRegex((ROOT / 'requirements.txt').read_text(), re.compile(r'^starlette>=1\.0\.1', re.M))


if __name__ == '__main__':
    unittest.main()
