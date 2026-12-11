<!-- implementation-symbols
Purpose: List every concrete implementation symbol referenced by this page so
repository checks can detect drift between the documentation and the code.
Keep this manifest in sync when referenced symbols are added, renamed, moved,
or removed. This block is machine-readable and does not define a public API.

frontend/src/AppRoutes.tsx:
  - AppRoutes
frontend/src/components/ProviderRuntimeStatusDetail.tsx:
  - ProviderRuntimeStatusDetail
frontend/src/components/layout/MainLayout.tsx:
  - MainLayout
frontend/src/components/layout/PageContainer.tsx:
  - PageContainer
frontend/src/components/layout/SidebarHeader.tsx:
  - SidebarHeader
frontend/src/components/layout/body/detail-table.tsx:
  - PageDetailTable
frontend/src/components/layout/body/notices.tsx:
  - InlineNotice
frontend/src/components/layout/body/panels.tsx:
  - PageSection
  - SectionHeading
frontend/src/components/layout/body/settings.tsx:
  - SettingsGroup
  - SettingsSection
frontend/src/components/layout/layout-tokens.ts:
  - SECTION_HEADING
frontend/src/components/layout/page-templates.tsx:
  - DashboardPageTemplate
  - DetailPageTemplate
  - ListPageTemplate
  - ReadablePageTemplate
  - SettingsFormPageTemplate
  - TabbedPageTemplate
frontend/src/components/ui/table.tsx:
  - StickyTableHeader
  - Table
  - TableHeader
frontend/src/components/ui/tabs.tsx:
  - TabsList
frontend/src/constants/route-meta.ts:
  - getRouteDisplayCategory
frontend/src/constants/visual-categories.ts:
  - VISUAL_CATEGORIES
  - VisualCategory
frontend/src/features/chat/parameters/panel/ParametersPanel.tsx:
  - ParametersPanel
-->
# Frontend / Architecture / Layout Contracts

Layout contracts keep standard application surfaces consistent without making
route pages reimplement page chrome, modal chrome, density, or persistent
positioning.

## Page Templates

Standard pages rendered inside the main application chrome choose one page
template from `components/layout/page-templates`: dashboard, list,
settings-form, detail, readable, or tabbed. The template owns scroll
containment, page width and spacing, the standard title/description/icon
block, optional actions, and optional pre-header content such as an admin
back link. Route pages pass feature-owned metadata, actions, and body content
into the selected template; they do not pass custom page width or padding
classes to the low-level container.

Settings-form templates own shared settings page chrome, save/discard actions,
and dirty-state confirmation where applicable. Tabbed feature wrappers may add
feature-owned tab definitions or data providers, but the tab row and page
spacing remain owned by the tabbed page template. Redirect-only pages and null
redirect shims are intentional exceptions because they do not render page
content. Dedicated workspaces such as chat still choose a page template and use
the bare detail variant when standard document spacing would be incorrect.
`lint:ux:page-template` guards this contract by requiring an approved page
template owner for route pages and rejecting direct `PageContainer` use from
route pages.

Page layout density is a code contract, not a page-local styling choice.
`components/layout/layout-tokens.ts` owns page widths, outer spacing, standard
section spacing, surface treatment, dashboard shortcut density, and shared back
link treatment. Admin and Settings route pages must consume templates and
`components/layout/body` primitives instead of setting page-level layout classes
such as custom containers, max widths, outer padding, large stack spacing, or
surface elevation. `lint:ux:page-layout-contract` guards that boundary.

The page width families are `content` for collection, settings, and diagnostic
surfaces, `detail` for a focused narrow single-column surface, and `readable`
for prose-heavy content. Their template owners are `DashboardPageTemplate`,
`ListPageTemplate`, `SettingsFormPageTemplate`, `TabbedPageTemplate`,
`DetailPageTemplate`, and `ReadablePageTemplate`. The shared page base owns
responsive outer margin and padding; callers choose a content family instead
of adding a second width or page shell. Provider runtime diagnostics use the
content family because their metric tables need the same usable measure as
Admin and Settings pages.

See [Modal Layout Contracts](modal-layout.md) for modal templates, body density, and dialog ownership.

## Body Components

Page templates own page chrome; body components own repeated page sections.
`PageSection`, settings rows, dashboard shortcuts, table state rows, and
page-level loading/error/empty states should be imported from
`components/layout/body` instead of being rebuilt in route pages. The directory
is the approval boundary: adding a named export there is the implementation act
that makes a body component reusable.

`PageSection` is the default page grouping primitive. It owns the section
heading, optional description and actions, and the section's local spacing. It
deliberately does not add a card shell, background, or shadow around its body
content. Settings, Admin, and focused diagnostic pages use this same
primitive so their page hierarchy and whitespace remain interchangeable. Shared
layout tokens own the spacing rhythm between page sections and within each
section.

## Table Scrolling

Standard page tables leave vertical scrolling to the page template. The shared
Table container may provide horizontal overflow for wide columns, and sticky
headers remain a visual option when they can follow the page scroll surface.
The table container has no bounded height or vertical overflow of its own.
Dialogs and workspaces that need local vertical scrolling assign it to their
existing parent surface, outside the Table container.

## Section Heading Hierarchy

`components/layout/layout-tokens.ts` owns the shared visual scale for section
headings. Page and settings primitives compose that scale; features
choose semantic levels and, where appropriate, a visual category instead of
recreating heading styles.

A settings section passes its category to nested groups so related headings
share one visual context. Cards are for independently isolated surfaces, not
for separating sequential page sections. `PageDetailTable` owns the compact
key-value presentation used by focused diagnostics and read-only settings.

## Persistent Positioning

The application viewport owner is responsible for the browser viewport contract
at the shell and full-screen auth/error surfaces. It uses the dynamic viewport
height when available, keeps a viewport-height fallback, and consumes the
safe-area inset at that surface exactly once. Child surfaces such as global
navigation, the composer, and modal/sheet content own their own inset
consumption when their task contract requires it; they must not reapply the
application inset by default. Modal and sheet bounds are additionally capped
by the small viewport height so a transient viewport reduction cannot move
their actions outside the visible surface.

Route loading preserves the auth and application-shell boundaries. Auth guards
run before protected route content and keep that content hidden while auth is
pending. Once access is established, a non-sensitive shell placeholder covers
the lazy application layout; after the layout is ready, lazy page loading is
contained in its content area so the shared shell remains visible. The root
route redirects to chat directly and does not load a redirect-only page.

Responsive JavaScript must use the shared breakpoint constants and media-query
hook so the runtime thresholds stay aligned with the CSS breakpoint contract.
Interactive primitives keep visual sizing separate from their touch hit area:
coarse-pointer surfaces opt into the shared target token while fine-pointer
desktop density remains unchanged.

Persistent viewport positioning is owned by the component that owns the
scrolling surface. `MainLayout` owns the application viewport and sidebar
containment, but it does not own page-local sticky offsets. Page templates own
page scrolling and standard chrome; standard page chrome keeps the back link,
title, description, icon, and page actions sticky so list/detail/dashboard pages
retain context while scrolling. Settings-form chrome uses the same persistent
page context and also keeps save/discard actions visible.

The desktop sidebar separates its persisted `isPinned` setting, owned by
the caller, from its own transient `isPeekOpen` interaction state: an
unpinned sidebar collapses to a rail and reveals full content as a
pointer-hover or keyboard-focus peek overlay without changing layout
geometry, while a pinned sidebar occupies its inline width. `SidebarHeader`
receives explicit pin-change and collapse callbacks; those actions must not
share a generic toggle contract. This is the same pin/peek ownership split
`ParametersPanel` uses; see [Chat Runtime UI](chat/runtime-ui.md).

`MainLayout` also owns the single compact global navigation trigger and its
left-side navigation sheet. The trigger is available on every authenticated
shell route, while the desktop sidebar is mounted only at the desktop shell
breakpoint. The sheet and desktop sidebar consume the same navigation model;
chat headers do not provide a second global navigation trigger.

Route composition is owned by [Routing](routing.md); the generated route constants remain the path source of truth.

Settings section headers remain ordinary content because multiple sticky group
headers compete for the same offset and obscure the page-level editing contract.
Route pages must not attach `sticky`, `fixed`, `top-*`, or competing `z-*`
classes to page chrome. Long data tables may use `StickyTableHeader` for sticky
positioning; it does not create a bounded local vertical scroll owner. Compact
editable tables may keep ordinary `TableHeader` when sticky offsets would fight
the editing surface. A containing page or surface owns any local vertical scroll.

Collection and navigation mechanics follow the same ownership boundary. The
shared `Table` primitive contains horizontal overflow in its own scroll surface
and keeps the semantic table structure intact. Every production table declares
a closed `responsiveMode` ([UI Contracts](ui.md#layout-and-responsive-surface-contracts) owns the modes). Feature tables own which columns are visible
at compact widths and provide any alternate detail or action path.
`StickyTableHeader` makes header cells sticky but does not create a bounded
local vertical scroll owner; the page or containing scroll surface supplies the
sticky containing block. In `scroll` mode `table-container` is the explicit
horizontal scroll owner. Plain tables do not claim vertical scrolling. Page and
panel shells do not provide a competing
horizontal scroll surface; long values must wrap or be assigned to an
explicitly scrollable local surface.
The shared `TabsList` primitive keeps tabs on one horizontally scrollable row,
and selected tabs remain reachable through focus and selection changes. Feature
code owns tab vocabulary and content, not overflow or keyboard mechanics.

Workspace-specific surfaces such as chat own their own message-context sticky
headers, and modal/sheet/overlay primitives own viewport-fixed layering for
their portals. Feature code should not create ad hoc persistent positioning
unless it is behind a surface owner or carries a narrow, reasoned exemption.
The chat workspace layout also owns Composer-adjacent session notices. Such a
notice remains in normal layout immediately above the Composer; it does not
join viewport-floating status badges or message-header sticky ownership.
