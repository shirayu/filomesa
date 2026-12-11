import { useTranslation } from "react-i18next";
import { SYSTEM_ONE_QUESTION_TYPE, type SystemOneQuestionType } from "@/types/api/contracts.gen";
import { DECISION_STATE_FORMAT, type DecisionStateFormat, DRAFT_ISSUE, type DraftIssueCode } from "./decisionDraft";

/** Localized names for the closed Decision vocabularies; every key is a static literal so key checks can see it. */
export const useDecisionLabels = () => {
  const { t } = useTranslation();
  const questionType: Record<SystemOneQuestionType, string> = {
    [SYSTEM_ONE_QUESTION_TYPE.CHOICE]: t("chat.decision.questionType.choice"),
    [SYSTEM_ONE_QUESTION_TYPE.SCORE]: t("chat.decision.questionType.score"),
    [SYSTEM_ONE_QUESTION_TYPE.NOUL]: t("chat.decision.questionType.noul"),
  };
  const addQuestion: Record<SystemOneQuestionType, string> = {
    [SYSTEM_ONE_QUESTION_TYPE.CHOICE]: t("chat.decision.addQuestion.choice"),
    [SYSTEM_ONE_QUESTION_TYPE.SCORE]: t("chat.decision.addQuestion.score"),
    [SYSTEM_ONE_QUESTION_TYPE.NOUL]: t("chat.decision.addQuestion.noul"),
  };
  const instructionsPlaceholder: Record<SystemOneQuestionType, string> = {
    [SYSTEM_ONE_QUESTION_TYPE.CHOICE]: t("chat.decision.question.placeholder.choice"),
    [SYSTEM_ONE_QUESTION_TYPE.SCORE]: t("chat.decision.question.placeholder.score"),
    [SYSTEM_ONE_QUESTION_TYPE.NOUL]: t("chat.decision.question.placeholder.noul"),
  };
  const stateFormat: Record<DecisionStateFormat, string> = {
    [DECISION_STATE_FORMAT.TEXT]: t("chat.decision.state.formatText"),
    [DECISION_STATE_FORMAT.JSON]: t("chat.decision.state.formatJson"),
  };
  const statePlaceholder: Record<DecisionStateFormat, string> = {
    [DECISION_STATE_FORMAT.TEXT]: t("chat.decision.state.placeholderText"),
    [DECISION_STATE_FORMAT.JSON]: t("chat.decision.state.placeholderJson"),
  };
  const issue: Record<DraftIssueCode, string> = {
    [DRAFT_ISSUE.MODEL_REQUIRED]: t("chat.decision.issues.modelRequired"),
    [DRAFT_ISSUE.STATE_REQUIRED]: t("chat.decision.issues.stateRequired"),
    [DRAFT_ISSUE.STATE_INVALID_JSON]: t("chat.decision.issues.stateInvalidJson"),
    [DRAFT_ISSUE.QUESTION_REQUIRED]: t("chat.decision.issues.questionRequired"),
    [DRAFT_ISSUE.TOO_MANY_QUESTIONS]: t("chat.decision.issues.tooManyQuestions"),
    [DRAFT_ISSUE.INSTRUCTIONS_REQUIRED]: t("chat.decision.issues.instructionsRequired"),
    [DRAFT_ISSUE.OPTIONS_TOO_FEW]: t("chat.decision.issues.optionsTooFew"),
    [DRAFT_ISSUE.OPTIONS_TOO_MANY]: t("chat.decision.issues.optionsTooMany"),
    [DRAFT_ISSUE.OPTION_NAME_REQUIRED]: t("chat.decision.issues.optionNameRequired"),
    [DRAFT_ISSUE.OPTION_NAME_DUPLICATE]: t("chat.decision.issues.optionNameDuplicate"),
    [DRAFT_ISSUE.LEVELS_OUT_OF_RANGE]: t("chat.decision.issues.levelsOutOfRange"),
    [DRAFT_ISSUE.LEVEL_TEXT_REQUIRED]: t("chat.decision.issues.levelTextRequired"),
  };
  return { questionType, instructionsPlaceholder, addQuestion, stateFormat, statePlaceholder, issue };
};
