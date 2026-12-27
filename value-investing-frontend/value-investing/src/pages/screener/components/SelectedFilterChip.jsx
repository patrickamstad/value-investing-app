import React from "react";
import Chip from "@mui/material/Chip";
import DeleteIcon from "@mui/icons-material/Delete";
import EditIcon from "@mui/icons-material/Edit";
import Tooltip from "@mui/material/Tooltip";
import { useDispatch } from "react-redux";
import { remvSelectedFilter } from "../../../features/stockScreenerSlice";
import ValuesTooltip from "./ValuesTooltip";
import { filterLabel, isTextFilter, sqlToValues } from "./filterValues";

function SelectedFilterChip({ filter, onEdit, isEditing }) {
  const dispatch = useDispatch();

  return (
    <Chip
      className={`custom-chip${isEditing ? " custom-chip-editing" : ""}`}
      label={
        <span className="custom-chip-label">
          {filterLabel(filter)}
          {isTextFilter(filter) ? (
            //the chip shows only the number of values if there are many
            <ValuesTooltip
              title={`Edit ${filter.readableName}`}
              values={sqlToValues(filter.qty)}>
              <EditIcon className="custom-chip-icon" />
            </ValuesTooltip>
          ) : (
            <Tooltip arrow title="Edit">
              <EditIcon className="custom-chip-icon" />
            </Tooltip>
          )}
        </span>
      }
      deleteIcon={
        <Tooltip arrow title="Delete">
          <DeleteIcon className="custom-chip-icon" />
        </Tooltip>
      }
      variant="outlined"
      onClick={() => onEdit(filter)}
      onDelete={() => dispatch(remvSelectedFilter(filter))}
    />
  );
}

export default SelectedFilterChip;
