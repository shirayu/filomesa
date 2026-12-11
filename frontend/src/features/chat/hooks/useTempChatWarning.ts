import { useCallback, useEffect, useRef } from "react";
import { useNavigationLeaveGuard } from "@/hooks/useNavigationLeaveGuard";
import { useTempChatReset } from "@/hooks/useTempChatReset";

export const useTempChatWarning = (enabled: boolean) => {
  // Suppress unload checks after a reset until the guard re-enables for
  // newly-typed content. The warning then protects that new content again.
  const suppressUnloadUntilReenabledRef = useRef(false);
  const { registerResetHandler } = useTempChatReset();

  useEffect(
    () =>
      registerResetHandler(() => {
        suppressUnloadUntilReenabledRef.current = true;
      }),
    [registerResetHandler],
  );

  useEffect(() => {
    if (enabled) {
      suppressUnloadUntilReenabledRef.current = false;
    }
  }, [enabled]);

  const shouldBlockBeforeUnload = useCallback(() => !suppressUnloadUntilReenabledRef.current, []);

  useNavigationLeaveGuard({
    enabled,
    beforeUnload: true,
    interceptLinks: false,
    interceptHistory: false,
    shouldBlockBeforeUnload,
  });
};
