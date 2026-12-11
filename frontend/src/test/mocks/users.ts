import type { useCreateUser, useDeleteUser, useResetUserPassword, useUpdateUser, useUsers } from "@/hooks/api/useUsers";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import {
  createMockMutationResult,
  createMockQueryError,
  createMockQueryLoading,
  createMockQuerySuccess,
} from "@/test/utils/test-utils";
import type {
  AdminUserResponse,
  CreateUserRequestWritable,
  HttpValidationError,
  UpdateUserRequest,
  UsersResponse,
} from "@/types/api/types.gen";
import type { UserId } from "@/types/semantic-types.gen";

/**
 * Mock user data
 */
type UsersResponseUser = UsersResponse["users"][number];

export const mockUser: UsersResponseUser = {
  id: buildUserId("user-uuid-1"),
  username: "testuser",
  email: "test@example.com",
  role: "user",
  is_active: true,
  created_at: "2024-01-01T00:00:00Z",
  expires_at: null,
};

export const mockAdminUser: UsersResponseUser = {
  id: buildUserId("user-uuid-2"),
  username: "admin",
  email: "admin@example.com",
  role: "admin",
  is_active: true,
  created_at: "2024-01-01T00:00:00Z",
  expires_at: null,
};

export const mockInactiveUser: UsersResponseUser = {
  id: buildUserId("user-uuid-3"),
  username: "inactive",
  email: "inactive@example.com",
  role: "user",
  is_active: false,
  created_at: "2024-01-01T00:00:00Z",
  expires_at: null,
};

/**
 * Mock users list response
 */
export const mockUsersResponse: UsersResponse = {
  users: [mockUser, mockAdminUser, mockInactiveUser],
  total: 3,
  page: 1,
  limit: 20,
  total_pages: 1,
};

/**
 * Mock for useUsers hook
 */
export const createMockUseUsers = (
  overrides: Partial<ReturnType<typeof useUsers>> = {},
): ReturnType<typeof useUsers> => {
  if (overrides.error) {
    const result: ReturnType<typeof useUsers> = createMockQueryError<UsersResponse | undefined, HttpValidationError>(
      overrides.error,
    );
    Object.assign(result, overrides);
    return result;
  }
  if (overrides.isLoading || overrides.isPending) {
    const result: ReturnType<typeof useUsers> = createMockQueryLoading<
      UsersResponse | undefined,
      HttpValidationError
    >();
    Object.assign(result, overrides);
    return result;
  }
  const result: ReturnType<typeof useUsers> = createMockQuerySuccess<UsersResponse | undefined, HttpValidationError>(
    mockUsersResponse,
  );
  Object.assign(result, overrides);
  return result;
};

/**
 * Base mutation hook mock defaults
 */
/**
 * Mock for useCreateUser hook
 */
export const createMockUseCreateUser = (
  overrides: Partial<ReturnType<typeof useCreateUser>> = {},
): ReturnType<typeof useCreateUser> =>
  createMockMutationResult<AdminUserResponse | undefined, HttpValidationError, CreateUserRequestWritable>(overrides);

/**
 * Mock for useUpdateUser hook
 */
export const createMockUseUpdateUser = (
  overrides: Partial<ReturnType<typeof useUpdateUser>> = {},
): ReturnType<typeof useUpdateUser> =>
  createMockMutationResult<AdminUserResponse | undefined, HttpValidationError, { id: UserId } & UpdateUserRequest>(
    overrides,
  );

/**
 * Mock for useDeleteUser hook
 */
export const createMockUseDeleteUser = (
  overrides: Partial<ReturnType<typeof useDeleteUser>> = {},
): ReturnType<typeof useDeleteUser> => createMockMutationResult<void, HttpValidationError, UserId>(overrides);

/**
 * Mock for useResetUserPassword hook
 */
export const createMockUseResetUserPassword = (
  overrides: Partial<ReturnType<typeof useResetUserPassword>> = {},
): ReturnType<typeof useResetUserPassword> =>
  createMockMutationResult<void, HttpValidationError, { id: UserId; password: string }>(overrides);

/**
 * Mock error responses
 */
export const mockDuplicateEmailError = {
  detail: "Email address already exists",
  status: 422,
};

export const mockValidationError = {
  detail: "Username is required",
  status: 422,
};
