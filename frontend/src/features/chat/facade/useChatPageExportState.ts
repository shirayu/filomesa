import { useChatExport } from "@/features/chat/import-export/useChatExport";

export const useChatPageExportState = () => {
  const {
    exportFormat,
    exportScope,
    includeMedia,
    handleFormatChange,
    handleScopeChange,
    handleIncludeMediaChange,
    exportChat,
    isExporting,
  } = useChatExport();

  return {
    exportFormat,
    exportScope,
    includeMedia,
    handleFormatChange,
    handleScopeChange,
    handleIncludeMediaChange,
    exportChat,
    isExporting,
  };
};
