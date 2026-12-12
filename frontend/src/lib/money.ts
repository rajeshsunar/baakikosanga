/**
 * Money display helpers.
 *
 * The backend computes every amount and sends it as a decimal STRING
 * (e.g. "123456.5"). This module only formats — it never does arithmetic
 * on money, and never converts to a JS number, which would lose precision.
 *
 * Decided (docs/05-open-questions.md Q2): Western digits, Nepali lakh/crore
 * grouping, रु prefix in both languages.
 */

const DECIMAL_PATTERN = /^-?\d+(\.\d+)?$/;

// en-IN gives lakh/crore grouping: 1,23,456.00
const npr = new Intl.NumberFormat("en-IN", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const qty = new Intl.NumberFormat("en-IN", {
  maximumFractionDigits: 3,
});

function assertDecimalString(value: string): void {
  if (!DECIMAL_PATTERN.test(value)) {
    throw new Error(`Expected a decimal string from the API, got "${value}"`);
  }
}

/** "123456.5" → "रु 1,23,456.50" */
export function formatNPR(amount: string): string {
  assertDecimalString(amount);
  // Intl.NumberFormat accepts decimal strings and formats them exactly,
  // without passing through a floating-point number.
  return `रु ${npr.format(amount as Intl.StringNumericLiteral)}`;
}

/** "5.000" → "5", "2.500" → "2.5" — decimals only when non-integer. */
export function formatQuantity(quantity: string): string {
  assertDecimalString(quantity);
  return qty.format(quantity as Intl.StringNumericLiteral);
}
