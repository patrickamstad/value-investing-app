// Shared number formatting for tables and charts. All helpers return "–" for missing values.

const EMPTY = "–";
const COMPACT_FROM = 1_000_000; // from here on even a "ratio" is only readable in compact form

const compactFormat = new Intl.NumberFormat("en-US", {
  notation: "compact",
  maximumSignificantDigits: 3,
});

const fixedFormat = (decimals) =>
  new Intl.NumberFormat("en-US", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
const oneDecimal = fixedFormat(1);
const twoDecimals = fixedFormat(2);
const exactFormat = new Intl.NumberFormat("en-US", {
  maximumFractionDigits: 6,
});

const isNumber = (value) => typeof value === "number" && Number.isFinite(value);

/** 2483920114 -> "2.48B", with a currency: "USD 2.48B" */
export const formatCompact = (value, currency) => {
  if (!isNumber(value)) return EMPTY;
  const text = compactFormat.format(value);
  return currency ? `${currency} ${text}` : text;
};

/** 27.02 -> "27.0", 0.1234 -> "0.12" (margins are stored as fractions, so small values keep two decimals) */
export const formatRatio = (value) => {
  if (!isNumber(value)) return EMPTY;
  const size = Math.abs(value);
  if (size >= COMPACT_FROM) return compactFormat.format(value);
  return (size >= 10 ? oneDecimal : twoDecimals).format(value);
};

/** 1313.1 -> "1,313.10" */
export const formatPrice = (value) =>
  isNumber(value) ? twoDecimals.format(value) : EMPTY;

/** The full number, for tooltips: 2483920114 -> "2,483,920,114" */
export const formatExact = (value) =>
  isNumber(value) ? exactFormat.format(value) : "";
