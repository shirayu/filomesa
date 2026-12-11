export type SettingsInputConstraintFixture = {
  surface:
    | "admin-export"
    | "admin-media"
    | "admin-media-cleanup"
    | "admin-maintenance"
    | "admin-chat-streaming"
    | "user-chat"
    | "user-attachments"
    | "user-notifications"
    | "user-media-cleanup";
  field: string;
  contract: string;
  min?: number;
  max?: number;
  defaultValue?: number;
  step?: number | "any";
  invalidValues: number[];
  validValues: number[];
  acceptsNull?: boolean;
};
