export interface PasswordChecks {
  length: boolean;
  upper: boolean;
  lower: boolean;
  digit: boolean;
  special: boolean;
  allValid: boolean;
}

export function evaluatePassword(value: string): PasswordChecks {
  const length = value.length >= 8;
  const upper = /\p{Lu}/u.test(value);
  const lower = /\p{Ll}/u.test(value);
  const digit = /\p{Nd}/u.test(value);
  const special = /[\p{P}\p{S}]/u.test(value);
  return {
    length,
    upper,
    lower,
    digit,
    special,
    allValid: length && upper && lower && digit && special,
  };
}
