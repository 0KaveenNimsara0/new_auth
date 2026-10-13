"""Generate missing local Keycloak secrets; never print their values."""
import secrets
from pathlib import Path

root = Path(__file__).resolve().parents[1]
path = root / ".env"
text = path.read_text() if path.exists() else ""
present = {line.split("=", 1)[0]: line.split("=", 1)[1] for line in text.splitlines()
           if "=" in line and not line.startswith("#")}
for key in ("KEYCLOAK_DB_PASSWORD", "KEYCLOAK_ADMIN_PASSWORD", "OIDC_CLIENT_SECRET"):
    if not present.get(key):
        # Remove empty placeholders so dotenv never has ambiguous duplicate entries.
        text = "\n".join(line for line in text.splitlines() if not line.startswith(key + "="))
        text += f"\n{key}={secrets.token_hex(32)}\n"
path.write_text(text)
print("Local Keycloak secrets are ready in ignored .env (values not displayed).")
