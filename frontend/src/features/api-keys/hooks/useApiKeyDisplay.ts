import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { copyToClipboard } from "@/utils/clipboard";

interface UseApiKeyDisplayReturn {
  showApiKey: boolean;
  setShowApiKey: (show: boolean) => void;
  toggleApiKeyVisibility: () => void;
  copyApiKey: (apiKey: string) => Promise<void>;
}

export const useApiKeyDisplay = (): UseApiKeyDisplayReturn => {
  const { t } = useTranslation();
  const [showApiKey, setShowApiKey] = useState(false);
  const { handleSuccess, handleError } = useApiErrorHandler("auth");

  const toggleApiKeyVisibility = () => {
    setShowApiKey(!showApiKey);
  };

  const copyApiKey = async (apiKey: string) => {
    try {
      await copyToClipboard(apiKey);
      handleSuccess(t("apiKeys.messages.copied"));
    } catch (error) {
      handleError(error, "Failed to copy API key");
    }
  };

  return {
    showApiKey,
    setShowApiKey,
    toggleApiKeyVisibility,
    copyApiKey,
  };
};
