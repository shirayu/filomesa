import { useTranslation } from "react-i18next";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import type { UserId } from "@/types/semantic-types.gen";
import { copyToClipboard } from "@/utils/clipboard";

const USER_ID_PREVIEW_LENGTH = 8;

interface UserIdCopyButtonProps {
  id: UserId;
}

export const UserIdCopyButton = ({ id }: UserIdCopyButtonProps) => {
  const { t } = useTranslation();
  const { handleError } = useApiErrorHandler("settings");

  const handleCopy = async () => {
    try {
      // lint: closed-contract-boundary-exempt - clipboard API only accepts plain text
      await copyToClipboard(id);
    } catch (error) {
      handleError(error, "Failed to copy user ID");
    }
  };

  return (
    <button
      type="button"
      className="font-mono"
      title={id}
      aria-label={t("users.id.copy", { id })}
      data-testid="user-id-copy"
      onClick={() => void handleCopy()}
    >
      {`${id.slice(0, USER_ID_PREVIEW_LENGTH)}…`}
    </button>
  );
};
