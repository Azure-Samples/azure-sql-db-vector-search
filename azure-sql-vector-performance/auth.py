import os
from pathlib import Path
import struct
import subprocess
import tempfile
import time


def add_login_options(parser):
    parser.add_argument("--login-timeout", type=int, default=15,
                        help="Seconds per initial ODBC login attempt (1-65535; default: 15). Not a query timeout.")
    parser.add_argument("--connect-retries", type=int, default=0,
                        help="Extra transient login attempts (0-5; default: 0). Never replays SQL.")


def validate_login_options(login_timeout, connect_retries):
    if type(login_timeout) is not int or not 1 <= login_timeout <= 65535:
        raise ValueError("--login-timeout must be an integer from 1 to 65535 seconds.")
    if type(connect_retries) is not int or not 0 <= connect_retries <= 5:
        raise ValueError("--connect-retries must be an integer from 0 to 5.")


def connect_odbc(connection_string, login_timeout, connect_retries, *, token_attributes=None):
    import pyodbc

    validate_login_options(login_timeout, connect_retries)
    for attempt in range(connect_retries + 1):
        options = {"attrs_before": token_attributes()} if token_attributes else {}
        try:
            return pyodbc.connect(connection_string, autocommit=True, timeout=login_timeout, **options)
        except pyodbc.Error as error:
            if (attempt == connect_retries or not error.args
                    or error.args[0] not in ("08001", "08S01", "HYT00", "HYT01")):
                raise
            time.sleep(1)


def managed_identity_token():
    from azure.core.exceptions import ClientAuthenticationError
    from azure.identity import ManagedIdentityCredential

    try:
        with ManagedIdentityCredential() as credential:
            token = credential.get_token("https://database.windows.net/.default").token
    except ClientAuthenticationError as error:
        raise ValueError(
            f"Managed identity token acquisition failed ({type(error).__name__}). "
            "Check the VM's system-assigned identity and access to Azure instance metadata."
        ) from None
    if not isinstance(token, str) or not token:
        raise ValueError("Managed identity returned an empty or invalid access token.")
    return token.encode("utf-16-le")


def managed_identity_attributes():
    token = managed_identity_token()
    return {1256: struct.pack("<I", len(token)) + token}


def run_sql_tool(command, environment, managed_identity=False):
    if not managed_identity:
        return subprocess.run(command, check=True, env=environment)
    with tempfile.TemporaryDirectory(prefix="yfcc-auth-") as directory:
        token_path = Path(directory) / "token"
        with token_path.open("xb") as output:
            os.chmod(token_path, 0o600)
            output.write(managed_identity_token())
        # Keep authentication switches before sqlcmd's variable-length -v arguments.
        index = command.index("-S")
        authenticated = command[:index] + ["-G", "-P", str(token_path)] + command[index:]
        return subprocess.run(authenticated, check=True, env=environment)
