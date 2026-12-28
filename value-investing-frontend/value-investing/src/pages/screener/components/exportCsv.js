// CSV download of the screener results, built from the material-react-table instance.

const toCsvValue = (value) => {
  if (value === null || value === undefined) return "";
  if (typeof value !== "string") return String(value);
  // text that starts like a formula would be executed by Excel / Google Sheets
  const text = /^[=+\-@\t\r]/.test(value) ? `'${value}` : value;
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
};

/**
 * All rows of the table (every page) in the current sorting and search, with the visible columns in
 * their current order. Uses the raw values, not the rounded ones shown in the cells.
 */
export const tableToCsv = (table) => {
  const columns = table
    .getVisibleLeafColumns()
    .filter((column) => column.columnDef.accessorKey); // leaves out icon columns such as the watchlist
  const header = columns.map((column) => toCsvValue(column.columnDef.accessorKey));
  const rows = table
    .getPrePaginationRowModel()
    .rows.map((row) =>
      columns.map((column) =>
        toCsvValue(row.original[column.columnDef.accessorKey])
      )
    );
  return [header, ...rows].map((line) => line.join(",")).join("\r\n");
};

export const downloadTableAsCsv = (table) => {
  const now = new Date();
  const date = [now.getFullYear(), now.getMonth() + 1, now.getDate()]
    .map((part) => String(part).padStart(2, "0"))
    .join("-");
  // the BOM makes Excel read special characters in company names correctly
  const blob = new Blob(["\uFEFF" + tableToCsv(table)], {
    type: "text/csv;charset=utf-8",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `screener_${date}.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
