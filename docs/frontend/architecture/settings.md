<!-- implementation-symbols
Purpose: List every concrete implementation symbol referenced by this page so
repository checks can detect drift between the documentation and the code.
Keep this manifest in sync when referenced symbols are added, renamed, moved,
or removed. This block is machine-readable and does not define a public API.

filomesa/domain/value_objects/model_selector_settings.py:
  - ModelSelectorSettings
filomesa/domain/value_objects/reasoning_effort.py:
  - ReasoningEffort
filomesa/presentation/schemas/responses/admin.py:
  - SystemSettingsResponse
frontend/src/components/layout/body/panels.tsx:
  - PageSection
frontend/src/components/layout/body/settings.tsx:
  - SettingsApplyStateNotice
  - SettingsFormRow
  - SettingsGroup
  - SettingsReadOnlyGroup
  - SettingsReadOnlyRow
  - SettingsSection
frontend/src/components/layout/layout-tokens.ts:
  - SECTION_HEADING
  - SURFACE_LAYOUT
frontend/src/components/layout/modal-body.tsx:
  - ModalFormBody
  - ModalFormSection
frontend/src/components/layout/page-templates.tsx:
  - PageTemplateSection
  - SettingsFormPageTemplate
frontend/src/components/ui/form-field.tsx:
  - FormField
frontend/src/features/settings/admin/components/SettingField.tsx:
  - SettingField
frontend/src/hooks/useUserSetting.tsx:
  - UserSettingProvider
frontend/src/hooks/userSettingState.ts:
  - UserSetting
frontend/src/utils/modelMeta.ts:
  - fromApiSettings
  - toApiSettings
-->
# Frontend / Architecture / Settings

Settings surfaces are generated-contract consumers. The frontend may stage
drafts and own editing experience, but saved shape, validation, and durable
meaning belong to backend models and generated API clients.

## Provider Configuration Diagnostics

Provider Create and Edit dialogs own only the current unsaved draft. Their
connection test submits the generated draft-test request directly from that
draft, omits blank credentials, and never relies on a saved Provider ID for
Create. A structured model-test failure in an HTTP 200 result renders as the same error state as a rejected request, with its localized canonical code and no success notification.
Create exposes the ID as an editable field; Edit renders the saved ID
as a selectable, non-editable input with immutable-ID guidance and never
registers it as an update field. Static llama-swap guidance is separate from editable fields and from saved upstream data.

Provider Info owns the saved Provider runtime status and, for administrators viewing a llama-swap Provider, the generated readback snapshot and app-owned recommendation. Each value cell shows the saved or observed value, app baseline, and status/action.
Readback is observational: unavailable upstream data must not
block Provider CRUD, while an authorization error remains a distinct display
state. The Provider table keeps its Provider Info link and does not perform
per-row readback. Provider management exposes Active/Inactive
state only; it has no Provider Default action or default-provider badge.

Provider Info is a focused diagnostic page, not an editable settings form. Its
runtime and upstream content uses flat detail sections; card shells are for
independent surfaces such as lists, forms, or operation results.

## Settings Layout

`SettingsSection` owns a plain page-level thematic section that can contain
multiple `SettingsGroup` instances. `SettingsGroup` owns the editable settings
group within that section, and `SettingsFormRow` owns the canonical editable
field layout. Settings pages
must not place field rows directly in `PageTemplateSection`; each editable
field belongs under an explicit group so the page hierarchy, header tone, title
size, and field spacing stay consistent.

| primitive | use | boundary |
| --- | --- | --- |
| `SettingsSection` | Page-level thematic grouping for multiple settings groups. | Owns section hierarchy and visual separation; it does not own fields, draft state, or saving. |
| `SettingsGroup` | Page-level editable settings grouping. | Composes the shared flat `PageSection` and owns field grouping. |
| `SettingsFormRow` | Canonical label/control layout for editable fields, including checkbox and radio controls. | Editable fields must live under an explicit settings group and receive row-level dirty state where relevant. |
| `SettingsReadOnlyGroup` / `SettingsReadOnlyRow` | Read-only settings display. | Use when there is no label/control pair or dirty-state styling. |
| `FormField` | Dialog-oriented react-hook-form wrapper. | Does not own page layout; settings pages use typed controls inside settings rows instead. |

Editable settings rows must receive an explicit `dirty` prop. The feature owns
the comparison between the saved snapshot and the current draft, while
`components/layout/body` owns the visual dirty-field contract and helper
exports for controls rendered inside a row. Read-only settings display belongs
to the shared layout body primitives (`SettingsReadOnlyGroup` and
`SettingsReadOnlyRow`) because it never needs a label/control pair or
dirty-state styling.

Row default hints: [Settings Shipped Defaults](settings-defaults.md).

Settings groups use shared `PageSection` headings, separators, and spacing,
not card shells. `SettingsSection` is an h2 subsection; nested `SettingsGroup`
is its h3 field group. Headings use the route category surface when available,
with a subtler h3 surface. Neutral field rows own dirty styling separately.
Dirty, validation, warning, disabled, and selected states belong to their field
or control; inputs add coarse-pointer hit areas while retaining fine-pointer density.

`lint:ux:settings-ui-template` therefore checks that settings body UI does not
reimplement the shared section heading, use card primitives, bypass grouping
for editable fields, omit the canonical `SettingsFormRow` row-level dirty
contract, or import
User-Settings-owned dirty-field helpers in Admin settings pages. Editable Admin settings pages
additionally must not use summary-card edit actions, edit-settings dialogs, or
read-only `SettingField` rows as primary UI. Settings component filenames must
use `Section` or `Settings` naming; `Card` naming is reserved for independent
surfaces outside settings. Settings UI inside a dialog/popover
without a page counterpart follows the interactive-surface exception and is
outside this contract's scope even when it lives under a directory the lint
otherwise scans.

`FormField` is a dialog-oriented wrapper around react-hook-form wiring and typed
control generation; it does not own page layout. Settings pages use the same
low-level typed controls inside `SettingsFormRow` so the control behavior is
shared without importing dialog grid layout into page forms. Apply-state
messages, when a backend settings response exposes them, are group-level status
notices (`SettingsApplyStateNotice`) rather than field values. Field controls
edit configured values; active runtime values are displayed only as status when
the backend reports pending application.

The low-level field spacing and readable control measure are shared through
`SURFACE_LAYOUT.settingsField`; page width remains owned by the selected page
template. Control width is chosen by semantic shape rather than by the page:
long text uses a readable measure, bounded selects use a stable control measure,
and numeric controls use one shared measure so values align within a settings
page. Long text and select controls remain responsive on narrow viewports, while
numeric controls keep a stable readable measure. Feature code should consume
these shared tokens instead of introducing page-local width values. Dialog forms share field
behavior and labels but keep their own DOM through `ModalFormBody` and
`FormField`. This preserves one spacing vocabulary without making page rows and
dialog rows interchangeable layout components. `SettingsGroup` and modal
`ModalFormSection` share the `SECTION_HEADING.h3` token but not DOM or
ownership; `ModalFormSection` is the modal-local primitive owned by
[Layout Contracts](layout.md).

| check | protects |
| --- | --- |
| No custom group shell or disallowed cards | Settings pages keep one page hierarchy and visual density contract. |
| No ungrouped editable fields | Field spacing, header tone, and dirty-state display stay consistent. |
| Canonical `SettingsFormRow` for settings fields | Labels and controls share one responsive grid across control types and User Settings pages. |
| No User-Settings-owned dirty helpers in Admin settings pages | User Settings and Admin settings keep separate feature ownership while sharing layout primitives. |
| Admin page restrictions | Editable Admin settings use page-level save/discard actions instead of summary-card actions, edit dialogs, or read-only rows as primary form UI. |

## Leave Confirmation

Route-leave and browser-leave confirmation transport is shared, but dirty-state
meaning is not. Features must use the shared navigation leave guard for
in-app link capture, browser history POP handling, and browser unload
protection instead of installing bespoke listeners or history sentinels. The
feature that owns the edited state still owns the confirmation copy and outcome:
User Settings discards route drafts, Admin settings discards dialog drafts, and
TempChat decides between saving, resetting, or discarding chat-local state.
Non-confirmation unload cleanup may use direct browser lifecycle listeners only
with a reasoned lint exemption.

Settings page actions own the entry affordance: the page-level Discard button
uses the neutral `outline` variant and opens the leave confirmation. The
confirmation's final Discard action uses `destructive`, while the dialog's
built-in Keep editing cancel is the only cancel action. The page template owns
this separation so callers do not duplicate cancel controls or rely on the
shared button default.

## Admin Settings

Admin settings pages consume the generated settings response, generated
region-owned update request types, and generated mutation clients. They must not
reconstruct a whole-system settings payload or define parallel value sets for
logging levels, media settings, model selector options, or secret update modes.

The admin dashboard navigation shortcuts consume route metadata and app-wide
visual categories. Shortcut grouping controls layout and reading order only;
card icon and color come from the route's visual category. These associations
do not reflect API field names, backend enums, or workflow vocabulary.

Each admin settings edit flow owns only the region it displays. Unedited regions
remain backend-owned state and are not re-sent by the browser. Read-only
deployment/security information shown in admin info surfaces is reference
material for operators, not a frontend-owned update contract.

Maintenance runtime configuration follows the same boundary: the
`/admin/info` page (`Server Configuration`) renders
`SystemSettingsResponse.maintenance` read-only, while Maintenance Settings
edits only database-owned execution limits through their dedicated API. Chat
streaming timeout is edited on its own `Chat Streaming Settings` page.

When one admin page presents multiple independent settings regions, the page
owns a saved baseline and draft for each region. Save validates all displayed
regions first, snapshots only dirty region payloads, and submits those payloads
in the page's defined order. Each successful response advances only its own
baseline; a refreshed full settings response may update a clean region but must
not replace a dirty region's draft. If a later region fails, the earlier
successful region remains clean and the page must keep the failed region dirty
and make the partial result visible to the operator. These pages do not create
an atomic whole-system request unless the backend contract explicitly provides
one.

Model selector settings' `context_window_overrides` (administrator-configured
real context window per wire model ID) are backend-owned: shape, positive-value
validation, and duplicate-model-ID rejection live in `ModelSelectorSettings`.
`utils/modelMeta.ts`'s `fromApiSettings`/`toApiSettings` round-trip this field.
Personal model-selector view state is separate: `UserSetting.chat_model_view`
owns grouping, favorite-first behavior, and filter/sort state, while the chat
selector applies optimistic updates through the chat setting mutation.

Admin settings and personal user settings share the same editing
semantics: an initial snapshot is compared with the current draft, clean drafts
cannot be saved, dirty drafts are visibly marked, and leaving or discarding a
dirty editing surface must require an explicit discard decision. Editable Admin
settings use `SettingsFormPageTemplate` page-level save/discard actions and the
same settings layout primitives as User Settings; read-only Admin information
uses shared read-only settings rows. Admin-specific feature components remain
acceptable for feature-owned actions such as media maintenance confirmation,
but not for a parallel settings form layout; they follow the shared [draft contract](ui.md#server-backed-form-drafts).

| editing concern | Admin settings | User Settings |
| --- | --- | --- |
| Saved contract | Generated settings response, region update types, and mutation clients. | Generated setting region response/request types and mutation clients. |
| Draft scope | The displayed settings region only. | The displayed setting category only. |
| Save payload | Unedited regions stay backend-owned and are not re-sent. | Unedited regions stay backend-owned and are not included. |
| Shared UI behavior | Dirty marking, clean-save blocking, explicit discard, page-level save/discard actions. | Dirty marking, clean-save blocking, explicit discard, page-level save/discard actions. |
| Out-of-scope data | Deployment/security reference information and feature-owned maintenance actions. | Model Library labels, groups, notes, annotations, and metadata merge/delete operations. |

## Authentication And Settings

Authentication state is application-level state. Feature code should use the
auth facade/hooks instead of manually interpreting token or refresh behavior.
Browser auth uses HttpOnly session cookies; frontend code treats
`session_expires_at` from generated auth responses as the scheduling/display
contract and does not parse, persist, or duplicate the cookie credential.

User settings are persisted backend contracts. UI state may stage edits, but
the saved shape and validation belong to generated API types and backend models.
The chat region composes nested value objects (`title_generation`, edited by the [Title
Generation Settings](title-generation-settings.md) page; `session_display`; `export`;
`chat_model_view`; `chat_parameter_view`), each a whole-submodel replace on write with
no flat compatibility alias for the pre-nesting layout.

The chat model selector uses the model-runtime setting `default_model` as
the durable selected-model contract. Its saved value is the qualified
`provider_id/provider_model_id` wire value or `null` for explicit re-selection.
Explicit selector choices update that setting, while URL `model` parameters
are temporary view state and must not write `default_model`. The selector must
not choose the current, first, or another provider's model when the setting
is `null` or cannot be resolved; it surfaces the generated provider error and
requires an explicit selection. The selector's grouping, favorite-first, and
filter/sort state use `chat_model_view` as their server-backed snapshot; they
are not persisted in browser storage.

Provider configuration and model selection remain separate frontend concerns.
Provider CRUD consumes generated provider request/response types and changes
only connection settings and Active state. Model selection consumes the
generated model and setting contracts; it does not infer provider ownership
from display names or duplicate backend model vocabularies. The backend
accepts a bare model only when exactly one provider is Active and that
provider has the model. Provider deactivation or deletion
invalidates its saved model selection and leaves the user at the explicit
re-selection state rather than switching providers silently.

The chat setting region also owns `reasoning_effort_default`. The setting
page has no model context and renders the whole generated `ReasoningEffort`
vocabulary; model-aware selectors narrow it to declared or default levels. The UI's `Default` choice is an
explicit `null`, while an omitted field means the region did not edit the
setting. The saved value is a user-level default; message-level overrides and
provider payload omission belong to the chat runtime consumer.

The chat setting region also owns `chat_parameter_view`, which persists only
the ordered list of composer generation parameters the user has pinned for
quick access (`pinned_parameters`). It does not persist parameter values,
provider default selections, or session-scoped overrides; those remain
composer-owned runtime state. An omitted `chat_parameter_view` field leaves the
saved order unchanged, while an explicit empty list clears all pinned
parameters. The same view setting stores whether the conversation history
control is pinned (`history_range_pinned`); its selected range remains
session-scoped and is never persisted by the pin.

The chat setting region also owns `chat_export_scope`, a backend-owned
closed setting whose default is `full_tree`. The chat export control persists
changes through the generated chat setting mutation; export format and scope
therefore survive reloads without creating browser storage state.

The chat setting region also owns `title_generation_media_enabled`. When
enabled, both manual and automatic title generation may include supported image
and input-audio parts from the conversation. The browser sends existing asset
references; the backend resolves the stored media and transfers the resulting
content to the selected provider as part of the separate title request. The
setting is disabled by default because this adds provider data transfer and
inference cost, and it is a shared consent boundary rather than an implicit
extension of `auto_title_generation_enabled`. Unknown or unsupported model
capabilities are handled conservatively by excluding the media.

The chat setting region also owns `composer_text_draft_persistence_enabled`,
which defaults to enabled for new users and persisted settings missing the
field. The browser text-draft consumer uses this generated setting to gate
same-tab reload recovery; draft text remains browser-local and is never part of
the setting payload or backend content contract.

`UserSettingProvider` is the app-wide read model owner for authenticated
routes. It reads the full `UserSetting` snapshot and surfaces the current
saved setting state to chat, notification, date/time, model-runtime, and
User Settings UI consumers. Setting editing pages may derive drafts from this
snapshot, but they must not replace the provider with page-local authoritative
state.

Successful setting-region mutations publish an empty cross-tab hint only
after receiving the saved full snapshot. `UserSettingProvider` reloads
backend truth when it receives that hint and when a visible tab regains
visibility or window focus. Overlapping reads use latest-request-wins, and a
rejected or no-data read retains the last applied snapshot.

User Settings writes are region-scoped. A category page owns only its draft,
dirty-field display, validation handoff, and generated mutation for that region;
unedited regions remain backend-owned and are not included in browser save
payloads. Region mutations return a refreshed full snapshot so the provider and
runtime consumers converge on the same saved state after a successful save.
Dirty drafts must not be silently overwritten by a later snapshot refresh.

The User Settings dashboard is the user-owned settings entry point and follows the
same navigation and page-template contract as other dashboard-like pages. Its
category pages use the settings-form template for title suffixes, unsaved
badges, save/discard actions, route-leave confirmation, and browser unload
protection, including browser back/forward attempts. Field-level unsaved
highlighting belongs to the feature components that know the edited controls,
while the template owns the shared page chrome.

Model Library user metadata is not a User Settings region. Labels, groups,
per-model notes, and model metadata merge/delete operations are owned by the
models feature and its generated `PUT /models/user-metadata` contract.
User Settings must not reintroduce those fields into personal settings pages or
send them through setting region updates. There is no bulk update route; new
frontend call sites use the generated region clients or the generated
model-metadata client.

Public API callers must use generated region-scoped request types. An internal
legacy-shaped request is not a compatibility contract and must not add a new
bulk setting update entry point. Initial setup owns only the first administrator and its one-time bootstrap claim; deployment-owned settings remain outside it. Application settings remain managed by the authenticated application after login.
