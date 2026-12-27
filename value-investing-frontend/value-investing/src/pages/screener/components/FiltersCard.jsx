import { Formik } from "formik";
import React, { useEffect, useRef, useState } from "react";
import * as Yup from "yup";
import Button from "@mui/material/Button";
import AddCircleOutlineOutlinedIcon from "@mui/icons-material/AddCircleOutlineOutlined";
import CheckCircleOutlineOutlinedIcon from "@mui/icons-material/CheckCircleOutlineOutlined";
import TextField from "@mui/material/TextField";
import Autocomplete from "@mui/material/Autocomplete";
import { useDispatch, useSelector } from "react-redux";
import MenuItem from "@mui/material/MenuItem";
import FormControl from "@mui/material/FormControl";
import Select from "@mui/material/Select";
import InputLabel from "@mui/material/InputLabel";
import FormHelperText from "@mui/material/FormHelperText";
import { NumericFormat } from "react-number-format";
import {
  addSelectedFilter,
  setQueryResult,
  updateSelectedFilter,
} from "../../../features/stockScreenerSlice";
import SelectedFilterChip from "./SelectedFilterChip";
import ValuesAutocomplete from "./ValuesAutocomplete";
import { sqlToValues, valuesToSql } from "./filterValues";
import FilterAltOutlinedIcon from "@mui/icons-material/FilterAltOutlined";
import Tooltip from "@mui/material/Tooltip";
import useAxiosWithAuth from "../../../axios/useAxiosWithAuth";

function FiltersCard() {
  const screenerState = useSelector((state) => state.stockscrenner);
  const axiosInstanceAuth = useAxiosWithAuth();

  const [value, setValue] = useState(null);
  const [fieldType, setFieldType] = useState("");
  const dispatch = useDispatch();
  const materialUITextFieldProps = {
    id: "filled-multiline-flexible",
    label: "Value",
    maxRows: 4,
    variant: "outlined",
    // fullWidth: true,
    size: "small",
  };

  const handleFilterStocks = () => {
    axiosInstanceAuth
      .post("/screener/filter-query/", screenerState.selectedFilters)
      .then((response) => {
        console.log("response of filter query: ", response.data);
        dispatch(setQueryResult(response.data?.queryResult));
      })
      .catch((error) => {
        console.error("ERROR: POST /screener/filter-query/: ", error);
      });
  };

  const [qty, setQty] = useState([]);
  const [editingId, setEditingId] = useState(null); //id of the applied filter that is being edited
  const formikRef = useRef(null);

  const resetFields = () => {
    formikRef.current?.resetForm();
    setFieldType("");
    setValue(null);
    setQty([]);
    setEditingId(null);
  };

  //load an applied filter into the three fields
  const handleEditFilter = (filter) => {
    const option =
      screenerState.autoCompleteFilters.find((item) =>
        filter.metricId !== undefined
          ? item.metricId === filter.metricId
          : item.techName === filter.techName &&
            item.readableName === filter.readableName
      ) ?? filter;

    setEditingId(filter.id);
    setValue(option);
    setFieldType(option.fieldType);
    setQty(option.fieldType === "CharField" ? sqlToValues(filter.qty) : []);
    formikRef.current?.setTouched({}, false);
    formikRef.current?.setValues({
      filter: option,
      comparison: filter.comparison,
      qty: filter.qty,
    });
  };

  //the edited filter was removed, or another template was loaded
  useEffect(() => {
    if (
      editingId &&
      !screenerState.selectedFilters.some((item) => item.id === editingId)
    ) {
      resetFields();
    }
  }, [screenerState.selectedFilters, editingId]);

  const validationSchema = Yup.object({
    filter: Yup.object().nullable().required("Filter is required"),
    // filter: Yup.string().required("Comparison operator is required"),
    comparison: Yup.string().required("Comparison operator is required"),
    qty: Yup.string().required("Value is required"),
  });

  const handleFilterChange = (e, newValue, formik) => {
    //comparison and value of a number do not fit a text field, and exchanges do not fit industries
    const isText = newValue?.fieldType === "CharField";
    if (isText || fieldType === "CharField") {
      setQty([]);
      formik.setFieldValue("qty", "");
      if (isText !== (fieldType === "CharField")) {
        formik.setFieldValue("comparison", "");
      }
    }
    setValue(newValue);
    setFieldType(newValue?.fieldType);
    formik.setFieldValue("filter", newValue);
  };

  const handleComparisonChange = (e, formik) => {
    console.log("comparison change, value: ", e.target.value);
    formik.setFieldValue("comparison", e.target.value);
  };

  const handleValueChange = (newValue, formik) => {
    setQty(newValue);
    formik.setFieldValue("qty", newValue.length ? valuesToSql(newValue) : "");
  };

  const handleNumberChange = (values, formik) => {
    const { formattedValue, value, floatValue } = values;
    formik.setFieldValue("qty", floatValue);
  };

  return (
    <div className="glass-card filters-criteria-grid-item">
      {" "}
      <div className="title-mid-size" style={{ marginBottom: "20px" }}>
        Filter Criteria
      </div>
      <div>
        {/* three fields: Filter autocomplete, comparison (select), value (depends on field type) */}
        <Formik
          innerRef={formikRef}
          initialValues={{
            filter: "",
            comparison: "",
            qty: "",
          }}
          enableReinitialize={true}
          validationSchema={validationSchema}
          onSubmit={(values) => {
            //flatten the values object
            //a custom metric can have been edited since it was selected
            const current = screenerState.autoCompleteFilters.find(
              (item) =>
                item.metricId !== undefined &&
                item.metricId === values.filter.metricId
            );
            var filter = {
              ...(current ?? values.filter),
              comparison: values.comparison,
              qty: values.qty,
            };

            if (editingId) {
              dispatch(updateSelectedFilter({ ...filter, id: editingId }));
            } else {
              dispatch(addSelectedFilter(filter));
            }
            resetFields();
          }}>
          {(formik) => (
            <form onSubmit={formik.handleSubmit}>
              <div className="flexbox-wrapper-filter-criteria-fields">
                {/* add fields for validation */}
                <div className="flex-item-filter-field">
                  <Autocomplete
                    slotProps={{
                      popper: {
                        className: "autocomplete-filter-metric",
                        placement: "bottom-start",
                      },
                    }}
                    // className="autocomplete-filter-metric"
                    clearOnEscape
                    value={value}
                    onChange={(e, newValue) =>
                      handleFilterChange(e, newValue, formik)
                    }
                    options={screenerState.autoCompleteFilters}
                    groupBy={(option) => option.table}
                    getOptionLabel={(option) => option.readableName}
                    renderInput={(params) => (
                      <TextField
                        {...params}
                        // fullWidth
                        size="small"
                        label="Filter"
                        // name={nameFilter}
                        name="filter"
                        helperText={
                          formik?.errors.filter && formik?.touched.filter
                            ? formik?.errors.filter
                            : " "
                        }
                        error={
                          formik?.errors.filter && formik?.touched.filter
                            ? true
                            : false
                        }
                      />
                    )}
                    renderGroup={(params) => {
                      return (
                        <li key={params.key}>
                          <div className="group-header-autocomplete">
                            {params.group}
                          </div>
                          <div>{params.children}</div>
                        </li>
                      );
                    }}
                  />
                </div>
                {/* comparison field */}
                <div className="flex-item-filter-field smaller-flex-item-select">
                  {fieldType !== "CharField" ? (
                    <FormControl
                      size="small"
                      fullWidth
                      error={
                        formik?.errors.comparison && formik?.touched.comparison
                          ? true
                          : false
                      }>
                      <InputLabel id="demo-simple-select-label">
                        Comparison
                      </InputLabel>
                      <Select
                        labelId="demo-simple-select-label"
                        id="demo-simple-select"
                        value={
                          formik?.values.comparison
                            ? formik?.values.comparison
                            : ""
                        }
                        name="comparison"
                        label="Comparison"
                        onChange={(e) => {
                          console.log("we call function");
                          handleComparisonChange(e, formik);
                        }}>
                        <MenuItem value="<=">
                          {"<= (smaller equal than)"}
                        </MenuItem>
                        <MenuItem value=">=">
                          {">= (greater equal than)"}
                        </MenuItem>
                        <MenuItem value="=">{"= (equal)"}</MenuItem>
                        <MenuItem value="!=">{"!= (not equal)"}</MenuItem>
                      </Select>
                      <FormHelperText>
                        {formik?.errors.comparison && formik?.touched.comparison
                          ? formik?.errors.comparison
                          : " "}
                      </FormHelperText>
                    </FormControl>
                  ) : (
                    <FormControl
                      size="small"
                      fullWidth
                      error={
                        formik?.errors.comparison && formik?.touched.comparison
                          ? true
                          : false
                      }>
                      <InputLabel id="demo-simple-select-label">
                        Comparison
                      </InputLabel>
                      <Select
                        labelId="demo-simple-select-label"
                        id="demo-simple-select"
                        value={
                          formik?.values.comparison
                            ? formik?.values.comparison
                            : ""
                        }
                        name="comparison"
                        label="Comparison"
                        onChange={(e) => {
                          console.log("we call function");
                          handleComparisonChange(e, formik);
                        }}>
                        <MenuItem value="in">{"in"}</MenuItem>
                        <MenuItem value="not in">{"not in"}</MenuItem>
                      </Select>
                      <FormHelperText>
                        {formik?.errors.comparison && formik?.touched.comparison
                          ? formik?.errors.comparison
                          : " "}
                      </FormHelperText>
                    </FormControl>
                  )}
                </div>
                <div className="flex-item-filter-field">
                  {/* value field */}
                  <Tooltip
                    placement="right-start"
                    className="tooltip-value-field"
                    title="Please select a filter first"
                    arrow
                    disableHoverListener={formik?.values.filter ? true : false}
                    disableFocusListener={formik?.values.filter ? true : false}
                    disableTouchListener={formik?.values.filter ? true : false}>
                    {fieldType !== "CharField" ? (
                      <div
                        // style={{ width: "100%" }}
                        className="flex-item-filter-field">
                        <NumericFormat
                          value={formik?.values.qty}
                          disabled={formik?.values.filter ? false : true}
                          onValueChange={(values) =>
                            handleNumberChange(values, formik)
                          }
                          thousandSeparator="'"
                          customInput={TextField}
                          {...{
                            ...materialUITextFieldProps,
                            name: "qty",
                            helperText:
                              formik?.errors.qty && formik?.touched.qty
                                ? formik?.errors.qty
                                : " ",
                            error:
                              formik?.errors.qty && formik?.touched.qty
                                ? true
                                : false,
                          }}
                        />
                      </div>
                    ) : (
                      <div className="flex-item-filter-field">
                        <ValuesAutocomplete
                          //a new field starts with an empty search
                          key={value?.techName}
                          options={
                            screenerState.charFieldOptions?.field_options?.[
                              value?.techName
                            ]
                          }
                          disabled={!formik.values.filter}
                          value={qty}
                          onChange={(newValue) =>
                            handleValueChange(newValue, formik)
                          }
                          textFieldProps={{
                            helperText:
                              formik.errors.qty && formik.touched.qty
                                ? formik.errors.qty
                                : " ",
                            error: Boolean(
                              formik.errors.qty && formik.touched.qty
                            ),
                          }}
                        />
                      </div>
                    )}
                  </Tooltip>
                </div>
                <div className="filter-buttons">
                <Button
                  type="submit"
                  variant="contained"
                  className="contained-custom-button fit-content-button"
                  startIcon={
                    editingId ? (
                      <CheckCircleOutlineOutlinedIcon className="button-icon" />
                    ) : (
                      <AddCircleOutlineOutlinedIcon className="button-icon" />
                    )
                  }>
                  {editingId ? "Update Filter" : "Add Filter"}
                </Button>
                {editingId && (
                  <Button
                    variant="outlined"
                    className="outlined-custom-button fit-content-button"
                    onClick={resetFields}>
                    Cancel
                  </Button>
                )}
                </div>
                {/* <Button
                type="submit"
                variant="contained"
                // startIcon={<AddIconButton />}>
              >
                Add Filter
              </Button> */}
              </div>
            </form>
          )}
        </Formik>
      </div>
      {/* <CustomMetrics /> */}
      <div
        className="title-mid-size"
        style={{ marginBottom: "20px", marginTop: "20px" }}>
        Applied Filters
      </div>
      <div className="applied-filters-flexbox-wrapper">
        {screenerState.selectedFilters.length > 0 ? (
          screenerState.selectedFilters.map((filter) => {
            return (
              <SelectedFilterChip
                key={filter.id}
                filter={filter}
                onEdit={handleEditFilter}
                isEditing={filter.id === editingId}
              />
            );
          })
        ) : (
          <div style={{ fontStyle: "italic" }} className="text-empty-filters">
            No selected filters{" "}
          </div>
        )}

        <Button
          style={{ marginLeft: "auto" }}
          onClick={handleFilterStocks}
          variant="contained"
          className="contained-custom-button fit-content-button"
          startIcon={<FilterAltOutlinedIcon className="button-icon" />}>
          Filter
        </Button>
      </div>
    </div>
  );
}

export default FiltersCard;
