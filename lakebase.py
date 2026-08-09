"""
Lakebase (Databricks-managed Postgres) connection helper for Weather Intelligence App.

Connects using a single LAKEBASE_URL (a standard Postgres connection URL,
e.g. postgresql://role:password@host:5432/databricks_postgres?sslmode=require)
pointing at a native Postgres role with a static, non-expiring password.

Handles multiple secret formats:
- Plain PostgreSQL URL: postgresql://...
- Base64-encoded URL
- JSON payload with 'url', 'connection_string', or 'dsn' key
"""

import base64
import json
import os
from contextlib import contextmanager

import psycopg2
from databricks.sdk import WorkspaceClient
from psycopg2.extras import RealDictCursor
from sqlalchemy import create_engine

_w = WorkspaceClient()

_SCOPE = os.environ.get("LAKEBASE_SECRET_SCOPE", "weather_database")
_KEY = os.environ.get("LAKEBASE_SECRET_KEY", "weather-lakebase-url")


def _parse_connection_string(raw_value: str) -> str:
    """Parse and validate connection string from various formats.
    
    Args:
        raw_value: Raw secret value (plain URL, base64, or JSON)
    
    Returns:
        Validated PostgreSQL connection URL
    
    Raises:
        ValueError: If the value cannot be parsed or is invalid
    """
    if not raw_value:
        raise ValueError("Connection string is empty")
    
    # Case 1: Plain PostgreSQL URL (starts with postgresql:// or postgres://)
    if raw_value.startswith(('postgresql://', 'postgres://')):
        return raw_value
    
    # Case 2: Try to parse as JSON
    try:
        parsed = json.loads(raw_value)
        if isinstance(parsed, dict):
            # Look for common JSON keys
            for key in ['url', 'connection_string', 'dsn', 'database_url', 'postgres_url']:
                if key in parsed and parsed[key]:
                    url = parsed[key]
                    if url.startswith(('postgresql://', 'postgres://')):
                        return url
            raise ValueError(f"JSON payload does not contain a valid connection URL. Keys found: {list(parsed.keys())}")
    except (json.JSONDecodeError, TypeError):
        # Not JSON, continue to next case
        pass
    
    # Case 3: Try to decode as base64
    try:
        decoded = base64.b64decode(raw_value).decode('utf-8')
        # Recursively parse the decoded value (could be JSON or plain URL)
        if decoded != raw_value:  # Avoid infinite recursion
            return _parse_connection_string(decoded)
    except Exception:
        # Not valid base64, continue
        pass
    
    # Case 4: If none of the above worked, raise an error
    raise ValueError(
        f"Unable to parse connection string. "
        f"Expected format: postgresql://user:pass@host:port/db or base64-encoded URL or JSON with 'url' key. "
        f"Received value starts with: {raw_value[:50]}..."
    )


def _lakebase_url() -> str:
    """Fetch and decode the Lakebase connection URL from the Databricks secret scope.
    
    Returns:
        PostgreSQL connection URL string
    """
    # For Databricks Apps deployment, read from environment variable
    env_url = os.environ.get('WEATHER_LAKEBASE_URL')
    if env_url:
        return _parse_connection_string(env_url)
    
    # For notebook execution, use WorkspaceClient
    secret = _w.secrets.get_secret(scope=_SCOPE, key=_KEY)
    return _parse_connection_string(secret.value)


@contextmanager
def get_connection():
    """Yield a raw psycopg2 connection with a RealDictCursor factory."""
    conn = psycopg2.connect(_lakebase_url(), cursor_factory=RealDictCursor)
    try:
        yield conn
    finally:
        conn.close()


def get_engine():
    """Return a SQLAlchemy engine for Lakebase."""
    return create_engine(_lakebase_url())


def run_query(sql: str, params: tuple | dict | None = None) -> list[dict]:
    """Run a read query against Lakebase and return rows as list[dict]."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()


def run_write(sql: str, params: tuple | dict | None = None) -> int:
    """Run an INSERT/UPDATE/DELETE against Lakebase, return affected row count."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            conn.commit()
            return cur.rowcount
