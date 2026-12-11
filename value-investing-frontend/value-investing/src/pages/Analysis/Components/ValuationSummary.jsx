import React from "react";
import ValuationSummaryCard from "./ValuationSummaryCard";
import { getCurrencySymbol } from "../../valuation/components/selectorFunctions";
import { useSelector } from "react-redux";
import { computeNetLiqValue } from "./selectorFunctions";
import SaveValuationModel from "./SaveValuationModel";
import SaveModel from "./SaveModel.tsx";
import MarketImpliedGrowthCard from "./MarketImpliedGrowthCard";

const equityValTitles = [
  "Equity Val (bear)",
  "Equity Val (base)",
  "Equity Val (bull)",
];

function ValuationSummary({
  currencyCode,
  equityVals,
  impliedGrowth,
  terminalGrowth,
  lastClosePrice,
  nrShares,
  qfsSymbol,
  penmanG,
  penmanGTtm,
  penmanGDate,
}) {
  //compute the equity value for bear, base, bull
  const netLiqValue = useSelector((state) =>
    computeNetLiqValue(state.analysis?.balanceSheet)
  );

  const netLiqValuePerShare = netLiqValue / nrShares;

  return (
    <div className="glass-card" style={{ marginTop: "20px" }}>
      {" "}
      <div
        className="title-mid-size"
        style={{
          marginBottom: "20px",
          display: "flex",
          justifyContent: "space-between",
        }}>
        <div>
          Valuation Summary {qfsSymbol}
          <span
            className="title-last-close-price"
            style={{ fontSize: "14px", marginLeft: "10px" }}>
            (Last Close Price: {getCurrencySymbol(currencyCode)}{" "}
            {lastClosePrice})
          </span>
        </div>
        <div style={{ display: "flex", gap: "10px", overflow: "visible" }}>
          <SaveValuationModel qfsSymbol={qfsSymbol} />
          <SaveModel />
        </div>
      </div>
      <div className="flex-wrapper-valuation-summary">
        {equityVals?.map((val, index) => {
          let valPerShare = val / nrShares;
          return (
            <ValuationSummaryCard
              currencyCode={currencyCode}
              title={equityValTitles[index]}
              price={valPerShare.toFixed(2)}
              marginOfSafety={(
                ((valPerShare - lastClosePrice) / lastClosePrice) *
                100
              ).toFixed(1)}
              colorPrice={
                valPerShare > lastClosePrice ? "undervalued" : "overvalued"
              }
              impliedGrowth={impliedGrowth?.[index]}
              terminalGrowth={terminalGrowth}
            />
          );
        })}
        {/* liquidation value */}
        <ValuationSummaryCard
          currencyCode={currencyCode}
          title="Net Liq. Value (per share)"
          price={netLiqValuePerShare.toFixed(2)}
          marginOfSafety={(
            ((netLiqValuePerShare - lastClosePrice) / lastClosePrice) *
            100
          ).toFixed(1)}
          colorPrice={
            netLiqValuePerShare > lastClosePrice ? "undervalued" : "overvalued"
          }
        />
        <MarketImpliedGrowthCard
          penmanG={penmanG}
          penmanGTtm={penmanGTtm}
          penmanGDate={penmanGDate}
          terminalGrowth={terminalGrowth}
        />
      </div>
    </div>
  );
}

export default ValuationSummary;
