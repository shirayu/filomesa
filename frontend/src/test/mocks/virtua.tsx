import type { ReactNode } from "react";

type RenderItem = (item: unknown, index: number) => ReactNode;

interface VListProps {
  children?: ReactNode | RenderItem;
  data?: readonly unknown[];
  [key: string]: unknown;
}

export const VList = ({ children, data, ...props }: VListProps) => (
  <div {...props}>{typeof children === "function" ? data?.map(children) : children}</div>
);
