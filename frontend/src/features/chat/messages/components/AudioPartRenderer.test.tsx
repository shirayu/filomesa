import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { buildMediaAssetId, buildPartId } from "@/test/utils/semantic-type-builders";
import type { InputAudioPartResponse } from "@/types/api/types.gen";
import { AudioPartRenderer } from "./AudioPartRenderer";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

const audioPart = (overrides: Partial<InputAudioPartResponse> = {}): InputAudioPartResponse => ({
  id: buildPartId("part-1"),
  type: "input_audio",
  media_asset_id: buildMediaAssetId("test-asset-id"),
  media_type: "audio/wav",
  format: "wav",
  filename: null,
  original_size_bytes: null,
  display_url: "/api/media/assets/test-asset-id/content?representation=display",
  full_url: "/api/media/assets/test-asset-id/content?representation=full",
  download_url: "/api/media/assets/test-asset-id/content?representation=download",
  ...overrides,
});

describe("AudioPartRenderer", () => {
  it("shows the filename beside playable audio", () => {
    render(<AudioPartRenderer part={audioPart({ filename: "recording.wav" })} />);

    expect(screen.getByText("recording.wav")).toHaveClass("opacity-0", "group-hover:opacity-100");
    expect(screen.getByLabelText("chat.attachment.receivedAudio")).toHaveAttribute("src", audioPart().display_url);
    expect(screen.getByLabelText("chat.attachment.receivedAudio")).toHaveClass("min-w-0", "flex-1");
  });

  it("keeps the filename visible for edit previews", () => {
    render(<AudioPartRenderer part={audioPart({ filename: "recording.wav" })} filenameVisibility="always" />);

    expect(screen.getByText("recording.wav")).toBeVisible();
  });

  it("keeps the filename visible when audio is unavailable", () => {
    render(<AudioPartRenderer part={audioPart({ filename: "recording.wav", display_url: "" })} />);

    expect(screen.getByText("chat.attachment.audioUnavailable")).toBeInTheDocument();
    expect(screen.getByText("recording.wav")).toBeInTheDocument();
  });

  it("does not render a filename for legacy parts without one", () => {
    render(<AudioPartRenderer part={audioPart({ filename: null })} />);

    expect(screen.queryByText("recording.wav")).not.toBeInTheDocument();
  });
});
