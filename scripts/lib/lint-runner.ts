import { pathToFileURL } from "node:url";

export type Issue = {
  file: string;
  line?: number;
  column?: number;
  severity?: "error" | "warning";
  message: string;
};

const formatIssue = (issue: Issue): string => {
  const loc = issue.line !== undefined && issue.column !== undefined ? `:${issue.line}:${issue.column}` : "";
  return `${issue.file}${loc}\n  ${issue.message}`;
};

const printIssues = (issues: Issue[]): void => {
  for (const issue of issues) {
    console.error(formatIssue(issue));
  }
  console.error(`\nTotal violations: ${issues.length}\n`);
};

export const runCli = async (checker: () => Issue[] | Promise<Issue[]>, successMessage: string): Promise<void> => {
  let issues: Issue[];
  try {
    issues = await checker();
  } catch (error) {
    if (error instanceof Error) {
      console.error(`Error: ${error.message}`);
    }
    process.exit(1);
  }
  if (issues.length > 0) {
    printIssues(issues);
    if (issues.some((issue) => issue.severity !== "warning")) process.exit(1);
  }
  console.log(successMessage);
};

export const runReportCli = async (reporter: () => unknown | Promise<unknown>): Promise<void> => {
  try {
    console.log(JSON.stringify(await reporter(), null, 2));
  } catch (error) {
    console.error(`Error: ${error instanceof Error ? error.message : String(error)}`);
    process.exit(1);
  }
};

export const runTextReportCli = async (reporter: () => string | Promise<string>): Promise<void> => {
  try {
    console.log(await reporter());
  } catch (error) {
    console.error(`Error: ${error instanceof Error ? error.message : String(error)}`);
    process.exit(1);
  }
};

export const isCli = (importMetaUrl: string): boolean => {
  const scriptPath = process.argv[1];
  return scriptPath !== undefined && pathToFileURL(scriptPath).href === importMetaUrl;
};
