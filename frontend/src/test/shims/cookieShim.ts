type CookieValue = string | undefined;
type CookieMap = Record<string, CookieValue>;

type ParseOptions = {
  decode?: (value: string) => string;
};

type SerializeOptions = {
  encode?: (value: string) => string;
  maxAge?: number;
  domain?: string;
  path?: string;
  expires?: Date;
  httpOnly?: boolean;
  secure?: boolean;
  partitioned?: boolean;
  priority?: "low" | "medium" | "high";
  sameSite?: true | "strict" | "lax" | "none";
};

export const parse = (header: string, options?: ParseOptions): CookieMap => {
  const decode = options?.decode ?? decodeURIComponent;
  const result: CookieMap = {};

  for (const part of header.split(";")) {
    const trimmed = part.trim();
    if (!trimmed) {
      continue;
    }

    const separatorIndex = trimmed.indexOf("=");
    if (separatorIndex < 0) {
      continue;
    }

    const key = trimmed.slice(0, separatorIndex).trim();
    const value = trimmed.slice(separatorIndex + 1).trim();

    if (!(key in result)) {
      result[key] = decode(value);
    }
  }

  return result;
};

export const serialize = (name: string, value: string, options?: SerializeOptions): string => {
  const encode = options?.encode ?? encodeURIComponent;
  const segments = [`${name}=${encode(value)}`];

  if (options?.maxAge !== undefined) {
    segments.push(`Max-Age=${options.maxAge}`);
  }
  if (options?.domain) {
    segments.push(`Domain=${options.domain}`);
  }
  if (options?.path) {
    segments.push(`Path=${options.path}`);
  }
  if (options?.expires) {
    segments.push(`Expires=${options.expires.toUTCString()}`);
  }
  if (options?.httpOnly) {
    segments.push("HttpOnly");
  }
  if (options?.secure) {
    segments.push("Secure");
  }
  if (options?.partitioned) {
    segments.push("Partitioned");
  }
  if (options?.priority) {
    segments.push(`Priority=${options.priority}`);
  }
  if (options?.sameSite) {
    segments.push(`SameSite=${options.sameSite === true ? "Strict" : options.sameSite}`);
  }

  return segments.join("; ");
};

export default {
  parse,
  serialize,
};
