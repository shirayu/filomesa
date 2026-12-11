import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import type { ReactNode } from "react";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter } from "react-router";
import { CACHE_KEYS } from "@/constants/cache";
import { AuthProvider } from "@/hooks/auth/useAuth";
import i18n from "@/lib/i18n";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import type { UserResponse } from "@/types/api/types.gen";
import { type DurationMilliseconds, trustedDurationMilliseconds } from "@/types/semantic-types.gen";
import { ProtectedRoute } from "./ProtectedRoute";

export const createUser = (): UserResponse => ({
  id: buildUserId("test-user-id"),
  username: "test",
  email: "test@example.com",
  role: "user",
  is_active: true,
  session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
});

export const AUTH_OVERLAY_TEST_TIMEOUT_MS: DurationMilliseconds = trustedDurationMilliseconds(5000);
export const AUTH_OVERLAY_TEST_CASE_TIMEOUT_MS: DurationMilliseconds = trustedDurationMilliseconds(10_000);

export const renderProtectedAuthTree = () => {
  const user = createUser();
  const queryClient = new QueryClient({
    defaultOptions: {
      mutations: { retry: false },
      queries: { retry: false },
    },
  });
  queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);

  // biome-ignore lint/correctness/noComponentHookFactories: This component is scoped to one test fixture.
  const Wrapper = ({ children }: { children: ReactNode }) => (
    <I18nextProvider i18n={i18n}>
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/dashboard"]}>{children}</MemoryRouter>
      </QueryClientProvider>
    </I18nextProvider>
  );

  return {
    queryClient,
    ...render(
      <AuthProvider>
        <ProtectedRoute>
          <div>Protected Content</div>
        </ProtectedRoute>
      </AuthProvider>,
      { wrapper: Wrapper },
    ),
  };
};
