# AI usage — KeyFive WMS

We used AI openly; the course allows AI-assisted development as long as every member can explain the code.
This file is the source for section 7 of the group report and section 5 of the individual reports.

## Tool

| AI tool | Where | Used for |
|---|---|---|
| **Claude Code** (Anthropic, Claude Opus models) in the terminal | Used only by the two developers: Ainiddin (`ainiddin`) and Aibar (`a-naimankhan`) | Writing and changing code in `backend/`, `frontend/`, `mobile/`, Alembic migrations, tests, README, diagrams in `docs/diagrams/`, report drafts |

Commits written with Claude end with the line `Co-Authored-By: Claude …`, so `git log` shows which work was AI-assisted.

**Who did what.** Ainiddin and Aibar wrote the code with Claude Code. Diana (team lead), Ayaulym (documents, UI/UX)
and Alua (testing, requirements) did not write code: they set requirements in the team chat and on calls — for
example the payment gateway (Diana), Stock IN in the Manager panel and invitation links (Ayaulym), the EAN-13
checksum, scanning every unit and typing barcodes by hand (Alua) — and then checked that the result does what was asked.

## How we worked with it

1. **We decided the rules, AI wrote the code.** Who approves orders, limits, roles, texts for users — the team
   decided these in chat. `CLAUDE.md` tells the AI: *never invent business rules, ask first*.
2. **Small steps, one feature per commit**, each with tests (`CLAUDE.md`, "How we work").
3. **Nothing was accepted without running it**: `pytest` (backend, real PostgreSQL), `npm test` + `npm run build`
   (frontend), `gradlew testDebugUnitTest` (Android), GitHub Actions CI on every push, and a manual check on the live
   Render site.

## What we checked or changed after the AI

| Problem | What happened | Fix |
|---|---|---|
| Email check refused real domains | The MX check used the KBTU network DNS, which hides the MX record of `kbtu.kz` | Ask the public DNS 8.8.8.8 instead — commit `469fca7` |
| Two migration heads | Two feature branches both started from the same Alembic revision; after the merge `alembic upgrade head` failed | Re-chained the invitation migration after the payments one, tested upgrade/downgrade — `a2614ca` |
| Double clicks used up the Admin code limit | Quick retries sent a new 2FA code each time, so the 3-codes limit ran out | Keep the code within the "Send again" minute and lock the rows — `2458b6e`, tests in `backend/tests/test_two_factor_retries.py` |
| Search ignored the chosen language | After translation the shop still searched only English names | Search and sort in the chosen language — `d13cdb0`, test in `frontend/src/i18n/i18n.test.ts` |
| Mistyped barcodes accepted | Any digits were saved as a barcode | EAN-13 check digit on server and in the form — `c1b6363`, test `test_barcode_must_be_a_valid_ean13` |

## Known limits of AI output

- **Kazakh texts** (`i18n/*.txt`) were translated by the AI and still need a check by a native speaker.
- Server error messages are English only.
- AI code is only as good as our tests: rules without a test are checked by hand on the live site.
