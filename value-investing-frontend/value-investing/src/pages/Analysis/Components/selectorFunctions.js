// import { type } from "@testing-library/user-event/dist/type";
import {
  computeTotalLiabilities,
  sumBalanceSheetItems,
} from "../../valuation/components/selectorFunctions";

export function computeOpIncomeTopDown(data, caseIndex) {
  var opIncome = data?.revenue[caseIndex] * data?.op_margins[caseIndex];

  return opIncome;
}

export function computeOpIncomeBottomUp(data, caseIndex) {
  var opIncome =
    data?.revenue[caseIndex] -
    data?.cogs[caseIndex] -
    data?.sga[caseIndex] -
    data?.rnd[caseIndex] -
    data?.other_opex[caseIndex];

  return opIncome;
}

export function computeOpMarginBottomUp(data, caseIndex) {
  var opIncome = computeOpIncomeBottomUp(data, caseIndex);
  return opIncome / data?.revenue[caseIndex];
}

export function computeNopatTopDown(data, taxRate, caseIndex) {
  var nopat =
    data?.revenue[caseIndex] * data?.op_margins[caseIndex] * (1 - taxRate);

  return nopat;
}

export function computeNopatBottomUp(data, taxRate, caseIndex) {
  var opIncome = computeOpIncomeBottomUp(data, caseIndex);
  return opIncome * (1 - taxRate);
}

export function computeEquityVal(b0, nopat, wacc, noa, g, caseIndex) {
  if (!b0 || !noa) return null;

  //compute residual earnings 1 = (NOPAT - r*NOA)/(1+r)
  var re1 = (nopat[caseIndex] - wacc * noa[caseIndex]) / (1 + wacc);

  // compute second term = (NOPAT - r*NOA)/((1+r)*(r-g))
  var re2 =
    (nopat[caseIndex] - wacc * noa[caseIndex]) / ((1 + wacc) * (wacc - g));

  return b0[caseIndex] + re1 + re2;
}

/**
 * Market-implied growth g: the terminal growth rate at which computeEquityVal reproduces the market cap.
 * Solves market_cap = b0 + RE/(1+r) + RE/((1+r)(r-g)) for g (same formula as the valuation migration,
 * see penman_core/SPEC.md §6):
 *   X = (1+r)(market_cap - b0) - RE ,  g = r - RE/X
 * A solution with g < r exists only if RE and X have the same sign, otherwise returns null (undefined):
 * - RE > 0, X <= 0: price at/below the no-growth floor, the market expects RE to turn negative
 * - RE < 0, X > 0: price above book despite negative RE, the market expects RE to turn positive
 */
export function computeImpliedGrowth(b0, nopat, wacc, noa, marketCap, caseIndex) {
  if (!b0 || !noa || !marketCap || wacc == null) return null;

  const re = nopat[caseIndex] - wacc * noa[caseIndex];
  const x = (1 + wacc) * (marketCap - b0[caseIndex]) - re;
  if (!Number.isFinite(re) || !Number.isFinite(x) || x === 0 || re / x <= 0) {
    return null;
  }
  return wacc - re / x;
}

export function computeNetOpAssets(data, caseIndex) {
  if (!data?.operatingAssets || !data?.operatingLiabilities) return null;
  return data.operatingAssets[caseIndex] - data.operatingLiabilities[caseIndex];
}

export function computeTotAssets(balanceSheet) {
  const sumCurrentAssets = sumBalanceSheetItems(balanceSheet.currentAssets);
  const sumNonCurrentAssets = sumBalanceSheetItems(
    balanceSheet.nonCurrentAssets
  );

  return sumCurrentAssets + sumNonCurrentAssets;
}

export function computeTotLiab(balanceSheet) {
  const sumCurrentLiab = sumBalanceSheetItems(balanceSheet.currentLiab);
  const sumNonCurrentLiab = sumBalanceSheetItems(balanceSheet.nonCurrentLiab);

  return sumCurrentLiab + sumNonCurrentLiab;
}

export function computeNetLiqValue(balanceSheet) {
  const totalAssets = computeTotAssets(balanceSheet);
  const totalLiabilities = computeTotLiab(balanceSheet);

  return totalAssets - totalLiabilities;
}

// nopat is already after tax (computeNopatTopDown / computeNopatBottomUp) - don't tax it again
export function computeRnoa(nopat, noa) {
  return nopat / noa;
}

// asset turnover = revenue / NOA of one case
export function computeAto(revenue, noa) {
  if (revenue == null || !noa) return null;
  return revenue / noa;
}
