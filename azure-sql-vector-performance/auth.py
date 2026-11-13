import os
from pathlib import Path
import struct
import subprocess
import tempfile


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
