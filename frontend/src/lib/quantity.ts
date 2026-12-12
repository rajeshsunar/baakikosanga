/**
 * Exact decimal arithmetic for stock quantities (3 dp) — used only to PREVIEW
 * a change ("5 → 2.5 kg") before sending it. The backend does the real
 * calculation. Values are held as BigInt thousandths, never JS floats, so
 * 0.1 + 0.2 is exactly 0.3.
 */

const SCALE = 1000n;
const QUANTITY_INPUT = /^\d{1,11}(\.\d{0,3})?$/;
const MONEY_INPUT = /^\d{1,12}(\.\d{0,2})?$/;
const API_DECIMAL = /^-?\d+(\.\d+)?$/;

/** Nepali keyboards type ०-९; the API takes Western digits (D6). */
export function normaliseDigits(input: string): string {
  return input.replace(/[०-९]/g, (digit) => String(digit.charCodeAt(0) - 0x0966)).replace(/,/g, "").trim();
}

/** User input → thousandths, or null if not a valid non-negative quantity (max 3 dp). */
export function parseQuantityInput(input: string): bigint | null {
  const value = normaliseDigits(input);
  if (!QUANTITY_INPUT.test(value)) return null;
  const [whole, fraction = ""] = value.split(".");
  return BigInt(whole) * SCALE + BigInt(fraction.padEnd(3, "0"));
}

/** API decimal string (may be negative, e.g. "-3.000") → thousandths. */
export function fromApiQuantity(value: string): bigint {
  if (!API_DECIMAL.test(value)) throw new Error(`Expected a decimal string, got "${value}"`);
  const negative = value.startsWith("-");
  const [whole, fraction = ""] = value.replace("-", "").split(".");
  const amount = BigInt(whole) * SCALE + BigInt(fraction.slice(0, 3).padEnd(3, "0"));
  return negative ? -amount : amount;
}

/** Thousandths → "2.500" (a decimal string formatQuantity accepts). */
export function toDecimalString(value: bigint): string {
  const negative = value < 0n;
  const absolute = negative ? -value : value;
  const fraction = (absolute % SCALE).toString().padStart(3, "0");
  return `${negative ? "-" : ""}${absolute / SCALE}.${fraction}`;
}

/** Normalised money input ("1,200.5" → "1200.5"), or null if invalid. */
export function parseMoneyInput(input: string): string | null {
  const value = normaliseDigits(input);
  if (!MONEY_INPUT.test(value)) return null;
  return value.endsWith(".") ? value.slice(0, -1) : value;
}
