import path from "node:path";
import tsLintGroups from "../../../../config/lint/ts-groups.json" with { type: "json" };
import { type Issue, isCli, runCli } from "../../../lib/lint-runner";
import { runCheck as runApplicationRouteComposition } from "../architecture/check-application-route-composition";
import { runCheck as runChatHistoryReconciliationBoundary } from "../architecture/check-chat-history-reconciliation-boundary";
import { runCheck as runChatHistoryReconciliationCallerClosure } from "../architecture/check-chat-history-reconciliation-caller-closure";
import { runCheck as runChatSaveBoundary } from "../architecture/check-chat-save-boundary";
import { runCheck as runChatSaveBoundaryExtensions } from "../architecture/check-chat-save-boundary-extensions";
import { runCheck as runCrossTabEventProviderComposition } from "../architecture/check-cross-tab-event-provider-composition";
import { runCheck as runCrossTabSingletonExport } from "../architecture/check-cross-tab-singleton-export";
import { runCheck as runDomainModelSpread } from "../architecture/check-domain-model-spread";
import { runCheck as runForbiddenUsageFrontend } from "../architecture/check-forbidden-usage-frontend";
import { runCheck as runFormResetEffect } from "../architecture/check-form-reset-effect";
import { runCheck as runFrontendArchitecture } from "../architecture/check-frontend-architecture";
import { runCheck as runFrontendHiddenQuery } from "../architecture/check-frontend-hidden-query";
import { runCheck as runFrontendNotificationPreferenceUsage } from "../architecture/check-frontend-notification-preference-usage";
import { runCheck as runFrontendProductionTestImports } from "../architecture/check-frontend-production-test-imports";
import { runCheck as runFrontendSingletonEffects } from "../architecture/check-frontend-singleton-effects";
import { runCheck as runFrontendStaticContractTests } from "../architecture/check-frontend-static-contract-tests";
import { runCheck as runPersistedActionSaveProof } from "../architecture/check-persisted-action-save-proof";
import { runCheck as runRawApiCalls } from "../architecture/check-raw-api-calls";
import { runCheck as runRegexUsage } from "../architecture/check-regex-usage";
import { runCheck as runSdkClient } from "../architecture/check-sdk-client";
import { runCheck as runTemporaryChatExportDeadline } from "../architecture/check-temporary-chat-export-deadline";
import { runCheck as runCompatExportsTs } from "../compat-exports/check-compat-exports-ts";
import { runCheck as runChatBoundaryLiterals } from "../contracts/check-chat-boundary-literals";
import { runCheck as runContractLiterals } from "../contracts/check-contract-literals";
import { runCheck as runFrontendContractDuplicates } from "../contracts/check-frontend-contract-duplicates";
import { runCheck as runI18nKeys } from "../contracts/check-i18n-keys";
import { DYNAMIC_I18N_PATTERNS } from "../contracts/check-i18n-keys/dynamic-patterns";
import { runCheck as runOutputVersionLiterals } from "../contracts/check-output-version-literals";
import { runCheck as runSemanticWideningExpectedFailureBoundary } from "../contracts/check-semantic-widening-expected-failure-boundary";
import { runCheck as runClosedContractWideningConfig } from "../contracts/closed-contract-widening/check-closed-contract-widening-config";
import { runCheck as runClosedContractWideningInventory } from "../contracts/closed-contract-widening/check-closed-contract-widening-inventory";
import { runCheck as runIntegrationTestAsyncBoundaries } from "../tests/check-integration-test-async-boundaries";
import { runCheck as runTestDatabaseIsolation } from "../tests/check-test-database-isolation";
import { runCheck as runTestExternalIoTimeouts } from "../tests/check-test-external-io-timeouts";
import { runCheck as runTestMkdtempCleanup } from "../tests/check-test-mkdtemp-cleanup";
import { runCheck as runTestStableTimeFixtures } from "../tests/check-test-stable-time-fixtures";
import { runCheck as runTestTmpdirUsage } from "../tests/check-test-tmpdir-usage";
import { runCheck as runToplevelSpyon } from "../tests/check-toplevel-spyon";
import { runCheck as runAdminDashboardLink } from "../ux/check-admin-dashboard-link";
import { runCheck as runAsyncUseEffectCleanup } from "../ux/check-async-useeffect-cleanup";
import { runCheck as runAutocompleteInput } from "../ux/check-autocomplete-input";
import { runCheck as runDashboardCardTemplate } from "../ux/check-dashboard-card-template";
import { runCheck as runDestructiveActionVariant } from "../ux/check-destructive-action-variant";
import { runCheck as runDraggableMediaImg } from "../ux/check-draggable-media-img";
import { runCheck as runFocusVisibleRing } from "../ux/check-focus-visible-ring";
import { runCheck as runFormFieldTypeEscapeHatches } from "../ux/check-form-field-type-escape-hatches";
import { runCheck as runFrontendButtonSizeOverride } from "../ux/check-frontend-button-size-override";
import { runCheck as runFrontendComposerTriggerSize } from "../ux/check-frontend-composer-trigger-size";
import { runCheck as runFrontendPropsCount } from "../ux/check-frontend-props-count";
import { runCheck as runFrontendTypographyToken } from "../ux/check-frontend-typography-token";
import { runCheck as runIneffectiveDynamicImports, violationToIssue } from "../ux/check-ineffective-dynamic-imports";
import { runCheck as runIntentAlertDialog } from "../ux/check-intent-alert-dialog";
import { runCheck as runLayoutContract } from "../ux/check-layout-contract";
import { runCheck as runModalFormSections } from "../ux/check-modal-form-sections";
import { runCheck as runMountedRefReset } from "../ux/check-mounted-ref-reset";
import { runCheck as runNavigationLeaveGuard } from "../ux/check-navigation-leave-guard";
import { runCheck as runNavigationLinks } from "../ux/check-navigation-links";
import { runCheck as runPageLayoutContract } from "../ux/check-page-layout-contract";
import { runCheck as runPageStateTemplate } from "../ux/check-page-state-template";
import { runCheck as runPageTemplate } from "../ux/check-page-template";
import { runCheck as runPersistentPositioning } from "../ux/check-persistent-positioning";
import { runCheck as runReactNodeInlineWrapper } from "../ux/check-reactnode-inline-wrapper";
import { runCheck as runSafeSearchParams } from "../ux/check-safe-search-params";
import { runCheck as runSettingsUiTemplate } from "../ux/check-settings-ui-template";
import { runCheck as runSurfaceElevation } from "../ux/check-surface-elevation";
import { runCheck as runTimerLifecycle } from "../ux/check-timer-lifecycle";
import { runCheck as runUnhandledClipboardWrite } from "../ux/check-unhandled-clipboard-write";
import { runCheck as runUsePageTitle } from "../ux/check-use-page-title";
import { runCheck as runUseStateInCallbackDeps } from "../ux/check-usestate-in-callback-deps";
import { runCheck as runDocImplementationSymbols } from "./check-doc-implementation-symbols";
import { runCheck as runForbiddenProcessExecution } from "./check-forbidden-process-execution";
import { runCheck as runLintRunnerUsage } from "./check-lint-runner-usage";
import { runCheck as runShortcutsCoverage } from "./check-shortcuts-coverage";
import { runCheck as runTypescriptCastPolicy } from "./check-typescript-cast-policy";
import { runCheck as runTypescriptNeverCasts } from "./check-typescript-never-casts";
import { runCheck as runWorkflowDocs } from "./check-workflow-docs";

type TsLintGroupName = keyof typeof tsLintGroups;
type CheckDefinition = {
  task: string;
  script: string;
};

type CheckRunner = () => Issue[] | Promise<Issue[]>;

const rootDir = process.cwd();

const runIneffectiveDynamicImportsAsIssues = (): Issue[] =>
  runIneffectiveDynamicImports(rootDir).map((violation) => violationToIssue(violation, rootDir));

const runnerByScript: Record<string, CheckRunner> = {
  "scripts/lint/ts/architecture/check-application-route-composition.ts": () => runApplicationRouteComposition(rootDir),
  "scripts/lint/ts/ux/check-admin-dashboard-link.ts": () => runAdminDashboardLink(rootDir),
  "scripts/lint/ts/ux/check-async-useeffect-cleanup.ts": () => runAsyncUseEffectCleanup(rootDir),
  "scripts/lint/ts/ux/check-autocomplete-input.ts": () => runAutocompleteInput(rootDir),
  "scripts/lint/ts/contracts/check-chat-boundary-literals.ts": () => runChatBoundaryLiterals(rootDir),
  "scripts/lint/ts/contracts/closed-contract-widening/check-closed-contract-widening-inventory.ts":
    runClosedContractWideningInventory,
  "scripts/lint/ts/contracts/closed-contract-widening/check-closed-contract-widening-config.ts": () =>
    runClosedContractWideningConfig(rootDir),
  "scripts/lint/ts/architecture/check-chat-save-boundary.ts": () => runChatSaveBoundary(rootDir),
  "scripts/lint/ts/architecture/check-chat-save-boundary-extensions.ts": () => runChatSaveBoundaryExtensions(rootDir),
  "scripts/lint/ts/architecture/check-chat-history-reconciliation-boundary.ts": () =>
    runChatHistoryReconciliationBoundary(rootDir),
  "scripts/lint/ts/architecture/check-chat-history-reconciliation-caller-closure.ts": () =>
    runChatHistoryReconciliationCallerClosure(rootDir),
  "scripts/lint/ts/architecture/check-cross-tab-event-provider-composition.ts": () =>
    runCrossTabEventProviderComposition(rootDir),
  "scripts/lint/ts/architecture/check-cross-tab-singleton-export.ts": () => runCrossTabSingletonExport(rootDir),
  "scripts/lint/ts/compat-exports/check-compat-exports-ts.ts": () => runCompatExportsTs(rootDir),
  "scripts/lint/ts/contracts/check-contract-literals.ts": () => runContractLiterals(rootDir),
  "scripts/lint/ts/architecture/check-domain-model-spread.ts": () => runDomainModelSpread(rootDir),
  "scripts/lint/ts/ux/check-dashboard-card-template.ts": () => runDashboardCardTemplate(rootDir),
  "scripts/lint/ts/ux/check-destructive-action-variant.ts": () => runDestructiveActionVariant(rootDir),
  "scripts/lint/ts/ux/check-draggable-media-img.ts": () => runDraggableMediaImg(rootDir),
  "scripts/lint/ts/repo/check-doc-implementation-symbols.ts": () => runDocImplementationSymbols(rootDir),
  "scripts/lint/ts/repo/check-forbidden-process-execution.ts": () => runForbiddenProcessExecution(rootDir),
  "scripts/lint/ts/architecture/check-forbidden-usage-frontend.ts": () => runForbiddenUsageFrontend(rootDir),
  "scripts/lint/ts/ux/check-focus-visible-ring.ts": () => runFocusVisibleRing(rootDir),
  "scripts/lint/ts/ux/check-form-field-type-escape-hatches.ts": () => runFormFieldTypeEscapeHatches(rootDir),
  "scripts/lint/ts/ux/check-frontend-button-size-override.ts": () => runFrontendButtonSizeOverride(rootDir),
  "scripts/lint/ts/ux/check-frontend-composer-trigger-size.ts": () => runFrontendComposerTriggerSize(rootDir),
  "scripts/lint/ts/architecture/check-frontend-architecture.ts": () => runFrontendArchitecture(rootDir),
  "scripts/lint/ts/architecture/check-form-reset-effect.ts": () => runFormResetEffect(rootDir),
  "scripts/lint/ts/contracts/check-frontend-contract-duplicates.ts": () => runFrontendContractDuplicates(rootDir),
  "scripts/lint/ts/architecture/check-frontend-hidden-query.ts": () => runFrontendHiddenQuery(rootDir),
  "scripts/lint/ts/architecture/check-frontend-notification-preference-usage.ts": () =>
    runFrontendNotificationPreferenceUsage(rootDir),
  "scripts/lint/ts/architecture/check-frontend-production-test-imports.ts": () =>
    runFrontendProductionTestImports(rootDir),
  "scripts/lint/ts/ux/check-frontend-props-count.ts": () => runFrontendPropsCount(rootDir),
  "scripts/lint/ts/architecture/check-frontend-singleton-effects.ts": () => runFrontendSingletonEffects(rootDir),
  "scripts/lint/ts/architecture/check-frontend-static-contract-tests.ts": () => runFrontendStaticContractTests(rootDir),
  "scripts/lint/ts/contracts/check-i18n-keys.ts": () =>
    runI18nKeys({ dynamicPatterns: [...DYNAMIC_I18N_PATTERNS], removeUnused: false }),
  "scripts/lint/ts/ux/check-ineffective-dynamic-imports.ts": runIneffectiveDynamicImportsAsIssues,
  "scripts/lint/ts/tests/check-integration-test-async-boundaries.ts": () => runIntegrationTestAsyncBoundaries(rootDir),
  "scripts/lint/ts/ux/check-intent-alert-dialog.ts": () => runIntentAlertDialog(rootDir),
  "scripts/lint/ts/ux/check-layout-contract.ts": () => runLayoutContract(rootDir),
  "scripts/lint/ts/repo/check-lint-runner-usage.ts": () => runLintRunnerUsage(rootDir),
  "scripts/lint/ts/ux/check-modal-form-sections.ts": () => runModalFormSections(rootDir),
  "scripts/lint/ts/ux/check-mounted-ref-reset.ts": () => runMountedRefReset(rootDir),
  "scripts/lint/ts/ux/check-navigation-leave-guard.ts": () => runNavigationLeaveGuard(rootDir),
  "scripts/lint/ts/ux/check-navigation-links.ts": () => runNavigationLinks(rootDir),
  "scripts/lint/ts/ux/check-timer-lifecycle.ts": () => runTimerLifecycle(rootDir),
  "scripts/lint/ts/contracts/check-output-version-literals.ts": () => runOutputVersionLiterals(rootDir),
  "scripts/lint/ts/ux/check-page-layout-contract.ts": () => runPageLayoutContract(rootDir),
  "scripts/lint/ts/ux/check-page-template.ts": () => runPageTemplate(rootDir),
  "scripts/lint/ts/ux/check-page-state-template.ts": () => runPageStateTemplate(rootDir),
  "scripts/lint/ts/ux/check-persistent-positioning.ts": () => runPersistentPositioning(rootDir),
  "scripts/lint/ts/architecture/check-persisted-action-save-proof.ts": () => runPersistedActionSaveProof(rootDir),
  "scripts/lint/ts/architecture/check-raw-api-calls.ts": () => runRawApiCalls(rootDir),
  "scripts/lint/ts/architecture/check-regex-usage.ts": () => runRegexUsage(rootDir, "frontend"),
  "scripts/lint/ts/ux/check-reactnode-inline-wrapper.ts": () => runReactNodeInlineWrapper(rootDir),
  "scripts/lint/ts/ux/check-safe-search-params.ts": () => runSafeSearchParams(rootDir),
  "scripts/lint/ts/architecture/check-sdk-client.ts": () => runSdkClient(rootDir),
  "scripts/lint/ts/architecture/check-temporary-chat-export-deadline.ts": () => runTemporaryChatExportDeadline(rootDir),
  "scripts/lint/ts/contracts/check-semantic-widening-expected-failure-boundary.ts": () =>
    runSemanticWideningExpectedFailureBoundary(rootDir),
  "scripts/lint/ts/ux/check-settings-ui-template.ts": () => runSettingsUiTemplate(rootDir),
  "scripts/lint/ts/ux/check-surface-elevation.ts": () => runSurfaceElevation(rootDir),
  "scripts/lint/ts/ux/check-frontend-typography-token.ts": () => runFrontendTypographyToken(rootDir),
  "scripts/lint/ts/repo/check-shortcuts-coverage.ts": runShortcutsCoverage,
  "scripts/lint/ts/tests/check-test-database-isolation.ts": () => runTestDatabaseIsolation(rootDir),
  "scripts/lint/ts/tests/check-test-external-io-timeouts.ts": () => runTestExternalIoTimeouts(rootDir),
  "scripts/lint/ts/tests/check-test-mkdtemp-cleanup.ts": () => runTestMkdtempCleanup(rootDir),
  "scripts/lint/ts/tests/check-test-stable-time-fixtures.ts": () => runTestStableTimeFixtures(rootDir),
  "scripts/lint/ts/tests/check-test-tmpdir-usage.ts": () => runTestTmpdirUsage(rootDir),
  "scripts/lint/ts/repo/check-typescript-cast-policy.ts": () => runTypescriptCastPolicy(rootDir),
  "scripts/lint/ts/repo/check-typescript-never-casts.ts": () => runTypescriptNeverCasts(rootDir),
  "scripts/lint/ts/tests/check-toplevel-spyon.ts": () => runToplevelSpyon(rootDir),
  "scripts/lint/ts/ux/check-unhandled-clipboard-write.ts": () => runUnhandledClipboardWrite(rootDir),
  "scripts/lint/ts/ux/check-use-page-title.ts": () =>
    runUsePageTitle(path.join(rootDir, "frontend", "src", "pages"), rootDir),
  "scripts/lint/ts/ux/check-usestate-in-callback-deps.ts": () => runUseStateInCallbackDeps(rootDir),
  "scripts/lint/ts/repo/check-workflow-docs.ts": () =>
    runWorkflowDocs(rootDir, { workflowDocRoot: path.join(rootDir, "docs", "workflow") }),
};

const isKnownGroup = (group: string): group is TsLintGroupName => group in tsLintGroups;

const missingRunnerIssue = (check: CheckDefinition): Issue => ({
  file: "scripts/lint/ts/repo/run-ts-lints.ts",
  message: `No aggregate runner is registered for ${check.task} (${check.script}).`,
});

const prefixIssues = (task: string, issues: Issue[]): Issue[] =>
  issues.map((issue) => ({
    ...issue,
    message: `[${task}] ${issue.message}`,
  }));

export const runCheck = async (groupName = process.argv[2]): Promise<Issue[]> => {
  if (!groupName || !isKnownGroup(groupName)) {
    return [
      {
        file: "scripts/lint/ts/repo/run-ts-lints.ts",
        message: `Unknown TypeScript lint group "${groupName ?? ""}". Expected one of: ${Object.keys(tsLintGroups).join(", ")}`,
      },
    ];
  }

  const issues: Issue[] = [];
  for (const check of tsLintGroups[groupName].checks as CheckDefinition[]) {
    const runner = runnerByScript[check.script];
    if (!runner) {
      issues.push(missingRunnerIssue(check));
      continue;
    }
    try {
      issues.push(...prefixIssues(check.task, await runner()));
    } catch (error) {
      const errorMessage = error instanceof Error ? (error.stack ?? error.message) : String(error);
      issues.push({
        file: check.script,
        message: `[${check.task}] ${errorMessage}`,
      });
    }
  }
  return issues;
};

export const listChecks = (groupName: TsLintGroupName): CheckDefinition[] => [
  ...(tsLintGroups[groupName].checks as CheckDefinition[]),
];

if (isCli(import.meta.url)) {
  void runCli(() => runCheck(process.argv[2]), `TypeScript lint group "${process.argv[2]}" passed.`);
}
