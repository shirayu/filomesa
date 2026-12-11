<!-- implementation-symbols
Purpose: List every concrete implementation symbol referenced by this page so
repository checks can detect drift between the documentation and the code.
Keep this manifest in sync when referenced symbols are added, renamed, moved,
or removed. This block is machine-readable and does not define a public API.

frontend/src/components/layout/body/default-value-hint.tsx:
  - DefaultValueHint
frontend/src/components/layout/body/settings.tsx:
  - SettingsDefaultHint
  - SettingsFormRow
-->
# Frontend / Architecture / Settings Shipped Defaults

Every `SettingsFormRow` must declare `defaultHint`, so a row cannot silently
omit how its shipped default is surfaced. The type is a closed union: `shown`
carries a `DefaultValueHint` rendered to the right of the control (it wraps
below on narrow widths), and `none` records why the row has no default to
compare against (derived value, action control, composite editor, or
bootstrap input). The compiler is the owning check; there is no lint to
remember.

The shipped values come from generated contract defaults (admin defaults from
`settingDefaults.ts` and generated system defaults, user defaults from
`USER_SETTING_DEFAULTS`), never from values restated in the frontend. The hint
appears only while the current value differs from the default and offers a
reset that edits the form input; saving stays with the form's normal save
action. A value that has not loaded yet shows nothing, so it cannot offer a
reset that would dirty the form. Long defaults such as prompts are shown in
full, and enum or boolean defaults use a human-readable label.
