import { describe, expect, it } from "vitest";
import { ROUTES } from "@/constants/routes.gen";
import { parseWorkflowId } from "@/types/semantic-types.gen";
import { toWorkflowMini62Id } from "@/utils/workflowMini62Id";
import { buildChatUrl, getSortedChatSearchParams } from "./chatUrl";

describe("chatUrl helpers", () => {
  const workflowUuid = "00000000-0000-4000-8000-000000000001";
  const workflowMini62Id = toWorkflowMini62Id(parseWorkflowId(workflowUuid));

  describe("getSortedChatSearchParams", () => {
    it("sorts known keys deterministically", () => {
      const params = getSortedChatSearchParams({
        model: "model-a",
        temp: true,
      });

      expect(params.toString()).toBe("model=model-a&temp=true");
    });
  });

  describe("buildChatUrl", () => {
    it("returns base path when params are omitted", () => {
      expect(buildChatUrl()).toBe(ROUTES.CHAT);
    });

    it("builds URL with model and temp only", () => {
      const url = buildChatUrl({ temp: true, model: "gpt-4" });
      expect(url).toBe(`${ROUTES.CHAT}?model=gpt-4&temp=true`);
    });

    it("builds URL with workflow", () => {
      const url = buildChatUrl({ model: "gpt-4", workflow: workflowUuid });
      expect(url).toBe(`${ROUTES.CHAT}?model=gpt-4&workflow=${workflowMini62Id}`);
    });

    it("builds URL with a session-scoped base path and messageId", () => {
      const url = buildChatUrl({ basePath: `${ROUTES.CHAT}/session-a`, messageId: "message-a" });
      expect(url).toBe(`${ROUTES.CHAT}/session-a?messageId=message-a`);
    });
  });
});
