# PCly Security Model

## Accounts

- Passwords are hashed with scrypt and a random salt.
- Access tokens are short-lived HS256 JWTs (`ACCESS_TOKEN_MINUTES`).
- Refresh tokens are random, stored hashed in `AuthSession`, rotated on every refresh, and revocable per session.
- Login and registration return generic errors; password change revokes other sessions.

## Connection codes

- A desktop creates a `ConnectRequest` with a private `request_secret` and a 6-character `request_code`.
- The bot creates a 12-character connection code (`XXXX-XXXX-XXXX`) for the linked Telegram user.
- Codes are random, single-use, expire after `CONNECT_CODE_TTL_SECONDS`, can be revoked, and are blocked after `CONNECT_CODE_MAX_ATTEMPTS` wrong attempts.
- Redemption requires the matching `request_id` and `request_secret`, so another installation cannot redeem a code even if it knows the code.
- Every code event is logged in `ActivityLog`.

## Device credentials

- After linking, the device receives its own token `pcly_dev_...`. Only a hash is stored on the server.
- Devices can be renamed and revoked from the bot or web panel. Revoking drops the live socket.
- The bot token (`BOT_TOKEN`) is read only by the bot process. It is never in desktop or web source.

## Multi-user isolation

- Every device, notification, file and command is scoped to the owning user.
- Command endpoints check that the device belongs to the caller before forwarding.
- Browser WebSocket subscriptions are keyed by user ID; telemetry and results are sent only to the owner's sockets.
- Changing a device ID in a request returns `device_not_found` for other users' devices.

## Sensitive operations

`SENSITIVE_COMMANDS` in `shared/protocol.py` includes power actions, file delete/move, recording start/stop, fan mode changes and RGB power. The server rejects calls without `confirm: true`, and the desktop router validates again before running the action. The desktop UI asks for confirmation in a dialog.

## Secrets

- Keep all secrets in `.env` (ignored by git) or in the hosting provider's environment settings.
- `.env.example` contains placeholders only.
- Rotate any key that was pasted into chat, logs or tickets. This applies to the Resend API key used for email.

## Email

- Resend is called server-side only (`server/services/email.py`).
- Emails are sent only when `EMAIL_ENABLED=true`, the user has an email address and `notify_email` is on.
- `POST /api/account/test-email` sends a test message to the signed-in user's own address.
- With `onboarding@resend.dev`, Resend only delivers to the account owner's address until a domain is verified.

## Known limits

- `ALLOWED_ORIGINS=*` is convenient for local development; set explicit web origins in production.
- Rate limiting is implemented for connection code attempts; add a reverse-proxy rate limit for auth endpoints in production.
- The desktop stores its device token in the local config file; protect the Windows account and revoke the device if the machine is compromised.
