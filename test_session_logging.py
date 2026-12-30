import contextlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from telethon.crypto import AuthKey
from telethon.sessions import StringSession

with patch("dotenv.load_dotenv"):
    import app


class SessionLoggingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.session_path = Path(directory.name) / "session.txt"
        path = patch.object(app, "session_file_path", str(self.session_path))
        path.start()
        self.addCleanup(path.stop)
        session = StringSession()
        session.set_dc(2, "192.0.2.1", 443)
        session.auth_key = AuthKey(bytes(range(256)))
        self.synthetic_session = session.save()
        self.client = SimpleNamespace(session=session)
        output = contextlib.ExitStack()
        self.addCleanup(output.close)
        self.stdout = output.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.stderr = output.enter_context(contextlib.redirect_stderr(io.StringIO()))

    def assert_status(self, status):
        self.assertEqual(self.stdout.getvalue(), status + "\n")
        self.assertEqual(self.stderr.getvalue(), "")

    def test_load_logs_only_status(self):
        self.session_path.write_text(self.synthetic_session)
        loaded = app.load_string_session()
        self.assertEqual(loaded.save(), self.synthetic_session)
        self.assert_status("Session loaded")

    def test_empty_session_file_is_not_reported_as_loaded(self):
        for content in ("", " \t\n"):
            with self.subTest(content=repr(content)):
                self.session_path.write_text(content)
                self.stdout.seek(0)
                self.stdout.truncate()
                self.stderr.seek(0)
                self.stderr.truncate()
                loaded = app.load_string_session()
                self.assertEqual(loaded.save(), "")
                self.assert_status("Session file is empty, using a new session.")

    async def test_save_logs_only_status(self):
        await app.save_string_session(self.client)
        self.assertEqual(self.session_path.read_text(), self.synthetic_session)
        self.assert_status("Session saved")

    async def test_write_failure_logs_only_status(self):
        self.session_path.mkdir()
        await app.save_string_session(self.client)
        self.assert_status("Session not saved")

    async def test_serialization_failure_does_not_log_exception_details(self):
        with patch.object(self.client.session, "save", side_effect=ValueError(self.synthetic_session)):
            await app.save_string_session(self.client)
        self.assert_status("Session not saved")
        self.assertFalse(self.session_path.exists())

    async def test_empty_session_does_not_replace_existing_session(self):
        self.session_path.write_text(self.synthetic_session)
        await app.save_string_session(SimpleNamespace(session=StringSession()))
        self.assert_status("Session not saved")
        self.assertEqual(self.session_path.read_text(), self.synthetic_session)
