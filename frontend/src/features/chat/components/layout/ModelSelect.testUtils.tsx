import type * as React from "react";
import type { ModelResponse } from "@/types/api/types.gen";
import type { WireModelId } from "@/types/semantic-types.gen";

export const popoverMocks = {
  Popover: ({ children }: { children: React.ReactNode }) => <div data-testid="popover-root">{children}</div>,
  PopoverTrigger: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  PopoverContent: ({
    children,
    className,
    style,
  }: {
    children: React.ReactNode;
    className?: string;
    style?: React.CSSProperties;
  }) => (
    <div data-testid="popover-content" className={className} style={style}>
      {children}
    </div>
  ),
};

export const modelAnnotationPopoverMocks = {
  ModelAnnotationPopover: ({ children }: { children: React.ReactNode }) => <>{children}</>,
};

type MockVListProps = {
  children?: React.ReactNode | ((item: unknown, index: number) => React.ReactNode);
  data?: readonly unknown[];
  className?: string;
  "data-testid"?: string;
  onKeyDown?: React.KeyboardEventHandler<HTMLDivElement>;
};

export const virtualListMocks = {
  VList: ({ children, data, ...props }: MockVListProps) => {
    const renderedChildren = typeof children === "function" ? data?.map(children) : children;
    return <div {...props}>{renderedChildren}</div>;
  },
};

export const modelSelectItemMocks = {
  ModelSelectItem: ({
    modelInfo,
    annotationControl,
    onSelect,
    onToggleFavorite,
    t,
  }: {
    modelInfo: { model: ModelResponse; modelPref?: { favorite?: boolean } | null; capabilities?: string[] };
    annotationControl?: React.ReactNode;
    onSelect?: (modelId: WireModelId) => void;
    onToggleFavorite?: (favorite: boolean) => Promise<void> | void;
    t: (key: string) => string;
  }) => (
    <div>
      {onToggleFavorite ? (
        <div data-testid="model-select-favorite-slot">
          <button
            type="button"
            aria-label={t("chat.models.favoriteAdd")}
            onClick={() => void onToggleFavorite(!modelInfo.modelPref?.favorite)}
          />
        </div>
      ) : null}
      <button type="button" onClick={() => onSelect?.(modelInfo.model.id)}>
        {modelInfo.model.id}
        {modelInfo.capabilities?.map((capability) => (
          <span key={capability}>{`chat.models.capability.${capability}`}</span>
        ))}
      </button>
      {annotationControl}
    </div>
  ),
};
