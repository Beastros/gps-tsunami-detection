"""Write .env for the pipeline from environment variables set by the workflow (secrets)."""
import os

KEYS = ["EARTHDATA_USER", "EARTHDATA_PASS", "DISCORD_WEBHOOK_URL", "NTFY_TOPIC", "NOTIFY_EMAIL",
        "NOTIFY_APP_PASSWORD", "NOTIFY_TO", "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM",
        "SMS_TO", "ALERT_NEAR_MISS_MIN_MAG"]
present = [k for k in KEYS if os.environ.get(k, "").strip()]
with open(".env", "w", encoding="utf-8") as f:
    for k in present:
        f.write(f"{k}={os.environ[k].strip()}\n")
if os.environ.get("NEEDS_EARTHDATA", "1") == "1" and not {"EARTHDATA_USER", "EARTHDATA_PASS"} <= set(present):
    print("::warning::EARTHDATA_USER / EARTHDATA_PASS secrets not set — RINEX downloads will fail")
alert = [k for k in ("DISCORD_WEBHOOK_URL", "NTFY_TOPIC", "NOTIFY_EMAIL", "TWILIO_ACCOUNT_SID") if k in present]
print("Configured:", ", ".join(k for k in present if "PASS" not in k and "TOKEN" not in k) or "nothing")
if not alert:
    print("::warning::No phone-alert channel configured (NTFY_TOPIC, NOTIFY_EMAIL + NOTIFY_APP_PASSWORD, or TWILIO_*)")
