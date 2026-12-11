import { createElement, type ReactNode } from "react";
import { useAuth } from "@/hooks/auth/useAuth";
import { ModelControlProvider } from "./useModelControl";
import { RunningModelsProvider } from "./useRunningModels";

// App-global model lease/runtime owner (the runtime lease contract's
// frontend_lifecycle: app-start acquires only for the current runtime owner). Gated on
// authentication so an unauthenticated tab does not poll leases or the running-models stream.
export const ModelRuntimeProvider = ({ children }: { children: ReactNode }) => {
  const { isAuthenticated } = useAuth();

  if (!isAuthenticated) {
    return children;
  }

  return createElement(RunningModelsProvider, null, createElement(ModelControlProvider, null, children));
};
