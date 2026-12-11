# URL Domain Policy For Tests And Docs

Tests and documentation use reserved domains so examples are readable and cannot
accidentally target real services.

## Contract

- `.test` is for mocked/stubbed external services in tests.
- `.invalid` is for cases that intentionally require name-resolution failure or
  invalid URL validation.
- `localhost` / `*.localhost` is for local services.
- `.example` and the `example.com` family are for documentation placeholders,
  sample config, and dummy email addresses.
- Real external domains require explicit allowlisting when they represent an
  intentional integration.

Avoid `.local`, `.lan`, and real-looking dummy domains. They can conflict with
local networking or accidentally resolve outside tests.

## Ownership

`config/policy/url-domains.json` owns allow/block policy. Inline exemptions should be
narrow and reasoned; update the config only when the durable policy changes.

Lint enforces the policy across tests and documentation.
