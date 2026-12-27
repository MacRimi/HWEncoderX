import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException, Request

from hwencoderx import app, auth, session


class AdministratorTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "admins.json"
        self.server = SimpleNamespace(
            admins=auth.AdminStore(self.path, "initial-password"),
            sessions=session.SessionStore(),
            limiter=session.LoginLimiter(),
        )
        self.request = Request({"type": "http", "path": "/api/login", "app": SimpleNamespace(state=self.server),
                                "client": ("127.0.0.1", 1234), "headers": [(b"host", b"localhost")],
                                "scheme": "https"})
        self.request.state.user = "admin"

    def test_password_change_persists_and_revokes_all_sessions(self):
        first = self.server.sessions.create("admin")
        second = self.server.sessions.create("admin")
        other = self.server.sessions.create("other")
        app.change_password("admin", app.Password(password="updated-password"), self.request)
        self.assertIsNone(self.server.sessions.user(first))
        self.assertIsNone(self.server.sessions.user(second))
        self.assertEqual(self.server.sessions.user(other), "other")
        restored = auth.AdminStore(self.path, "initial-password")
        self.assertFalse(restored.verify("admin", "initial-password"))
        self.assertTrue(restored.verify("admin", "updated-password"))
        self.assertNotIn("updated-password", self.path.read_text())
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_failed_write_preserves_previous_credentials(self):
        with patch("hwencoderx.auth.os.replace", side_effect=OSError):
            with self.assertRaises(OSError):
                self.server.admins.change_password("admin", "updated-password")
        self.assertTrue(self.server.admins.verify("admin", "initial-password"))
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_login_is_rate_limited_and_cookie_is_separate_from_password(self):
        response = app.login(app.Login(name="admin", password="initial-password"), self.request)
        cookie = response.headers["set-cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("Secure", cookie)
        self.assertNotIn("initial-password", cookie)
        for _ in range(session.FAILURES):
            with self.assertRaises(HTTPException) as error:
                app.login(app.Login(name="admin", password="wrong-password"), self.request)
            self.assertEqual(error.exception.status_code, 401)
        with self.assertRaises(HTTPException) as error:
            app.login(app.Login(name="admin", password="initial-password"), self.request)
        self.assertEqual(error.exception.status_code, 429)

    def test_admin_removal_and_session_expiry(self):
        app.add_admin(app.Login(name="second", password="second-password"), self.request)
        token = self.server.sessions.create("second")
        with self.assertRaises(ValueError):
            app.remove_admin("admin", self.request)
        app.remove_admin("second", self.request)
        self.assertIsNone(self.server.sessions.user(token))
        self.assertEqual(self.server.admins.names(), ["admin"])
        clock = [0]
        sessions = session.SessionStore(lambda: clock[0])
        token = sessions.create("admin")
        clock[0] = session.IDLE + 1
        self.assertIsNone(sessions.user(token))
