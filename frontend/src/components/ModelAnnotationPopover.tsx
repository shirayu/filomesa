import { type ComponentType, createContext, type ReactNode, useContext } from "react";
import type { ModelAnnotationPopoverProps } from "@/types/modelAnnotation";

const ModelAnnotationPopoverContext = createContext<ComponentType<ModelAnnotationPopoverProps> | null>(null);

export const ModelAnnotationPopoverProvider = ({
  component,
  children,
}: {
  component: ComponentType<ModelAnnotationPopoverProps>;
  children: ReactNode;
}) => <ModelAnnotationPopoverContext.Provider value={component}>{children}</ModelAnnotationPopoverContext.Provider>;

export const ModelAnnotationPopover = (props: ModelAnnotationPopoverProps) => {
  const Component = useContext(ModelAnnotationPopoverContext);
  if (!Component) throw new Error("Model annotation UI is unavailable outside application composition");
  // biome-ignore lint/nursery/useReactCompiler: the component is injected once by application composition and keeps its identity
  return <Component {...props} />;
};
