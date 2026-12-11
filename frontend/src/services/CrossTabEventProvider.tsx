import { type ReactNode, useLayoutEffect, useRef } from "react";
import { registerCrossTabEventService } from "./crossTabEventBus";
import type { CrossTabEventService } from "./crossTabEvents";
import { createCrossTabEventService } from "./crossTabEvents";

export const CrossTabEventProvider = ({ children }: { children: ReactNode }) => {
  const serviceRef = useRef<CrossTabEventService | null>(null);

  useLayoutEffect(() => {
    const service = createCrossTabEventService();
    serviceRef.current = service;
    const unregister = registerCrossTabEventService(service);
    return () => {
      unregister();
      service.close();
      if (serviceRef.current === service) {
        serviceRef.current = null;
      }
    };
  }, []);

  return children;
};
