export type AttachmentFilenameVisibility = "hover" | "always" | "hidden";
export type AttachmentFilenamePlacement = "below" | "flow" | "overlay" | "thumbnail";

export const attachmentFilenameClassName = (
  visibility: Exclude<AttachmentFilenameVisibility, "hidden">,
  placement: AttachmentFilenamePlacement = "below",
): string => {
  const visibilityClassName =
    visibility === "always"
      ? ""
      : "opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100";

  if (placement === "flow") {
    return `block w-fit max-w-[min(20rem,calc(100vw-2rem))] break-all bg-background px-2 py-1 text-xs font-medium ${visibilityClassName}`;
  }

  if (placement === "thumbnail") {
    return `block w-24 max-w-24 break-all bg-background px-2 py-1 text-xs font-medium ${visibilityClassName}`;
  }

  if (placement === "overlay") {
    return `pointer-events-none absolute bottom-0 left-0 z-10 w-fit max-w-full break-all bg-black/65 px-2 py-1 text-xs font-medium text-white ${visibilityClassName}`;
  }

  return `pointer-events-none absolute left-0 top-full z-20 w-full break-all bg-background px-2 py-1 text-xs font-medium ${visibilityClassName}`;
};
