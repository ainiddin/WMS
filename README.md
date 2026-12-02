# KeyFive WMS

Warehouse Management System for an online household-goods shop — course **Basics of Information Systems**, KBTU, autumn 2026.

- `backend/` — FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL
- `frontend/` — the shop website for customers: React + TypeScript + Vite + MUI
- `mobile/` — **KeyFive Staff**, the Android app for Workers, Managers and Admins: Kotlin + Jetpack Compose
- `sql/` — schema, queries and tests from Task 9 (reference)

## Requirements

- Python 3.12+ (tested on 3.14)
- PostgreSQL 16 or 17
- Node.js 20+ (for the frontend)

## Backend: first run

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt

# 1. Database
psql -U postgres -c "CREATE DATABASE keyfive_wms"
psql -U postgres -c "CREATE DATABASE wms_test"      # only for pytest

# 2. Settings: copy and fill in JWT_SECRET, ADMIN_PASSWORD, DEMO_PASSWORD
copy .env.example .env          # macOS/Linux: cp .env.example .env

# 3. Tables
alembic upgrade head

# 4. Data (choose one)
python -m app.seed                   # only the first admin
python -m app.seed --demo            # + demo shop with one year of history
python -m app.seed --demo --reset    # wipe everything and recreate the demo

# 5. Run
uvicorn app.main:app --reload
```

- API: http://localhost:8000 · Swagger: **http://localhost:8000/docs** (*Authorize* signs in customers only; staff get tokens from `POST /api/auth/staff/login/`)
- The first admin `Admin001@wms.kz` is created automatically on start; its password is `ADMIN_PASSWORD` from `.env`.

### Tests

```bash
cd backend
pytest -q
```

Tests use the separate `wms_test` database (`TEST_DATABASE_URL`) and wipe it on every test.

### Demo users (`--demo`, password = `DEMO_PASSWORD`)

| Role | Logins |
|---|---|
| Admin | `Admin001@wms.kz` (password = `ADMIN_PASSWORD`) |
| Manager | `dauren@wms.kz`, `aigerim@wms.kz`, `nurlan@wms.kz` — one team each |
| Worker | Team Dauren: `arman@`, `dana@`, `yerlan@` · Team Aigerim: `madina@`, `timur@` · Team Nurlan: `asel@`, `bekzat@` (all `@wms.kz`) |
| Customer | `aliya@mail.kz`, `ruslan@mail.kz`, `saule@mail.kz` … (12 in total) |

Staff logins work only in the KeyFive Staff app, and only on a phone the Admin has approved (see below).

The demo year is simulated through the real services (orders → approve → ship, daily restock), so stock always
matches the history (`/api/reports/reconciliation/`). At the end some products are below minimum and some orders
wait in the PENDING / APPROVED queues.

## Frontend: first run

The backend must be running on port 8000 (Vite forwards `/api` to it).

```bash
cd frontend
npm install
npm run dev            # http://localhost:5173
```

- `npm run build` — type-check + production build into `dist/`
- `npm test` — unit tests (Vitest + Testing Library): Admin sign in, session, password, audit view

**Admin panel:** http://localhost:5173/admin — password, then the 6-digit code from the corporate mailbox
(`ADMIN_2FA_EMAIL`; locally without email delivery the code is in the backend log). Demo setup: with
`TG_BOT_TOKEN` and `TG_OWNER_CHAT_ID` set, the code goes to the owner's Telegram chat instead. Users (role, team, block,
Clear timer), Staff requests, Staff phones, Performance, Audit log, Change password. The session ends after 4 hours.
The panel is loaded only when /admin is opened, so shop visitors never download it.
### Pages

Home, Catalog (search, category, price, in stock), Product, Cart, Checkout, My orders, My account (balance), Profile.
The shop is for customers: `/api/auth/login/` refuses staff accounts. The Admin has his own sign in at `/admin`.

```
frontend/src/
├── api/          axios client (JWT + automatic refresh), endpoint functions, response types
├── auth/         AuthContext, ProtectedRoute
├── cart/         cart in localStorage
├── components/   shop layout, order parts, shared UI
└── pages/        auth, customer
```

## Staff app (Android, `mobile/`)

Workers, Managers and Admins work only in **KeyFive Staff**. It is a separate program from the shop, so a customer
never gets the warehouse screens, and a staff password that leaks is not enough to get in:

1. The app makes a random 32-byte secret on its first start and keeps it in `EncryptedSharedPreferences`
   (key in the Android Keystore, excluded from backups). The server stores only its SHA-256 hash (`staff_devices`).
2. `POST /api/auth/staff/login/` needs the right password **and** an approved phone. A new phone is saved as
   PENDING and refused; the Admin approves or blocks it in **Staff phones**. The first Admin phone is approved
   automatically (otherwise nobody could approve anything). A Manager's new phone is approved by the sign in code
   instead (the login answers 202, the code goes to the owner's channel); a blocked phone never gets a code.
3. Staff tokens carry the phone id (`dev`). Every request checks that the phone is still approved, so blocking a
   phone (lost, stolen, unknown request) signs it out at once. A token without a phone gives no staff access.
4. Release builds forbid screenshots (`FLAG_SECURE`) and plain `http`.

| Role | Screens |
|---|---|
| Worker | Orders to ship (scan every unit → Ship), Stock IN (scanner), Stock, Movement history, My performance, Leaderboard |
| Manager | + Invitations (one-time links: create, copy / send, revoke), team members (block / unblock) and their phones, Dashboard, Orders (approve / reject / cancel, workload, rebalance), Restock list, Reports + Excel/PDF, Products, Categories, Suppliers, Customers, My team; Orders to ship shows only his team's orders |
| Admin | + All teams performance, Invitations (all teams: revoke; the first Manager's link), Staff phones, Users (role, team, block, Clear timer), Payments (read only), Audit log |

Build (JDK 17 and the Android SDK; Android Studio can simply open `mobile/`):

```bash
cd mobile
gradlew assembleDebug      # app/build/outputs/apk/debug/app-debug.apk   (allows http, e.g. http://10.0.2.2:8000)
gradlew assembleRelease    # app/build/outputs/apk/release/app-release.apk (https only, no screenshots)
gradlew testDebugUnitTest  # JVM unit tests of the sign-in / invitation logic (app/src/test)
```

The app talks to https://keyfive-wms.onrender.com by default; **Server** on the sign-in screen changes it
(emulator + local backend: `http://10.0.2.2:8000`, debug build only). The barcode scanner is the Google Play
services scanner, so the phone needs Google Play services; typing the code always works too.

Install the APK only on work phones. Staff join **only by invitation**: a Manager invites a Worker into his team
(or a Manager, who gets a team of his own) by a one-time link, made in the app or on the website → the person opens
`/join/<token>` in a browser, fills in the form → first sign in in the app → the phone waits for approval
(a Worker's phone: his Manager).

## Deploy (Render)

**Live:** https://keyfive-wms.onrender.com · API docs: https://keyfive-wms.onrender.com/docs

`render.yaml` describes everything: one Docker web service (FastAPI serves the API **and** the built React site)
plus a free PostgreSQL database, region Frankfurt.

1. render.com → sign in with GitHub → **New → Blueprint** → choose `ainiddin/WMS`.
2. Fill the two secret values Render asks for: `ADMIN_PASSWORD` and `DEMO_PASSWORD`. `JWT_SECRET` and
   `FAKEPAY_SECRET` are generated.
3. **Apply**. The first build takes ~5 min. On start the container runs `alembic upgrade head`, creates the first
   admin and (because `SEED_DEMO=true`) fills an empty database with the demo shop.
4. Every push to `main` redeploys automatically.

Free plan limits: the service sleeps after 15 min without visits (the first request then takes ~1 min), and the
free database expires after 30 days — create a new one and the demo seed runs again.

Run the same image locally: `docker build -t keyfive-wms .` and
`docker run -p 8000:8000 -e DATABASE_URL=... -e JWT_SECRET=... -e ADMIN_PASSWORD=... keyfive-wms`.

## Backend structure

```
backend/app/
├── main.py            app, CORS, DB error handler, routers, first-admin on startup
├── core/              config (.env), security (JWT, bcrypt), deps (get_db, current user, require_role)
├── db/session.py      engine, session, Base
├── models/            12 tables: users, categories, suppliers, products, employees, customers,
│                      orders, order_items, stock_movements, accounts, account_transactions,
│                      email_verifications (all CHECK / UNIQUE / RESTRICT rules)
├── schemas/           Pydantic request / response models
├── services/          movement_service (record_movement), order_service (auto-approval + stock queue),
│                      assignment_service (least loaded Worker, rebalance), eta_service (expected wait),
│                      account_service (ledger: top-up / payment / refund), payment_service + payment_gateway
│                      (card top-ups, webhook), user_service, email_service,
│                      report_service, performance_service, export_service
├── routers/           auth, admin, catalog, customers, movements, orders, reports, performance
└── seed.py            first admin + demo data
```

### Main rules (enforced in PostgreSQL and in the API)

1. `quantity >= 0` for products, `> 0` for movements and order lines.
2. OUT always has a customer, IN never (`chk_customer_for_out`).
3. Rows with history cannot be deleted (`ON DELETE RESTRICT` → HTTP 409); use `is_active = false`.
4. Approve checks that every line fits in stock.
5. Ship is one transaction: OUT for every line + SHIPPED; any shortage rolls everything back. Any Worker may ship
   any approved order (it becomes his); a Manager (website: Orders to ship) only an order of his own team, and
   the order stays the Worker's (the Manager is recorded as the shipper). Every unit is checked by its barcode.
6. Order line price is frozen at order time; 7. the total is calculated by the server.
8. Only `ACTIVE` accounts can log in (checked on every request, so blocking works at once).
9. A Worker always has a Manager (`chk_employees_manager`); a team = Manager + his Workers.
10. Brute-force protection (`core/rate_limit.py`, sliding window): 5 failed logins per email or 20 per IP in 15 min →
    HTTP 429 with `Retry-After`, even for the right password; 10 sign ups and 10 sent code emails per IP per hour.
    Limits are in `config.py`. Both logins (website and Staff app) are counted. An Admin sees the timer of each
    account in Users and can clear it (`POST /api/admin/users/{id}/clear-login-timer/`) to let the user in at once.
11. Admin two-factor sign in, always on. After the password a 6-digit code goes **only** to `ADMIN_2FA_EMAIL`
    (one corporate mailbox for Admin and CEO; demo: the owner's Telegram chat when `TG_BOT_TOKEN` and
    `TG_OWNER_CHAT_ID` are set). A code lives 6 min and works once; 5 wrong codes → a new code is
    sent automatically; "Send again" once a minute; at most 3 codes per account in 15 min, then 429 (cleared by
    Clear timer). Signing in again on the same website/phone within that minute sends no new code (the same code
    keeps working with the new screen), and parallel requests of one account wait for each other, so retries and
    double clicks cannot use up the limit. Website: `POST /api/auth/admin/login/` → `POST /api/auth/2fa/verify/`, the session ends hard after
    4 hours. App: the code is asked once per phone (`/staff/login/` answers 202). Every step is in the audit log.
    Managers sign in the same way (phone or code on the website, code once per phone in the app); their website
    session lasts `REFRESH_TOKEN_DAYS` and every refresh renews it.
12. Passwords: `POST /api/auth/password/` (current + new; the new one must differ from the previous, checked only
    on the server). A change signs out every older session. An Admin must change the password every 180 days;
    with an expired password only `/api/auth/me/` and `/api/auth/password/` work (403 + `X-Password-Expired`).
    Every NEW password (sign up, invitation, change; customers and staff) needs at least 8 characters, a letter,
    a digit and a special character (`@ _ - $ ...`, not a space): `schemas/common.py` `password_problems`,
    the same rule on the website (`src/password.ts`) and in the app (`Flows.kt`), each says what is missing.
    Old passwords keep working for sign in.
13. Staff join only by invitation LINK (`invitations`, `/api/team/invitations/`): a Manager makes a one-time link for
    a WORKER (his team) or a MANAGER (new team) — never above his rank — and sends it (any messenger). Only the
    SHA-256 of its 32-byte token is stored; it works once and lives 1 hour (`INVITATION_LINK_MINUTES`). The person
    opens `/join/<token>`, types first and last name, work email, phone and a password, and gets an ACTIVE account
    with an employee id; then signs in in the Staff app, where the new phone waits for the Manager's approval.
    Unknown, used, revoked or expired links all get the same 404. The Admin sees and can revoke every link and
    makes one only for the first Manager when none is active. A Manager sees and manages only his own team
    (`/api/team/members/`, `/api/team/devices/`); anything else answers 404.
14. Audit log (`audit_log`, `GET /api/admin/audit/`): who did what to whom, when, from which IP. Append-only:
    PostgreSQL refuses UPDATE and DELETE.
15. Top-ups by card through **CardPay Fake** (`app/fakepay/`, a pretend gateway: no real money, nothing stored).
    `POST /api/payments/top-up/` opens a PENDING payment and returns a signed link to the gateway's own page; the
    card is typed only there, never sent to `/api`. The gateway sends a webhook signed with HMAC-SHA256
    (`FAKEPAY_SECRET`); the shop credits the money only if the signature is right, the event is fresh, the amount
    matches and the payment is still open (the same event again changes nothing). The return to the site proves
    nothing: the page asks `GET /api/payments/{code}/`. Limits: 100 … 300 000 KZT per top-up, 1 000 000 KZT per
    customer per calendar day (open links count), a link lives 15 min. Test cards: `4242 4242 4242 4242` paid,
    `4000 0000 0000 0002` declined, `4000 0000 0000 9995` not enough money. Admin: `GET /api/admin/payments/`,
    read only; nobody can withdraw.
16. Money in PostgreSQL: `account_transactions` is append-only and the only way a balance moves (a trigger sets
    `balance_after` and the balance; a direct `UPDATE accounts SET balance` is refused); a TOPUP needs a SUCCEEDED
    payment of the same account and amount, credited once; a REFUND needs the payment of that order; a finished
    payment never changes and no payment is deleted. (The database owner can still disable triggers.)
17. Staff link their own Telegram (`/api/me/telegram/`, panels → **Telegram**): only an Admin or a Manager, and only
    after a full sign in (so a stolen password cannot point the codes to a stranger's chat). **Connect Telegram**
    makes a one-time code (8 characters, 10 min, only its SHA-256 stored) and opens
    `https://t.me/WMSSender_bot?start=<code>`; Telegram sends `/start <code>` to the bot (`/link <code>` or the
    bare code also work), and the chat that sent it is linked. From then on that person's sign in codes go only to
    their own chat; others keep the shared channel. An account has one Telegram (disconnect to change it), one
    Telegram may serve several accounts; group chats are ignored; at most 3 codes per account and 5 wrong codes per
    chat in 15 min. The person or an Admin (Users → Telegram icon) disconnects it; every step is in the audit log.
    The bot gets messages by webhook (`/api/telegram/webhook/`, header `X-Telegram-Bot-Api-Secret-Token` =
    `TG_WEBHOOK_SECRET`); locally Telegram cannot reach localhost, so `python -m app.telegram_bot poll` reads
    them instead. Production, once: `python -m app.telegram_bot set-webhook https://<host>`. Tests:
    `tests/test_telegram_link.py` (24) with a fake Telegram.

Codes like `P001`, `O0001`, `M0001` are PostgreSQL generated columns built from the integer id, so they never collide.

### Leaderboard

Points = orders shipped × 10 + orders approved × 2 + stock IN × 1 (constants in `services/performance_service.py`).
Periods: last 7 / 30 / 90 / 365 days (`?period=week|month|quarter|year`).
