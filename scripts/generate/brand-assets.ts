import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import pngToIco from "png-to-ico";
import sharp from "sharp";
import { type Issue, isCli, runCli } from "../lib/lint-runner";

const scriptDirectory = path.dirname(fileURLToPath(import.meta.url));
const repositoryRoot = path.resolve(scriptDirectory, "../..");
const sourceFile = path.join(repositoryRoot, "assets/brand/filomesa-mark.svg");
const appPublicDirectory = path.join(repositoryRoot, "frontend/public");
const landingPublicDirectory = path.join(repositoryRoot, "landing/public");
const iconSizes = [16, 32, 48] as const;

const renderPng = (source: Buffer, size: number): Promise<Buffer> =>
  sharp(source).resize(size, size, { fit: "contain" }).png({ compressionLevel: 9 }).toBuffer();

const generateBrandAssets = async (): Promise<Issue[]> => {
  const source = await fs.readFile(sourceFile);
  const renderedIcons = await Promise.all(iconSizes.map((size) => renderPng(source, size)));
  const landingIcon = renderedIcons[2];
  if (!landingIcon) throw new Error("The 48 px brand icon was not rendered");

  const temporaryDirectory = await fs.mkdtemp(path.join(os.tmpdir(), "filomesa-brand-assets-"));
  try {
    const iconPaths = await Promise.all(
      renderedIcons.map(async (buffer, index) => {
        const size = iconSizes[index];
        if (!size) throw new Error(`Missing favicon size at index ${index}`);
        const filePath = path.join(temporaryDirectory, `favicon-${size}.png`);
        await fs.writeFile(filePath, buffer);
        return filePath;
      }),
    );
    const ico = await pngToIco(iconPaths);
    await fs.mkdir(appPublicDirectory, { recursive: true });
    await fs.mkdir(landingPublicDirectory, { recursive: true });
    await Promise.all([
      fs.writeFile(path.join(appPublicDirectory, "favicon.ico"), ico),
      fs.writeFile(path.join(landingPublicDirectory, "favicon.png"), landingIcon),
    ]);
  } finally {
    await fs.rm(temporaryDirectory, { recursive: true, force: true });
  }

  return [];
};

if (isCli(import.meta.url)) {
  void runCli(generateBrandAssets, "Brand assets generated from assets/brand/filomesa-mark.svg.");
}
