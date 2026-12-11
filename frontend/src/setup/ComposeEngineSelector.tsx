import { createContext, type ReactNode, useContext, useState } from "react";
import { useTranslation } from "react-i18next";

export type ComposeEngine = "docker" | "podman";

interface ComposeEngineContextValue {
  engine: ComposeEngine;
  setEngine: (engine: ComposeEngine) => void;
}

const ComposeEngineContext = createContext<ComposeEngineContextValue | null>(null);

export function ComposeEngineProvider({ children }: { children: ReactNode }) {
  const [engine, setEngine] = useState<ComposeEngine>("docker");
  return <ComposeEngineContext.Provider value={{ engine, setEngine }}>{children}</ComposeEngineContext.Provider>;
}

export function useComposeEngine(): ComposeEngineContextValue {
  const context = useContext(ComposeEngineContext);
  if (!context) throw new Error("ComposeEngineSelector requires ComposeEngineProvider");
  return context;
}

export function formatComposeCommand(command: string, engine: ComposeEngine): string {
  if (engine === "docker" || !command.startsWith("docker compose")) return command;
  return `podman compose${command.slice("docker compose".length)}`;
}

export function ComposeEngineSelector() {
  const { t } = useTranslation();
  const { engine, setEngine } = useComposeEngine();
  const engineLabels: Record<ComposeEngine, string> = {
    docker: t("setup.engine.docker"),
    podman: t("setup.engine.podman"),
  };

  return (
    <fieldset className="space-y-2">
      <legend className="font-medium">{t("setup.engine.label")}</legend>
      <div className="grid grid-cols-2 gap-2">
        {(["docker", "podman"] as const).map((engineOption) => (
          <button
            key={engineOption}
            type="button"
            aria-pressed={engine === engineOption}
            className={`flex min-h-11 min-w-0 items-center justify-center rounded-md border border-border px-3 py-2 text-center text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring ${
              engine === engineOption
                ? "border-primary bg-primary/10 text-foreground ring-1 ring-primary/30"
                : "border-border bg-background text-muted-foreground hover:bg-accent hover:text-accent-foreground"
            }`}
            onClick={() => setEngine(engineOption)}
          >
            {engineLabels[engineOption]}
          </button>
        ))}
      </div>
    </fieldset>
  );
}
