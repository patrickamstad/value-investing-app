import React from "react";
import { Tooltip } from "@mui/material";
import HelpOutlineIcon from "@mui/icons-material/HelpOutline";

// Parameters of migrations/quickfs_database/migrate_valuation_data.py (equity_val_penman / _ttm)
const WACC = "10 %";
const TAX = "30 %";

function formatG(g) {
  if (g == null) return "n/a";
  return `${g > 0 ? "+" : ""}${(g * 100).toFixed(1)} %`;
}

const EBIT_ASSUMPTION = {
  hist: "EBIT = avg. revenue × avg. operating margin of the last 3 fiscal years",
  ttm: "EBIT = operating income of the last 12 months (4 quarters or 2 half-years)",
};

/** Market-implied growth g from stored historical valuation data (Valuation.penman_g / penman_g_ttm). */
function MarketImpliedGrowthCard({
  penmanG,
  penmanGTtm,
  penmanGDate,
  terminalGrowth,
}) {
  // same color logic as the scenario cards: market expects less growth than the model → green
  const colorClass = (g) =>
    g == null || terminalGrowth == null ? "" : g < terminalGrowth ? "undervalued" : "overvalued";

  const rows = [
    ["hist", "Hist. (3y avg)", penmanG],
    ["ttm", "TTM", penmanGTtm],
  ];

  return (
    <div className="valuation-summary-card">
      <div className="flexbox-wrapper-price-tag">
        <div className="title-price-tag">Market-implied g</div>
      </div>
      {rows.map(([variant, label, g]) => (
        <div
          className="margin-of-safety-section"
          key={variant}
          style={{ display: "flex", alignItems: "center", gap: "6px" }}>
          <span>{label}:</span>
          <span className={colorClass(g)} style={{ backgroundColor: "transparent", fontSize: "16px" }}>
            {formatG(g)}
          </span>
          <Tooltip
            arrow
            placement="top"
            enterTouchDelay={0}
            title={
              <span style={{ fontFamily: "var(--font-family)", fontSize: "12px" }}>
                {EBIT_ASSUMPTION[variant]}
              </span>
            }>
            <HelpOutlineIcon
              aria-label={`How ${label} is computed`}
              sx={{ fontSize: 16, color: "var(--text-color-grey-scale)", cursor: "help" }}
            />
          </Tooltip>
        </div>
      ))}
      {penmanGDate && (
        <div style={{ fontSize: "12px", color: "var(--text-color-grey-scale)", marginTop: "8px" }}>
          as of {penmanGDate} · WACC {WACC}, tax {TAX}
        </div>
      )}
    </div>
  );
}

export default MarketImpliedGrowthCard;
