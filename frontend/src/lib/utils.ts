import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

// Shared look for text-entry controls (Input, Textarea, AutoExpandingTextarea):
// border/background/placeholder/disabled/focus treatment stays in one place
// so a focus-style change doesn't need to be repeated per component.
export const textFieldClassName =
  "rounded-md border border-input bg-background text-base placeholder:text-muted-foreground focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-50";
