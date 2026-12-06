# Cloud hosting checklist: before real customer data leaves the branch PCs

Status 2026-12-06: only the Supabase *test* database exists; nothing below is live. Do the steps in this order and
tick each box in the commit or PR that finishes it. `R19` is the open question on region in
`docs/open-questions.md`.

## 1. Decide first (founder)

- [ ] **Region (R19).** UAE customers point to a UAE or GCC region (for example Azure UAE North, AWS
      `me-central-1`, Oracle Dubai). Supabase's current region is Mumbai: fine for tests, **not** for production
      customer data until a lawyer confirms. One question for them: "may payroll, IBAN and customer data of UAE
      businesses be stored outside the UAE under PDPL?" Write the answer into an ADR.
- [ ] **Who holds the data key in the cloud?** A: the cloud holds it (the cloud API can read sealed fields, but a
      cloud breach exposes them). B: the cloud never has it (sealed fields show as "protected" in the cloud; only
      branch PCs read them). Recommended: **B** for salaries and IBANs; the cloud has no need to show them.
- [ ] A domain (for example `app.<yourdomain>`), a DNS provider with MFA, and one owner account at the host with MFA.

## 2. Network and TLS

- [ ] The API runs **only** behind a reverse proxy or load balancer that ends TLS 1.2+ (managed: Azure Front Door,
      AWS ALB, Cloudflare). No public address on the API itself.
- [ ] HTTPS only, HTTP redirects to HTTPS (the API already sends HSTS over HTTPS), a managed certificate that
      renews itself, a CAA record.
- [ ] Set `SMARTBIZ_TRUST_PROXY_HEADERS=true` **only** once the proxy overwrites `X-Forwarded-For`; otherwise the
      rate limit sees the proxy's address and limits everybody together.
- [ ] Limits at the proxy too: body 20 MB, 60 s timeout, a WAF rule set (OWASP core), geo rules if customers are
      UAE-only.
- [ ] `SMARTBIZ_ENVIRONMENT=prod` (hides `/docs`; the API refuses to start with the development JWT secret) and
      `SMARTBIZ_CORS_ORIGINS` set to the real web address only.

## 3. The database

- [ ] A managed PostgreSQL 17 in the chosen region on a private network (no public endpoint), or Supabase with
      network restrictions on.
- [ ] **TLS enforced end to end:** add `sslmode=verify-full` (with the provider's CA file) to the cloud URL; the
      saved Supabase URL has no `sslmode` today. Refuse non-TLS on the server.
- [ ] Three separate logins, none a superuser: `smartbiz_owner` (migrations, from CI only), `smartbiz_app` (the
      API; row-level security applies), `smartbiz_backup` (read-only). Rotate passwords every 90 days and at any
      staff change.
- [ ] Encryption at rest on (managed services default to it; verify the setting, do not assume).
- [ ] Automated backups with point-in-time recovery, 30 days, and a **restore drill every quarter** onto a scratch
      instance. An untested backup is not a backup.
- [ ] Pooling: pool size per worker x workers must stay under the database's connection limit. The API sets its
      timeouts per connection, so a transaction-mode pooler works.

## 4. Secrets

- [ ] Every secret lives in the provider's secret store (Key Vault, Secrets Manager), never in the repository,
      images or plain environment files: JWT secret, database URLs, `SMARTBIZ_DATA_KEY(S)` if option A, email and
      SMS keys.
- [ ] The JWT secret differs from the development one; rotate it on staff change.
- [ ] Two named people can reach the secret store's admin role and the cloud copy of the recovery key.

## 5. The application

- [ ] More than one API worker behind the proxy; health check on `/health`; automatic restart; rolling deploys
      with the migration run first by a one-off job, not at API start.
- [ ] A container image from a pinned base, running as non-root, read-only file system except a temp folder and the
      files volume, scanned in CI.
- [ ] Attachments in S3-compatible storage: private bucket, no public ACLs, server-side encryption, access only by
      the API's role, signed URLs that last a few minutes.
- [ ] `pip-audit` and `pnpm audit --prod` as **CI jobs** that fail the build on a known vulnerability. Both pass
      today, but nothing re-runs them.
- [ ] The jobs worker: Redis and Celery as planned, Redis private and password-protected.

## 6. Watching it

- [ ] Central logs (the request id is already on every line), kept 90 days, with **no** request bodies, passwords
      or tokens.
- [ ] Alerts: error rate, spikes of 429 or 503, failed-login spikes, database CPU, connections and disk,
      certificate expiry, a failed backup, a branch silent for 24 hours (sync gap).
- [ ] An uptime check from outside the host that pages a named person.
- [ ] A monthly look at the audit log for owner-role changes and exports.

## 7. People and process

- [ ] MFA for **everyone** with access to the host, DNS, GitHub or the database; a hardware key for the owner.
- [ ] Least privilege: developers have no production database login by default; break-glass access is logged.
- [ ] A one-page incident plan: who decides, how to rotate every secret within an hour, how to tell customers
      (PDPL expects prompt notice of a breach).
- [ ] An independent **penetration test** of a staging copy before the first paying customer, then yearly.
- [ ] A privacy page, data-processing terms for customers, retention rules, and an export and erase process (PDPL).

## 8. The day before going live

1. Deploy from scratch into a staging copy with the real settings.
2. Run the full end-to-end suite against it.
3. Restore last night's backup into a scratch database and compare row counts.
4. Stop one API worker and check nothing is lost.
5. Rotate one secret and check sign-in still works.
6. Only then point the real domain at it.
