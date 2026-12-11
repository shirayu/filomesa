export const mergeContinuationContent = (prefix: string, providerContent: string): string => {
  if (prefix.length === 0) {
    return providerContent;
  }
  if (providerContent.length === 0) {
    return prefix;
  }
  const overlap = suffixPrefixOverlap(prefix, providerContent);
  return `${prefix}${providerContent.slice(overlap)}`;
};

const suffixPrefixOverlap = (text: string, pattern: string): number => {
  const table = buildPrefixTable(pattern);
  let matched = 0;
  for (let index = 0; index < text.length; index += 1) {
    const char = text[index];
    if (matched === pattern.length) {
      matched = table[matched - 1] ?? 0;
    }
    while (matched > 0 && char !== pattern[matched]) {
      matched = table[matched - 1] ?? 0;
    }
    if (char === pattern[matched]) {
      matched += 1;
    }
  }
  return matched;
};

const buildPrefixTable = (pattern: string): number[] => {
  const table = Array<number>(pattern.length).fill(0);
  let matched = 0;
  for (let index = 1; index < pattern.length; index += 1) {
    while (matched > 0 && pattern[index] !== pattern[matched]) {
      matched = table[matched - 1] ?? 0;
    }
    if (pattern[index] === pattern[matched]) {
      matched += 1;
      table[index] = matched;
    }
  }
  return table;
};
