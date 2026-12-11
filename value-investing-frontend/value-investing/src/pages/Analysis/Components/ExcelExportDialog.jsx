import React, { useEffect, useState } from "react";
import {
  Button,
  Checkbox,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControlLabel,
  FormLabel,
  InputAdornment,
  Stack,
  TextField,
  ToggleButton,
  ToggleButtonGroup,
} from "@mui/material";
import FileDownloadIcon from "@mui/icons-material/FileDownload";

// Dialog text inherits the orange header color from the global dark theme (App.css); these keep
// labels, hints and options readable and consistent with the Valuation Assumptions panel.
const labelSx = {
  display: "block",
  fontFamily: "var(--font-family)",
  fontSize: "13px",
  mb: 1,
  color: "var(--label-color-input-fields) !important",
};
const toggleSx = {
  "& .MuiToggleButton-root": {
    fontFamily: "var(--font-family)",
    color: "var(--text-color-grey-scale)",
    borderColor: "var(--border-color-button-group, #444444)",
  },
  "& .MuiToggleButton-root.Mui-selected": {
    color: "var(--action-color)",
    backgroundColor: "var(--action-color-more-transparent)",
  },
  "& .MuiToggleButton-root.Mui-selected:hover": {
    backgroundColor: "var(--action-color-transparent)",
  },
};
const checkboxLabelSx = {
  ml: 0,
  "& .MuiFormControlLabel-label": {
    fontFamily: "var(--font-family)",
    fontSize: "14px",
    color: "var(--inner-text-input-fields)",
  },
};
const taxFieldSx = {
  "& .MuiOutlinedInput-notchedOutline": { borderColor: "var(--border-color-button-group, #444444)" },
  "& .MuiOutlinedInput-root:hover .MuiOutlinedInput-notchedOutline": {
    borderColor: "var(--action-color)",
  },
  "& .MuiOutlinedInput-root.Mui-focused .MuiOutlinedInput-notchedOutline": {
    borderColor: "var(--action-color)",
  },
  "& .MuiInputAdornment-root .MuiTypography-root": { color: "var(--input-fields-icons-color)" },
  "& .MuiFormHelperText-root": {
    fontFamily: "var(--font-family)",
    color: "var(--text-color-grey-scale)",
    mx: 0,
  },
  "& .MuiFormHelperText-root.Mui-error": { color: "var(--error-red)" },
};

/**
 * Options for the per-company Excel export (backend: CompanyExcelExportAPIView).
 * All available periods are always exported.
 */
function ExcelExportDialog({
  open,
  onClose,
  onExport,
  isExporting,
  defaultCurrency = "reporting",
  defaultTaxRate = 0.25,
  reportingCurrencyCode,
  tradingCurrencyCode,
}) {
  const [currency, setCurrency] = useState(defaultCurrency);
  const [units, setUnits] = useState("millions");
  const [ttm, setTtm] = useState(true);
  const [includeSources, setIncludeSources] = useState(true);
  // tax rate is edited in percent, sent as a fraction (25 -> 0.25)
  const [taxRatePct, setTaxRatePct] = useState(String(defaultTaxRate * 100));

  useEffect(() => {
    if (open) {
      setCurrency(defaultCurrency);
      setTaxRatePct(String(Math.round(defaultTaxRate * 1000) / 10));
    }
  }, [open, defaultCurrency, defaultTaxRate]);

  const taxRateNum = Number(taxRatePct);
  const taxRateInvalid = taxRatePct === "" || Number.isNaN(taxRateNum) || taxRateNum < 0 || taxRateNum >= 100;

  const handleExport = () =>
    onExport({
      currency,
      units,
      ttm,
      include_sources: includeSources,
      tax_rate: taxRateNum / 100,
    });

  return (
    <Dialog open={open} onClose={isExporting ? undefined : onClose} maxWidth="xs" fullWidth>
      <DialogTitle sx={{ fontFamily: "var(--font-family)", fontWeight: 700 }}>
        Export to Excel
      </DialogTitle>
      <DialogContent>
        <Stack spacing={3} sx={{ mt: 1 }}>
          <div>
            <FormLabel sx={labelSx}>Currency</FormLabel>
            <ToggleButtonGroup
              exclusive
              fullWidth
              size="small"
              sx={toggleSx}
              value={currency}
              onChange={(_, v) => v && setCurrency(v)}>
              <ToggleButton value="reporting">
                Reporting{reportingCurrencyCode ? ` (${reportingCurrencyCode})` : ""}
              </ToggleButton>
              <ToggleButton value="trading">
                Trading{tradingCurrencyCode ? ` (${tradingCurrencyCode})` : ""}
              </ToggleButton>
            </ToggleButtonGroup>
          </div>
          <div>
            <FormLabel sx={labelSx}>Units</FormLabel>
            <ToggleButtonGroup
              exclusive
              fullWidth
              size="small"
              sx={toggleSx}
              value={units}
              onChange={(_, v) => v && setUnits(v)}>
              <ToggleButton value="millions">Millions</ToggleButton>
              <ToggleButton value="raw">Raw</ToggleButton>
            </ToggleButtonGroup>
          </div>
          <div>
            <TextField
              fullWidth
              size="small"
              type="number"
              label="Tax rate (NOPAT)"
              sx={taxFieldSx}
              value={taxRatePct}
              onChange={(e) => setTaxRatePct(e.target.value)}
              error={taxRateInvalid}
              helperText={
                taxRateInvalid
                  ? "Enter a value between 0 and 100"
                  : "Fixed rate for all periods, editable later on the Assumptions sheet"
              }
              inputProps={{ min: 0, max: 99.9, step: 0.5 }}
              InputProps={{ endAdornment: <InputAdornment position="end">%</InputAdornment> }}
            />
          </div>
          <Stack spacing={0.5}>
            <FormControlLabel
              sx={checkboxLabelSx}
              control={<Checkbox checked={ttm} onChange={(e) => setTtm(e.target.checked)} />}
              label="Include TTM / latest quarter columns"
            />
            <FormControlLabel
              sx={checkboxLabelSx}
              control={
                <Checkbox
                  checked={includeSources}
                  onChange={(e) => setIncludeSources(e.target.checked)}
                />
              }
              label="Include source column (DB field per row)"
            />
          </Stack>
        </Stack>
      </DialogContent>
      <DialogActions sx={{ px: 3, pb: 2 }}>
        <Button
          onClick={onClose}
          disabled={isExporting}
          sx={{
            fontFamily: "var(--font-family)",
            color: "var(--text-color-grey-scale)",
            "&:hover": { color: "var(--inner-text-input-fields)" },
          }}>
          Cancel
        </Button>
        <Button
          variant="contained"
          onClick={handleExport}
          disabled={isExporting || taxRateInvalid}
          startIcon={
            isExporting ? <CircularProgress size={18} color="inherit" /> : <FileDownloadIcon />
          }
          sx={{
            fontFamily: "var(--font-family)",
            fontWeight: 600,
            color: "black",
            bgcolor: "var(--action-color)",
            "&:hover": { bgcolor: "var(--header-color)" },
            // light theme: white text on indigo, no dark-navy hover (dark theme unchanged)
            "body.light-theme &": { color: "white" },
            "body.light-theme &:hover": { bgcolor: "var(--action-color-monaco-editor-hover)" },
          }}>
          Download
        </Button>
      </DialogActions>
    </Dialog>
  );
}

export default ExcelExportDialog;
