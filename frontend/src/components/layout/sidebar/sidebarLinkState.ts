export const getSidebarLinkState = (active: boolean) => ({
  activeClassName: active ? "bg-primary text-primary-foreground" : undefined,
  ariaCurrent: active ? ("page" as const) : undefined,
});
