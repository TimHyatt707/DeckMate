import errno
import ssl
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "py_modules"))

from deckmate.network import tls_context
from deckmate.runtime import CODEX_BINARY_SIZE, CODEX_SIZE, CodexRuntime
from deckmate.state import UserError


class RuntimeInstallTest(unittest.IsolatedAsyncioTestCase):
    def test_explicit_ca_bundle_keeps_tls_verification_enabled(self):
        context = tls_context()
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)
        self.assertGreater(len(context.get_ca_certs()), 0)

    async def asyncSetUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.runtime = CodexRuntime(Path(directory.name))
        self.enterContext(patch("deckmate.runtime.platform.system", return_value="Linux"))
        self.enterContext(patch("deckmate.runtime.platform.machine", return_value="x86_64"))

    async def test_requires_room_for_archive_and_binary_before_downloading(self):
        free_bytes = CODEX_SIZE + CODEX_BINARY_SIZE - 25_000_000
        with patch("deckmate.runtime.shutil.disk_usage") as usage:
            usage.return_value.free = free_bytes
            with patch.object(self.runtime, "_download", new_callable=AsyncMock) as download:
                with self.assertRaisesRegex(UserError, "needs 445 MB free"):
                    await self.runtime.install(lambda _: None)
                download.assert_not_awaited()

    async def test_reports_certificate_problem_and_preserves_existing_install(self):
        self.runtime.binary.write_bytes(b"existing install")
        with patch.object(self.runtime, "_download", side_effect=ssl.SSLCertVerificationError("private TLS details")):
            with self.assertRaisesRegex(UserError, "secure connection to GitHub") as failure:
                await self.runtime.install(lambda _: None)
        self.assertNotIn("private TLS details", str(failure.exception))
        self.assertEqual(self.runtime.binary.read_bytes(), b"existing install")
        self.assertEqual(set(self.runtime.directory.iterdir()), {self.runtime.binary, self.runtime.home, self.runtime.cwd})

    async def test_reports_when_space_runs_out_mid_download(self):
        with patch.object(self.runtime, "_download", side_effect=OSError(errno.ENOSPC, "No space")):
            with self.assertRaisesRegex(UserError, "ran out of space"):
                await self.runtime.install(lambda _: None)
