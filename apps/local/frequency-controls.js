/* Shared frequency & transformation editor embedded in Indicator Workbench and comparison pins. */
"use strict";

window.FrequencyControls = (() => {
  const labels = {
    D: "Daily",
    W: "Weekly",
    M: "Monthly",
    Q: "Quarterly",
    A: "Annual",
  };

  const transforms = {
    level: "Original level",
    change: "Absolute change",
    pct_change: "Percentage change",
    mom_pct: "Month-over-month (%)",
    qoq_pct: "Quarter-over-quarter (%)",
    yoy_pct: "Year-over-year (%)",
    mom_annualized_pct: "Monthly annualized growth (%)",
    qoq_annualized_pct: "Quarterly annualized growth (%)",
    index: "Index to base period (Base = 100)",
    log: "Natural logarithm",
    rolling_average: "Rolling average",
    rolling_std: "Rolling standard deviation (sample)",
    bp_change: "Basis-point change (bp)",
    pp_change: "Percentage-point change (pp)",
  };

  const code = (freq) => Object.keys(labels).find((k) => String(freq).startsWith(labels[k])) || freq;

  function buildSelect(values, selectedValue) {
    const el = document.createElement("select");
    for (const [val, text] of Object.entries(values)) {
      const opt = document.createElement("option");
      opt.value = val;
      opt.textContent = text;
      el.append(opt);
    }
    if (selectedValue) {
      el.value = selectedValue;
    }
    return el;
  }

  function addField(container, labelText, inputEl, controlKey) {
    const label = document.createElement("label");
    label.textContent = labelText;
    inputEl.dataset.frequencyControl = controlKey;
    label.append(inputEl);
    container.append(label);
    return inputEl;
  }

  function editor(
    container,
    rawEntry,
    initialValues = {},
    onChanged = () => {},
    getTargetFrequency = () => document.getElementById("homeDisplayFrequency").value
  ) {
    const entry = {
      ...rawEntry,
      units: rawEntry.units || "",
      frequency: rawEntry.frequency || "Monthly",
    };

    const fields = {};
    const srcCode = code(entry.frequency);

    fields.source_frequency = addField(
      container,
      "Source frequency (loaded)",
      buildSelect({ [srcCode]: labels[srcCode] || srcCode }, srcCode),
      "source_frequency"
    );
    fields.source_frequency.disabled = true;

    fields.aggregation = addField(
      container,
      "Aggregation method",
      buildSelect(
        {
          automatic: "Automatic from metadata",
          average: "Arithmetic average",
          sum: "Period sum",
          last: "End of period",
          first: "Start of period",
          minimum: "Minimum",
          maximum: "Maximum",
        },
        initialValues.aggregation
      ),
      "aggregation"
    );

    fields.transformation = addField(
      container,
      "Transformation",
      buildSelect(transforms, initialValues.transformation),
      "transformation"
    );

    fields.display_units = addField(
      container,
      "Display scale",
      buildSelect(
        {
          original: "Original / calculated units",
          billions: "Billions (from millions)",
          millions: "Millions (from billions)",
        },
        initialValues.display_units
      ),
      "display_units"
    );

    fields.axis = addField(
      container,
      "Y-axis assignment",
      buildSelect({ primary: "Primary (left)", secondary: "Secondary (right)" }, initialValues.axis),
      "axis"
    );

    fields.window = addField(container, "Rolling window (periods)", document.createElement("input"), "window");
    fields.window.type = "number";
    fields.window.min = 2;
    fields.window.max = 1000;
    fields.window.value = initialValues.window || 3;

    fields.base_period = addField(container, "Index base date", document.createElement("input"), "base_period");
    fields.base_period.type = "date";
    fields.base_period.value = initialValues.base_period || document.getElementById("start").value;

    function sync() {
      const targetFreq = getTargetFrequency() === "native" ? code(entry.frequency) : getTargetFrequency();
      const growthCodes = [
        "pct_change",
        "mom_pct",
        "qoq_pct",
        "yoy_pct",
        "mom_annualized_pct",
        "qoq_annualized_pct",
      ];

      for (const opt of fields.transformation.options) {
        const t = opt.value;
        opt.disabled = Boolean(
          (entry.already_percentage_change && growthCodes.includes(t)) ||
            (t.startsWith("mom_") && targetFreq !== "M") ||
            (t.startsWith("qoq_") && targetFreq !== "Q") ||
            (t === "yoy_pct" && !["M", "Q", "A"].includes(targetFreq)) ||
            (t === "bp_change" && !["GS2","GS10","FEDFUNDS","MORTGAGE30US","TERMCBCCALLNS","TERMCBCCINTNS"].includes(entry.id || entry.series_id)) ||
        (t === "pp_change" && !/percent|^rate$/i.test(entry.units))
        );
      }
      if (fields.transformation.selectedOptions[0]?.disabled) {
        fields.transformation.value = "level";
      }

      fields.window.parentElement.hidden = !fields.transformation.value.startsWith("rolling_");
      fields.base_period.parentElement.hidden = fields.transformation.value !== "index";

      const dimensional = ["level", "change", "rolling_average", "rolling_std"].includes(fields.transformation.value);
      fields.display_units.options[1].disabled = !dimensional || !entry.units.startsWith("Millions");
      fields.display_units.options[2].disabled = !dimensional || !entry.units.startsWith("Billions");
      if (fields.display_units.selectedOptions[0]?.disabled) {
        fields.display_units.value = "original";
      }
      fields.source_frequency.disabled = true;
    }

    const read = () =>
      Object.fromEntries(
        Object.entries(fields).map(([key, input]) => [key, key === "window" ? Number(input.value) : input.value])
      );

    for (const input of Object.values(fields)) {
      input.onchange = () => {
        sync();
        onChanged(read());
      };
    }

    sync();
    return { read, sync, fields };
  }

  return { code, labels, editor };
})();
