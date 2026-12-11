export const OG_IMAGE_PATH = "/og.png";

export interface SiteMeta {
  title: string;
  description: string;
  url: string;
  image: string;
}

export const buildSiteMeta = (input: {
  site: URL;
  pathname: string;
  title: string;
  description: string;
}): SiteMeta => ({
  title: input.title,
  description: input.description,
  url: new URL(input.pathname, input.site).href,
  image: new URL(OG_IMAGE_PATH, input.site).href,
});
