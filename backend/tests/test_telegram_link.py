"""Staff link their own Telegram (after a full sign in); then their sign in codes go to that chat.

Telegram itself is faked: messages "arrive" through the webhook, and what the bot sends is recorded.
"""

import hashlib
import re

import httpx
import pytest
from sqlalchemy import text

from app.core.config import settings
from app.services import telegram_service
from tests.conftest import CORPORATE, OUTBOX, PASSWORD

SECRET = "test-webhook-secret"
CHAT = 555000111
OWNER = "999"


@pytest.fixture
def bot(monkeypatch):
    """A fake Telegram: records every sendMessage as (chat_id, text)."""
    sent: list[tuple[int | str, str]] = []

    def post(url, json=None, timeout=None):
        sent.append((json["chat_id"], json["text"]))
        return httpx.Response(200, json={"ok": True, "result": {}})

    monkeypatch.setattr(telegram_service.httpx, "post", post)
    monkeypatch.setattr(settings, "TG_BOT_TOKEN", "123:fake-token")  # no owner chat: unlinked codes -> mailbox
    monkeypatch.setattr(settings, "TG_WEBHOOK_SECRET", SECRET)
    return sent


@pytest.fixture
def boss(api):
    headers, _ = api.staff("boss@wms.kz", "MANAGER")
    return headers


def message(chat_id, body, chat_type="private"):
    return {"update_id": 1, "message": {"message_id": 1, "chat": {"id": chat_id, "type": chat_type}, "text": body}}


def say(client, chat_id, body, chat_type="private", secret=SECRET):
    headers = {"X-Telegram-Bot-Api-Secret-Token": secret} if secret is not None else {}
    return client.post("/api/telegram/webhook/", json=message(chat_id, body, chat_type), headers=headers)


def new_code(client, headers):
    r = client.post("/api/me/telegram/link-code/", headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def linked(client, headers) -> bool:
    return client.get("/api/me/telegram/", headers=headers).json()["linked"]


def replies_to(bot, chat_id):
    return [t for c, t in bot if c == chat_id]


# ---------------- linking ----------------
def test_a_manager_links_his_telegram_with_the_start_link(client, bot, boss, db):
    assert linked(client, boss) is False
    out = new_code(client, boss)
    assert re.fullmatch(r"[A-HJ-NP-Z2-9]{8}", out["code"])
    assert out["link"] == f"https://t.me/WMSSender_bot?start={out['code']}"

    assert say(client, CHAT, f"/start {out['code']}").status_code == 200
    assert linked(client, boss) is True
    assert "connected to the KeyFive account boss@wms.kz" in replies_to(bot, CHAT)[-1]
    me = client.get("/api/auth/me/", headers=boss).json()
    assert me["telegram_linked_at"] and "telegram_chat_id" not in me  # the chat id is not shown
    stored = db.execute(text("SELECT code_hash FROM telegram_link_codes")).scalar_one()
    assert stored == hashlib.sha256(out["code"].encode()).hexdigest()  # only the hash is kept


@pytest.mark.parametrize("form", ["/link {}", "{}", "/start {}", "/start@WMSSender_bot {}"])
def test_other_ways_to_send_the_code_and_lowercase(client, bot, boss, form):
    code = new_code(client, boss)["code"]
    say(client, CHAT, form.format(code.lower()))
    assert linked(client, boss) is True


def test_a_code_works_once_and_a_new_code_cancels_the_old(client, bot, api, boss):
    first = new_code(client, boss)["code"]
    second = new_code(client, boss)["code"]
    say(client, CHAT, f"/start {first}")
    assert linked(client, boss) is False and "not valid" in replies_to(bot, CHAT)[-1]
    say(client, CHAT, f"/start {second}")
    assert linked(client, boss) is True
    other, _ = api.staff("other@wms.kz", "MANAGER")
    say(client, CHAT + 1, f"/start {second}")  # the same code again, from another chat
    assert linked(client, other) is False and "not valid" in replies_to(bot, CHAT + 1)[-1]


def test_an_expired_code_does_not_link(client, bot, boss, db):
    code = new_code(client, boss)["code"]
    db.execute(text("UPDATE telegram_link_codes SET expires_at = now() - interval '1 second'"))
    db.commit()
    say(client, CHAT, f"/start {code}")
    assert linked(client, boss) is False


def test_groups_are_ignored(client, bot, boss):
    code = new_code(client, boss)["code"]
    say(client, -100123, f"/start {code}", chat_type="group")
    assert linked(client, boss) is False and replies_to(bot, -100123) == []


def test_a_plain_start_gets_help_and_links_nothing(client, bot, boss):
    say(client, CHAT, "/start")
    say(client, CHAT, "hello")
    assert linked(client, boss) is False
    assert all("Connect Telegram" in t for t in replies_to(bot, CHAT))


@pytest.mark.parametrize("secret", [None, "wrong-secret"])
def test_the_webhook_needs_the_secret(client, bot, boss, secret):
    code = new_code(client, boss)["code"]
    assert say(client, CHAT, f"/start {code}", secret=secret).status_code == 403
    assert linked(client, boss) is False


def test_without_a_configured_secret_the_webhook_is_closed(client, bot, boss, monkeypatch):
    monkeypatch.setattr(settings, "TG_WEBHOOK_SECRET", None)
    assert say(client, CHAT, "/start AAAAAAAA", secret="").status_code == 403


# ---------------- limits ----------------
def test_five_wrong_codes_from_a_chat_and_it_is_ignored_for_a_while(client, bot, boss):
    for _ in range(settings.TG_LINK_WRONG_MAX):
        say(client, CHAT, "/start ZZZZZZZZ")
    good = new_code(client, boss)["code"]
    say(client, CHAT, f"/start {good}")
    assert linked(client, boss) is False and "Too many wrong codes" in replies_to(bot, CHAT)[-1]
    say(client, CHAT + 1, f"/start {good}")  # another chat is not blocked
    assert linked(client, boss) is True


def test_at_most_three_codes_per_account_in_the_window(client, bot, boss):
    for _ in range(settings.TG_LINK_CODES_MAX):
        new_code(client, boss)
    r = client.post("/api/me/telegram/link-code/", headers=boss)
    assert r.status_code == 429 and "Retry-After" in r.headers


# ---------------- who may ----------------
def test_one_telegram_per_account_disconnect_first(client, bot, boss):
    say(client, CHAT, f"/start {new_code(client, boss)['code']}")
    r = client.post("/api/me/telegram/link-code/", headers=boss)
    assert r.status_code == 409 and "Disconnect it first" in r.json()["detail"]
    assert client.delete("/api/me/telegram/", headers=boss).json()["linked"] is False
    assert client.delete("/api/me/telegram/", headers=boss).status_code == 409
    assert new_code(client, boss)["code"]


def test_one_telegram_may_serve_several_accounts(client, bot, api, boss):
    other, _ = api.staff("other@wms.kz", "MANAGER")
    say(client, CHAT, f"/start {new_code(client, boss)['code']}")
    say(client, CHAT, f"/start {new_code(client, other)['code']}")
    assert linked(client, boss) and linked(client, other)


def test_workers_customers_and_strangers_cannot_link(client, bot, api, boss):
    worker, _ = api.staff("w@wms.kz", "WORKER", next(iter(api.managers)))
    for headers in (worker, api.customer("c@mail.kz")):
        assert client.post("/api/me/telegram/link-code/", headers=headers).status_code == 403
    assert client.post("/api/me/telegram/link-code/").status_code == 401


def test_a_code_dies_when_its_account_is_blocked(client, bot, api, boss):
    code = new_code(client, boss)["code"]
    admin = api.admin
    uid = next(u["id"] for u in client.get("/api/admin/users/?search=boss", headers=admin).json())
    assert client.post(f"/api/admin/users/{uid}/block/", headers=admin).status_code == 200
    say(client, CHAT, f"/start {code}")
    assert "not valid" in replies_to(bot, CHAT)[-1]


def test_no_bot_token_no_linking(client, bot, boss, monkeypatch):
    monkeypatch.setattr(settings, "TG_BOT_TOKEN", None)
    assert client.post("/api/me/telegram/link-code/", headers=boss).status_code == 503


# ---------------- sign in codes go to the person's own chat ----------------
def manager_code_web_login(client, email="boss@wms.kz"):
    started = client.post("/api/auth/web/login/", json={"email": email, "password": PASSWORD}).json()
    return client.post("/api/auth/web/email-code/", json={"request_token": started["request_token"]})


def test_once_linked_the_sign_in_code_goes_to_his_own_chat_only(client, bot, boss):
    say(client, CHAT, f"/start {new_code(client, boss)['code']}")
    bot.clear()
    r = manager_code_web_login(client)
    assert r.status_code == 200, r.text
    assert r.json()["sent_via"] == "telegram" and r.json()["sent_to"] == "your Telegram"
    assert [c for c, _ in bot] == [CHAT]  # not the owner's chat
    code = re.search(r"code: (\d{6})", bot[-1][1]).group(1)
    r = client.post("/api/auth/2fa/verify/", json={"challenge_token": r.json()["challenge_token"], "code": code})
    assert r.status_code == 200


def test_not_linked_codes_still_go_to_the_shared_channel(client, bot, boss, monkeypatch):
    monkeypatch.setattr(settings, "TG_OWNER_CHAT_ID", OWNER)
    r = manager_code_web_login(client)
    assert r.json()["sent_to"] == "Telegram"
    assert [c for c, _ in bot] == [OWNER]


def test_the_admin_disconnects_someones_telegram_and_codes_go_back(client, bot, api, boss):
    say(client, CHAT, f"/start {new_code(client, boss)['code']}")
    admin = api.admin
    uid = next(u["id"] for u in client.get("/api/admin/users/?search=boss", headers=admin).json())
    r = client.post(f"/api/admin/users/{uid}/telegram/unlink/", headers=admin)
    assert r.status_code == 200 and r.json()["telegram_linked_at"] is None
    assert client.post("/api/admin/users/99999/telegram/unlink/", headers=admin).status_code == 404
    bot.clear()
    OUTBOX.clear()
    manager_code_web_login(client)
    assert [c for c, _ in bot] == [] and CORPORATE in OUTBOX  # back to the shared channel (here: the mailbox)


def test_every_step_is_in_the_audit_log(client, bot, api, boss):
    say(client, CHAT, f"/start {new_code(client, boss)['code']}")
    client.delete("/api/me/telegram/", headers=boss)
    rows = client.get("/api/admin/audit/?limit=20", headers=api.admin).json()
    actions = [r["action"] for r in rows if r["action"].startswith("TELEGRAM_")]
    assert actions == ["TELEGRAM_UNLINKED", "TELEGRAM_LINKED", "TELEGRAM_LINK_CODE"]
    assert all("code" not in str(r["details"]).lower() or "chat_id" in r["details"] for r in rows
               if r["action"].startswith("TELEGRAM_"))


def test_without_linking_nothing_changes_for_email_setups(client, boss):
    """No bot at all (tests' default): the corporate mailbox as before."""
    manager_code_web_login(client)
    assert CORPORATE in OUTBOX
