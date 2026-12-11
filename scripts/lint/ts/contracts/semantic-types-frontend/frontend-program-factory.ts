import ts from "@typescript/typescript6";

type ProgramConstructionObserver = () => void;

let observer: ProgramConstructionObserver | undefined;

export const createFrontendAnalysisProgram = (
  rootNames: readonly string[],
  options: ts.CompilerOptions,
): ts.Program => {
  observer?.();
  return ts.createProgram(rootNames, options);
};

/** Counts analyzer-owned Program constructions for one synchronous test operation. */
export const withFrontendProgramConstructionCounter = <T>(
  operation: () => T,
): { readonly value: T; readonly count: number } => {
  let count = 0;
  const previousObserver = observer;
  observer = () => {
    count += 1;
    previousObserver?.();
  };
  try {
    return { value: operation(), count };
  } finally {
    observer = previousObserver;
  }
};
