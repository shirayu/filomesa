import { Toaster as Sonner } from "sonner";
import { MAX_VISIBLE_TOASTS } from "@/constants/ui";

type ToasterProps = React.ComponentProps<typeof Sonner>;

/**
 * richColors is intentionally disabled: sonner's built-in palette doesn't share the
 * --success/--warning/--info/--destructive design tokens used by NotificationCenterItem and
 * filter buttons, so toast/history colors would drift apart. classNames.success/info/warning/error
 * below apply the same tokens instead, keeping toast and notification center colors in sync.
 */
const Toaster = ({ ...props }: ToasterProps) => {
  return (
    <Sonner
      theme="light"
      className="toaster group"
      closeButton
      expand
      visibleToasts={MAX_VISIBLE_TOASTS}
      position="bottom-right"
      toastOptions={{
        classNames: {
          toast:
            "group toast group-[.toaster]:bg-background group-[.toaster]:text-foreground group-[.toaster]:border-border/60 group-[.toaster]:shadow-lg",
          description: "group-[.toast]:text-muted-foreground",
          actionButton: "group-[.toast]:bg-primary group-[.toast]:text-primary-foreground",
          cancelButton: "group-[.toast]:bg-muted group-[.toast]:text-muted-foreground",
          closeButton:
            "group-[.toast]:bg-background group-[.toast]:text-muted-foreground group-[.toast]:border-border hover:group-[.toast]:bg-accent",
          success:
            "group-[.toaster]:bg-success group-[.toaster]:text-success-foreground group-[.toaster]:border-success-foreground/30",
          info: "group-[.toaster]:bg-info group-[.toaster]:text-info-foreground group-[.toaster]:border-info-foreground/30",
          warning:
            "group-[.toaster]:bg-warning group-[.toaster]:text-warning-foreground group-[.toaster]:border-warning-foreground/30",
          error:
            "group-[.toaster]:bg-destructive group-[.toaster]:text-destructive-foreground group-[.toaster]:border-destructive-foreground/30",
        },
      }}
      {...props}
    />
  );
};

export { Toaster };
