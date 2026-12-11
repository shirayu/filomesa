export const DYNAMIC_EXPRESSION_PREFIX = "__DYNAMIC_EXPRESSION__:";

export interface InterpolationOptions {
  providedKeys: string[];
  isStatic: boolean;
}

export interface TranslationUsage {
  key: string;
  file: string;
  line: number;
  column: number;
  isDynamic?: boolean;
  interpolation?: InterpolationOptions;
}

export interface PropertyKeyUsage {
  key: string;
  file: string;
  line: number;
  column: number;
}

export interface TranslationExtraction {
  usages: TranslationUsage[];
  propertyKeyValues: Map<string, PropertyKeyUsage[]>;
}
