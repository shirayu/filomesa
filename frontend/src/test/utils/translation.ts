import { createInstance, type TFunction } from "i18next";

export const createTestTranslator = (translations: Record<string, string> = {}): TFunction => {
  const instance = createInstance();
  void instance.init({
    lng: "en",
    fallbackLng: false,
    resources: { en: { translation: translations } },
    initAsync: false,
    interpolation: { escapeValue: false },
  });
  return instance.t;
};
