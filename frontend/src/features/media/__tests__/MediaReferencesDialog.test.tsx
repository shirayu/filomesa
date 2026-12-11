import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { MediaReferencesDialog } from "@/features/media/components/MediaReferencesDialog";
import { createMockMediaItem, createMockMediaReference } from "@/test/mocks/media";
import type { MediaResponseItem } from "@/types/api/types.gen";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

const getMediaReferencesMock = vi.fn();

vi.mock("@/types/api/sdk.gen", () => ({
  getMediaReferencesApiMediaAssetsMediaAssetIdReferencesGet: (...args: unknown[]) => getMediaReferencesMock(...args),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: {},
}));

function makeItem(overrides: Partial<MediaResponseItem> = {}): MediaResponseItem {
  return createMockMediaItem({
    status: "in_use",
    display_name: "photo.jpg",
    content_type: "image/avif",
    preview_url: "/preview",
    download_url: "/download",
    referenced_session_count: 1,
    image_properties: { width: 100, height: 80 },
    ...overrides,
  });
}

function renderWithProviders(children: ReactNode) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>{children}</MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("MediaReferencesDialog", () => {
  it("does not fetch references while closed", () => {
    renderWithProviders(<MediaReferencesDialog item={makeItem()} open={false} onOpenChange={vi.fn()} />);

    expect(getMediaReferencesMock).not.toHaveBeenCalled();
  });

  it("fetches references only once opened", () => {
    getMediaReferencesMock.mockResolvedValue({ data: { items: [] } });
    const item = makeItem();

    renderWithProviders(<MediaReferencesDialog item={item} open={true} onOpenChange={vi.fn()} />);

    expect(getMediaReferencesMock).toHaveBeenCalledWith(
      expect.objectContaining({ path: { media_asset_id: item.media_asset_id } }),
    );
  });

  it("lists referencing sessions with a link to jump to the message", async () => {
    const item = createMockMediaReference({ session_title: "Trip planning" });
    getMediaReferencesMock.mockResolvedValue({
      data: {
        items: [item],
      },
    });

    renderWithProviders(<MediaReferencesDialog item={makeItem()} open={true} onOpenChange={vi.fn()} />);

    expect(await screen.findByText("Trip planning")).toBeInTheDocument();
    const link = screen.getByRole("link", { name: /Trip planning/ });
    expect(link).toHaveAttribute("href", `/chat/${item.session_id}?messageId=${item.message_id}`);
  });

  it("shows an untitled-session fallback", async () => {
    getMediaReferencesMock.mockResolvedValue({
      data: {
        items: [createMockMediaReference({ session_title: null, message_role: "assistant" })],
      },
    });

    renderWithProviders(<MediaReferencesDialog item={makeItem()} open={true} onOpenChange={vi.fn()} />);

    expect(await screen.findByText("media.references.untitledSession")).toBeInTheDocument();
  });

  it("shows a load error message when the request fails", async () => {
    getMediaReferencesMock.mockRejectedValue(new Error("boom"));

    renderWithProviders(<MediaReferencesDialog item={makeItem()} open={true} onOpenChange={vi.fn()} />);

    await waitFor(
      () => {
        expect(screen.getByText("media.references.loadError")).toBeInTheDocument();
      },
      { timeout: 3000 },
    );
  });
});
