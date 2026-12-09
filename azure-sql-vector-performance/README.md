# MSSQL Vector Performance

This sample measures vector index build time, server-side search latency, and
recall using YFCC image vectors. Download, load, build, and search are separate
stages. Build timing excludes loading and table creation, while search requires
an existing compatible vector index.

**Use the demonstrated 10M dataset for the end-to-end workflow.** Downloads need
approximately **51.79 GB**, plus staging space and SQL data, index, and log storage.
Only `10M` and `100M` are supported. The `1M` option was removed because its
published ground truth is incompatible with its corpus. Existing downloads and
results are left untouched. Do not remap or discard invalid neighbor IDs.

## Disclaimer
These scripts and accompanying results are provided for informational and illustrative purposes only. They are intended to demonstrate how vector index build and vector search performance can be measured for Azure SQL Database under the specific configurations and workloads described in this repository.
Performance results were obtained using the specified dataset, workload, database configuration, compute configuration, and test environment. Actual performance may vary depending on factors including data characteristics and size, vector dimensions, index configuration, query patterns, concurrency, service tier, compute resources, system load, and other environmental conditions.
The results presented here should not be interpreted as a performance guarantee, service-level commitment, or prediction of performance for a particular production workload. They are also not intended as comparative benchmark results against other products or services.
Customers should evaluate performance using their own data, workloads, configurations, and production requirements before making deployment or capacity-planning decisions.
MICROSOFT MAKES NO WARRANTIES, EXPRESS OR IMPLIED, WITH RESPECT TO THE INFORMATION, SCRIPTS, OR RESULTS PROVIDED HERE.

## Verified Azure SQL Hyperscale 10M Results

A completed run on **2026-11-17** used the publisher's YFCC Images 10M corpus:
10,000,000 float32 vectors of dimension 1,280, Euclidean distance, 100,000
available query vectors, and matching publisher ground truth.

| Configuration | Observed value |
| --- | --- |
| Service objective | `HS_Gen5_32` |
| vCores / hardware generation | 32 / Gen5 |
| Region | West US 2 (`westus2`) |
| Storage | Hyperscale managed data/log storage; backup storage redundancy `Local` |
| Replicas / read scale | 1 HA replica; read scale enabled; this run used the primary read-write endpoint |
| Zone redundancy | Disabled |
| Engine | `12.0.2000.8`, build stamp `Oct 9 2026 20:51:24` |
| Compatibility level | 170 |
| Build / search MAXDOP requested | 32 / 1 |
| Database-scoped MAXDOP / PREVIEW_FEATURES | 8 / 1, unchanged |
| Authentication | VM system-assigned managed identity |

| Measured result | Value |
| --- | ---: |
| Server-side index-build duration | **4,789.708148 seconds** (79 minutes 49.708 seconds) |
| Measured search samples | **10,000** |

Search statistics below are the per-repetition values emitted by the benchmark,
not a post-processed pooled summary. Every repetition reported mean recall@10
`0.9661000000000001` (approximately 96.61%). The original floating-point values,
records, and file formatting are preserved in the linked outputs.

| Repetition result JSON | Search p50 (ms) | Search p95 (ms) | Original query CSV |
| --- | ---: | ---: | --- |
| [1](results/hyperscale-10m-20261117/search/repetition-01/result.json) | 7.2285 | 10.46225 | [CSV](results/hyperscale-10m-20261117/search/repetition-01/queries.csv) |
| [2](results/hyperscale-10m-20261117/search/repetition-02/result.json) | 7.15 | 10.26965 | [CSV](results/hyperscale-10m-20261117/search/repetition-02/queries.csv) |
| [3](results/hyperscale-10m-20261117/search/repetition-03/result.json) | 7.131 | 10.31415 | [CSV](results/hyperscale-10m-20261117/search/repetition-03/queries.csv) |
| [4](results/hyperscale-10m-20261117/search/repetition-04/result.json) | 7.1275 | 10.41345 | [CSV](results/hyperscale-10m-20261117/search/repetition-04/queries.csv) |
| [5](results/hyperscale-10m-20261117/search/repetition-05/result.json) | 7.1935 | 10.36635 | [CSV](results/hyperscale-10m-20261117/search/repetition-05/queries.csv) |
| [6](results/hyperscale-10m-20261117/search/repetition-06/result.json) | 7.2145 | 10.5018 | [CSV](results/hyperscale-10m-20261117/search/repetition-06/queries.csv) |
| [7](results/hyperscale-10m-20261117/search/repetition-07/result.json) | 7.135 | 10.2267 | [CSV](results/hyperscale-10m-20261117/search/repetition-07/queries.csv) |
| [8](results/hyperscale-10m-20261117/search/repetition-08/result.json) | 7.3075 | 10.57 | [CSV](results/hyperscale-10m-20261117/search/repetition-08/queries.csv) |
| [9](results/hyperscale-10m-20261117/search/repetition-09/result.json) | 7.181 | 10.248399999999998 | [CSV](results/hyperscale-10m-20261117/search/repetition-09/queries.csv) |
| [10](results/hyperscale-10m-20261117/search/repetition-10/result.json) | 7.2 | 10.3642 | [CSV](results/hyperscale-10m-20261117/search/repetition-10/queries.csv) |

Search used k=10, one discarded warm-up, and ten repetitions of the same
1,000-query subset. A preceding ten-query smoke run is excluded. The runner
calculates each repetition's percentiles from its 1,000 individual measured
statement durations. Timing and recall use separate paired executions.
These are server-side search timings, not application latency or throughput.
All measured samples returned k results and reported zero physical and
page-server reads. Cache state was uncontrolled; other workloads were not
independently isolated throughout the run.

The executed source commit was `3239d69ffee6e365ef1cb4a521ecca7ffcd5df7c`.
The top-level timed CREATE completed and the enabled DiskANN index and unchanged
10M population were verified. Earlier dynamic-SQL attempts returned error 2571;
this successful execution does not establish the internal cause of that error.
No permissions, trace flags, database settings, or resource sizes were changed.

Original framework-generated result files, copied byte-for-byte from the VM:

- [Build JSON](results/hyperscale-10m-20261117/build/result.json) /
  [build CSV](results/hyperscale-10m-20261117/build/result.csv)
- [Search run result](results/hyperscale-10m-20261117/search/result.json),
  [settings](results/hyperscale-10m-20261117/search/settings.json),
  [target](results/hyperscale-10m-20261117/search/target.json),
  [population checks](results/hyperscale-10m-20261117/search/population.json), and
  [dataset manifest](results/hyperscale-10m-20261117/search/manifest.json). That
  run predates load receipts; its manifest does not attest which bytes were loaded.
- Each `search/repetition-NN` folder contains the original `result.json`,
  `queries.csv`, `queries.json`, and `event-counters.json`. Together these
  preserve all 10,000 measured per-query records.

The 47 original files retain all fields, including endpoint/identity metadata,
precision, and line endings. They are not regenerated, redacted, flattened, or
aggregated exports. The previous derived `summary.csv`, `summary.json`,
`repetitions.csv`, and sanitized build/search exports have been removed.
The [SHA-256/size manifest](results/hyperscale-10m-20261117/SHA256SUMS.json) was
created on the VM solely to verify the transfer; it is not benchmark output.
Git attributes disable line-ending normalization for these files and override
the CSV LFS rule only within this result folder.

The [configuration snapshot](results/hyperscale-10m-20261117/configuration.json)
is supplemental configuration documentation assembled from ARM/SQL observations,
not a benchmark-generated performance result. Its before/after observations were
unchanged. ARM `maxSizeBytes=-1` is not a capacity measurement; SQL file metadata
is not the benchmark's storage footprint or billed storage.
Raw SQL result sets and XEvent XML remain with the original VM run and are not
included in this folder. The original measured query CSV/JSON files were checked
against retained XEvent-derived rows on the VM before this copy.

## Prerequisites

The commands below use Windows, PowerShell, and Windows authentication on a local
SQL Server. Build `18.0.251.0` was tested locally. The separate Hyperscale run
above validated managed-identity authentication and database-scoped XEvents on
Azure SQL build `12.0.2000.8`; use the Linux managed-identity instructions for
that workflow. Local SQL Server results do not establish Azure SQL performance.

### Tested environments

| What was tested | Client OS and Python | SQL and client tools |
| --- | --- | --- |
| Live 10M load/build/search, Azure SQL | Ubuntu 24.04.4 LTS; CPython 3.12.3 | Hyperscale `12.0.2000.8`; ODBC Driver 18.6.2.1, ODBC sqlcmd 18.6.2.1, BCP 18.7.1.1; system-assigned managed identity |
| Live 10M load/build/search, local SQL Server | Windows; exact OS and Python patch versions not recorded | SQL Server `18.0.251.0`, Windows authentication; exact driver/BCP/sqlcmd builds not recorded |
| Offline unit suite (no SQL endpoint) | Windows 11 build 26200; CPython 3.12.10 | pyodbc 5.4.0, azure-identity 1.27.0; database and bulk imports mocked |

Python 3.11 is the minimum, not a claim that every newer Python/OS combination
was tested. [requirements.txt](requirements.txt) gives the package ranges, not
a lockfile for the historical live runs. The matrix has no live macOS or
Windows-to-WSL result.

- Install Python 3.11 or newer and the packages in [requirements.txt](requirements.txt).
- Install [Microsoft ODBC Driver 18](https://learn.microsoft.com/en-us/sql/connect/odbc/download-odbc-driver-for-sql-server).
- Install [BCP](https://learn.microsoft.com/en-us/sql/tools/bcp/bcp-download-install)
  and [sqlcmd](https://learn.microsoft.com/en-us/sql/tools/sqlcmd/sqlcmd-download-install).
  For `-n -z0`, the loader requires BCP **18.6.1.1+ on Windows** or **18.7.1.1+
  for Unix tools (including WSL)**. The loader checks the numeric version, not
  the wording of the help page. The loader never passes sqlcmd script variables
  with `-v`: ODBC sqlcmd's `-v` parser rejects values with spaces, such as
  `ExpectedDatabase=Vector Test`, before login, and Unix ODBC sqlcmd does not
  implement `-v`. Each sqlcmd child process receives them in its own environment
  instead. With `--wsl`, that child-only environment also lists each loader
  variable as `Name/u` in `WSLENV`, so `wsl.exe` copies the literal value into
  Linux under its exact name. Unrelated `WSLENV` entries are kept, and the
  `wsl.exe --distribution DISTRO --exec TOOL ...` command is unchanged, with no
  shell. Neither sqlcmd (Go) nor `--sqlcmd` is required; the default is
  `/opt/mssql-tools18/bin/sqlcmd` (ODBC). These values are the nonsecret load
  fields only; credentials are never passed this way. The parent environment is
  unchanged, and `-d` still receives the database name as its own argument.
  Every loader sqlcmd call passes `-Nm` rather than relying on client defaults,
  so it requires an encrypted session and validates the server certificate
  unless `--trust-server-certificate` adds `-C`. Use a sqlcmd that accepts
  `-N[s|m|o]`. Before staging, the loader only checks that sqlcmd's parser
  accepts `-Nm -?`, without a server or SQL. That is not a live compatibility
  check: login, TLS, and script-variable resolution are proven only when the
  setup script runs, and it checks the target database before creating tables.
- Prepare a dedicated user database supporting `VECTOR(1280)`, DiskANN,
  `TOP ... WITH APPROXIMATE`, and `FORCE_ANN_ONLY`. Enable any required preview
  features yourself; the scripts do not change server or database settings.
- Grant table-creation, bulk-import, SELECT, and ALTER permissions. Server-scoped
  search collection also requires `ALTER ANY EVENT SESSION` and
  `VIEW SERVER PERFORMANCE STATE`.

Use an empty destination for loading and avoid concurrent writes during the
benchmark. Inspect the engine and client versions before starting. If PATH
selects older tools, pass explicit `--bcp` and `--sqlcmd` paths to the load stage.

## Run The Four Stages

From the repository root, prepare the Python environment:

```powershell
Set-Location azure-sql-vector-performance
python -m pip install -r requirements.txt
```

The example assumes an existing database named `MSSQLVectorBenchmark`. Replace
the server and database values for your target. The certificate-trust switch is
only for a local test server with an untrusted certificate; omit it when the
certificate is trusted. Finish each stage before starting the next.

```powershell
python benchmark.py download --size 10M

python benchmark.py load --size 10M --server tcp:localhost,1433 --database MSSQLVectorBenchmark --trusted-connection --trust-server-certificate

python benchmark.py build --size 10M --server tcp:localhost,1433 --database MSSQLVectorBenchmark --trusted-connection --trust-server-certificate --maxdop 1 --output-dir data/build-runs/10M-first

python benchmark.py search --size 10M --server tcp:localhost,1433 --database MSSQLVectorBenchmark --trusted-connection --trust-server-certificate --expected-engine-version 18.0.251.0 --query-count 10 --repetitions 1 --output-dir data/search-runs/10M-first
```

Search starts with ten queries and one measured repetition. Its version pin is
currently required; replace the example with your observed engine version.
Build accepts the pin optionally. A matching version alone does not guarantee
that every required feature is available.

After the small run succeeds, use `--query-count 1000 --repetitions 10` with a new
output directory. Search accepts 1-1,000 queries per repetition; larger counts
are rejected before connecting. This is the sample's validated ring-buffer
collection limit, not a SQL search limit. Use a stage's `--help` for more options.

For slow connections, build and search accept `--login-timeout 45 --connect-retries 2`,
for example. The timeout is seconds per initial login (default 15); retries are
additional attempts (default 0, maximum 5), one second apart, for connectivity
or timeout SQLSTATEs `08001`, `08S01`, `HYT00`, and `HYT01` only. Both settings
are recorded. Neither setting limits query execution. Once connected, driver
reconnection stays disabled (`ConnectRetryCount=0`): no CREATE or search is
replayed, and XEvents remain attributable to the original SQL session.

SQL authentication uses `--username` instead of `--trusted-connection` and hidden
password prompts. Passwords are not cached. The default 10M load requires about
205 prompts, so the tested local workflow uses Windows authentication. Windows
trusted authentication is not supported by Azure SQL Database, and this sample
supports Entra authentication through a VM's system-assigned managed identity as
described below.

### Azure SQL Hyperscale With Managed Identity

Run directly on a Linux Azure VM with a system-assigned managed identity and
network access to the intended database. An authorized administrator must first
provision that identity as a database user with the required table, schema, bulk
load, and index permissions. Search requires `ALTER ANY DATABASE EVENT SESSION`
and `VIEW DATABASE STATE`. Azure resource-management permissions alone do not
grant SQL database access. The scripts do not create users or grant permissions.

Install the packages in [requirements.txt](requirements.txt), **BCP 18.7.1.1 or
newer**, and **ODBC sqlcmd 18 or newer** (not Go sqlcmd).
The older Linux BCP 18.6.2.1 advertises only `-z` and rejects `-z0`, despite
passing the version floor used by the local Windows workflow. Loading with managed
identity is supported directly on Linux, not through the Windows WSL wrapper.
Linux ODBC sqlcmd does not implement `-v`; this mode supplies script variables
through each sqlcmd process's environment without changing the parent environment.
Allow approximately 51.79 GB for the 10M dataset, bounded chunk staging space,
and sufficient free-space reserve. Keep the database's storage requirements
separate from the VM's download/staging storage.

From this sample directory, replace the server, database, paths, and observed
engine version:

```bash
python benchmark.py download --size 10M --data-dir /path/to/benchmark-data
python benchmark.py load --size 10M --data-dir /path/to/benchmark-data --server YOUR_SERVER.database.windows.net --database YOUR_DATABASE --managed-identity --bcp /opt/mssql-tools18/bin/bcp --sqlcmd /opt/mssql-tools18/bin/sqlcmd
python benchmark.py build --size 10M --server YOUR_SERVER.database.windows.net --database YOUR_DATABASE --managed-identity --maxdop 16 --output-dir /path/to/results/build-10M
python benchmark.py search --size 10M --data-dir /path/to/benchmark-data --server YOUR_SERVER.database.windows.net --database YOUR_DATABASE --managed-identity --expected-engine-version OBSERVED_VERSION --query-count 1000 --repetitions 10 --output-dir /path/to/results/search-10M
```

`--managed-identity` is mutually exclusive with SQL-login and Windows
authentication. It uses `ManagedIdentityCredential` explicitly, rather than a
credential chain that could select a different local identity. An Azure CLI
login is not required. The runner requests a SQL token for each tool invocation
or ODBC connection, including long loads. BCP and ODBC sqlcmd receive `-G -P`
with a private UTF-16LE token file, which is deleted when the invocation finishes
or fails. Tokens are never command-line values or exported result fields.
ODBC connections use the packed access-token attribute without username,
password, or integrated-authentication attributes.

These are run instructions, not published Hyperscale performance results.
Retain the actual database SKU/vCores, hardware family, region, storage/backup
configuration, HA/read replicas and zone redundancy with each run. Publish
measured build and search artifacts only after their validation succeeds.

## Dataset And Loading

[Big ANN Benchmarks](https://github.com/harsha-simhadri/big-ann-benchmarks/blob/main/benchmark/datasets.py)
defines the YFCC Images dataset: 1,280-dimensional float32 vectors, 100,000 query
vectors, Euclidean distance, and size-specific ground truth. The reported GT
depth is 100. Document/query IDs are zero-based source positions; GT ranks are
one-based. Check dataset licensing before redistributing downloaded files.

| Size | Document count | Download space |
| --- | ---: | ---: |
| 10M | 10,000,000 | 51.79 GB |
| 100M | 98,735,605 | 506.12 GB |

These decimal sizes include queries and ground truth. Only 10M has completed
the demonstrated full workflow; 100M has not been validated end to end here.

Downloads go to `data/yfcc-images-SIZE` beside the scripts. Use the same
`--data-dir` parent across stages when choosing another location. Each dataset
contains `base.bin`, `queries.bin`, `groundtruth.bin`, and a manifest with source
URLs, shapes, byte counts, and the SHA-256 of each complete local file as
downloaded. These are integrity records, not publisher checksums or proof of
exact nearest neighbors. Load and search accept only the downloader's exact
manifest structure for the requested size; missing or extra fields, other URLs,
non-integer values, or digests other than 64 lowercase hex characters are
rejected. There is no fallback without a manifest.

Downloads are sequential. Completed files are skipped without rehashing, and
interrupted `.part` files restart from the beginning. There is no automatic retry
or byte-level resume. Before any SQL/tool calls or staging output, loading
validates the manifest, checks source shapes, and reads `groundtruth.bin` once
sequentially to scan all GT IDs and duplicate neighbors, require finite,
nonnegative distances that never decrease from one rank to the next within a
query (ties keep their ranks), and compare its SHA-256 with the manifest.
Unsorted GT is rejected, never sorted or rewritten. GT values are checked again
during conversion; non-finite vectors are rejected per chunk. These checks
preserve source files and do not establish exact nearest neighbors.

### Source Fingerprints And Load Receipts

The converter hashes exactly the bytes it reads rather than trusting an earlier
pass. It reads `base.bin` and `queries.bin` once each, from offset 0 including
the header through end of file; a file's final chunk is imported only if that
stream's SHA-256 equals the manifest and no bytes follow. Ground truth is
converted from two streams: the header plus neighbor-ID block, and the distance
block. The sequential pre-SQL pass records the SHA-256 of each section in the
same read whose whole-file digest matched the manifest. The two conversion
streams must reproduce both section digests and reach end of file before the
final GT chunk is imported. A file changed, truncated, or extended after
validation therefore stops the load. The base file is still read only once, and
search never rereads datasets.

Only after every chunk import, rejected-row check, chunk and final row count, and
all three fingerprints succeed does the loader run
[scripts/setup/record-load.sql](scripts/setup/record-load.sql). It creates
`dbo.yfcc_SIZE_load_receipt` with one row: the dataset, the three manifest
SHA-256 values, the object IDs of the three loaded tables, and the UTC time. A
mismatch, partial import, or other failure records no receipt. Earlier committed
chunks remain for inspection, and setup refuses existing tables or receipts.

Search requires exactly one receipt row whose version, dataset, and three digests
equal the requested manifest and whose object IDs are the current tables. A
missing, malformed, mismatched, or other-dataset receipt stops search before
XEvent and population checks, warm-up, or measurement. Search saves the observed
receipt as `load-receipt-observed.json` and exports `manifest.json` only after the
match. Databases loaded without a receipt, including those loaded by earlier
versions of this sample, are refused; reload into an empty database. There is no
bypass.

A receipt attests the loader's inputs: the converted and loaded bytes were exactly
the manifest's files, and row counts were verified at load time. It is not an
ongoing audit of database contents. Later row changes in the same tables are not
detected, and the digests are not publisher checksums.

`--chunk-rows` defaults to 100,000 source rows per temporary file. Independently,
`--batch-size` defaults to 10,000 imported rows per BCP transaction. A default
vector chunk needs about 490 MiB; a depth-100 GT chunk needs about 153 MiB. Error
files and SQL storage require additional space. Each chunk is imported, checked
for rejected or missing rows, and removed only after successful verification.

A complete 10M load has 10,000,000 documents, 100,000 queries, and 10,000,000 GT
rows in `dbo.yfcc_10M_documents`, `dbo.yfcc_10M_queries`, and
`dbo.yfcc_10M_groundtruth`. Table creation and verification SQL are in
[scripts/setup/create-table.sql](scripts/setup/create-table.sql) and
[scripts/setup/load-data.sql](scripts/setup/load-data.sql).

## Measurement Method

### Index Build

Each invocation measures one fresh CREATE with no build warm-up. The runner
records the actual population, engine version, exact SQL, and requested settings.
Build MAXDOP is explicit: `1` suppresses parallel plans, while `0` permits
server-selected parallelism and does not mean one worker. Omitted options are
recorded as server defaults without guessing their effective values.

The metric is **server-side CREATE VECTOR INDEX elapsed time**.
[scripts/build-index.sql](scripts/build-index.sql) measures the interval around
CREATE using `SYSUTCDATETIME()` and `DATEDIFF_BIG`. It includes server execution
and waits but excludes connection setup, validation, approved DROP operations,
postchecks, and export. It is neither CPU time nor a Python client timer. The
clock is not monotonic, so clock adjustments can affect the result.

The runner submits CREATE directly within the timed SQL batch, not through
`sp_executesql`. Only the already-validated dataset, index identifier, and integer
MAXDOP are rendered into the single CREATE placeholder. Results retain the exact
timed batch and its execution mode. Compilation boundaries can differ from the
earlier dynamic-SQL mode; do not combine measurements from different modes.
A `validated-target.json` checkpoint records the SQL session ID before CREATE
for monitoring. This execution change alone does not establish a fix for any
Azure SQL permission error; successful live results must still be verified.

### Search Latency And Recall

Defaults are k=10, 1,000 queries, one discarded warm-up, ten measured repetitions,
and MAXDOP=1. Each repetition sends one sequential server-side loop, visible in
[scripts/vector-search.sql](scripts/vector-search.sql), on a dedicated connection.

Each query executes twice: a timing SELECT consumes IDs on the server, then a
separate execution captures IDs for recall. The pair fails if row counts differ.
`CONTEXT_INFO` identifies the run, query, and execution kind. Per-query latency
comes from the timing SELECT's public statement-completed XEvent, not a wall-clock
delta. Events are filtered by session and their own statement text. Missing,
duplicate, dropped, or truncated evidence invalidates the repetition; evidence
is saved before collection stops.

Recall@k is distinct overlap with validated GT top-k divided by k. Three correct
neighbors at k=10 means 30%, even if only three are returned. Short and empty
successful answers remain in summaries; failed queries never become empty answers.
Mean recall is the arithmetic mean across queries. p50 and p95 use individual
durations with linear interpolation at `(n - 1) * p` (type 7). Milliseconds equal
microseconds divided by 1000.0.

Equal row counts do not prove identical neighbors across the two executions.
The second can benefit from the first, so this is not a single-search throughput
test. Validation and warm-up can warm pages; neither cold-cache nor warm-plan-cache
execution is claimed. Hot data reads require zero physical reads and, on Hyperscale,
zero page-server reads. Search records the service objective (`HS_...` identifies
Hyperscale) and edition. For pooled or unrecognized objectives it also checks
the tier; if neither identifies a known non-Hyperscale tier, page-server reads
are required rather than assuming hot data. A positive required counter rules
out hot data; otherwise a missing required counter means unknown. Read-bearing
results are retained, and absence of fallback is not independently verified.

## Results And Recovery

Build saves `request.json`, a CREATE completion checkpoint, and final JSON/CSV
results. Search saves settings, the observed load receipt, the receipt-matched
manifest, SQL, raw rows, XEvent evidence, and summaries.
Each validated measured pass writes `queries.csv` with run/repetition/query IDs,
returned and matched counts, GT count, latency in microseconds and milliseconds,
recall, read counters, and hot status. Recall is a 0-1 fraction; unavailable
counters are blank, not zero. Warm-up is excluded from measured CSVs. Generated
CSVs and datasets remain ignored by Git except for the explicitly included
original Hyperscale build and per-query CSVs linked above.

Existing outputs are never overwritten. Loading does not drop or truncate tables.
An existing empty staging directory is allowed, but setup still refuses existing
destination tables or load receipts. Nonempty staging requires inspection before another attempt.
Build replacement requires `--replace-existing` and confirmation of the exact
index name. By default the runner prompts; for unattended runs use both
`--replace-existing --confirm-index-name NAME`, where `NAME` matches `--index-name`
exactly, including case. The confirmation alone never authorizes a drop. Only
after authorization, never while waiting for input, both paths open one short
explicit transaction: a one-row read with `TABLOCKX, HOLDLOCK` takes and holds
an exclusive table lock, the table and index identity and vector type are
reread under that lock, the index is dropped, and the transaction commits before
the separately timed CREATE. The held lock conflicts with the locks index and
table DDL require, so other sessions cannot substitute an index between the
reread and DROP; it also briefly blocks other readers and writers of the table.
Lock waits are bounded by the session's 10-second `LOCK_TIMEOUT`. Any change,
unconfirmed lock, or error rolls back and stops without CREATE or retry; a failed
COMMIT leaves the outcome for inspection. Neither path can replace a non-vector
index. Search never replaces indexes. Failed chunks and available evidence
remain for inspection. Earlier BCP transactions may have committed, so never
replay a failed load blindly. No automatic load rollback or resume is performed.

CREATE completion, successful postchecks, and successful export are distinct.
After an export failure, inspect all retained records rather than trusting one
CSV status. Recover build reporting without a database connection or another CREATE:

```powershell
python benchmark.py build --recover-result data/build-runs/10M-first
```

Recovery writes new files. A partial export or missing completion checkpoint
must not be treated as a successful measurement.

## Validation And Tests

A local SQL Server `18.0.251.0` run completed 10M load, build, and search on
2026-09-24 using publisher GT, build MAXDOP=16, and search MAXDOP=1. It checked
10,000 query records and uniquely attributed timing events. This is execution
evidence, not an independent exact-GT audit, full-corpus readback, or an Azure SQL
performance guarantee. No local SQL Server performance numbers are included.
That run used a separate parallel-download helper, not the sample's sequential
downloader. The separately measured Hyperscale results above are from the
2026-11-17 Azure SQL run, not the local validation.

A separate 100,000-query collection experiment on the same build completed all
result rows, but the ring buffer retained only 3,795 events and serialized 1,909
into truncated XML. The runner rejected the evidence and published no success CSV.
The 1,000-query cap prevents such unsupported repetitions from starting.

Run offline tests from this sample directory:

```powershell
python -m unittest discover -s tests -v
```

Tests use local HTTP fixtures and mocked SQL calls. The live loader test is
opt-in through `MSSQL_VECTOR_LIVE_TEST=1` and requires a dedicated empty database;
it also reads the load receipt with search's query through ODBC Driver 18.
Review [tests/test_live_load.py](tests/test_live_load.py) before enabling it.
Offline tests do not replace live validation on the intended server and clients.
Mocked build tests model, but cannot prove, the engine locking that protects
index replacement.