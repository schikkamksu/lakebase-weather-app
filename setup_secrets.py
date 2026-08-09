"""Utility to retrieve Lakebase database connection URL from Databricks secrets"""
import os
import json
import base64
from databricks.sdk import WorkspaceClient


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


def get_lakebase_url(
    scope: str = "weather_database",
    key: str = "weather-lakebase-url"
) -> str:
    """Retrieve Lakebase connection URL from Databricks secrets.
    
    For Databricks Apps: Reads from WEATHER_LAKEBASE_URL environment variable
    For Notebooks: Uses WorkspaceClient to fetch from secrets
    
    Handles multiple secret formats:
    - Plain PostgreSQL URL: postgresql://...
    - Base64-encoded URL
    - JSON payload with 'url', 'connection_string', or 'dsn' key
    
    Args:
        scope: Secret scope name (default: weather_database)
        key: Secret key name (default: weather-lakebase-url)
    
    Returns:
        PostgreSQL connection URL string (postgresql://...)
    
    Raises:
        Exception: If secret cannot be retrieved or parsed
    """
    # For Databricks Apps deployment, read from environment variable
    env_url = os.environ.get('WEATHER_LAKEBASE_URL')
    if env_url:
        return _parse_connection_string(env_url)
    
    # For notebook execution, use WorkspaceClient
    w = WorkspaceClient()
    raw_value = w.secrets.get_secret(scope=scope, key=key).value
    return _parse_connection_string(raw_value)