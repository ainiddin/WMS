"""The bot's side, run by hand: `python -m app.telegram_bot <command>`.

- poll            local development: read messages with getUpdates (Telegram cannot reach localhost) and handle them
                  exactly like the webhook does. Stops a set webhook first, because Telegram allows only one of them.
- set-webhook URL production: Telegram will POST every message to URL/api/telegram/webhook/ with the secret header
                  (TG_WEBHOOK_SECRET). Example: python -m app.telegram_bot set-webhook https://keyfive-wms.onrender.com
- delete-webhook  back to polling.
The token is in Telegram's URL: never print the URL or an exception that may contain it.
"""

import sys
import time

import httpx

from app.core.config import settings
from app.db.session import SessionLocal
from app.routers.telegram import handle_update
from app.services.telegram_service import API


def _call(method: str, **params) -> dict:
    try:
        r = httpx.post(f"{API}/bot{settings.TG_BOT_TOKEN}/{method}", json=params, timeout=40)
    except httpx.HTTPError as exc:
        raise SystemExit(f"Telegram is not reachable ({type(exc).__name__})") from None
    data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if not data.get("ok"):
        raise SystemExit(f"Telegram refused {method}: {r.status_code} {data.get('description', '')}")
    return data


def set_webhook(base_url: str) -> None:
    if not settings.TG_WEBHOOK_SECRET:
        raise SystemExit("Set TG_WEBHOOK_SECRET first (any long random string, letters/digits/_-)")
    url = base_url.rstrip("/") + "/api/telegram/webhook/"
    _call("setWebhook", url=url, secret_token=settings.TG_WEBHOOK_SECRET, allowed_updates=["message"])
    print(f"Webhook set: {url}")


def poll() -> None:
    _call("deleteWebhook")
    print(f"Polling @{settings.TG_BOT_USERNAME} (Ctrl+C to stop). The webhook is off while this runs.")
    offset = None
    while True:
        params = {"timeout": 25, "allowed_updates": ["message"]}
        if offset is not None:
            params["offset"] = offset
        try:
            updates = _call("getUpdates", **params)["result"]
        except SystemExit as exc:
            print(exc)
            time.sleep(5)
            continue
        for update in updates:
            offset = update["update_id"] + 1
            chat = (update.get("message") or {}).get("chat") or {}
            print(f"message from chat {chat.get('id')} ({chat.get('type')})")
            with SessionLocal() as db:
                handle_update(db, update)


def main() -> None:
    if not settings.TG_BOT_TOKEN:
        raise SystemExit("TG_BOT_TOKEN is not set")
    args = sys.argv[1:]
    if args == ["poll"]:
        poll()
    elif len(args) == 2 and args[0] == "set-webhook":
        set_webhook(args[1])
    elif args == ["delete-webhook"]:
        _call("deleteWebhook")
        print("Webhook deleted")
    else:
        print(__doc__)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
