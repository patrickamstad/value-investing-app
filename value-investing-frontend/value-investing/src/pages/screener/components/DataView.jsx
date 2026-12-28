import {
  MaterialReactTable,
  useMaterialReactTable,
} from "material-react-table";
import React, { useMemo, useState } from "react";
import { useDispatch, useSelector } from "react-redux";
import PlaylistAddIcon from "@mui/icons-material/PlaylistAdd";
import FileDownloadOutlinedIcon from "@mui/icons-material/FileDownloadOutlined";
import IconButton from "@mui/material/IconButton";
import Tooltip from "@mui/material/Tooltip";
import ColumnAddModal from "./ColumnAddModal";
import { downloadTableAsCsv } from "./exportCsv";
import {
  columnLabel,
  isNumericColumn,
  numberColumnSize,
  numberFormatter,
  textColumnSize,
} from "./screenerColumns";
import { formatExact } from "../../../utils/formatNumber";
import { setDataViewTickers } from "../../../features/stockScreenerSlice";
import "./screenerTableStyles.css";
import PanToolOutlinedIcon from "@mui/icons-material/PanToolOutlined";
import MenuOpenIcon from "@mui/icons-material/MenuOpen";
import StarMenu from "../../GlobalComponents/StarMenu"; // <-- Import StarMenu
import { useNavigate } from "react-router-dom";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import BackdropLoading from "../../GlobalComponents/BackdropLoading";
import useAxiosWithAuth from "../../../axios/useAxiosWithAuth";
import { useSnackbar } from "../../GlobalComponents/SnackbarProvider";
import {
  initializeTickerSymbol,
  initializeCompanyData,
  initializeValuationData,
  initalizeBalanceSheet,
} from "../../../features/analysisSlice";
import { setHighlightedTicker } from "../../../features/stockScreenerSlice";

const SmallDragIcon = (props) => (
  <PanToolOutlinedIcon {...props} style={{ fontSize: 16 }} />
);

function DataView() {
  const screenerState = useSelector((state) => state.stockscrenner);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const dispatch = useDispatch();

  // --- NEW STATE & NAVIGATION LOGIC ---
  const navigate = useNavigate();
  const axiosInstanceAuth = useAxiosWithAuth();
  const { showMessage } = useSnackbar();

  const [anchorEl, setAnchorEl] = useState(null);
  const [selectedTickerData, setSelectedTickerData] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const isMenuOpen = Boolean(anchorEl);

  const handleCloseMenu = () => {
    setAnchorEl(null);
    setSelectedTickerData(null);
  };

  const handleNavigateToAnalysis = (targetTab) => {
    handleCloseMenu();

    if (selectedTickerData) {
      setIsLoading(true);

      // FIX: Handle both qfs_symbol_id (from Screener) and qfs_symbol (Analysis convention)
      const symbol =
        selectedTickerData.qfs_symbol || selectedTickerData.qfs_symbol_id;

      // Create a normalized object to ensure Analysis page has the correct 'qfs_symbol' property
      const normalizedTickerData = {
        ...selectedTickerData,
        qfs_symbol: symbol,
      };

      // Initialize symbol in Redux
      dispatch(initializeTickerSymbol(normalizedTickerData));

      // 1. Fetch Analysis Data (Uses axiosInstanceAuth for token)
      const fetchAnalysis = axiosInstanceAuth
        .get(`screener/analysis/${symbol}/`)
        .then((response) => {
          dispatch(initializeCompanyData(response.data));
          dispatch(initializeValuationData(response?.data?.valuationDefaults));
        })
        .catch((error) => {
          if (error.response && error.response.status === 401) {
            showMessage("Session expired. Please log in again.", "error");
            navigate("/"); // Redirect to Login
            return;
          }
          // Show error to user
          showMessage(`Error fetching data: ${error.message || error}`);
          console.error("ERROR: GET screener/analysis/: ", error);
          throw error;
        });

      // 2. Fetch Balance Sheet Data (Uses axiosInstanceAuth for token)
      const fetchBalanceSheet = axiosInstanceAuth
        .post("/screener/asset-val-fundamentals/", {
          qfs_symbols: [symbol],
        })
        .then((response) => {
          dispatch(initalizeBalanceSheet(response.data[0]?.data));
        })
        .catch((error) => {
          if (error.response && error.response.status === 401) {
            return;
          }
          showMessage(`Error computing asset val ${error}`, "error");
          console.error(
            "ERROR: POST /screener/asset-val-fundamentals/: ",
            error
          );
        });

      // Wait for requests to finish
      Promise.all([fetchAnalysis, fetchBalanceSheet])
        .then(() => {
          setIsLoading(false);
          // Navigate only after successful fetch
          navigate("/analysis", { state: { initialTab: targetTab } });
        })
        .catch(() => {
          setIsLoading(false);
        });
    }
  };
  // ------------------------------------

  //define columns
  const columns = useMemo(() => {
    if (screenerState?.queryResult.length > 0) {
      const rows = screenerState.queryResult;
      let generatedColumns = [];

      // Create the dynamic columns from data
      for (const key of Object.keys(rows[0])) {
        // Define which columns are clickable
        const isClickable =
          key === "qfs_symbol" || key === "name" || key === "company";

        if (isNumericColumn(rows, key)) {
          const format = numberFormatter(rows, key);
          generatedColumns.push({
            accessorKey: key,
            header: columnLabel(key),
            size: numberColumnSize,
            meta: { numeric: true },
            Cell: ({ cell }) => (
              <span title={formatExact(cell.getValue())}>
                {format(cell.getValue())}
              </span>
            ),
          });
        } else {
          generatedColumns.push({
            accessorKey: key,
            header: columnLabel(key),
            size: textColumnSize(key),
            // the pinned column keeps its width, the others share the free space
            grow: key !== "name",
            Cell: ({ row, cell }) => {
              if (isClickable) {
                return (
                  <span
                    className="screener-cell-text"
                    title={cell.getValue()}
                    style={{
                      cursor: "pointer",
                      color: "var(--header-color)",
                      textDecoration: "underline",
                    }}
                    onClick={(event) => {
                      event.stopPropagation(); // Prevent default row click behavior
                      setAnchorEl(event.currentTarget);
                      setSelectedTickerData(row.original);
                    }}>
                    {cell.getValue()}
                  </span>
                );
              }
              return (
                <span className="screener-cell-text" title={cell.getValue()}>
                  {cell.getValue()}
                </span>
              );
            },
          });
        }
      }

      // Prepend the Watchlist/StarMenu column
      return [
        {
          id: "watchlist", // Unique ID for the column
          header: "", // Empty header for the icon column
          size: 50, // Small width
          grow: false,
          enableSorting: false,
          enableColumnFilter: false,
          enableColumnActions: false,
          enableColumnResizing: false,
          enableColumnOrdering: false,
          Cell: ({ row }) => (
            <div
              style={{ display: "flex", justifyContent: "center" }}
              onClick={(e) => e.stopPropagation()} // Prevent row click events
            >
              <StarMenu ticker={row.original.qfs_symbol_id} />
            </div>
          ),
        },
        ...generatedColumns,
      ];
    }
    return [];
  }, [screenerState.queryResult]);

  const extractDataViewTickers = useMemo(() => {
    if (screenerState.queryResult) {
      dispatch(
        setDataViewTickers(
          screenerState.queryResult.map((item) => item.qfs_symbol_id)
        )
      );
    }
  }, [screenerState.queryResult, dispatch]);

  const handleColumnAdd = () => {
    //we need to open modal
    setIsModalOpen(true);

    //extract all ids
    const ids = screenerState.queryResult.map((item) => item.qfs_symbol_id);
  };

  const handleClose = () => {
    setIsModalOpen(false);
  };

  // Note: 'table' instance defined here was unused in the return below
  // (replaced by direct component props), but kept logic consistent if you switch back.
  const table = useMaterialReactTable({
    columns,
    data: screenerState.queryResult || [],
    initialState: {
      density: "compact",
      columnVisibility: { id: false },
      pagination: {
        pageIndex: 0,
        pageSize: 35,
      },
    },
    enableRowSelection: true,
    enableColumnOrdering: true,
    renderTopToolbarCustomActions: () => {
      return (
        <div style={{ marginLeft: "auto" }}>
          <Tooltip title="Add column" arrow>
            <IconButton
              edge="start"
              onClick={handleColumnAdd}
              //   sx={{ mr: 2, display: { sm: "none" } }}
            >
              <PlaylistAddIcon />
            </IconButton>
          </Tooltip>
        </div>
      );
    },
  });

  {
    /* console.log("columns we pass: ", columns); */
  }

  return (
    <div className="table-container">
      {/* <MaterialReactTable table={table} /> */}
      <MaterialReactTable
        columns={columns}
        data={screenerState.queryResult || []} // Handle potential null/undefined
        layoutMode="grid" // columns keep their size and share the free space
        enableColumnOrdering // the drag handle shows when hovering a header (screenerTableStyles.css)
        enableColumnPinning
        enableColumnResizing
        enableSorting
        enablePagination
        enableStickyHeader
        renderTopToolbarCustomActions={({ table }) => {
          const nrOfRows = table.getPrePaginationRowModel().rows.length;
          return (
            <Tooltip title={`Export ${nrOfRows} companies as CSV`} arrow>
              {/* the span keeps the tooltip working while the button is disabled */}
              <span>
                <IconButton
                  aria-label="Export as CSV"
                  disabled={nrOfRows === 0}
                  onClick={() => downloadTableAsCsv(table)}
                  sx={{ color: "var(--header-color)" }}>
                  <FileDownloadOutlinedIcon />
                </IconButton>
              </span>
            </Tooltip>
          );
        }}
        initialState={{
          density: "compact",
          // the exchange is already the suffix of the ticker (NEN.US)
          columnVisibility: { id: false, exchange: false },
          columnPinning: { left: ["watchlist", "name"] },
          pagination: {
            pageIndex: 0,
            pageSize: 35,
          },
        }}
        // --- START OF NEW STYLING PROPS ---

        // 1. Force the Main Paper (Container) to be transparent
        muiTablePaperProps={{
          elevation: 0,
          sx: {
            borderRadius: "0px",
            border: "none",
            backgroundColor: "transparent",
          },
        }}
        // 2. Force the Top Toolbar (Search/Filters) to be Dark
        muiTopToolbarProps={{
          sx: {
            backgroundColor: "var(--table-header-actions-bg-color)", // Dark #181818
            color: "var(--header-color)", // Orange
            borderBottom: "1px solid var(--border-input-fields)",
          },
        }}
        muiTableBodyCellProps={({ column }) => ({
          align: column.columnDef.meta?.numeric ? "right" : "left",
          sx: {
            color: "var(--screener-table-cell-content-color)",
            fontVariantNumeric: "tabular-nums",
          },
        })}
        // 3. Force the Bottom Toolbar (Pagination) to be Dark
        muiBottomToolbarProps={{
          sx: {
            backgroundColor: "transparent",
            color: "var(--text-color-grey-scale)",
            borderTop: "1px solid var(--border-input-fields)",
          },
        }}
        // 4. Force the Table Body to be transparent
        muiTableBodyProps={{
          sx: {
            "& tr:nth-of-type(odd)": {
              backgroundColor: "transparent",
            },
            "& tr:nth-of-type(even)": {
              backgroundColor: "var(--background-glass-card-less-transparent)",
            },
            "& tr:hover": {
              backgroundColor: "var(--input-fields-hover-bg-color)",
            },
          },
        }}
        // muiTableHeadProps={{
        //   sx: {
        //     padding: "24px 8px",
        //   },
        // }}
        // 5. Force the Table Head to be Dark
        muiTableHeadCellProps={({ column }) => ({
          align: column.columnDef.meta?.numeric ? "right" : "left",
          className: column.columnDef.meta?.numeric
            ? "table-header-cell numeric"
            : "table-header-cell",
          sx: {
            backgroundColor: "var(--table-header-actions-bg-color)",
            color: "var(--header-color)",
            fontFamily: "var(--font-family)",
            fontWeight: "600",
            padding: "12px 8px !important",
            borderBottom: "1px solid var(--border-input-fields)",
            "& .MuiSvgIcon-root": {
              color: "var(--screener-table-header-icons-color) !important", // change icon color
            },
            "& .Mui-TableHeadCell-ResizeHandle-Wrapper": {
              display: column.id === "watchlist" ? "none" : "block",
              "& hr.MuiDivider-root.MuiDivider-fullWidth": {
                borderColor: "var(--input-fields-icons-color) !important", // change handle color
              },
            },
          },
        })}
        // --- END OF NEW STYLING PROPS ---
        icons={{ DragHandleIcon: SmallDragIcon }}
        renderColumnActionsMenuIcon={() => (
          <MenuOpenIcon sx={{ color: "#4f46e5", fontSize: 20 }} />
        )}
        muiTableHeadRowProps={{
          className: "table-header-row",
        }}
        muiTableBodyRowProps={({ row }) => {
          const isHighlighted =
            row.original.qfs_symbol_id === screenerState.highlightedTicker;
          return {
            className: `table-row ${row.index % 2 === 0 ? "even" : "odd"}${
              isHighlighted ? " highlighted" : ""
            }`,
            sx: {
              backgroundColor: isHighlighted
                ? "rgba(255, 152, 0, 0.15) !important"
                : undefined,
              border: isHighlighted
                ? "1px solid var(--action-color) !important"
                : undefined,
              transition: "all 0.2s ease",
              // Optional: Scroll to view logic can be added here using refs if needed
            },
            onClick: () => {
              // Optional: Allow clicking row to highlight it in chart too
              dispatch(setHighlightedTicker(row.original.qfs_symbol_id));
            },
          };
        }}
      />
      <ColumnAddModal isOpen={isModalOpen} handleClose={handleClose} />

      {/* --- ANALYSIS NAVIGATION MENU --- */}
      <Menu
        anchorEl={anchorEl}
        open={isMenuOpen}
        onClose={handleCloseMenu}
        PaperProps={{
          style: {
            backgroundColor: "var(--background-glass-card, #1e1e1e)",
            color: "var(--text-color, #fff)",
            border: "1px solid var(--border-color, #333)",
          },
        }}>
        <MenuItem onClick={() => handleNavigateToAnalysis(0)}>
          Go to Company Overview
        </MenuItem>
        <MenuItem onClick={() => handleNavigateToAnalysis(1)}>
          Go to Valuation
        </MenuItem>
      </Menu>

      <BackdropLoading open={isLoading} />
    </div>
  );
}

export default DataView;
