export type MarkdownImageTarget = { kind: "image"; src: string } | { kind: "link"; href: string } | { kind: "text" };

/**
 * Decide how a Markdown image URL may be rendered. Only URLs that the browser resolves to the
 * application origin (or inline data images) may become an img element, so rendering never
 * triggers an automatic request to a third-party host. External HTTP(S) URLs become explicit links.
 */
const resolveMarkdownImageTarget = (src: unknown, applicationOrigin: string): MarkdownImageTarget => {
  if (typeof src !== "string" || src.trim() === "") {
    return { kind: "text" };
  }

  let resolved: URL;
  try {
    resolved = new URL(src, applicationOrigin);
  } catch {
    return { kind: "text" };
  }

  if (resolved.protocol === "data:") {
    return { kind: "image", src };
  }
  if (resolved.protocol !== "http:" && resolved.protocol !== "https:") {
    return { kind: "text" };
  }
  if (resolved.origin === new URL(applicationOrigin).origin) {
    return { kind: "image", src };
  }
  return { kind: "link", href: resolved.href };
};

interface HastNode {
  type: string;
  tagName?: string;
  value?: string;
  properties?: Record<string, unknown>;
  children?: HastNode[];
}

const rewriteImages = (node: HastNode, applicationOrigin: string): void => {
  if (!node.children) {
    return;
  }
  node.children = node.children.map((child) => {
    if (child.type !== "element" || child.tagName !== "img") {
      rewriteImages(child, applicationOrigin);
      return child;
    }
    const alt = typeof child.properties?.alt === "string" ? child.properties.alt : "";
    const target = resolveMarkdownImageTarget(child.properties?.src, applicationOrigin);
    if (target.kind === "image") {
      return child;
    }
    if (target.kind === "link") {
      return {
        type: "element",
        tagName: "a",
        properties: { href: target.href },
        children: [{ type: "text", value: alt || target.href }],
      };
    }
    return { type: "text", value: alt };
  });
};

/**
 * Rehype plugin that must run before the sanitizer. The sanitizer rewrites protocol-relative URLs
 * to local paths, so external images have to be turned into links while the original URL is intact.
 */
const createMarkdownImagePolicyPlugin = (applicationOrigin: string) => () => (tree: HastNode) => {
  rewriteImages(tree, applicationOrigin);
};

/** Insert the image policy right after the `raw` stage of Streamdown's default plugin chain. */
export const withMarkdownImagePolicy = <T>(defaultPlugins: Record<string, T>, applicationOrigin: string) =>
  Object.entries(defaultPlugins).flatMap(([name, plugin]) =>
    name === "raw" ? [plugin, createMarkdownImagePolicyPlugin(applicationOrigin)] : [plugin],
  );
