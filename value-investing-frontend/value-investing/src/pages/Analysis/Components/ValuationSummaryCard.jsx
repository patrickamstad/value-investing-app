import React from "react";
import { getCurrencySymbol } from "../../valuation/components/selectorFunctions";
import PriceTag from "../../valuation/components/PriceTag";

function ValuationSummaryCard({
  currencyCode,
  title,
  price,
  colorPrice,
  marginOfSafety,
  impliedGrowth,
  terminalGrowth,
}) {
  // undefined → card without implied growth (e.g. net liquidation value); null → no g reproduces the price
  const showImpliedGrowth = impliedGrowth !== undefined;
  // market expects less growth than the model assumes → cheap (green), more → expensive (red)
  const impliedGrowthClass =
    impliedGrowth == null || terminalGrowth == null
      ? ""
      : impliedGrowth < terminalGrowth
      ? "undervalued"
      : "overvalued";

  return (
    <div className="valuation-summary-card">
      <PriceTag
        title={title}
        currencyCode={currencyCode}
        price={price}
        colorPrice={colorPrice}
      />
      <div className="margin-of-safety-section">
        MoS:{" "}
        <span
          className={colorPrice}
          style={{ backgroundColor: "transparent", fontSize: "16px" }}>

          {marginOfSafety > 0 ? "+" : ""}
          {marginOfSafety} %
        </span>
      </div>
      {showImpliedGrowth && (
        <div
          className="margin-of-safety-section"
          title={
            impliedGrowth == null
              ? "No growth rate reproduces the current price with these assumptions (residual earnings and the price premium over book value have opposite signs)"
              : "Growth rate of residual earnings that the current market price implies"
          }>
          Implied g:{" "}
          <span
            className={impliedGrowthClass}
            style={{ backgroundColor: "transparent", fontSize: "16px" }}>
            {impliedGrowth == null
              ? "n/a"
              : `${impliedGrowth > 0 ? "+" : ""}${(impliedGrowth * 100).toFixed(1)} %`}
          </span>
        </div>
      )}
    </div>
  );
}

export default ValuationSummaryCard;
