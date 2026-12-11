import type { ChatErrorCode } from "@/types/api/contracts.gen";
import { ClientDetailedError } from "@/types/errors";

export class ChatImportError extends ClientDetailedError {
  constructor(message: string, code: ChatErrorCode) {
    super(code, message);
    this.name = "ChatImportError";
  }
}
