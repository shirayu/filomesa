import type { ImportedChatPortableDocument } from "@/features/chat/import-export/chatImportParser";
import { buildSessionId, buildSessionRevision, buildUserId } from "@/test/utils/semantic-type-builders";
import type { ExportFormatVersion } from "@/types/api/types.gen";

const TEST_EXPORT_FORMAT_VERSION: ExportFormatVersion = "2.0";

export const mockChatComposerImportData: ImportedChatPortableDocument = {
  export_info: { format_version: TEST_EXPORT_FORMAT_VERSION, exported_at: "2026-01-01T00:00:00Z" },
  session: {
    id: buildSessionId("import-session"),
    title: "Imported",
    user_id: buildUserId("import-user"),
    created_at: "2026-01-01T00:00:00Z",
    last_activity: "2026-01-01T00:00:00Z",
    revision: buildSessionRevision(1),
  },
  messages: [],
  workflow_execution_history: { entries: [], next_cursor: null },
};
