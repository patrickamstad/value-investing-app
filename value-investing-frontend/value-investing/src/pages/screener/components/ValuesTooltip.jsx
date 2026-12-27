import React from "react";
import Tooltip from "@mui/material/Tooltip";

//Tooltip that shows the values of a text filter (exchanges, industries, ...) as a list
function ValuesTooltip({ title, values, children }) {
  return (
    <Tooltip
      arrow
      classes={{ tooltip: "values-tooltip" }}
      title={
        <>
          <div className="values-tooltip-title">{title}</div>
          <ul>
            {values.map((value) => (
              <li key={value}>{value.trim()}</li>
            ))}
          </ul>
        </>
      }>
      {children}
    </Tooltip>
  );
}

export default ValuesTooltip;
