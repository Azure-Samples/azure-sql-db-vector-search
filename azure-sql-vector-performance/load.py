import argparse
from contextlib import ExitStack
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

from auth import run_sql_tool
from download import DEFAULT_DATA_DIR, SIZES, build_manifest, get_yfcc_urls


ROOT = Path(__file__).resolve().parent
DIMENSIONS = 1280
QUERY_COUNT = 100000
SOURCE_FILES = (("base.bin", "base"), ("queries.bin", "queries"), ("groundtruth.bin", "ground_truth"))
# Mandatory whole-session TLS, validating the certificate unless -C is added. Without -N, sqlcmd (Go) encrypts
# only the login and skips validation, and older ODBC sqlcmd releases default to -No (optional encryption).
SQLCMD_ENCRYPTION = "-Nm"


def tool_command(name, executable, wsl):
    if wsl:
        return ["wsl.exe", "--distribution", wsl, "--exec", executable or f"/opt/mssql-tools18/bin/{name}"]
    return [shutil.which(executable or name) or executable or name]


def tool_path(path, wsl):
    path = Path(path).resolve()
    if not wsl:
        return str(path)
    translated = subprocess.check_output(
        ["wsl.exe", "--distribution", wsl, "--exec", "wslpath", "-a", "-u", str(path)],
        text=True,
    ).strip()
    if not translated.startswith("/"):
        raise ValueError(f"WSL did not return an absolute Linux path for {path}.")
    return translated


def run_sql_script(command, script, variables, environment, managed_identity, *, wsl=False):
    # sqlcmd resolves $(Name) from its own environment, so no -v is passed: ODBC sqlcmd's -v parser rejects values
    # with spaces before login, and Unix ODBC sqlcmd has no -v. Each child gets a copy that replaces inherited names
    # in any letter case; the parent environment is unchanged.
    names = {name.upper() for name in variables}
    environment = {name: value for name, value in environment.items() if name.upper() not in names}
    environment.update(variables)
    if wsl:
        # wsl.exe copies only WSLENV-listed names into Linux; /u passes these nonsecret values literally, one way.
        inherited = [entry for entry in environment.get("WSLENV", "").split(":")
                     if entry and entry.split("/", 1)[0].upper() not in names]
        environment["WSLENV"] = ":".join(inherited + [f"{name}/u" for name in variables])
    return run_sql_tool(command + ["-i", script], environment, managed_identity)


def tool_version(banner):
    match = re.search(r"\bv?(\d+(?:\.\d+){2,3})\b", banner)
    if not match or match[1].count(".") != 3:
        return ()
    return tuple(map(int, match[1].split(".")))


def check_tools(bcp_command, sqlcmd_command, environment, *, unix_tools, managed_identity):
    def probe(command):
        result = subprocess.run(command, check=True, capture_output=True, text=True, errors="replace",
                                stdin=subprocess.DEVNULL, timeout=15, env=environment)
        return result.stdout + result.stderr

    version = probe(bcp_command + ["-v"])
    minimum = (18, 7, 1, 1) if unix_tools else (18, 6, 1, 1)
    if tool_version(version) < minimum:
        raise ValueError(f"Native -z0 loading requires BCP {'.'.join(map(str, minimum))} or newer on this platform.")
    print(version.strip(), flush=True)
    # Parser check only: ODBC sqlcmd rejects an unsupported -N value, then reports its four-part version with -?.
    # No probe supplies a server or runs SQL, so login, TLS, and script-variable resolution are proven only live.
    banner = probe(sqlcmd_command + [SQLCMD_ENCRYPTION, "-?"])
    if managed_identity and tool_version(banner) < (18, 0, 0, 0):
        raise ValueError("Managed-identity loading requires ODBC sqlcmd 18 or newer, not Go sqlcmd.")


def unique_object(pairs):
    names = [name for name, _ in pairs]
    if len(set(names)) != len(names):
        raise ValueError("duplicate JSON key")
    return dict(pairs)


def read_manifest(dataset, size):
    """Return the downloader's manifest only if it has exactly the canonical content for this dataset."""
    path = dataset / "manifest.json"
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
        depth = manifest["files"]["groundtruth.bin"]["width"]
        digests = {name: manifest["files"][name]["sha256"] for name, _ in SOURCE_FILES}
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ValueError(f"Missing or malformed dataset manifest {path} ({type(error).__name__}). "
                         "Download the dataset with download.py; there is no fallback without it.") from None
    if (type(depth) is not int or not 1 <= depth <= SIZES[size]
            or not all(type(digest) is str and re.fullmatch("[0-9a-f]{64}", digest) for digest in digests.values())):
        raise ValueError(f"Invalid ground-truth depth or SHA-256 in {path}.")
    shapes = {"base.bin": (SIZES[size], DIMENSIONS, 4), "queries.bin": (QUERY_COUNT, DIMENSIONS, 4),
              "groundtruth.bin": (QUERY_COUNT, depth, 8)}
    urls = get_yfcc_urls(size)
    files = {}
    for name, role in SOURCE_FILES:
        rows, width, item_bytes = shapes[name]
        files[name] = {"url": urls[role], "bytes": 8 + rows * width * item_bytes, "sha256": digests[name],
                       "rows": rows, "width": width}
    # Serialized comparison rejects missing or extra keys and also distinguishes 1, 1.0, and true.
    if json.dumps(manifest, sort_keys=True) != json.dumps(build_manifest(size, files), sort_keys=True):
        raise ValueError(f"{path} is not the downloader's manifest for yfcc-images-{size}.")
    return manifest


class DigestReader:
    """Passes reads through to the converter and hashes exactly the bytes it consumed."""

    def __init__(self, source):
        self.source, self.sha256 = source, hashlib.sha256()

    def read(self, size):
        data = self.source.read(size)
        self.sha256.update(data)
        return data


def validate_sources(dataset, size):
    shapes = {}
    for filename in ("base.bin", "queries.bin", "groundtruth.bin"):
        path = dataset / filename
        with path.open("rb") as source:
            header = source.read(8)
        if len(header) != 8:
            raise ValueError(f"Incomplete header in {filename}.")
        rows, width = struct.unpack("<II", header)
        expected_rows = SIZES[size] if filename == "base.bin" else QUERY_COUNT
        if rows != expected_rows:
            raise ValueError(f"{filename}: expected {expected_rows} rows, found {rows}.")
        if filename == "groundtruth.bin":
            if not 1 <= width <= SIZES[size]:
                raise ValueError("Ground-truth depth must be between 1 and the document count.")
            expected_bytes = 8 + rows * width * 8
        else:
            if width != DIMENSIONS:
                raise ValueError(f"{filename}: expected {DIMENSIONS} dimensions, found {width}.")
            expected_bytes = 8 + rows * width * 4
        if path.stat().st_size != expected_bytes:
            raise ValueError(f"{filename}: expected exactly {expected_bytes} bytes.")
        shapes[filename] = (rows, width)
    return shapes


def write_vector_chunk(source, output, chunk_start, count, dimensions):
    vector_bytes = dimensions * 4
    prefix = struct.pack("<HBBI2x", vector_bytes + 8, 0xA9, 1, dimensions)
    for row_offset in range(count):
        vector = source.read(vector_bytes)
        if len(vector) != vector_bytes:
            raise EOFError("Incomplete vector data.")
        if not all(math.isfinite(value) for (value,) in struct.iter_unpack("<f", vector)):
            raise ValueError(f"Non-finite vector at source ID {chunk_start + row_offset}.")
        output.write(struct.pack("<i", chunk_start + row_offset))
        output.write(prefix)
        output.write(vector)


def check_neighbors(query_id, neighbor_bytes, depth, document_count):
    if len(neighbor_bytes) != depth * 4:
        raise EOFError("Incomplete ground-truth data.")
    neighbor_ids = struct.unpack(f"<{depth}i", neighbor_bytes)
    for rank, neighbor_id in enumerate(neighbor_ids, start=1):
        if not 0 <= neighbor_id < document_count:
            raise ValueError(
                f"Ground-truth query {query_id}, rank {rank}: neighbor ID {neighbor_id} is outside "
                f"the document ID range 0..{document_count - 1}. "
                "Use ground truth matching this corpus; do not remap or discard invalid IDs."
            )
    if len(set(neighbor_ids)) != depth:
        raise ValueError(f"Duplicate ground-truth neighbors for query {query_id}.")


def check_distances(query_id, distance_bytes, depth):
    if len(distance_bytes) != depth * 4:
        raise EOFError("Incomplete ground-truth data.")
    previous = 0.0
    for rank, (distance,) in enumerate(struct.iter_unpack("<f", distance_bytes), start=1):
        if not (math.isfinite(distance) and distance >= 0):
            raise ValueError(f"Invalid ground-truth distance for query {query_id}.")
        # Equal distances (ties) keep their published ranks; only a decrease within one query is invalid.
        if distance < previous:
            raise ValueError(
                f"Ground-truth query {query_id}, rank {rank}: distance {distance!r} is below rank {rank - 1}'s "
                f"{previous!r}. Use ground truth ranked by nondecreasing distance; do not sort or edit it."
            )
        previous = distance


def groundtruth_rows(neighbors, distances, chunk_start, count, depth, document_count):
    for row_offset in range(count):
        query_id = chunk_start + row_offset
        neighbor_bytes = neighbors.read(depth * 4)
        distance_bytes = distances.read(depth * 4)
        check_neighbors(query_id, neighbor_bytes, depth, document_count)
        check_distances(query_id, distance_bytes, depth)
        yield query_id, neighbor_bytes, distance_bytes


def scan_groundtruth(path, query_count, depth, document_count):
    """Validate every GT value in one sequential read; return the whole-file SHA-256 and the SHA-256 of
    the header-plus-neighbors and distances sections that the converter later reads as two streams."""
    with path.open("rb") as source:
        neighbors = DigestReader(source)
        neighbors.read(8)
        for query_id in range(query_count):
            check_neighbors(query_id, neighbors.read(depth * 4), depth, document_count)
        whole, distances = neighbors.sha256.copy(), DigestReader(source)
        for query_id in range(query_count):
            distance_bytes = distances.read(depth * 4)
            check_distances(query_id, distance_bytes, depth)
            whole.update(distance_bytes)
        if source.read(1):
            raise ValueError("groundtruth.bin grew during validation.")
    return whole.hexdigest(), (neighbors.sha256.hexdigest(), distances.sha256.hexdigest())


def write_groundtruth_chunk(neighbors, distances, output, chunk_start, count, depth, document_count):
    for query_id, neighbor_bytes, distance_bytes in groundtruth_rows(
            neighbors, distances, chunk_start, count, depth, document_count):
        for rank_offset in range(depth):
            offset = rank_offset * 4
            output.write(struct.pack("<ii", query_id, rank_offset + 1))
            output.write(neighbor_bytes[offset:offset + 4])
            output.write(distance_bytes[offset:offset + 4])


def load_data(size, data_dir, server, database, username=None, wsl=None, bcp=None, sqlcmd=None, batch_size=10000,
              trust_server_certificate=False, chunk_rows=100000, trusted_connection=False, managed_identity=False):
    if size not in SIZES or batch_size < 1 or chunk_rows < 1:
        raise ValueError("Choose a supported size and positive chunk and batch sizes.")
    if sum(map(bool, (username, trusted_connection, managed_identity))) != 1:
        raise ValueError("Choose either a SQL username, a trusted connection, or managed identity; exactly one is required.")
    if managed_identity and (wsl or sys.platform != "linux"):
        raise ValueError("Run managed-identity loading directly on Linux, without the WSL wrapper.")
    dataset = Path(data_dir).resolve() / f"yfcc-images-{size}"
    output_dir = dataset / "bcp"
    if output_dir.exists() and (not output_dir.is_dir() or any(output_dir.iterdir())):
        raise FileExistsError(f"Inspect existing staging files before loading: {output_dir}")
    manifest = read_manifest(dataset, size)
    digests = {name: manifest["files"][name]["sha256"] for name, _ in SOURCE_FILES}
    shapes = validate_sources(dataset, size)
    if shapes["groundtruth.bin"][1] != manifest["ground_truth_k"]:
        raise ValueError("groundtruth.bin depth differs from the dataset manifest.")
    query_count, depth = shapes["groundtruth.bin"]
    print("Validating all ground-truth IDs, unique neighbors, distance order, and SHA-256 before loading.",
          flush=True)
    groundtruth_digest, groundtruth_streams = scan_groundtruth(
        dataset / "groundtruth.bin", query_count, depth, SIZES[size])
    if groundtruth_digest != digests["groundtruth.bin"]:
        raise ValueError("groundtruth.bin does not match its manifest SHA-256.")
    bcp_command = tool_command("bcp", bcp, wsl)
    sqlcmd_command = tool_command("sqlcmd", sqlcmd, wsl)
    connection = ["-S", server, "-d", database]
    bcp_auth = [] if managed_identity else (["-T"] if trusted_connection else ["-U", username])
    sqlcmd_auth = [] if managed_identity else (["-E"] if trusted_connection else ["-U", username])
    bcp_options = connection + bcp_auth + ["-n", "-z0", "-b", str(batch_size), "-m", "1"]
    if trust_server_certificate:
        bcp_options.append("-u")
    environment = os.environ.copy()
    environment.pop("SQLCMDPASSWORD", None)
    environment.pop("OSQLPASSWORD", None)
    check_tools(bcp_command, sqlcmd_command, environment,
                unix_tools=bool(wsl) or sys.platform != "win32", managed_identity=managed_identity)
    sqlcmd_command += connection + sqlcmd_auth + ["-b", SQLCMD_ENCRYPTION]
    if trust_server_certificate:
        sqlcmd_command.append("-C")
    create_script = tool_path(ROOT / "scripts/setup/create-table.sql", wsl)
    verify_script = tool_path(ROOT / "scripts/setup/load-data.sql", wsl)
    receipt_script = tool_path(ROOT / "scripts/setup/record-load.sql", wsl)
    staging_path = tool_path(output_dir, wsl)
    output_dir.mkdir(exist_ok=True)
    if wsl:
        for option, path in (("-d", staging_path), ("-r", create_script), ("-r", verify_script),
                             ("-r", receipt_script)):
            subprocess.run(["wsl.exe", "--distribution", wsl, "--exec", "test", option, path],
                           check=True, env=environment)

    print(f"Loading yfcc-images-{size} into {server}, database {database}", flush=True)
    print("Checking the SQL target and creating empty tables.", flush=True)
    if username:
        print("Enter your SQL password at each tool prompt.", flush=True)
    run_sql_script(
        sqlcmd_command, create_script,
        {"DatasetSize": size, "DocumentDimensions": str(shapes["base.bin"][1]),
         "QueryDimensions": str(shapes["queries.bin"][1]), "ExpectedDatabase": database.replace("'", "''")},
        environment, managed_identity, wsl=bool(wsl),
    )

    for filename, table in (("base.bin", "documents"), ("queries.bin", "queries"),
                            ("groundtruth.bin", "groundtruth")):
        row_count, width = shapes[filename]
        rows_per_source_row = width if table == "groundtruth" else 1
        with ExitStack() as files:
            # Hash exactly what the converter reads, from offset 0, instead of trusting an earlier pass.
            source = DigestReader(files.enter_context((dataset / filename).open("rb")))
            if source.read(8) != struct.pack("<II", row_count, width):
                raise ValueError(f"{filename} header changed after validation.")
            streams, expected = (source,), (digests[filename],)
            if table == "groundtruth":
                distance_file = files.enter_context((dataset / filename).open("rb"))
                distance_file.seek(8 + row_count * width * 4)
                distances = DigestReader(distance_file)
                streams, expected = (source, distances), groundtruth_streams
            for chunk_start in range(0, row_count, chunk_rows):
                count = min(chunk_rows, row_count - chunk_start)
                chunk_end = chunk_start + count
                native_path = output_dir / f"{table}-{chunk_start:010d}.bcp"
                partial = native_path.with_suffix(".bcp.part")
                errors = native_path.with_suffix(".errors.txt")
                print(f"Converting {table}: source rows {chunk_start:,} to {chunk_end - 1:,}", flush=True)
                with partial.open("xb") as output:
                    if table == "groundtruth":
                        write_groundtruth_chunk(source, distances, output, chunk_start, count,
                                                width, SIZES[size])
                    else:
                        write_vector_chunk(source, output, chunk_start, count, width)
                if chunk_end == row_count and (streams[-1].read(1) or
                                               tuple(stream.sha256.hexdigest() for stream in streams) != expected):
                    raise ValueError(f"The {filename} bytes read for conversion do not match its manifest SHA-256. "
                                     f"Retained {partial.name} was not imported; no load receipt was recorded.")
                partial.rename(native_path)

                with errors.open("xb"):
                    pass
                run_sql_tool(
                    bcp_command + [f"dbo.yfcc_{size}_{table}", "in", tool_path(native_path, wsl),
                                   "-e", tool_path(errors, wsl)] + bcp_options,
                    environment, managed_identity,
                )
                if errors.stat().st_size:
                    raise ValueError(f"BCP reported rejected rows. Inspect {errors} and {native_path}.")
                run_sql_script(
                    sqlcmd_command, verify_script,
                    {"TableName": f"yfcc_{size}_{table}", "IdColumn": "query_id" if table == "groundtruth" else "id",
                     "FirstId": str(chunk_start), "EndId": str(chunk_end),
                     "ExpectedRows": str(count * rows_per_source_row), "TotalSourceRows": str(row_count),
                     "ExpectedTotal": str(row_count * rows_per_source_row)},
                    environment, managed_identity, wsl=bool(wsl),
                )
                native_path.unlink()
                errors.unlink()
                print(f"Verified {table}: {chunk_end:,}/{row_count:,} source rows; chunk removed.", flush=True)

    print(f"Recording the verified load receipt in dbo.yfcc_{size}_load_receipt.", flush=True)
    run_sql_script(
        sqlcmd_command, receipt_script,
        {"DatasetSize": size, "ExpectedDatabase": database.replace("'", "''"), "BaseSha256": digests["base.bin"],
         "QueriesSha256": digests["queries.bin"], "GroundTruthSha256": digests["groundtruth.bin"]},
        environment, managed_identity, wsl=bool(wsl),
    )
    print("Load complete. All chunk and final table counts and source SHA-256 fingerprints verified; "
          "receipt recorded.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Convert and bulk-load YFCC data using native BCP.")
    parser.add_argument("--size", type=str.upper, choices=SIZES, required=True)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--server", required=True)
    parser.add_argument("--database", required=True)
    authentication = parser.add_mutually_exclusive_group(required=True)
    authentication.add_argument("--username", help="SQL login; each tool prompts for its password.")
    authentication.add_argument("--trusted-connection", action="store_true",
                                help="Use the current Windows identity without password prompts.")
    authentication.add_argument("--managed-identity", action="store_true",
                                help="Use this Linux Azure VM's system-assigned managed identity.")
    parser.add_argument("--wsl", metavar="DISTRO", help="Run BCP and sqlcmd in WSL from Windows.")
    parser.add_argument("--bcp", help="BCP executable path in the selected environment.")
    parser.add_argument("--sqlcmd", help="sqlcmd executable path in the selected environment.")
    parser.add_argument("--chunk-rows", type=int, default=100000,
                        help="Source rows per temporary file (GT: queries, not neighbor rows).")
    parser.add_argument("--batch-size", type=int, default=10000,
                        help="Rows per BCP transaction, independent of chunk size.")
    parser.add_argument(
        "--trust-server-certificate", action="store_true",
        help="Trust the SQL Server certificate (local/test servers only).",
    )
    args = parser.parse_args()
    try:
        load_data(**vars(args))
    except (OSError, ValueError, EOFError, struct.error, subprocess.SubprocessError) as error:
        print(f"Load stopped: {error}. Files and any committed rows were retained. No retry was attempted.", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("Load cancelled. Files and any committed rows were retained.", file=sys.stderr)
        sys.exit(130)