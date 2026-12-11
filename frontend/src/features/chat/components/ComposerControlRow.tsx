import type { ReactNode } from "react";

export type ComposerControlRowProps = {
  label: ReactNode;
  control: ReactNode;
  actions: ReactNode;
  "data-testid"?: string;
};

export const ComposerControlRow = ({
  label,
  control,
  actions,
  "data-testid": testSelector,
}: ComposerControlRowProps) => (
  <div
    className="grid min-w-0 grid-cols-[minmax(0,1fr)_6rem_auto] items-center gap-2 py-1.5"
    data-testid={testSelector}
  >
    <div className="min-w-0">{label}</div>
    {control}
    <div className="flex items-center gap-2">{actions}</div>
  </div>
);
