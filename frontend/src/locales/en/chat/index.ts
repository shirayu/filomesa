import actions from "./actions.json";
import attachment from "./attachment.json";
import branchNavigator from "./branchNavigator.json";
import common from "./common.json";
import contextUsage from "./contextUsage.json";
import decision from "./decision.json";
import deleteMsg from "./delete.json";
import edit from "./edit.json";
import finishNotice from "./finishNotice.json";
import generationOutcome from "./generationOutcome.json";
import messageDetails from "./messageDetails.json";
import messageNavigation from "./messageNavigation.json";
import messageSearch from "./messageSearch.json";
import models from "./models.json";
import outline from "./outline.json";
import parameters from "./parameters.json";
import parametersGeneration from "./parametersGeneration.json";
import roles from "./roles.json";
import save from "./save.json";
import sessionInfo from "./sessionInfo.json";
import sessions from "./sessions.json";
import shortcuts from "./shortcuts.json";
import structuredOutput from "./structuredOutput.json";
import workflow from "./workflow.json";
import workflowComposer from "./workflowComposer.json";
import workflowPresets from "./workflowPresets.json";

export default {
  ...common,
  roles,
  branchNavigator,
  contextUsage,
  messageDetails,
  messageSearch,
  messageNavigation,
  actions,
  attachment,
  edit,
  finishNotice,
  generationOutcome,
  structuredOutput,
  decision,
  delete: deleteMsg,
  save,
  sessionInfo,
  sessions,
  parameters: {
    ...parameters,
    generation: parametersGeneration,
    workflows: {
      ...parameters.workflows,
      ...workflow,
      presets: workflowPresets,
    },
    outline,
  },
  models,
  shortcuts,
  workflowComposer,
};
