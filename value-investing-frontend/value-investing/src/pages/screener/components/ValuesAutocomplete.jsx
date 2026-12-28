import React, { useMemo, useRef, useState } from "react";
import Autocomplete, { createFilterOptions } from "@mui/material/Autocomplete";
import Checkbox from "@mui/material/Checkbox";
import CheckBoxIcon from "@mui/icons-material/CheckBox";
import CheckBoxOutlineBlankIcon from "@mui/icons-material/CheckBoxOutlineBlank";
import Chip from "@mui/material/Chip";
import IndeterminateCheckBoxIcon from "@mui/icons-material/IndeterminateCheckBox";
import TextField from "@mui/material/TextField";
import ValuesTooltip from "./ValuesTooltip";

const SELECT_ALL = "__select_all_matches__";
const MAX_VISIBLE_VALUES = 2;
const filterMatches = createFilterOptions();

//"Banks-Regional" and " Banks - Regional" are different values in the data: sort them next to each other
const sortKey = (value) => value.toLowerCase().replace(/[^a-z0-9]/g, "");

//Choose several values of a text field (exchange, industry, ...). The search text stays after a selection, and all
//matches can be selected at once.
function ValuesAutocomplete({ options, value, onChange, disabled, textFieldProps }) {
  const [search, setSearch] = useState("");
  const matchesRef = useRef([]);

  const sortedOptions = useMemo(
    () =>
      [...(options ?? [])].sort((a, b) => sortKey(a).localeCompare(sortKey(b))),
    [options]
  );

  const handleChange = (e, newValue) => {
    if (!newValue.includes(SELECT_ALL)) {
      onChange(newValue);
      return;
    }
    const matches = matchesRef.current;
    const allSelected = matches.every((item) => value.includes(item));
    onChange(
      allSelected
        ? value.filter((item) => !matches.includes(item))
        : [...new Set([...value, ...matches])]
    );
  };

  return (
    <Autocomplete
      multiple
      id="checkboxes-tags-demo"
      slotProps={{
        popper: {
          className: "autocomplete-filter-metric",
          placement: "bottom-start",
        },
      }}
      options={sortedOptions}
      disabled={disabled}
      disableCloseOnSelect
      value={value}
      onChange={handleChange}
      inputValue={search}
      onInputChange={(e, newSearch, reason) => {
        //"reset" comes after every selection and would empty the search
        if (reason !== "reset") setSearch(newSearch);
      }}
      onClose={() => setSearch("")}
      filterOptions={(all, state) => {
        const matches = filterMatches(all, state);
        matchesRef.current = matches;
        return state.inputValue.trim() && matches.length > 1
          ? [SELECT_ALL, ...matches]
          : matches;
      }}
      renderTags={(selected, getTagProps) => {
        const hidden = selected.slice(MAX_VISIBLE_VALUES);
        return (
          <>
            {selected.slice(0, MAX_VISIBLE_VALUES).map((item, index) => {
              const { key, ...tagProps } = getTagProps({ index });
              return <Chip key={key} size="small" label={item} {...tagProps} />;
            })}
            {hidden.length > 0 && (
              <ValuesTooltip title="Also selected" values={hidden}>
                <span className="more-values">+{hidden.length}</span>
              </ValuesTooltip>
            )}
          </>
        );
      }}
      renderOption={(props, option, { selected }) => {
        const { key, ...optionProps } = props;
        const isAll = option === SELECT_ALL;
        const matches = matchesRef.current;
        const nrSelected = isAll
          ? matches.filter((item) => value.includes(item)).length
          : 0;
        return (
          <li
            key={option}
            {...optionProps}
            className={`${optionProps.className}${
              isAll ? " select-all-option" : ""
            }`}>
            <Checkbox
              icon={<CheckBoxOutlineBlankIcon fontSize="small" />}
              checkedIcon={<CheckBoxIcon fontSize="small" />}
              indeterminateIcon={<IndeterminateCheckBoxIcon fontSize="small" />}
              style={{ marginRight: 8 }}
              checked={isAll ? nrSelected === matches.length : selected}
              indeterminate={
                isAll && nrSelected > 0 && nrSelected < matches.length
              }
            />
            {isAll ? `Select all ${matches.length} matches` : option}
          </li>
        );
      }}
      renderInput={(params) => (
        <TextField
          {...params}
          size="small"
          name="qty"
          label="Value"
          {...textFieldProps}
        />
      )}
    />
  );
}

export default ValuesAutocomplete;
