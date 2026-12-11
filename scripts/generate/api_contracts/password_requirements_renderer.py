"""Render the password requirement frontend contract."""

import json

from filomesa.domain.constants import PasswordValidationSettings, UserSettings


def render_password_requirement_contracts() -> list[str]:
    """Render PASSWORD_REQUIREMENTS_CONTRACT from the domain password settings."""
    return [
        "export const PASSWORD_REQUIREMENTS_CONTRACT = {",
        f"  minLength: {UserSettings.MIN_PASSWORD_LENGTH},",
        f"  maxLength: {UserSettings.MAX_PASSWORD_LENGTH},",
        f"  minUppercase: {PasswordValidationSettings.MIN_UPPERCASE},",
        f"  minLowercase: {PasswordValidationSettings.MIN_LOWERCASE},",
        f"  minDigits: {PasswordValidationSettings.MIN_DIGITS},",
        f"  minSpecialChars: {PasswordValidationSettings.MIN_SPECIAL_CHARS},",
        f"  specialChars: {json.dumps(PasswordValidationSettings.SPECIAL_CHARS, ensure_ascii=True, sort_keys=True)},",
        "} as const;",
        "",
    ]
