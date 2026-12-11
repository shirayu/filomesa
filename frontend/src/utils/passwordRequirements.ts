import { PASSWORD_REQUIREMENTS_CONTRACT } from "@/types/api/contracts.gen";

const { minLength, maxLength, minSpecialChars, specialChars } = PASSWORD_REQUIREMENTS_CONTRACT;
const specialCharsSet = new Set(specialChars);

const isUppercaseAsciiLetter = (char: string): boolean => char >= "A" && char <= "Z";
const isLowercaseAsciiLetter = (char: string): boolean => char >= "a" && char <= "z";
const isAsciiDigit = (char: string): boolean => char >= "0" && char <= "9";
const isPrintableAscii = (char: string): boolean => {
  const codePoint = char.codePointAt(0) ?? 0;
  return codePoint >= 0x20 && codePoint <= 0x7e;
};

export const PASSWORD_REQUIREMENTS = [
  { key: "length", test: (password: string) => password.length >= minLength && password.length <= maxLength },
  { key: "uppercase", test: (password: string) => [...password].some(isUppercaseAsciiLetter) },
  { key: "lowercase", test: (password: string) => [...password].some(isLowercaseAsciiLetter) },
  { key: "digit", test: (password: string) => [...password].some(isAsciiDigit) },
  {
    key: "special",
    test: (password: string) => [...password].filter((char) => specialCharsSet.has(char)).length >= minSpecialChars,
  },
  { key: "printable", test: (password: string) => password.length > 0 && [...password].every(isPrintableAscii) },
] as const;

export type PasswordRequirementKey = (typeof PASSWORD_REQUIREMENTS)[number]["key"];

export const getPasswordRequirementState = (password: string): Record<PasswordRequirementKey, boolean> =>
  Object.fromEntries(PASSWORD_REQUIREMENTS.map(({ key, test }) => [key, test(password)])) as Record<
    PasswordRequirementKey,
    boolean
  >;
