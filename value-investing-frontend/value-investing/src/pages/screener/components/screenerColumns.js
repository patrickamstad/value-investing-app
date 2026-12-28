// How the screener columns are labelled, sized and formatted. The columns depend on the filters the
// user picked, so everything is derived from the column key and the values in it.
import {
  formatCompact,
  formatPrice,
  formatRatio,
} from "../../../utils/formatNumber";

const LABELS = { qfs_symbol_id: "Ticker", qfs_symbol: "Ticker" };

const TEXT_SIZES = {
  qfs_symbol_id: 110,
  qfs_symbol: 110,
  name: 200,
  company: 200,
  industry: 160,
  exchange: 100,
};
const DEFAULT_TEXT_SIZE = 140;
const NUMBER_SIZE = 100;

// a column whose typical value is at least this large holds amounts (market cap, revenue, shares)
const AMOUNT_FROM = 100_000;

/** "penman_mos_ttm" -> "Penman mos ttm" */
export const columnLabel = (key) => {
  if (LABELS[key]) return LABELS[key];
  const text = key.replace(/_+/g, " ").trim();
  return text ? text[0].toUpperCase() + text.slice(1) : key;
};

export const textColumnSize = (key) => TEXT_SIZES[key] ?? DEFAULT_TEXT_SIZE;
export const numberColumnSize = NUMBER_SIZE;

/** All rows count, not just the first one: a company can have no value for a metric. */
export const isNumericColumn = (rows, key) => {
  const values = rows.map((row) => row[key]).filter((value) => value != null);
  return values.length > 0 && values.every((v) => typeof v === "number");
};

const isPrice = (key) =>
  /(^|_)price(_|$)|per_share/i.test(key) && !/price_to/i.test(key);

/** One format per column. The median decides, so a single outlier can't change the whole column. */
export const numberFormatter = (rows, key) => {
  if (isPrice(key)) return formatPrice;
  const sizes = rows
    .map((row) => row[key])
    .filter((value) => typeof value === "number")
    .map(Math.abs)
    .sort((a, b) => a - b);
  const median = sizes[Math.floor(sizes.length / 2)] ?? 0;
  return median >= AMOUNT_FROM ? (value) => formatCompact(value) : formatRatio;
};
