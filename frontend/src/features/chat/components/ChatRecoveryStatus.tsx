import { useTranslation } from "react-i18next";
import type { RecoveryPresentationSnapshot } from "@/features/chat/sessions/runtimeReconciliationFacade";

export interface ChatRecoveryStatusProps {
  readonly snapshot: RecoveryPresentationSnapshot;
}

export const ChatRecoveryStatus = ({ snapshot }: ChatRecoveryStatusProps) => {
  const { t } = useTranslation();
  return (
    <div data-recovery-phase={snapshot.phase} className="px-2 pb-2 text-sm text-muted-foreground md:px-3">
      <span>{t("chat.remoteChange.canonicalUpdateRequired")}</span>{" "}
      <span>
        {snapshot.phase === "stalled"
          ? t("chat.remoteChange.recoveryStalled")
          : t("chat.remoteChange.recoveryInProgress")}
      </span>
    </div>
  );
};
