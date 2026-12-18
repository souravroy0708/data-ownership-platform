# Architecture

## Components

```
 Browser (React SPA, Bootstrap)
        │  HTTPS, same origin
        ▼
 ┌──────────────┐     /api/*      ┌────────────────────────┐
 │ web (nginx)  │ ──────────────▶ │ api (FastAPI, N pods)  │──▶ Claude API, or LiteLLM ──▶ any LLM
 │ SPA + proxy  │  rate limits    │ stateless              │
 └──────────────┘                 └──┬───────────┬─────────┘
                                     │           │
                          ┌──────────▼──┐   ┌────▼──────────┐   ┌──────────────┐
                          │ PostgreSQL  │   │ S3 storage    │   │ Key store    │
                          │ accounts,   │   │ encrypted     │   │ (KMS) master │
                          │ ciphertext, │   │ file blobs    │   │ key, never   │
                          │ summaries,  │   └───────────────┘   │ leaves it    │
                          │ FTS, history│                       └──────────────┘
                          └─────────────┘
```

* **Stateless API.** No session state in memory; JWTs are verified per request against the user's `token_version`, so any replica can serve any request. Scale horizontally behind the web tier or a load balancer.
* **Background expiry sweep** runs in every replica but uses `SELECT … FOR UPDATE SKIP LOCKED`, so replicas never double-process. Access expiry is also enforced at read time, so it is exact to the second even if the sweep is late.
* **Migrations** run once in a dedicated `migrate` job, never on replica start-up.

## Data model

| Table | Purpose |
|---|---|
| `users` | Account, roles (owner / requester / admin, combinable), pseudonymous codes `P-xxxx` and `R-xxxx`, `token_version` for instant sign-out |
| `owner_limits` | Minimum and opening price, allowed purposes, maximum days, currency |
| `records` | `category` (plain) + `wrapped_key`, `key_id`, `ciphertext` (label and fields as JSON, AES-256-GCM) |
| `record_files` | Storage key, encrypted filename, type, size. The blob itself is in S3, encrypted |
| `summaries` | Owner-approved public metadata, status `draft / published / removed`, generated `tsvector` with a GIN index |
| `access_requests` | Scope (record / category / profile), what was asked, terms on the table, status machine, expiry |
| `negotiation_messages` | The conversation, with structured proposals |
| `access_grants` | **One row per (request, record)**, with `expires_at` and `revoked_at` |
| `activity_events` | Append-only owner history |

### Request states

```
negotiating ──accept terms──▶ awaiting_owner ──approve──▶ approved ──stop / all grants stopped──▶ revoked
     │  ▲                            │                        └── grants simply lapse at expires_at
     │  └──── requester writes ──────┘
     ├── owner counter-offer (stays negotiating)
     ├── decline ──▶ declined      ├── withdraw ──▶ withdrawn      └── not decided in time ──▶ expired
```

## Keys and encryption

1. Creating a record generates a random 256-bit **data key (DEK)**.
2. Record fields are encrypted with AES-256-GCM using the DEK. The record id is bound as **associated data**, so a ciphertext copied to another row fails to decrypt.
3. The DEK is **wrapped** by the master key in the key store (`LocalKeyStore` for development, `AwsKmsKeyStore` for production, with the record id as encryption context). Only the wrapped form is stored.
4. Files and file names are encrypted with the same record DEK (associated data binds record and file id) before they reach S3.
5. **Requesters never receive a key.** On every read the API checks for an active grant for *that requester and that record*, then decrypts server-side. Removing the grant therefore removes access, which a handed-over key could not do.

Consequence (SOW §7): the operator holds the master key, so the platform could technically decrypt. "Not even the platform" requires client-side keys and harder account recovery: a separate design.

## The negotiation agent

```
requester message ─▶ Claude / LLM via LiteLLM (or rules engine) ─▶ proposal ─▶ guardrails.py ─▶ terms table
                         sees: public summary,              may be anything      code check against
                         limits, conversation                                    min price, purposes,
                         never: private data                                     max days
```

* Requester text is treated as untrusted input. Even when the model is fully compromised (tested with a fake model that returns £1 / marketing / 365 days and claims approval), guardrails repair the proposal and replace the reply.
* The agent **cannot approve**. Only the owner's `approve` call creates grants.
* Model outages fall back to the rules engine, so negotiation never stops.

## Security controls

| Area | Control |
|---|---|
| Passwords | Argon2id (`argon2-cffi`), constant-time handling of unknown emails |
| Sessions | 15-minute access JWT in memory only; 7-day refresh token in an `httpOnly`, `SameSite=Strict` cookie scoped to `/api/v1/auth`; `token_version` revokes everything at once (block, sign out everywhere) |
| Authorisation | Role dependencies per route; ownership checks in services; requesters only reach `/access/*` which checks grants on every call; unknown and forbidden ids answer the same |
| Privacy in summaries | Server-side rules block emails, phones, account/ID numbers, links, exact amounts and the owner's own name; any edit sends a summary back to draft until re-approved |
| Pseudonymity | Requesters see `P-` codes only; owners see `R-` codes and the requester's stated organisation type |
| Viewing | No-store caching, watermark with requester code and time, copy deterrents. Photographing a screen cannot be prevented by technology; terms of use cover it (SOW §7) |
| Web tier | CSP, `X-Frame-Options: DENY`, `nosniff`, referrer policy, request size limit, per-IP rate limits (stricter on auth) |
| Uploads | Type allow-list, size limit, 20 files per record, stored under random keys |
| Logging | JSON logs with a request id; no personal data or record contents logged |

## Ready for later phases

* **Payments:** one extra step between `approve` and grant creation (`services/requests.approve`), e.g. `awaiting_payment`.
* **First Person / OpenVTC:** replace or link the login identity in `api/routes/auth.py`; the vault is untouched.
* **Buyer-side agent, auctions:** new senders in `negotiation_messages`; guardrails stay the single point of enforcement.
