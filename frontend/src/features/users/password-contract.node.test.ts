import { describe, expect, it } from "vitest";
import { zChangePasswordRequest, zCreateUserRequestWritable, zResetUserPasswordRequest } from "@/types/api/zod.gen";

const passwordCases = [
  { password: "Aa1!aaaa", valid: true },
  { password: "Abcdef1!x", valid: true },
  { password: " Aa1!aaa", valid: true },
  { password: "\u00c4bcdef1!", valid: false },
  { password: "Abcdef\u0661!", valid: false },
  { password: "Abcdef1\uFF01", valid: false },
  { password: "Abc\ndef1!", valid: false },
] as const;

describe("password contract", () => {
  it.each(passwordCases)(
    "applies the printable ASCII contract to generated writable schemas: $password",
    ({ password, valid }) => {
      const results = [
        zCreateUserRequestWritable.safeParse({ username: "testuser", password, role: "user" }),
        zResetUserPasswordRequest.safeParse({ password }),
        zChangePasswordRequest.safeParse({ current_password: "old", new_password: password }),
      ];

      expect(results.every((result) => result.success)).toBe(valid);
    },
  );
});
