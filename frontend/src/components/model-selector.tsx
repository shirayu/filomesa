import { type ComponentType, createContext, type ReactNode, useContext } from "react";
import type { ModelSelectorStateInput, ModelSelectorStateResult, ModelSelectProps } from "@/types/modelSelector";

export interface ModelSelectorPort {
  ModelSelect: ComponentType<ModelSelectProps>;
  useModelSelectorState: (input: ModelSelectorStateInput) => ModelSelectorStateResult;
}

const ModelSelectorPortContext = createContext<ModelSelectorPort | null>(null);
export type ModelLibraryLinkRenderer = (onNavigate: () => void, label: string) => ReactNode;
const ModelLibraryLinkContext = createContext<ModelLibraryLinkRenderer | null>(null);

export const ModelLibraryLinkProvider = ({
  value,
  children,
}: {
  value: ModelLibraryLinkRenderer;
  children: ReactNode;
}) => <ModelLibraryLinkContext.Provider value={value}>{children}</ModelLibraryLinkContext.Provider>;

export const useModelLibraryLinkRenderer = () => useContext(ModelLibraryLinkContext);

export const ModelSelectorPortProvider = ({ value, children }: { value: ModelSelectorPort; children: ReactNode }) => (
  <ModelSelectorPortContext.Provider value={value}>{children}</ModelSelectorPortContext.Provider>
);

const useModelSelectorPort = (): ModelSelectorPort => {
  const port = useContext(ModelSelectorPortContext);
  if (!port) throw new Error("Model selector is unavailable outside application composition");
  return port;
};

export const ModelSelect = (props: ModelSelectProps) => {
  const Component = useModelSelectorPort().ModelSelect;
  return <Component {...props} />;
};

export const useModelSelectorState = (input: ModelSelectorStateInput): ModelSelectorStateResult =>
  // biome-ignore lint/nursery/useReactCompiler: hooks are injected through the composition port and stay the same for its lifetime
  useModelSelectorPort().useModelSelectorState(input);
