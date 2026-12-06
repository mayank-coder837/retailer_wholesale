# Security: where we stand (2026-12-06)

Written after the founder's four questions. Everything here was checked in the code or measured on a running
server on that day; where something is *not* done, it says so.

## 1. Where the API lives, and is it rate limited?

**Where it runs.** SmartBiz is local-first (ADR 0008). There is no single central API server today:

- On each branch's **main PC** the desktop app runs the API (a packaged Python service) and PostgreSQL as Windows
  services. The web app is served by that same API at one address. Office PCs connect to the main PC over the
  LAN, over HTTPS with a self-signed certificate that they pin when paired (`core/pairing.py`).
- **Supabase** (project `retailer`, Mumbai) holds only the *cloud database* for sync. It is test data. No cloud
  API is hosted yet (needs a host, a domain and HTTPS; decision R19).

**Rate limiting.** Before 2026-12-06 there was none. Now (`core/ratelimit.py`, in front of everything):

| Protection | Setting | Default |
| --- | --- | --- |
| Per client address, all requests | `rate_limit_per_minute` | 1,200 a minute (burst allowed) |
| Sign-in and sign-up | `rate_limit_auth_per_minute` + `rate_limit_auth_burst` | 15 a minute sustained, a burst of 60 (an office signing in together) |
| Requests being worked on at once | `max_in_flight_requests` | 150, the next gets `503` at once |
| Database connections | `database_pool_size` + overflow | 10 + 10, wait at most 10 s, then `503` |
| A query running too long | `database_statement_timeout_ms` | stopped after 60 s |
| A transaction left open and idle | `database_idle_in_transaction_timeout_ms` | closed after 120 s |
| Request size | `max_upload_bytes` | 20 MB, refused before it is read |

Refusals are quick, polite answers (`429` or `503` with `Retry-After`), not crashes or hangs. Health checks are
never limited. Behind a proxy you run, set `trust_proxy_headers` so the real client address is used; otherwise
the header is ignored, because anyone can send it. Sign-in also locks an account for 15 minutes after 5 wrong
passwords, and passwords are hashed with argon2id.

## 2. What if 10,000 users start the app at once?

Honest answer: **one main PC is not built for that, and it is not meant to be.** A branch has 2 to 50 people.
What matters is that a flood **cannot break the data**. Measured on 2026-12-06, one API process on this PC,
1,500 requests fired at the same moment at a database-backed search:

- 1,220 were served (in about 21 s), 15 were told "busy" (`503`), about 260 never connected (the operating
  system's accept queue; no server error), and **no request failed with a 5xx**.
- PostgreSQL stayed at about 20 connections (the pool cap), not 1,500.
- A normal request straight afterwards worked; nothing needed restarting.

So the database does not break and the data is not at risk: the pool caps connections, the rate limiter and the
in-flight cap shed the excess, and the statement timeout stops runaway queries. What 10,000 *simultaneous*
users would see is "busy, try again" for most of them, not a crash. To actually *serve* that many (the cloud
phase), the API needs a proper front: several API workers, a reverse proxy or load balancer that terminates
TLS and absorbs connections, a managed PostgreSQL sized for it, and the limits above tuned per node.

## 3. SQL injection

Checked and tested:

- Every value from a person reaches the database as a **bound parameter** through SQLAlchemy; no user text is
  ever pasted into SQL. The only places that build SQL text are (a) migrations, with table names from our own
  code, (b) `SET ROLE` with a role name validated as a plain identifier at start-up, and (c) the sync upsert,
  whose table and column names come from our own models and are checked against them (an unknown table is
  refused), never from the other machine's message.
- Row-level security (forced on every tenant table) is a second wall: even a bug could not read another
  business's rows.
- `tests/test_security_hardening.py` throws attack text (`'; DROP TABLE party; --`, `' OR '1'='1`, `UNION
  SELECT`, `pg_sleep`, NUL bytes, 500 percent signs, script tags, path tricks, forged tokens, forged tenant
  headers) at every search, name field, id and the login, and checks nothing breaks and nothing is dropped.
- **Found and fixed by that test:** a search containing a NUL character crashed the request with a server error
  (PostgreSQL cannot store that byte). Not injection and no data at risk, but it is the "bad input crashes a
  request" class. Now such URLs are refused (`400`), and any "this data cannot be stored" database error
  becomes a clean `422`.
- Also fixed: `%` and `_` typed in a search were treated as wildcards (a search for `%` matched everything).
  Searches now match what was typed (`core/search.py`).

## 4. Encryption and the other measures

| Question | Today |
| --- | --- |
| **In transit, office PCs to the main PC** | HTTPS, self-signed certificate pinned at pairing |
| **In transit, cloud database** | Supabase requires TLS; the pooler connection is TLS. Not yet *enforced* by us (`sslmode=require` should be added to the saved URL) |
| **Passwords** | argon2id hashes, never stored or logged in clear |
| **Sign-in tokens** | Short-lived signed access tokens; refresh tokens are stored only as hashes, rotate on use, and reuse of an old one revokes the family; refresh cookie is HttpOnly |
| **Secrets on the main PC** (JWT secret, database password) | Windows DPAPI-encrypted file, never in plain configuration |
| **Database files and the attachments folder** | **Not encrypted by the app.** They are as safe as the PC. Turn on Windows **BitLocker** on every main PC |
| **Backups** (and their USB/NAS copies) | **Not encrypted.** A stolen USB stick is readable. See the recommendations |
| **Cloud database at rest** | Encrypted by Supabase (AES-256) |
| **Sensitive fields** (salaries, IBANs, TRNs, phone numbers) | Plain in the database; protected by tenant isolation and permissions (`employee.*`, `payroll.*`), not by field encryption |

In place besides encryption: row-level security forced on all 80-odd tenant tables, an append-only audit log of
who did what, permissions on every route, per-tenant isolation tests for every table, upload size limits,
`defusedxml` for Tally files, idempotency keys, and (new) response headers that stop caching, framing, sniffing
and cross-site use, a Content-Security-Policy that only lets the app run its own scripts (verified against the
real app: no blocked resource), HSTS over HTTPS, the API's `/docs` hidden in production, and dependency audits
(web and Python) now clean.

### Recommended next, in this order

1. **BitLocker on every main PC and on backup USB drives** (no code; put it in the install guide and the
   first-run check). This covers the database, files and backups at rest at once.
2. **Encrypt the backup files themselves** (AES-256-GCM), with a **recovery key shown to the owner to print**.
   Needs a decision: if the key is lost the backups are unreadable, so the owner must keep a copy.
3. **Two-step sign-in (an authenticator code)** for owner and accountant roles, the accounts that can see money.
4. **Encrypt the most sensitive fields** (IBAN, person code, salaries) with a per-business key, so a copied
   database file or a Supabase breach does not expose them. Same key-recovery question as (2).
5. **Cloud hosting checklist** before real customer data leaves the PCs: region (R19), TLS only, a reverse proxy
   with its own limits, `sslmode=require` to the database, separate roles, log shipping and alerts.
6. **Session controls**: list and revoke devices, sign out everywhere, an idle timeout for the till.
7. **Independent penetration test** before public launch, and a dependency audit in CI (the two audits ran clean
   on 2026-12-06 but nothing re-runs them yet).
8. **A privacy page and retention rules** (UAE PDPL): what is stored, how long, how a customer's data is
   exported or erased, and who at the business may see salaries.
