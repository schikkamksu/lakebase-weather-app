from databricks.sdk import WorkspaceClient
from databricks.sdk.service import workspace
import getpass

w = WorkspaceClient()

w.secrets.create_scope(scope="weather_database")
w.secrets.put_secret(
    scope="weather_database",
    key="weather-lakebase-url",
    string_value=getpass.getpass("Paste your Weather Lakebase URL: ")
)

w.secrets.put_acl(
    scope="weather_database",
    principal="users",
    permission=workspace.AclPermission.READ,
)