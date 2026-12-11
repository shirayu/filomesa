import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import { createTestConfigCapture } from "@/test/utils/test-utils";
import type { CreateUserRequestWritable, UpdateUserRequest, UsersResponse } from "@/types/api/types.gen";
import type { UserId } from "@/types/semantic-types.gen";
import { useCreateUser, useDeleteUser, useResetUserPassword, useUpdateUser, useUsers } from "./useUsers";

const mockUseApiQuery = vi.fn();
const mockUseApiMutation = vi.fn();

vi.mock("@/hooks/api/useApiQuery", () => ({
  useApiQuery: (config: unknown) => mockUseApiQuery(config),
}));

vi.mock("@/hooks/api/useApiMutation", () => ({
  useApiMutation: (config: unknown) => mockUseApiMutation(config),
}));

const mockListUsers = vi.fn();
const mockCreateUser = vi.fn();
const mockUpdateUser = vi.fn();
const mockDeleteUser = vi.fn();
const mockResetUserPassword = vi.fn();

vi.mock("@/types/api/sdk.gen", () => ({
  listUsersApiAdminUsersGet: (...args: unknown[]) => mockListUsers(...args),
  createUserApiAdminUsersPost: (...args: unknown[]) => mockCreateUser(...args),
  updateUserApiAdminUsersUserIdPut: (...args: unknown[]) => mockUpdateUser(...args),
  deleteUserApiAdminUsersUserIdDelete: (...args: unknown[]) => mockDeleteUser(...args),
  resetUserPasswordApiAdminUsersUserIdPasswordPut: (...args: unknown[]) => mockResetUserPassword(...args),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: { name: "api-client" },
}));

describe("useUsers", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("configures list users query", async () => {
    const response: UsersResponse = { users: [], total: 0, page: 1, limit: 20, total_pages: 0 };
    mockListUsers.mockResolvedValue({ data: response });
    const configCapture = createTestConfigCapture<{
      queryKey: unknown;
      queryFn: () => Promise<UsersResponse>;
    }>();
    mockUseApiQuery.mockImplementation(configCapture.capture);

    renderHook(() => useUsers({ page: 2, limit: 10 }));
    const config = configCapture.get();

    expect(mockUseApiQuery).toHaveBeenCalledWith(
      expect.objectContaining({ queryKey: [CACHE_KEYS.USERS, 2, 10], queryFn: expect.any(Function) }),
    );
    await expect(config.queryFn()).resolves.toEqual(response);
    expect(mockListUsers).toHaveBeenCalledWith({
      client: { name: "api-client" },
      query: { page: 2, limit: 10 },
    });
  });

  it("configures create user mutation", async () => {
    const configCapture = createTestConfigCapture<{
      mutationFn: (data: CreateUserRequestWritable) => Promise<{ id: string }>;
      successMessage: string;
    }>();
    mockUseApiMutation.mockImplementation(configCapture.capture);
    const payload: CreateUserRequestWritable = {
      username: "new",
      email: "new@example.com",
      password: "secret",
      role: "user",
    };
    mockCreateUser.mockResolvedValue({ data: { id: "user-1" } });

    renderHook(() => useCreateUser());
    const config = configCapture.get();

    expect(mockUseApiMutation).toHaveBeenCalledWith(
      expect.objectContaining({
        mutationFn: expect.any(Function),
        successMessage: "User created successfully",
        failurePolicy: {
          kind: "report",
          source: "settings",
          operationMessage: "Failed to create user",
          dedupeScope: "user-create",
        },
      }),
    );
    await expect(config.mutationFn(payload)).resolves.toEqual({ id: "user-1" });
    expect(mockCreateUser).toHaveBeenCalledWith({
      client: { name: "api-client" },
      body: payload,
    });
  });

  it("configures update user mutation", async () => {
    const configCapture = createTestConfigCapture<{
      mutationFn: (data: { id: UserId } & UpdateUserRequest) => Promise<{ id: string }>;
      successMessage: string;
    }>();
    mockUseApiMutation.mockImplementation(configCapture.capture);
    const payload: UpdateUserRequest = { username: "updated" };
    const userId = buildUserId();
    mockUpdateUser.mockResolvedValue({ data: { id: "user-1" } });

    renderHook(() => useUpdateUser());
    const config = configCapture.get();

    expect(mockUseApiMutation).toHaveBeenCalledWith(
      expect.objectContaining({
        mutationFn: expect.any(Function),
        successMessage: "User updated successfully",
        failurePolicy: {
          kind: "report",
          source: "settings",
          operationMessage: "Failed to update user",
          dedupeScope: "user-update",
        },
      }),
    );
    await expect(config.mutationFn({ id: userId, ...payload })).resolves.toEqual({ id: "user-1" });
    expect(mockUpdateUser).toHaveBeenCalledWith({
      client: { name: "api-client" },
      path: { user_id: userId },
      body: payload,
    });
  });

  it("configures delete user mutation", async () => {
    const configCapture = createTestConfigCapture<{
      mutationFn: (id: UserId) => Promise<void>;
      successMessage: string;
    }>();
    mockUseApiMutation.mockImplementation(configCapture.capture);
    const userId = buildUserId();
    mockDeleteUser.mockResolvedValue({});

    renderHook(() => useDeleteUser());
    const config = configCapture.get();

    expect(mockUseApiMutation).toHaveBeenCalledWith(
      expect.objectContaining({
        mutationFn: expect.any(Function),
        successMessage: "User deleted successfully",
        failurePolicy: {
          kind: "report",
          source: "settings",
          operationMessage: "Failed to delete user",
          dedupeScope: "user-delete",
        },
      }),
    );
    await expect(config.mutationFn(userId)).resolves.toBeUndefined();
    expect(mockDeleteUser).toHaveBeenCalledWith({
      client: { name: "api-client" },
      path: { user_id: userId },
    });
  });

  it("configures reset user password mutation", async () => {
    const configCapture = createTestConfigCapture<{
      mutationFn: (data: { id: UserId; password: string }) => Promise<void>;
      successMessage: string;
      authRecoveryPolicy: { mode: "disabled" };
    }>();
    mockUseApiMutation.mockImplementation(configCapture.capture);
    const userId = buildUserId();
    mockResetUserPassword.mockResolvedValue({ data: undefined });

    renderHook(() => useResetUserPassword());
    const config = configCapture.get();

    expect(mockUseApiMutation).toHaveBeenCalledWith(
      expect.objectContaining({
        mutationFn: expect.any(Function),
        successMessage: "User password reset successfully",
        authRecoveryPolicy: { mode: "disabled" },
        failurePolicy: {
          kind: "report",
          source: "settings",
          operationMessage: "Failed to reset user password",
          dedupeScope: "user-password-reset",
        },
      }),
    );
    await expect(config.mutationFn({ id: userId, password: "NewSecurePass123!" })).resolves.toBeUndefined();
    expect(mockResetUserPassword).toHaveBeenCalledWith({
      client: { name: "api-client" },
      path: { user_id: userId },
      body: { password: "NewSecurePass123!" },
    });
  });
});
