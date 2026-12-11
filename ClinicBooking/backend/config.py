"""Central configuration for the clinic booking system."""
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent          # .../backend
ROOT_DIR = BASE_DIR.parent                           # project root

DB_PATH = Path(os.environ.get("CLINIC_DB", BASE_DIR / "database" / "clinic.db"))
SCHEMA_PATH = BASE_DIR / "database" / "schema.sql"
TEMPLATE_DIR = ROOT_DIR / "frontend" / "templates"
STATIC_DIR = ROOT_DIR / "frontend" / "static"

# The base visit (examination) always takes one hour per patient.
# Optional services never add time to the visit.
VISIT_MINUTES = 60

WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


def load_secret_key() -> str:
    """Use CLINIC_SECRET if set, otherwise create and reuse a local key file."""
    env = os.environ.get("CLINIC_SECRET")
    if env:
        return env
    key_file = BASE_DIR / "instance" / "secret.key"
    try:
        if key_file.exists():
            return key_file.read_text().strip()
        key_file.parent.mkdir(parents=True, exist_ok=True)
        key = secrets.token_hex(32)
        key_file.write_text(key)
        return key
    except OSError:
        return secrets.token_hex(32)

# ---- Loyalty points -------------------------------------------------------
POINTS_PER_VISIT = 20      # points earned when a visit is completed
POINT_VALUE_EGP = 1        # 1 point = 1 EGP discount
