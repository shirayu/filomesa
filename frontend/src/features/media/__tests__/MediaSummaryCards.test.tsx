import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { MediaSummaryCards } from "@/features/media/components/MediaSummaryCards";
import { createMockMediaSummary } from "@/test/mocks/media";
import { buildByteSize } from "@/test/utils/semantic-type-builders";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

describe("MediaSummaryCards", () => {
  it("renders four summary cards with storage savings", () => {
    render(
      <MediaSummaryCards
        summary={createMockMediaSummary({
          total_source_size_bytes: buildByteSize(4096),
          total_original_variant_size_bytes: buildByteSize(3072),
          total_stored_size_bytes: buildByteSize(2048),
          total_variants_count: 5,
          temporary_count: 1,
          in_use_count: 2,
          unreferenced_count: 3,
          vision_count: 4,
          audio_count: 1,
          document_count: 1,
        })}
      />,
    );

    expect(screen.getByText("media.summary.assetsTotal")).toBeInTheDocument();
    expect(screen.getByText("media.summary.inUse")).toBeInTheDocument();
    expect(screen.getByText("media.summary.unreferenced")).toBeInTheDocument();
    expect(screen.getByText("media.summary.storageUsed")).toBeInTheDocument();
    expect(screen.getByText("6")).toBeInTheDocument();
    expect(screen.getByText("media.summary.savedDetail")).toBeInTheDocument();
  });
});
