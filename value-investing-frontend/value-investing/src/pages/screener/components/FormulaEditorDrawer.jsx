import React, { useContext, useState } from "react";
import Drawer from "@mui/material/Drawer";
import { Formik } from "formik";
import * as Yup from "yup";
import { useDispatch, useSelector } from "react-redux";
import TextField from "@mui/material/TextField";
import {
  setSavedFilterViews,
  updateCustomMetric,
  addCustomMetric,
  setCustomMetricDescription,
  setCustomMetricName,
  setRefetchFilterQuantities,
} from "../../../features/stockScreenerSlice";
import FormulaEditorMonaco from "./FormulaEditorMonaco";
import Button from "@mui/material/Button";
import SaveOutlinedIcon from "@mui/icons-material/SaveOutlined";
import { Persist } from "formik-persist";
import useAxiosWithAuth from "../../../axios/useAxiosWithAuth";
import { useSnackbar } from "../../GlobalComponents/SnackbarProvider";

//metric: the custom metric to edit; without it a new one is created
function FormulaEditorDrawer({ open, handleClose, metric }) {
  const screenerState = useSelector((state) => state.stockscrenner);
  const dispatch = useDispatch();
  const [errorFormula, setErrorFormula] = useState(false);
  const axiosInstanceAuth = useAxiosWithAuth();
  const { showMessage } = useSnackbar();

  const validationSchema = Yup.object({
    metricName: Yup.string().required("Metric Name is required"),
    metricDescription: Yup.string().required("Metric Description is required"),
    formulaEditor: Yup.string()
      .test("custom-validation", "Formula is invalid", (value) => {
        // Your custom validation logic for field3

        console.log("inside formulaEditor custom validation: ", errorFormula);
        if (errorFormula) {
          return false;
        } else {
          return true;
        }
        // try {
        //   let customValidation = validateFormula(
        //     screenerState.formulaInnerHtml
        //   );
        //   if (!customValidation) {
        //     throw new Error("customValidation Failed");
        //   }
        //   const parsed = math.parse(screenerState.formula); // Parse the formula
        //   var texFormat = parsed.toTex(); // Convert to LaTeX
        //   return true;
        // } catch (error) {
        //   console.error("error toLatex: ", error);
        //   return false;
        // }
      })
      .required("Formula is required"),
  });

  //   const initialValues = {
  //     metricName: screenerState.customMetricName,
  //     metricDescription: screenerState.customMetricDescription,
  //     formulaEditor: screenerState.formula,
  //   };

  const initialValues = {
    metricName: metric?.readable_name ?? "",
    metricDescription: metric?.description ?? "",
    formulaEditor: metric?.tech_name ?? "",
  };

  return (
    <Drawer
      open={open}
      onClose={handleClose}
      anchor="top"
      className="custom-drawer">
      <div className="title-mid-size" style={{ marginBottom: "20px" }}>
        {metric ? "Edit custom Filter" : "Create custom Filter"}
      </div>
      <Formik
        initialValues={initialValues}
        enableReinitialize={true}
        validationSchema={validationSchema}
        onSubmit={(values, { resetForm }) => {
          console.log("we submit these values: ", values);

          const payload = {
            tech_name: values.formulaEditor,
            readable_name: values.metricName,
            description: values.metricDescription,
            // html_formula: screenerState.formulaInnerHtml,
          };

          if (metric) {
            axiosInstanceAuth
              .put("/screener/custom-metrics/", { ...payload, id: metric.id })
              .then((response) => {
                //also updates the applied filters that use the metric
                dispatch(updateCustomMetric(response.data));
                dispatch(
                  setRefetchFilterQuantities(
                    !screenerState.refetchFilterQuantities
                  )
                );
                showMessage("Custom metric was successfully updated", "success");
                handleClose();

                //the backend changed the saved templates that use the metric
                return axiosInstanceAuth
                  .get("/screener/filter-view/")
                  .then((views) => dispatch(setSavedFilterViews(views.data)));
              })
              .catch((error) => {
                showMessage(`Error updating custom metric: ${error}`, "error");
                console.error("ERROR: PUT /screener/custom-metrics/: ", error);
              });
            return;
          }

          axiosInstanceAuth
            .post("/screener/custom-metrics/", payload)
            .then((response) => {
              console.log("response.data from custom metrics: ", response.data);
              //fetch again all metrics
              dispatch(
                setRefetchFilterQuantities(
                  !screenerState.refetchFilterQuantities
                )
              );

              //add to custom metrics array
              dispatch(addCustomMetric(response.data));

              //add to custom metrics
              showMessage("Custom metric was successfully created", "success");

              resetForm();
            })
            .catch((error) => {
              showMessage(`Error creating custom metric: ${error}`, "error");
              console.error("ERROR: POST /screener/custom-metrics/: ", error);
            });

          //   axiosInstanceAuth
          //     .post("/screener/custom-metrics/", payload)
          //     .then((response) => {
          //       dispatch(
          //         setRefetchFilterQuantities(
          //           !screenerState.refetchFilterQuantities
          //         )
          //       );
          //       //fetch again all metrics
          //     })
          //     .catch((error) => {
          //       console.error("ERROR: POST /screener/custom-metrics/: ", error);
          //     });
        }}>
        {(formik) => (
          <form onSubmit={formik.handleSubmit}>
            <div className="metric-description-flex-wrapper">
              <TextField
                label="Metric Name"
                variant="outlined"
                name="metricName"
                helperText={
                  formik?.errors.metricName && formik?.touched.metricName
                    ? formik?.errors.metricName
                    : " "
                }
                error={
                  formik?.errors.metricName && formik?.touched.metricName
                    ? true
                    : false
                }
                // value={screenerState.customMetricName}
                value={formik.values.metricName}
                onChange={formik.handleChange}
                // onChange={(e) => {
                //   dispatch(setCustomMetricName(e.target.value));
                //   formik.setFieldValue("metricName", e.target.value);
                // }}
              />{" "}
              <TextField
                className="custom-metric-description"
                id="outlined-textarea"
                name="metricDescription"
                label="Metric Description"
                placeholder="Describe your custom metric ..."
                // value={screenerState.customMetricDescription}
                value={formik.values.metricDescription}
                onChange={formik.handleChange}
                // onChange={(e) => {
                //   dispatch(setCustomMetricDescription(e.target.value));
                //   formik.setFieldValue("metricDescription", e.target.value);
                // }}
                multiline
                helperText={
                  formik?.errors.metricDescription &&
                  formik?.touched.metricDescription
                    ? formik?.errors.metricDescription
                    : " "
                }
                error={
                  formik?.errors.metricDescription &&
                  formik?.touched.metricDescription
                    ? true
                    : false
                }
              />
            </div>
            {/* <FormulaEditor formik={formik} /> */}
            <FormulaEditorMonaco
              error={errorFormula}
              setError={setErrorFormula}
              formik={formik}
              submitLabel={metric ? "Save changes" : "Save custom filter"}
            />

            {/* keeps a half-written new metric; editing must not overwrite it */}
            {!metric && <Persist name="custom-filter-form" />}
          </form>
        )}
      </Formik>
    </Drawer>
  );
}

export default FormulaEditorDrawer;
