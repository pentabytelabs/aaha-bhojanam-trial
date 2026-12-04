from pathlib import Path
import os
import secrets

backend = Path(__file__).parent
config = Path(os.environ.get("AAHA_CONFIG_PATH", backend / ".env"))
if config.exists():
    print("Using existing backend/.env local configuration.")
    raise SystemExit(0)
secret = lambda: secrets.token_urlsafe(36)
admin_password = secrets.token_urlsafe(15)
lines = [
    "APP_ENV=production",
    f"SQLITE_PATH={Path(os.environ.get('AAHA_DATA_DIR', backend / 'data')) / 'aaha.sqlite3'}",
    f"JWT_SECRET={secret()}",
    "ADMIN_EMAIL=admin@aaha.local",
    f"ADMIN_PASSWORD={admin_password}",
    f"DEMO_PASSWORD={admin_password}",
    "CORS_ORIGINS=http://localhost:8765,http://127.0.0.1:8765",
    "RESTAURANT_NAME=Your Hotel",
    "RESTAURANT_ADDRESS=Update this in Settings",
    "SMS_PROVIDER=none",
    "PAYMENT_PROVIDER=none",
    f"SANDBOX_WEBHOOK_SECRET={secret()}",
    f"OTP_PEPPER={secret()}",
]
config.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("Created a private local configuration.")
print("Local admin email: admin@aaha.local")
print(f"Local admin password: {admin_password}")
print("Save this password somewhere safe; it is stored only in the private local config.")
