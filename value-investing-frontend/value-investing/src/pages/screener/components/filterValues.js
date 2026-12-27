//filters on text fields (exchange, industry, ...) store their values as SQL: ('US', 'F')

export function valuesToSql(values) {
  return `(${values.map((v) => `'${v.replaceAll("'", "''")}'`).join(", ")})`;
}

//reverse of valuesToSql, also for templates that were saved before editing was possible
export function sqlToValues(sql) {
  const inner = /^\('(.*)'\)$/s.exec(sql ?? "");
  return inner
    ? inner[1].split("', '").map((v) => v.replaceAll("''", "'"))
    : [];
}

export function isTextFilter(filter) {
  return filter?.comparison === "in" || filter?.comparison === "not in";
}

const MAX_VALUES_ON_CHIP = 3;

export function filterLabel(filter) {
  const values = isTextFilter(filter) ? sqlToValues(filter.qty) : [];
  const qty =
    values.length > MAX_VALUES_ON_CHIP
      ? `(${values.length})`
      : values.length > 0
      ? values.join(", ")
      : filter.qty;
  return `${filter.readableName} ${filter.comparison} ${qty}`;
}
