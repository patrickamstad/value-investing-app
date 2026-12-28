import React, { useState, useEffect, useRef, useMemo } from "react";
import Editor from "@monaco-editor/react";
import * as math from "mathjs";
import MathJax from "react-mathjax";
import { useSelector } from "react-redux";
import ErrorOutlineOutlinedIcon from "@mui/icons-material/ErrorOutlineOutlined";
import CheckCircleOutlineOutlinedIcon from "@mui/icons-material/CheckCircleOutlineOutlined";
import Button from "@mui/material/Button";
import SaveOutlinedIcon from "@mui/icons-material/SaveOutlined";

//End of the text before the cursor that belongs to this name: names have several words, so for "2 * penman per"
//it is "penman per" and not only "per". Accepting the suggestion replaces this part.
function typedPartOf(textBefore, names) {
  const wordStarts = [...textBefore.matchAll(/\w+/g)].map((m) => m.index);
  for (const start of wordStarts) {
    const typed = textBefore.slice(start);
    if (names.some((n) => n.toLowerCase().startsWith(typed.toLowerCase()))) {
      return typed;
    }
  }
  return /\w*$/.exec(textBefore)[0];
}

function FormulaEditorMonaco({ formik, error, setError, submitLabel }) {
  const screenerState = useSelector((state) => state.stockscrenner);

  const [formula, setFormula] = useState(formik.values.formulaEditor);

  console.log("formula value: ", formula);
  console.log("formika formula value: ", formik.values.formulaEditor);

  //   const [error, setError] = useState(null);
  const [latex, setLatex] = useState("");
  const editorRef = useRef(null);
  const suggestionsRef = useRef(null);
  //   const ALLOWED_VARIABLES_TEST = screenerState.filters.flatMap((item) =>
  //     item.tableColumns.filter((col) => col.fieldType !== "CharField")
  //   );
  const ALLOWED_VARIABLES_TEST = useMemo(() => {
    return screenerState.filters.flatMap((item) =>
      item.tableColumns.filter((col) => col.fieldType !== "CharField")
    );
  }, [screenerState.filters]);

  //always the current list, also if metrics are loaded while the editor is open
  const variablesRef = useRef(ALLOWED_VARIABLES_TEST);
  variablesRef.current = ALLOWED_VARIABLES_TEST;

  // ✅ Validate and convert formula to LaTeX
  function validateAndConvert(formula) {
    try {
      const node = math.parse(formula);

      console.log("node parsed formula: ", node);

      const variables = [];
      node.traverse((n) => {
        //   checks if symbol in formula is a variable (and not an operator)
        if (n.isSymbolNode) variables.push(n.name);
      });

      console.log("variables that we set: ", variables);

      const invalidVars = variables.filter(
        (v) => !ALLOWED_VARIABLES_TEST.some((obj) => obj.techName === v)
      );

      if (invalidVars.length > 0) {
        return {
          error: `Invalid variables: ${invalidVars.join(", ")}`,
          latex: "",
        };
      }

      return { error: null, latex: node.toTex({ parenthesis: "keep" }) };
    } catch (err) {
      return { error: err.message, latex: "" };
    }
  }

  useEffect(() => {
    const { error, latex } = validateAndConvert(formik.values.formulaEditor);
    console.log(
      "inside useEffect, formik formulaeditor: ",
      formik.values.formulaEditor
    );

    console.log("inside useEffect, error: ", error);
    setError(error);
    setLatex(latex);
  }, [formik.values.formulaEditor]);

  useEffect(() => {
    console.log("formula from editor: ", formula);
    //   formula contains the raw string that appears in the editor field
    const { error, latex } = validateAndConvert(formula);
    setError(error);

    console.log("this is latex: ", latex);
    setLatex(latex);
  }, [formula]);

  // ✅ Trigger autocomplete with Ctrl+I / Cmd+I
  const handleEditorDidMount = (editor, monaco) => {
    editorRef.current = editor;
    registerSuggestions(monaco);

    monaco.editor.defineTheme("muiLight", {
      base: "vs",
      inherit: true,
      rules: [],
      colors: {
        "editorSuggestWidget.background": "#fff",
        "editor.background": "#00000000",
      },
    });
    monaco.editor.setTheme("muiLight");

    editor.onKeyDown((e) => {
      if (e.keyCode === monaco.KeyCode.Enter) {
        const suggestController = editor.getContribution(
          "editor.contrib.suggestController"
        );

        if (
          !suggestController.model ||
          !suggestController.model.state ||
          suggestController.model.state !== "open"
        ) {
          // Suggest widget not open → block Enter
          e.preventDefault();
          console.log("Enter blocked");
        }
        // Else → let Enter confirm the suggestion
      }
    });

    editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyI, () => {
      editor.trigger("keyboard", "editor.action.triggerSuggest", {});
    });
  };

  //Suggestions are registered for the whole page, not for this editor. Without removing them on close, every
  //opening adds the same list once more.
  const registerSuggestions = (monaco) => {
    suggestionsRef.current?.dispose();
    suggestionsRef.current = monaco.languages.registerCompletionItemProvider(
      "plaintext",
      {
        provideCompletionItems: (model, position) => {
          const textBefore = model
            .getLineContent(position.lineNumber)
            .slice(0, position.column - 1);

          return {
            incomplete: true, //ask again after every key: the typed text can span several words
            suggestions: variablesRef.current.map((v) => {
              const label = v.readableName || v.techName;
              const typed = typedPartOf(textBefore, [label, v.techName]);
              return {
                label,
                kind: monaco.languages.CompletionItemKind.Variable,
                //the formula of a custom metric needs brackets: 1 / (a / b)
                insertText: v.isCustomMetric ? `(${v.techName})` : v.techName,
                filterText: typed.includes("_") ? v.techName : label,
                range: {
                  startLineNumber: position.lineNumber,
                  endLineNumber: position.lineNumber,
                  startColumn: position.column - typed.length,
                  endColumn: position.column,
                },
              };
            }),
          };
        },
      }
    );
  };

  useEffect(() => () => suggestionsRef.current?.dispose(), []);

  return (
    <div>
      <fieldset class="custom-fieldset">
        <legend className="legend-formula-editor">Metric Definition</legend>
        <Editor
          //   height="40px"
          height="100px"
          defaultLanguage="plaintext"
          theme="vs-light"
          value={formik.values.formulaEditor}
          //   onChange={formik.handleChange}
          //   value={formula}
          onChange={(value) => {
            setFormula(value || "");
            formik.setFieldValue("formulaEditor", value || "");
          }}
          onMount={handleEditorDidMount}
          options={{
            minimap: { enabled: false },
            fontFamily: '"Plus Jakarta Sans", sans-serif',
            lineNumbers: "off",
            glyphMargin: false,
            folding: false,
            scrollBeyondLastLine: false,
            overviewRulerLanes: 0,
            lineDecorationsWidth: 0,
            wordWrap: "on", // wrap long lines
            scrollBeyondLastLine: false,
            // acceptSuggestionOnEnter: "off", // Enter won't insert new line
            fontSize: 16,
            renderLineHighlight: "none",
            padding: { top: 4, bottom: 4 },
          }}
        />
        <div className="floating-hint">
          <span>
            <kbd>ctrl</kbd>+<kbd>i</kbd> (<kbd>⌘</kbd>+<kbd>i</kbd>) - Show all
            variables
          </span>
        </div>
      </fieldset>
      {/* {error ? (
        <p style={{ color: "red", marginTop: 8 }}>❌ {error}</p>
      ) : (
        <p style={{ color: "green", marginTop: 8 }}>✅ Valid formula</p>
      )} */}
      {/* <div className="editor-error-state"></div> */}

      <div className="editor-error-state">
        {error || !formik.values.formulaEditor ? (
          <div className="editor-state-and-icon">
            <ErrorOutlineOutlinedIcon className="fail-icon" />
            <div>{error ? error : "Formula cannot be empty"}</div>
          </div>
        ) : (
          <div className="editor-state-and-icon success">
            {formik.values.formulaEditor && (
              <>
                <CheckCircleOutlineOutlinedIcon className="success-icon" />
                <div>Valid formula </div>
              </>
            )}
          </div>
        )}
        <Button
          className="contained-custom-button"
          type="submit"
          variant="contained"
          startIcon={<SaveOutlinedIcon className="button-icon" />}>
          {submitLabel}
        </Button>
      </div>

      <div className="formula-editor-latex-repr" style={{ minHeight: "80px" }}>
        <MathJax.Provider>
          {latex ? (
            <MathJax.Node formula={latex} />
          ) : (
            // <span style={{ color: "#d32f2f" }}>⚠️ Invalid formula</span>
            <div className="editor-state-and-icon latex-formula">
              {/* <ErrorOutlineOutlinedIcon className="warning-icon" /> */}
              <div style={{ fontStyle: "italic" }}>Invalid formula</div>
            </div>
          )}
        </MathJax.Provider>
      </div>

      {/* {!error && latex && (
        <div className="formula-editor-latex-repr">
          <MathJax.Provider>
            <MathJax.Node formula={latex} />
          </MathJax.Provider>
        </div>
      )} */}
    </div>
  );
}

export default FormulaEditorMonaco;
