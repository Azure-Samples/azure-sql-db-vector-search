import os
from pathlib import Path
import struct
import subprocess
import sys
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import auth


class ManagedIdentityTests(unittest.TestCase):
    def test_explicit_system_identity_and_sql_scope(self):
        with patch("azure.identity.ManagedIdentityCredential") as factory:
            credential = factory.return_value.__enter__.return_value
            credential.get_token.return_value.token = "fixture-token"
            self.assertEqual(auth.managed_identity_token(), "fixture-token".encode("utf-16-le"))
        factory.assert_called_once_with()
        credential.get_token.assert_called_once_with("https://database.windows.net/.default")
        factory.return_value.__exit__.assert_called_once()

    def test_token_acquisition_failure_is_explicit_and_does_not_log_credentials(self):
        from azure.core.exceptions import ClientAuthenticationError
        with patch("azure.identity.ManagedIdentityCredential") as factory:
            factory.return_value.__enter__.return_value.get_token.side_effect = ClientAuthenticationError("fixture-token")
            with self.assertRaisesRegex(ValueError, "token acquisition failed") as caught:
                auth.managed_identity_token()
        self.assertNotIn("fixture-token", str(caught.exception))

    def test_invalid_token_is_rejected(self):
        for token in ("", None, b"not-a-string"):
            with self.subTest(token=token), patch("azure.identity.ManagedIdentityCredential") as factory:
                factory.return_value.__enter__.return_value.get_token.return_value.token = token
                with self.assertRaisesRegex(ValueError, "invalid access token"):
                    auth.managed_identity_token()

    def test_odbc_attribute_has_byte_length_and_utf16_payload(self):
        raw = "fixture-token".encode("utf-16-le")
        with patch.object(auth, "managed_identity_token", return_value=raw):
            attributes = auth.managed_identity_attributes()
        self.assertEqual(attributes, {1256: struct.pack("<I", len(raw)) + raw})

    def test_native_tool_uses_private_file_and_refreshes_for_each_invocation(self):
        paths = []
        observed_tokens = []

        def run(command, **kwargs):
            self.assertTrue(kwargs["check"])
            self.assertNotIn("-U", command)
            self.assertNotIn("-T", command)
            self.assertNotIn("-E", command)
            self.assertIn("-G", command)
            self.assertLess(command.index("-G"), command.index("-v"))
            path = Path(command[command.index("-P") + 1])
            paths.append(path)
            observed_tokens.append(path.read_bytes())
            if os.name == "posix":
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
            self.assertNotIn("fixture-token", " ".join(command))
            return subprocess.CompletedProcess(command, 0)

        command = ["sqlcmd", "-S", "server", "-d", "database", "-i", "setup.sql", "-v", "Size=10M"]
        tokens = [value.encode("utf-16-le") for value in ("fixture-token-1", "fixture-token-2")]
        with patch.object(auth, "managed_identity_token", side_effect=tokens) as token, \
                patch.object(auth.subprocess, "run", side_effect=run):
            for _ in range(2):
                auth.run_sql_tool(command, {}, managed_identity=True)
        self.assertEqual(token.call_count, 2)
        self.assertEqual(observed_tokens, tokens)
        self.assertTrue(all(not path.exists() and not path.parent.exists() for path in paths))
        self.assertNotIn("-P", command)

    def test_native_tool_failure_removes_token_file_and_propagates(self):
        paths = []

        def fail(command, **kwargs):
            paths.append(Path(command[command.index("-P") + 1]))
            raise subprocess.CalledProcessError(1, command)

        with patch.object(auth, "managed_identity_token", return_value=b"fixture"), \
                patch.object(auth.subprocess, "run", side_effect=fail):
            with self.assertRaises(subprocess.CalledProcessError):
                auth.run_sql_tool(["bcp", "dbo.data", "in", "data.bcp", "-S", "server"], {}, True)
        self.assertFalse(paths[0].exists())
        self.assertFalse(paths[0].parent.exists())

    def test_non_managed_authentication_does_not_request_a_token(self):
        command = ["bcp", "dbo.data", "in", "data.bcp", "-S", "server", "-T"]
        with patch.object(auth, "managed_identity_token") as token, patch.object(auth.subprocess, "run") as run:
            auth.run_sql_tool(command, {"example": "value"})
        token.assert_not_called()
        run.assert_called_once_with(command, check=True, env={"example": "value"})


if __name__ == "__main__":
    unittest.main()
