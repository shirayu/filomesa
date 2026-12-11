import { Badge } from "@/components/ui/badge";

type UserExpirationCellProps = {
  expiresAt: string | null;
  formatDisplay: (dateString: string) => string;
  neverLabel: string;
  expiredLabel: string;
};

export const UserExpirationCell = ({ expiresAt, formatDisplay, neverLabel, expiredLabel }: UserExpirationCellProps) => {
  if (!expiresAt) {
    return <>{neverLabel}</>;
  }

  const expired = new Date(expiresAt) <= new Date();
  return (
    <div className="space-y-1">
      <div>{formatDisplay(expiresAt)}</div>
      {expired ? <Badge variant="destructive">{expiredLabel}</Badge> : null}
    </div>
  );
};
