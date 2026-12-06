# Data protection (sealing): what is encrypted, the keys, and what to do if a PC is lost

Built 2026-12-06. AES-256-GCM everywhere (`apps/api/app/core/crypto.py` for the API,
`apps/desktop/src/runtime/backup-crypto.cjs` for the desktop app; each opens the other's files, and a test
checks it).

## What is sealed

| What | How |
| --- | --- |
| **Salaries** (basic, housing, transport, other) and **every payroll-line amount** | stored as text `enc1:…` in the database; the API seals on write and opens on read |
| **IBAN and person code** of an employee, **document numbers** (Emirates ID, passport, visa) | same |
| **Backup files** (`smartbiz-….dump`, also the copy on the USB stick or NAS) | whole file sealed in 1 MiB chunks; a cut or edited file refuses to open |
| The **audit log** | never holds these values: it records `[protected]` instead of old and new |

Not sealed (use BitLocker, `bitlocker.md`): the rest of the database, the attachments folder, logs.

Each sealed value is tied to its business, so a value copied from one business's row into another's cannot be
opened there. Payroll totals are added up by the program, not by SQL, because the database cannot see inside a
sealed amount; for the same reason nobody can run a database query over salaries.

## The keys

- One **data key** per installation (32 random bytes). It lives in the same DPAPI-encrypted secrets file as the
  database password (`secrets/db.bin`), readable only by Administrators, SYSTEM and the API service, and useless
  on another PC.
- The **recovery key** is that same key written as `XXXXXXXX-XXXXXXXX-…` (60 characters with a check at the end,
  so a typing mistake is caught). It is shown when the owner turns protection on, and again at any time from
  Settings → This PC → Data protection → *Show the recovery key* (needs Windows admin approval).
- **If the recovery key is lost and the PC is lost too, sealed data and sealed backups cannot be recovered by
  anyone, including us.** That is the price of protection that holds. Print it, keep it with the BitLocker key in
  a safe, and say so in the setup guide.

## Turning it on (the owner, once)

Settings → This PC → **Data protection** → *Turn on data protection* → approve the Windows prompt. The app then:

1. makes the key and saves it first (an interrupted run is simply run again);
2. stops the API, seals every existing salary, IBAN and payroll value, and starts the API again;
3. seals the backups already on disk, also the ones in the USB / NAS copy folder;
4. shows the recovery key. *Done* stays disabled until the owner ticks "I have printed it".

From then on every new backup is sealed as it is made (the plain dump exists on disk only for the moment before).

## Restoring

- **Same PC:** Restore works as before; the PC's own key opens a sealed backup. Nothing to type.
- **New PC (the old one was lost):** install SmartBiz, Settings → This PC → Backups, pick the backup from the USB
  stick, type the **recovery key**, Restore. The key is kept on the new PC afterwards, so the restored data opens
  and new data is sealed with the same key.
- A sealed backup with a wrong key fails with "wrong key, or it is damaged" and changes nothing.
- If an upgrade fails and rolls back, the pre-upgrade backup (sealed) is opened with the PC's own key.

## Cloud and sync

Rows sync to the cloud as they are (sealed). A cloud node needs the key to *read* them: `SMARTBIZ_DATA_KEY` (one
key for everything) or `SMARTBIZ_DATA_KEYS` (JSON, per business id), from the cloud's secret store. Without it the
cloud API answers `423 protected_data_locked` for those rows instead of showing a wrong number. Who holds the
cloud copy of the key is decision 1 in `cloud-hosting-checklist.md`.

## Turning it off

`python -m app.scripts.protect_data unseal` (the same environment as sealing) writes plain values again. Migration
0037 refuses to be rolled back while any sealed value exists, so a rollback cannot silently corrupt amounts. It is
not in the app on purpose.

## Limits, said plainly

- Customer and supplier names, phones and TRNs are **not** sealed (they are searched and printed on documents).
  Other columns can be added: one line per column (`ProtectedText` or `ProtectedDecimal`), plus a migration.
- While the API runs, an administrator on the main PC can read the key from the running service. BitLocker and
  Windows accounts cover the stolen-PC case; they do not stop a dishonest administrator.
- When a restore uses a typed recovery key, it passes through the elevated helper's command line, visible to
  administrators on that PC for a moment. Showing the key uses a one-time file that the app deletes right after
  reading it.
