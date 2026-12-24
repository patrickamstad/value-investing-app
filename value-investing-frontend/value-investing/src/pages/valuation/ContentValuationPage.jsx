import React, { useEffect, useRef, useState } from "react";
import Layout from "../GlobalComponents/Layout";
import "./styles.css";
import TickerAutoComplete from "./components/TickerAutoComplete";
import { useSelector } from "react-redux";
import LineGraph from "./components/LineGraph";
import CompanySearchField from "./components/CompanySearchField";
import CompanyValuation from "./components/CompanyValuation";

function ContentValuationPage() {
  const valuationState = useSelector((state) => state.valuation);

  return (
    <>
      <Layout>
      <main className="main-content-wrapper relative-position">
        <div className="flex-wrapper-main-content">
          <div className="title-section" style={{ marginBottom: "3rem" }}>
            <div className="title">Stock Valuation</div>
            <div className="sub-title" style={{ marginTop: "6px" }}>
              Value stocks to find your next winning investment.
            </div>
          </div>
          <CompanySearchField />

          {/* loop through valuation data */}
          {valuationState.assetValuations.map(({ qfsSymbol }) => (
            <CompanyValuation key={qfsSymbol} qfsSymbol={qfsSymbol} />
          ))}
        </div>
      </main>
      </ Layout>
    </>
  );
}

export default ContentValuationPage;
