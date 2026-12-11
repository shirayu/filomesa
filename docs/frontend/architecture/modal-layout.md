<!-- implementation-symbols
Purpose: List every concrete implementation symbol referenced by this page so
repository checks can detect drift between the documentation and the code.
Keep this manifest in sync when referenced symbols are added, renamed, moved,
or removed. This block is machine-readable and does not define a public API.

frontend/src/components/layout/body/notices.tsx:
  - InlineNotice
frontend/src/components/layout/modal-body.tsx:
  - ActionList
  - ActionListItem
  - ModalActions
  - ModalFormBody
  - ModalFormSection
  - ModalState
frontend/src/components/layout/modal-templates.tsx:
  - DetailModalTemplate
  - FormModalTemplate
  - ModalTemplateWidth
  - PickerModalTemplate
frontend/src/components/ui/form-field.tsx:
  - FormField
frontend/src/components/ui/intent-alert-dialog.tsx:
  - IntentAlertDialog
-->
# Frontend / Architecture / Modal Layout Contracts

Modal templates own standard dialog chrome and density while feature code owns
modal content and behavior. For page and body layout contracts, see
[Layout Contracts](layout.md).

## Modal Templates

Standard product modals choose one modal template from
`components/layout/modal-templates`: `DetailModalTemplate`,
`FormModalTemplate`, or `PickerModalTemplate`. The
template owns the modal chrome, width family, standard icon/title/description
header, and route/category visual tone. Feature code owns the modal body,
workflow state, and submit/select behavior. Route-backed modals must consume
`constants/route-meta.ts` through the template so modal, page, navigation, and
dashboard surfaces share the same icon and tone source of truth. Modals without
a route counterpart must declare a frontend visual category and may override
the icon only for the local task. Highly custom modal workspaces may use the
lower-level dialog primitives only with a reasoned `lint: modal-template-exempt`
annotation. `lint:ux:intent-alert-dialog` guards this by requiring
confirmation dialogs to use `IntentAlertDialog` and ordinary product dialogs to
use modal templates unless explicitly exempted.

Modal body density is owned by modal-specific layout primitives, not by page body
components or local Tailwind shells. `ModalFormBody` is the density producer: it offers
`standard` and `compact` densities, and the spacing values for each are owned by
`MODAL_FORM_LAYOUT` in `frontend/src/components/layout/layout-tokens.ts`. A titled
`ModalFormSection` is a nested group under the modal title: its heading band spans the
modal body while its fields are indented beneath it; an untitled single-group section
stays aligned with the modal body. The modal context carries the template-resolved
route/category to titled `ModalFormSection` headings, which use only that category's
`surfaceSubtle` tone. `FormField` consumes the density only inside that context, so page
form defaults remain unchanged. Standard form dialogs use `ModalFormBody` and
`ModalActions` for field spacing, footer placement, button order, and busy-state
behavior. Picker/detail dialogs use `ModalState` for loading, empty, and error states,
and `ActionList`/`ActionListItem` for compact selectable or action-bearing rows. Inline
status copy inside a larger surface uses `InlineNotice` from `components/layout/body`;
backend-owned status-to-color mapping remains feature-owned.

Modal templates expose the closed `ModalTemplateWidth` family: `sm`, `md`,
`lg`, `xl`, and `full`. The template owns width, padding, outer overflow,
position, and display structure. Feature `className` and `bodyClassName` values
may provide content-specific visual styling, but must not replace those
structural decisions. A custom workspace that needs an exception must use a
`modal-layout-exempt` comment with a reason, owner, and follow-up task; the
layout-contract check validates this metadata.

Modal counterparts that also have a fixed page render the same shared content
component in both places. The page wrapper may choose a page template, but it
must not fork a second body UI contract for the modal version. Dialogs, sheets,
and popovers without a page counterpart remain feature-owned interactive
surfaces.

Every `FormModalTemplate` consumer groups its editable and composite fields, plus
closely related auxiliary content such as a connection-test action or password guidance,
through `ModalFormSection` inside `ModalFormBody`. The caller supplies `title` only when
a modal has more than one sibling group; each titled group gets its own real `<h3>`
built from the same `SECTION_HEADING.h3` token `PageSection`/`SettingsGroup` use, and
its field content is indented beneath the heading band. A single-group modal omits
`title` and renders no heading DOM or additional section indent, avoiding duplication
with the modal's own title. `ModalFormSection` never adds a card shell or
feature-specific accent color; its titled heading may apply only the template-resolved
category's subtle surface. `lint:ux:modal-form-sections` guards this by requiring
`ModalFormBody` and rejecting fields placed directly under it or inside a bespoke
`fieldset`-style wrapper instead of `ModalFormSection`.

Modal header actions belong to the shared dialog primitive, not to individual
features. Close actions and secondary actions such as opening the same surface
in a full page should be passed through the dialog header action slot so modal
spacing, hit targets, and title alignment stay one UI contract.

The dialog and sheet primitives own only portal/layering mechanics, the
safe-area-aware viewport clamp, and the close target. Standard modal templates
provide explicit header, body, and footer slots: the body slot is the only
scroll owner, while footer actions remain visible and reachable when the body
is longer than the available viewport. Form actions rendered in the footer use
the HTML form association contract when the form itself remains in the body
slot. Feature-owned custom workspaces may keep their own scroll regions when a
reasoned `lint: modal-template-exempt` annotation documents that ownership.
