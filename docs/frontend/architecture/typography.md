# Frontend / Architecture / Typography

Section heading levels (`h2`/`h3`/`h4`) are a layout contract, not a body-text
contract; see [Section Heading Hierarchy](layout.md#section-heading-hierarchy)
in the layout doc.

## Semantic Body Scale

`frontend/src/index.css` defines `--text-body-sm`, `--text-body`, and
`--text-body-lg` as `@theme inline` aliases of the existing Tailwind
`--text-sm`/`--text-base`/`--text-lg` tokens. Tailwind v4 generates the
matching `text-body-sm`/`text-body`/`text-body-lg` utilities from these theme
keys. The aliases exist so that primary reading content can be pinned to a
named "body text" role instead of a numeric Tailwind scale step, without
changing the underlying scale values that other UI (labels, captions, badges)
still references directly.

## Chat Message Body

Chat message content (`features/chat/messages/components/MessageBody.tsx` and
the Markdown renderer in `components/ui/markdown.tsx`) uses `text-body`
instead of `text-sm`. Message text is the primary reading surface of the
product; rendering it at the same size as secondary UI chrome (badges,
metadata, timestamps) made it harder to read. Headings, inline code, code
block language labels, and other non-body elements inside the Markdown
renderer are unaffected by this change and keep their existing sizes.

## Lint Boundary

`lint:ux:typography-token` (`scripts/lint/ts/ux/check-frontend-typography-token.ts`)
enforces two things:

- A contract pin: `MessageBody.tsx` must use `text-body` and must not
  reintroduce `text-sm`; `markdown.tsx` must keep both of its `text-body`
  wrapper class strings. This guards against silently shrinking the chat
  body font again.
- A forward-looking guard: no `frontend/src/**/*.tsx` file (excluding tests)
  may introduce a new arbitrary `text-[Npx]` utility at or above 12px. Sizes
  below 12px (compact badges, icon glyphs, metadata chrome) are unaffected.
  A structurally fixed size that the semantic scale cannot express, such as a
  status glyph sized to fill a fixed icon slot, may use a
  `// lint: typography-scale-exempt - <reason>` (or `{/* ... */}` in JSX)
  comment; placeholder reasons such as `todo`/`temp`/`tbd` are rejected.
