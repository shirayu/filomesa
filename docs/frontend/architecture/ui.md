# Frontend / Architecture / UI Contracts

Frontend UI contracts define reusable presentation meaning without turning
shared UI into a second business layer. Feature modules still own product
behavior.

## Browser UI Capability

Responsive media-query behavior is a UI capability, not an authentication
prerequisite. When `matchMedia` and the current `MediaQueryList` event API are
available, responsive subscriptions use `addEventListener` and
`removeEventListener`. If the event API is unavailable, the UI keeps the
current match or configured default and omits the subscription; it does not use
the deprecated listener API. The capability is determined from the runtime API
shape, without User-Agent or browser-version checks. Login and re-login remain
available regardless of this capability.

Removing the deprecated listener path is an intentional browser-compatibility
boundary, not a browser support expansion: runtimes without the current event
API keep a stable snapshot and do not receive responsive change events. A
polyfill or compatibility shim is outside this UI contract.

## Experience Ownership

UI should preserve task continuity: composing, streaming, editing, dragging
files, opening modals, and switching sessions must not fight each other. Keep
ownership of focus, drop routing, scroll behavior, and modal suppression in the
feature surface that coordinates the user experience.

Reusable components may provide mechanics, but feature modules decide product
behavior.

## Credential Autofill Semantics

Editable fields must describe their actual purpose to browsers and password
managers. Use `type="password"` for account passwords, with
`autocomplete="current-password"` or `autocomplete="new-password"` according
to the operation. Do not use password input semantics solely to conceal an API
key or another non-password secret: password managers may interpret a nearby
text identifier and that secret field as a login pair, and may fill saved
credentials even when `autocomplete="off"` is set. Use a text input for these
values, set `autocomplete="off"` where appropriate, and treat that hint as
best-effort because browser and password-manager behavior varies.

## Dialog Draft Lifecycle

An editing dialog owns its draft and transient form state for the current open
session. The dialog must initialize that state from its source or create
defaults when the session opens, and discard it through
`useDraftDialogLifecycle` when close is confirmed. Cancel, the close button,
backdrop dismissal, and successful mutation completion share that close path
before the parent is notified.

The parent owns the selected source, controlled open state, and post-save
refetch; it does not make unmounting the reset mechanism. A source object
identity change while the same session remains open must not overwrite an
active draft. Async work started by a dialog captures the session version and
may update state or notify only while that session is still current. Dirty
confirmation dialogs use their feature-owned confirmation decision, while the
lifecycle helper remains responsible for reset timing after confirmation.

## Server-Backed Form Drafts

Forms that edit saved server values keep a baseline beside the current draft.
When a newer snapshot arrives, each unchanged field adopts it and each edited
field stays in the draft. Matching a new value makes a field clean so it can
follow later snapshots. Compare converted form values; treat arrays and fields
that form one meaningful setting as a unit. A dialog session follows its source
identity; a server-backed form follows its latest saved baseline.
In User Settings, cleanup mode/delay and auto-attach enabled/threshold each form
one decision group so synchronization cannot create a combination no editor chose.
The TypeScript architecture check rejects direct `useForm` reset calls inside
`useEffect`; it does not inspect state drafts or indirect helper calls.

During save, hold snapshot synchronization. On success, use submitted values as
the baseline and apply server corrections only to fields unchanged since
submission. On failure, preserve the draft and reconcile clean fields against
the latest deferred snapshot. Discard resets to the latest saved snapshot. The
shared react-hook-form owner is `useSynchronizedFormDraft`; settings components
own the form conversions and visible controls ([settings contract](settings.md)).

## React Content Model

Reusable display slots must keep their DOM content model honest. If a prop is
typed as `ReactNode`, the component cannot assume the caller will pass only
phrasing content; render named slots through block-safe wrappers or narrow the
prop type to an inline-safe primitive. `lint:ux:reactnode-inline-wrapper`
guards named ReactNode slots that are rendered directly inside inline-restricted
HTML tags.

## Number Formatting

User-facing numeric quantities in locale resources use the i18next `number`
interpolation format, such as `{{count, number}}`. The shared i18n instance
formats these values with `Intl.NumberFormat` for the active language, and
`lint:contracts:i18n` rejects unformatted quantity placeholders such as
`count`, `total`, and token totals. Keep already formatted values such as
percentages or byte sizes in plain interpolation fields. Direct numeric UI
labels use the shared `formatNumber` utility. Identifiers, short ordinals, and
compact values such as `128K` keep their domain-specific presentation.

## Props API Surface

Large custom props surfaces are treated as a UI ownership smell. They usually
mean that display, editing, selection, filtering, pagination, row commands, or
other workflows are sharing a component boundary that should be split or
expressed through a cohesive view-model contract. The owning check is
`lint:ux:props-count`; the checker owns the exact threshold so this document does
not mirror implementation values.

Shared UI primitives may pass through native HTML attributes and Radix/shadcn
primitive props because those surfaces are mechanics, not product workflow
contracts. Custom props added by those wrappers still count as local API
surface. Product component props must not be re-publicized with
`ComponentProps<typeof ProductComponent>` as an escape hatch; wrappers should
either own a smaller contract or let callers use the product component directly.

## Constants And Literals

Closed backend contracts are imported from generated runtime constants/types.
Frontend-local constants are acceptable only for frontend-only behavior. When a
value crosses the API, persistence, or workflow boundary, make the backend or
generated workflow schema the source of truth.

Visual categories are frontend-only display contracts owned by
`constants/visual-categories.ts`. They define the app-wide icon family and
subtle color tone for broad UI areas such as chat, models, media, access,
operations, and settings. They are not backend enums and must not be used to
encode API, persistence, or workflow meaning.

Route and navigation UI metadata is owned by `constants/route-meta.ts`. It maps
routes to visual categories, optional route-specific icons, and localization
keys. Consumers such as side navigation, dashboard shortcuts, and page headers
should import these definitions instead of choosing parallel icons or Tailwind
color classes for the same route.

## Layout And Responsive Surface Contracts

Shared page and modal templates own surface structure; feature components own
content meaning and information priority. Consumers use the named page width
families, modal width family, and `Table` `responsiveMode` rather than adding
structural width, padding, positioning, display, or overflow utilities to a
template boundary. The `layout-contract` UX check guards the parts of this
boundary that are statically observable.

Table modes are intentionally explicit. `fit` keeps a table within its
container, `adaptive` records that the feature owns compact-width column
selection or an alternate view, and `scroll` permits a local table-container
horizontal scroll owner for information-dense data. `fit` and `adaptive` never
expose horizontal overflow from the table container. The compatibility-preserving
default is `scroll`; changing it is a separate compatibility decision, and a
feature must choose the mode that matches its information design.

Which mode a table uses, which form-modal family a form uses, and which page
width a status page uses are feature-owned information-priority decisions built
on the shared templates, not new layout primitives. Compact settings headers use
labeled icon actions when text actions cannot fit, while preserving the same
keyboard and touch action targets.

## Button Variant And Size

`Button` (`components/ui/button.tsx`) owns rendered size through its `size`
variant (`default`/`sm`/`lg`/`icon`/`icon-sm`/`icon-lg`). Callers must not
reintroduce a fixed square size (`h-N w-N` with matching values, or `size-N`)
through `className`; doing so silently bypasses the variant and lets the same
icon button category drift to a different rendered size per screen. A
responsive `md:` shrink pairing (for example `touch-target size-11
md:size-9`) is the one intentional exception: it expresses a touch-vs-desktop
sizing contract, not an unowned override. `lint:ux:button-size-override`
enforces this; use a `// lint: button-size-exempt - <reason>` comment only
for a structurally fixed size, such as a round badge overlaid on a thumbnail
corner, that the size variant scale cannot express.

The chat composer uses a shared size contract for its icon triggers.
`lint:ux:composer-trigger-size` checks this feature boundary, including
non-`Button` triggers that the general button-size check does not cover. Use a
`// lint: composer-trigger-size-exempt - <reason>` comment for a structurally
distinct trigger, such as an indicator widget whose own internal proportions
would be distorted by the shared icon size.

`ghost` is the default `variant` for an icon-only supporting action, such as
a toolbar action or a standalone open/close toggle, especially inside a
surface (card, panel, toolbar) that already has its own border. A table row
and a Popover/DropdownMenu content area count as such a bordered surface too,
so icon-only row or menu actions use `ghost` even though the row/content
itself supplies the border. Actions in the same row-action group must not mix
`ghost` and `outline` merely because one action opens a confirmation dialog;
the trigger remains part of the same neutral action group, while the final
confirmation action carries any destructive variant.

Use `SurfaceIconButton` for icon-only supporting actions on these surfaces so
the borderless default is owned by a shared component. `DeleteTriggerButton`
uses the same component; callers must not wrap its confirmation behavior in a
separate visual variant.

`outline` is reserved for a dialog/form cancel-or-back action that must read
as neutral next to a primary action; a standalone action rendered directly on
the page background with no surrounding border to signal it is pressable; or
text-bearing peer actions where a border helps mark each as a distinct
target. The surface context takes precedence over the action's domain intent
for confirmation-entry and other icon-only supporting controls.

The filled `default` variant is the shared primary action. Its semantic
`primary` token uses the same blue accent in light and dark themes, with a
foreground selected for normal-text contrast of at least 4.5:1. The token is
app-wide: route or visual-category tones may identify a surface, but they do
not replace the action color. Keep one primary action for the main purpose of
each context; use `secondary` for a low-emphasis neutral action, `outline` for
a meaningful peer, cancel/back, or standalone page action, and `ghost` for a
supporting action on an existing surface. `destructive` is reserved for an
irreversible or materially harmful operation and remains distinct from the
neutral hierarchy. `link` is for inline navigation or disclosure, not a
replacement for a button action.

The `Button` recipe owns these role-to-token mappings. Callers may select the
existing variant and size contracts, but must not substitute a route-specific
primary color or add a border solely to signal clickability. Focus indication
continues to use the shared focus ring, while structural and input boundaries
continue to use semantic borders owned by the relevant surface primitive.

Confirmation dialogs use `IntentAlertDialog` for the simple action pattern. Each
primary or secondary action must explicitly choose a `Button` variant; the
primitive does not infer a variant from the dialog icon intent or supply a
fallback for omitted values. The primary action uses `default` for a normal
operation and `destructive` for an irreversible or materially harmful final
operation. A secondary action is normally `outline` when it is a neutral peer,
and the built-in cancel action is always the single `outline` cancel. A
confirmation entry button remains owned by its page or feature and may stay
`outline` even when the final action in the dialog is `destructive`.

## Surface Elevation And Borders

UI surfaces use three visual roles. The page background stays flat; structural
surfaces such as cards, fields, tables, and separators use a subtle semantic
border; floating surfaces such as popovers, menus, dialogs, sheets, and toasts
use shadow as the primary elevation cue with a subtle semantic border for edge
definition. Shared primitives own these defaults so feature code does not need
to recreate surface treatment.

Direct black, gray, or arbitrary-value borders are not part of the product
surface contract. `lint:ux:surface-elevation` owns the mechanical enforcement
of semantic borders and shared primitive treatment. Status-specific borders
remain feature-owned when they communicate a domain state, and focus
indication uses the shared focus ring.

Every visible border-width utility, including directional and numeric widths,
shares a default semantic color in the same static class composition. The
check covers TypeScript/TSX string literals and static template segments; it
does not infer runtime class construction or judge whether a feature's status
color is product-appropriate. Non-visible width utilities and transparent
colors are intentional exceptions, while arbitrary selector variants must
provide their color in the same selector scope. Shared primitives own default
surface colors, and feature modules own domain-status overrides.

## Global Search

The authenticated shell owns one global-search modal and its shortcut. Feature
surfaces open that shared experience instead of mounting another search modal
or shortcut. Settings search is navigation metadata: selecting a result uses
the destination route's normal dirty-form guard and does not retain settings
state or scroll context.

## Session Terminology

"Session" names two unrelated concepts: an auth session (login/device
lifecycle) and a chat session (a conversation thread). Because both are
reachable within a couple of clicks from the settings dashboard, a heading or
internal identifier that says only "session" does not tell the reader which
concept it means, and a name reused across both sides reads as a false
symmetry between unrelated ownership boundaries.

Display copy and internal identifiers (component/hook/file names) must not
let the two meanings collide in the same nearby navigation path or a
matching name. Auth-derived UI keeps plain "session" wording (for example the
settings dashboard "Sessions" heading) and prefixes its internal identifiers
with `useAuthSessions`. Chat-derived UI that surfaces session history uses
"Chat History" as display wording and prefixes its internal identifiers with
`ChatHistory` (for example `ChatHistorySettings`) instead of a bare
"session"/"sessionList" name. This ownership split applies to headings and
identifiers that represent the session concept itself; it does not require
renaming lower-level field or action copy (such as per-message session
metadata toggles) that is scoped to a single feature and not read as a
competing top-level "session" heading.

## Domain Status Styles

Domain-specific visual styles that map backend-owned status values, such as
workflow execution status, media item status, or chat role, remain in the
feature module that owns the domain. Moving them to shared constants would
couple unrelated features and obscure the owning boundary. Category color
describes functional area; status color describes state.
