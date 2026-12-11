# ADR 0005: Server-Side Cookie Sessions, Argon2id, and Double-Submit CSRF

## Status
Accepted

## Context
Groundwork stores private study PDFs and assessment history. Stateless JWTs in localStorage expose tokens to XSS and are awkward to revoke on logout or password change.

## Decision
Use Argon2id password hashing (`argon2-cffi`), opaque 32-byte server-side session tokens stored as SHA-256 digests in PostgreSQL (`sessions`), `HttpOnly` + `SameSite=Lax` cookies (`gw_session`), and double-submit CSRF protection (`gw_csrf` cookie matched against `X-CSRF-Token` header via constant-time comparison) for state-changing requests.

## Consequences
- Sessions can be inspected, sliding-renewed, and individually or globally revoked (`logout-all` and password change).
- Because the SPA and `/api` are served same-origin (Vite proxy in dev, Caddy in production), cookies stay first-party without CORS complexity.
- Every state-changing authenticated request must carry matching `gw_csrf` cookie and `X-CSRF-Token` header.
