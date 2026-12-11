# Accessing development services over the tailnet

Development services bind to localhost by default. To access their published
ports from another device on the tailnet, use the `tailnet` task variants when
creating the Compose containers or installing the Quadlet unit:

```bash
task dev:compose:up:tailnet
# On Linux with Quadlet:
task dev:quadlet:install:tailnet
task dev:quadlet:up
```

Run either Compose or Quadlet, not both at once. They share the same ports and
persistent data; their start tasks stop with an error if the other stack is
already running.

Tailnet mode requires Tailscale to be connected on the host when the containers
are created or the Quadlet unit is installed. Reinstall the Quadlet unit if the
host's Tailscale IPv4 address changes. The setup screen is reachable over the
tailnet in tailnet mode. PostgreSQL and S3 host ports remain localhost-only.

If you use a tailnet hostname instead of the Tailscale IP in the browser, allow
that hostname in the Vite dev server before creating the Compose container:

```bash
FILOMESA_DEV_FRONTEND_ADDITIONAL_ALLOWED_HOSTS=myhost.ts.net \
  task dev:compose:up:tailnet
```

Multiple hostnames can be separated by commas.

If the same hostname also serves a production FiloMesa over HTTPS with HSTS
enabled, browsers redirect these HTTP development ports to HTTPS. HSTS ignores
the port. Open the development services by Tailscale IP address instead, or
delete the hostname's HSTS entry in the browser.

Cookies on the same hostname can span ports. Older HTTPS deployments issued
`Secure` cookies under the names now used by HTTP development environments.
Browsers neither send these cookies over HTTP nor let HTTP responses replace
or delete them. If refresh fails with `error.auth.tokenMissing`, delete the
hostname's old `filomesa_*` cookies in the browser, or open the development
services by IP address. New HTTPS deployments configured for secure cookies
use separate names with the `__Secure-` prefix.

## Manual UI check login user

`task dev:backend:manual-ui-check-user-create` creates (or reuses) a fixed,
regular-role user named `manual-ui-check-user` and writes its login credentials
to `/home/appuser/.local/state/filomesa/manual-ui-check-user.json` (mode
`0600`) so you can log in at the normal login screen or `/auth/login` without
admin credentials. The state directory is backed by the `filomesa-home`
volume, and the username, credentials path, and single-dev-container scope are
fixed; concurrent create/delete invocations from multiple agents in the same
container serialize safely.
`task dev:backend:manual-ui-check-user-delete` removes the user and the
credentials file. The lock file is
`/home/appuser/.local/state/filomesa/manual-ui-check-user.lock`.

The default fake `browser-check` flow creates and removes its own
execution-scoped temporary user. It does not require this fixed user. Create
the fixed user only for a real-mode check or a manual UI check, and pass the
credential file explicitly to real mode with `--credentials`.

The former `dev-debug-user` username, credential file, and lock file are not
read or migrated. To migrate existing development state, remove old credential
and lock files explicitly, remove the old database user through the normal
admin deletion flow (or recreate a disposable database), and then run
`task dev:backend:manual-ui-check-user-create`. Do not reset the password, take
over the user, or delete the row with an unverified direct database command.
This tool only runs inside the `filomesa-dev` container against its own dev
database; it refuses to run anywhere else.
