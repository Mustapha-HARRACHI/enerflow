"""
EnerFlow - Storage helpers (local disk or Onyxia S3).

Set ENERFLOW_DATA to choose where the pipeline reads and writes:
  - unset (default): local folder "data"            -> data/raw/..., data/processed/...
  - s3://<bucket>/<prefix>: Onyxia S3 object storage -> s3://<bucket>/<prefix>/raw/..., .../processed/...

S3 credentials are read from ~/.aws/credentials (profile AWS_PROFILE, default
"default"), as given by Onyxia > Mon compte > Connexion au stockage. If that file
is missing, the AWS_* environment variables injected by Onyxia are used.
No credential is ever written to the repository.
"""

import configparser
import os
from pathlib import Path

import duckdb

DATA_ROOT = os.environ.get("ENERFLOW_DATA", "data").rstrip("/")
IS_S3 = DATA_ROOT.startswith("s3://")
DEFAULT_ENDPOINT = "s3.seaweedfs.adm.adaltas.cloud"


def data_path(*parts: str) -> str:
    """Build a path under the data root, e.g. data_path("raw", "rte_energy.csv")."""
    return "/".join([DATA_ROOT, *parts])


def _credentials() -> tuple[str, str, str]:
    profile = os.environ.get("AWS_PROFILE", "default")
    file = Path.home() / ".aws" / "credentials"
    if file.is_file():
        parser = configparser.ConfigParser()
        parser.read(file)
        if parser.has_section(profile):
            section = parser[profile]
            return (
                section["aws_access_key_id"],
                section["aws_secret_access_key"],
                section.get("aws_session_token", ""),
            )
    try:
        return (
            os.environ["AWS_ACCESS_KEY_ID"],
            os.environ["AWS_SECRET_ACCESS_KEY"],
            os.environ.get("AWS_SESSION_TOKEN", ""),
        )
    except KeyError as error:
        raise RuntimeError(
            "No S3 credentials: copy them from Onyxia > Mon compte > "
            "Connexion au stockage into ~/.aws/credentials"
        ) from error


def _sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def connect() -> duckdb.DuckDBPyConnection:
    """Open DuckDB; when the data root is on S3, configure access to it."""
    con = duckdb.connect()
    if not IS_S3:
        return con

    key, secret, token = _credentials()
    endpoint = os.environ.get("AWS_S3_ENDPOINT", DEFAULT_ENDPOINT)
    use_ssl = not endpoint.startswith("http://")
    endpoint = endpoint.removeprefix("https://").removeprefix("http://")

    con.execute("INSTALL httpfs; LOAD httpfs;")
    con.execute(f"""
        CREATE SECRET enerflow_s3 (
            TYPE S3,
            KEY_ID {_sql_literal(key)},
            SECRET {_sql_literal(secret)},
            SESSION_TOKEN {_sql_literal(token)},
            ENDPOINT {_sql_literal(endpoint)},
            REGION {_sql_literal(os.environ.get("AWS_DEFAULT_REGION", "us-east-1"))},
            URL_STYLE 'path',
            USE_SSL {str(use_ssl).lower()}
        )
    """)
    return con


def exists(con: duckdb.DuckDBPyConnection, path: str) -> bool:
    if not IS_S3:
        return Path(path).is_file()
    return con.execute("SELECT COUNT(*) FROM glob(?)", [path]).fetchone()[0] > 0


def read_bytes(con: duckdb.DuckDBPyConnection, path: str) -> bytes:
    if not IS_S3:
        return Path(path).read_bytes()
    return con.execute("SELECT content FROM read_blob(?)", [path]).fetchone()[0]


def list_files(con: duckdb.DuckDBPyConnection, pattern: str) -> list[tuple[str, int]]:
    """Return (path, size in bytes) for files matching a glob pattern."""
    if not IS_S3:
        root = Path(pattern).parent
        return [(str(p), p.stat().st_size) for p in sorted(root.glob(Path(pattern).name))]
    return con.execute(
        "SELECT filename, size FROM read_blob(?) ORDER BY filename", [pattern]
    ).fetchall()
