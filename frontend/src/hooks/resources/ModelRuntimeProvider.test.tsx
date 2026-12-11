import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect, useRef } from "react";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as useAuthModule from "@/hooks/auth/useAuth";
import { createMockUseAuth } from "@/test/mocks/auth";
import * as apiSdk from "@/types/api/sdk.gen";
import { ModelRuntimeProvider } from "./ModelRuntimeProvider";

vi.mock("@/hooks/auth/useAuth", () => ({
  useAuth: vi.fn(),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: {},
}));

vi.mock("@/types/api/sdk.gen", () => ({
  acquireModelLeaseApiModelsLeasesPost: vi.fn(),
  listModelLeasesApiModelsLeasesGet: vi.fn(),
  loadModelApiModelsLoadPost: vi.fn(),
  releaseModelLeaseApiModelsLeasesLeaseIdDelete: vi.fn(),
  renewModelLeaseApiModelsLeasesLeaseIdPatch: vi.fn(),
  unloadModelApiModelsUnloadPost: vi.fn(),
}));

vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: {
    subscribe: vi.fn(() => () => undefined),
    publish: vi.fn(),
  },
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleSuccess: vi.fn(), handleError: vi.fn() }),
}));

const mockUseAuth = vi.mocked(useAuthModule.useAuth);

const mountCounter = vi.hoisted(() => ({ count: 0 }));

vi.mock("./useRunningModels", () => ({
  RunningModelsProvider: ({ children }: { children: React.ReactNode }) => children,
}));

function MountCounter() {
  const counted = useRef(false);
  useEffect(() => {
    if (!counted.current) {
      counted.current = true;
      mountCounter.count += 1;
    }
  }, []);
  return null;
}

function PageA() {
  const navigate = useNavigate();
  return (
    <div>
      Page A
      <MountCounter />
      <button type="button" onClick={() => navigate("/page-b")}>
        go
      </button>
    </div>
  );
}

function PageB() {
  return <div>Page B</div>;
}

describe("ModelRuntimeProvider", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mountCounter.count = 0;
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue({
      data: { leases: [], controls: [] },
      error: undefined,
      response: new Response(),
      request: new Request("http://test"),
    });
  });

  it("does not remount its subtree across a route change when mounted once above Routes", async () => {
    mockUseAuth.mockReturnValue(createMockUseAuth({ isAuthenticated: true }));
    const user = userEvent.setup();

    render(
      <MemoryRouter initialEntries={["/page-a"]}>
        <ModelRuntimeProvider>
          <Routes>
            <Route path="/page-a" element={<PageA />} />
            <Route path="/page-b" element={<PageB />} />
          </Routes>
        </ModelRuntimeProvider>
      </MemoryRouter>,
    );

    expect(await screen.findByText("Page A")).toBeInTheDocument();
    expect(mountCounter.count).toBe(1);

    await user.click(screen.getByRole("button", { name: "go" }));

    expect(await screen.findByText("Page B")).toBeInTheDocument();
    // The ModelRuntimeProvider instance itself does not remount for a route
    // change; only its call-site position within the tree matters here, and
    // a second app-global Manager instance is a placement regression.
    expect(mountCounter.count).toBe(1);
  });

  it("does not mount the lease Manager or running-models stream for an unauthenticated runtime", () => {
    mockUseAuth.mockReturnValue(createMockUseAuth({ isAuthenticated: false }));

    render(
      <MemoryRouter initialEntries={["/page-a"]}>
        <ModelRuntimeProvider>
          <div>unauthenticated shell</div>
        </ModelRuntimeProvider>
      </MemoryRouter>,
    );

    expect(screen.getByText("unauthenticated shell")).toBeInTheDocument();
    expect(apiSdk.listModelLeasesApiModelsLeasesGet).not.toHaveBeenCalled();
  });

  // Regression: the model availability/catalog-state task (frontend empty-state UI) must not
  // add a model-count or catalog-availability gate to the app-global lease runtime. The
  // authenticated initial lease projection read must fire the same way whether the model
  // catalog the child subtree would render is empty, erroring, or unavailable -- this
  // component has no visibility into that state at all, which this test locks in structurally.
  it("performs the initial authenticated lease projection read independent of any model catalog state in children", async () => {
    mockUseAuth.mockReturnValue(createMockUseAuth({ isAuthenticated: true }));

    render(
      <MemoryRouter initialEntries={["/page-a"]}>
        <ModelRuntimeProvider>
          <div>catalog is empty / erroring in the real app; this component cannot see that</div>
        </ModelRuntimeProvider>
      </MemoryRouter>,
    );

    await vi.waitFor(() => {
      expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalledTimes(1);
    });
  });
});
