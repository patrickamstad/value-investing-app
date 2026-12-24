import { createSlice } from "@reduxjs/toolkit";

const initialState = {
  tickerSymbols: [],
  selectedTickerSymbols: [],
  assetValuations: [],
  penmanValuations: [],
};

export const valuationSlice = createSlice({
  name: "valuation",
  initialState,
  reducers: {
    initializeTickerSymbols: (state, action) => {
      state.tickerSymbols = action.payload;
    },
    setSelectedTickers: (state, action) => {
      state.selectedTickerSymbols = action.payload;
    },
    initializeAssetValuations: (state, action) => {
      state.assetValuations = action.payload;
    },
    initializePenmanValuations: (state, action) => {
      state.penmanValuations = action.payload;
    },
    updateAssetValMultChange: (state, action) => {
      const { qfsSymbol, category, metric, newValue } = action.payload;

      // get company out of asset valuation data
      const company = state.assetValuations.find(
        (item) => item.qfsSymbol === qfsSymbol
      );
      if (!company) return; // Symbol not found

      // categories are currentAssets, nonCurrentAssets, etc.
      const items = company.data[category];
      if (!items) return; // Invalid category

      // find the metric of interest
      const target = items.find((entry) => entry.metric === metric);
      if (!target) return; // Metric not found

      target.multiplier = newValue; // Immer lets you mutate directly
    },
    updateAssetValuationData: (state, action) => {
      const { qfsSymbol, category, metric, newValue } = action.payload;

      // get company out of asset valuation data
      const company = state.assetValuations.find(
        (item) => item.qfsSymbol === qfsSymbol
      );
      if (!company) return; // Symbol not found

      // categories are currentAssets, nonCurrentAssets, etc.
      const items = company.data[category];
      if (!items) return; // Invalid category

      // find the metric of interest
      const target = items.find((entry) => entry.metric === metric);
      if (!target) return; // Metric not found

      target.value = newValue; // Immer lets you mutate directly
    },
  },
});

export const {
  initializeTickerSymbols,
  setSelectedTickers,
  updateAssetValuationData,
  updateAssetValMultChange,
  initializeAssetValuations,
  initializePenmanValuations,
} = valuationSlice.actions;

export default valuationSlice.reducer;
