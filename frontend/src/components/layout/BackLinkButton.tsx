import { ArrowLeft } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { NAVIGATION_LAYOUT } from "./layout-tokens";

type BackLinkButtonProps = {
  to: string;
  children: ReactNode;
};

export function BackLinkButton({ to, children }: BackLinkButtonProps) {
  return (
    <Button asChild variant="ghost" size="sm" className={NAVIGATION_LAYOUT.backLink}>
      <Link to={to}>
        <ArrowLeft className="h-4 w-4" />
        {children}
      </Link>
    </Button>
  );
}
