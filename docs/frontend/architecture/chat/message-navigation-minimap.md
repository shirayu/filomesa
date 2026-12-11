# Message Navigation Minimap

This document owns the scrollbar-gutter minimap's visible-range snapshot and
scroll-ownership contract, split out of [Runtime UI](./runtime-ui.md) as its
own change boundary.

## Visible-Range Tracking

`MessageListViewport` owns a range tracker (`useVisibleMessageRange`) that
reads every VList `onScroll` notification before `useMessageScroll`'s own
follow/pause handling runs, so an unmeasured or non-scrollable viewport never
suppresses the tracker's measurement. The tracker only reads VList geometry
(`scrollOffset`, `viewportSize`, `findItemIndex`, `getItemOffset`) and never
scrolls it; the VList remains the message list's sole scroll owner.

## Open-Time Snapshot

`MessageListMinimap` starts tracking the range as soon as any open path
(click, pointer hover, keyboard focus, or the underlying Radix
`onOpenChange`) reaches the open state, including a measurement that only
arrives after the popover has already opened. While the popover stays open,
it keeps following the latest tracked range: scrolling the main viewport
updates the row highlight live. Closing discards the snapshot, and the next
open starts following from whatever range is current at that time.

If the snapshot's start or end message is no longer present in the current
outline (for example after a branch or session change), the minimap shows no
highlight and performs no auto-scroll until the followed range's endpoints
are present again, rather than guessing a different range.

## Scrollbar Hover And Ownership

On desktop, entering the main message scrollbar opens the navigation popover
immediately. The minimap's aligned anchor is pointer-transparent so native
scrollbar dragging remains owned by the VList. Hover detection uses the current
scroll-owner geometry and pointer coordinates, and re-evaluates after viewport
or scroll-owner resize. The popover remains interactive when the pointer moves
from the scrollbar into its portal content; keyboard focus remains an
independent open path.

## Row Highlight

Each outline row exposes its overlap with the snapshot as a coverage value in
`0..1`, rendered as a left-edge indicator bar independent of the row's
role-based background and of the existing `activeMessageId` branch-selection
state. The range tracker reports the snapshot's start and end row's actual
pixel overlap with the main viewport (`startCoverage`/`endCoverage`, each in
`(0, 1]`), so a row that is only partially inside the viewport at the range's
edge gets a proportionally lower coverage instead of the full value. Every
row strictly between the start and end row is fully covered by definition and
always reports `1`.

Every time the followed range's leading row changes (including the first
value observed after open), the popover scrolls that row into view within
its own scroll container via a bounded, cancellable retry, independent of
the main list. Auto-scroll always takes priority: it fires regardless of
whether the user is mid-scroll inside the popover's own list.

## Edge Jump

The popover title row carries a "jump to top" and a "jump to bottom" icon
button, so both stay reachable however long the outline is. Below the desktop
breakpoint, where the minimap is not shown, `MessageListEdgeJumpButtons`
offers the same two jumps as floating buttons.

`MessageListMinimap` and `MessageListEdgeJumpButtons` only request a jump;
the VList owner in `MessageList` performs the scroll. The jump is
programmatic navigation: it does not depend on auto-follow state, it
discards the relative-navigation cursor, and mobile button touches never
count as user-scroll evidence. The buttons are always available and do not
depend on the visible range.
