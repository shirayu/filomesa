import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { render } from "@/test/utils/test-utils";
import { SettingField, SettingFieldWithPending } from "./SettingField";

describe("SettingField", () => {
  it("renders a boolean value as a badge", () => {
    render(<SettingField label="Credentials" value={true} />);
    expect(screen.getByText("true")).toBeInTheDocument();
  });

  it("renders an array value as badges", () => {
    render(<SettingField label="Origins" value={["a", "b"]} />);
    expect(screen.getByText("a")).toBeInTheDocument();
    expect(screen.getByText("b")).toBeInTheDocument();
  });

  it("masks a secret-looking string value", () => {
    render(<SettingField label="API Key" value="sk-***" />);
    expect(screen.getByText("***")).toBeInTheDocument();
  });
});

describe("SettingFieldWithPending", () => {
  it("shows only the active value when configured matches active", () => {
    render(
      <SettingFieldWithPending
        label="Quality"
        activeValue={95}
        configuredValue={95}
        isPending={false}
        afterRestartLabel="after restart"
      />,
    );

    expect(screen.getByText("95")).toBeInTheDocument();
    expect(screen.queryByText(/after restart/i)).not.toBeInTheDocument();
  });

  it("shows the pending configured value labeled after restart when it differs from active", () => {
    render(
      <SettingFieldWithPending
        label="Quality"
        activeValue={95}
        configuredValue={80}
        isPending={true}
        afterRestartLabel="after restart"
      />,
    );

    expect(screen.getByText("95")).toBeInTheDocument();
    expect(screen.getByText(/after restart: 80/i)).toBeInTheDocument();
  });

  it("does not infer pending state from value differences", () => {
    render(
      <SettingFieldWithPending
        label="Quality"
        activeValue={95}
        configuredValue={80}
        isPending={false}
        afterRestartLabel="after restart"
      />,
    );

    expect(screen.getByText("95")).toBeInTheDocument();
    expect(screen.queryByText(/after restart/i)).not.toBeInTheDocument();
  });
});
