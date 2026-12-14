(function () {
  "use strict";

  var DATA_URL = "./dashboard-data.json";
  var THEME_STORAGE_KEY = "nutrition-compass:theme";
  var SHOPPING_STORAGE_PREFIX = "nutrition-compass:shopping:";
  var REMOVAL_QUEUE_STORAGE_KEY = "nutrition-compass:removal-queue";
  var VALID_VIEWS = ["today", "week", "shopping", "library", "help"];

  var HELP_SECTIONS = [
    {
      id: "weekly-planning",
      title: "WEEKLY PLANNING",
      hasDatePicker: true,
      items: [
        {
          type: "prompt",
          title: "Next week",
          text: "Create a new menu for {WEEK}."
        },
        {
          type: "prompt",
          title: "Next week with changes",
          text:
            "Create a new menu for {WEEK}. Changes: 4 people for dinner on Wednesday, skip fish, and include spaghetti bolognese."
        },
        {
          type: "prompt",
          title: "Budget week",
          text:
            "Create an extra budget-friendly menu for {WEEK} — skip steak and fish and lean on chicken, mince, and legumes."
        }
      ]
    },
    {
      id: "meal-library",
      title: "MEAL LIBRARY & PREFERENCES",
      meta: "Update recipes, ingredients, exclusions, and seasonal staples",
      items: [
        {
          type: "prompt",
          title: "Add a meal",
          text:
            "Add [meal name] as a new [breakfast/lunch/dinner/snack] to my meal library."
        },
        {
          type: "prompt",
          title: "Edit a meal",
          text:
            "Update [meal name] in my meal library to [describe change]."
        },
        {
          type: "prompt",
          title: "Update preferences",
          text:
            "Update my preferences to [add a dislike / exclusion / budget note] without changing my 2,000 kcal target."
        },
        {
          type: "prompt",
          title: "Seasonal refresh",
          text:
            "Suggest a [Autumn/Winter/Spring/Summer] refresh for my meal library using Melbourne seasonal produce, and wait for my approval before editing."
        }
      ]
    },
    {
      id: "maintenance",
      title: "MAINTENANCE & COMMANDS",
      meta: "Validation, agy commands, and local server",
      items: [
        {
          type: "prompt",
          title: "Rebuild after edits",
          text:
            "I edited my data files manually — please run the tests and rebuild the dashboard."
        },
        {
          type: "reference",
          title: "Useful agy commands",
          commands: [
            { cmd: "/clear", desc: "Start a fresh conversation context without exiting agy." },
            { cmd: "/diff", desc: "Review uncommitted changes made during the session." },
            { cmd: "/model", desc: "View or switch the active model." },
            { cmd: "/context", desc: "Inspect current context usage and loaded files." },
            { cmd: "/permissions", desc: "View or adjust command and tool approval settings." },
            { cmd: "/exit", desc: "Quit the current agy session." }
          ]
        },
        {
          type: "command",
          title: "Start dashboard server",
          text:
            'python3 -m http.server 8080 --directory dashboard --bind "$(tailscale ip -4)"'
        }
      ]
    },
    {
      id: "nutrition-data",
      title: "NUTRITION DATA",
      meta: "Source & calculation basis",
      items: [
        {
          type: "info",
          title: "FSANZ Australian Food Composition Database (AFCD)",
          paragraphs: [
            "All calories, macronutrients, and fibre values are calculated deterministically from data/ingredients.json using FSANZ Australian Food Composition Database (AFCD) per-100g reference values.",
            "Reference weights use raw/dry weights for meats, grains, pasta, and oats, and drained weights for canned goods. Liquid ingredients recorded in ml are converted to grams using each item's density factor."
          ]
        }
      ]
    }
  ];

  var AFCD_ATTRIBUTION_TEXT =
    "Values calculated from FSANZ Australian Food Composition Database (AFCD) per 100g raw/dry reference data.";

  var MACRO_SPECS = [
    { key: "kcal", label: "Calories", unit: "kcal", short: "kcal" },
    { key: "protein_g", label: "Protein", unit: "g", short: "P" },
    { key: "carbs_g", label: "Carbs", unit: "g", short: "C" },
    { key: "fat_g", label: "Fat", unit: "g", short: "F" },
    { key: "fibre_g", label: "Fibre", unit: "g", short: "Fb" }
  ];

  var LIBRARY_FILTERS = [
    { key: "all", label: "All" },
    { key: "breakfast", label: "Breakfast" },
    { key: "lunch", label: "Lunch" },
    { key: "dinner", label: "Dinner" },
    { key: "snack", label: "Snack" }
  ];

  var SHORT_MONTHS = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"
  ];

  var state = {
    data: null,
    mealsById: Object.create(null),
    activeView: "today",
    selectedDayIndex: 0,
    todayIsoDate: getLocalIsoDate(new Date()),
    helpPlanDate: "",
    expandedTodayKeys: Object.create(null),
    expandedLibraryIds: Object.create(null),
    collapsedBatchIds: Object.create(null),
    shoppingChecked: Object.create(null),
    removalQueue: Object.create(null),
    hideChecked: false,
    libraryFilter: "all",
    loadError: null
  };

  /* ------------------------------------------------------------------------
     Utility & Formatting Helpers
     ------------------------------------------------------------------------ */

  function el(tag, attrs, children) {
    var node = document.createElement(tag);
    if (attrs) {
      var keys = Object.keys(attrs);
      for (var i = 0; i < keys.length; i++) {
        var key = keys[i];
        var val = attrs[key];
        if (val === undefined || val === null || val === false) {
          continue;
        }
        if (key === "className") {
          node.className = val;
        } else if (key === "text") {
          node.textContent = String(val);
        } else if (key === "checked") {
          node.checked = Boolean(val);
        } else if (key === "disabled") {
          node.disabled = Boolean(val);
        } else if (key === "value") {
          node.value = String(val);
        } else if (key.indexOf("on") === 0 && typeof val === "function") {
          node.addEventListener(key.slice(2).toLowerCase(), val);
        } else {
          node.setAttribute(key, String(val));
        }
      }
    }
    if (children !== undefined && children !== null) {
      appendChildren(node, children);
    }
    return node;
  }

  function appendChildren(parent, children) {
    if (Array.isArray(children)) {
      for (var i = 0; i < children.length; i++) {
        appendChildren(parent, children[i]);
      }
      return;
    }
    if (children === undefined || children === null || children === false) {
      return;
    }
    if (typeof children === "string" || typeof children === "number") {
      parent.appendChild(document.createTextNode(String(children)));
    } else {
      parent.appendChild(children);
    }
  }

  function getLocalIsoDate(dateObj) {
    var year = dateObj.getFullYear();
    var month = String(dateObj.getMonth() + 1).padStart(2, "0");
    var day = String(dateObj.getDate()).padStart(2, "0");
    return year + "-" + month + "-" + day;
  }

  function parseLocalIsoDate(isoDate) {
    if (!isoDate || typeof isoDate !== "string") {
      return null;
    }
    var match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(isoDate.trim());
    if (!match) {
      return null;
    }
    var year = parseInt(match[1], 10);
    var month = parseInt(match[2], 10);
    var day = parseInt(match[3], 10);
    var dateObj = new Date(year, month - 1, day, 12, 0, 0);
    if (
      dateObj.getFullYear() !== year ||
      dateObj.getMonth() !== month - 1 ||
      dateObj.getDate() !== day
    ) {
      return null;
    }
    return dateObj;
  }

  function formatNumber(value, maxDecimals) {
    var num = Number(value);
    if (!Number.isFinite(num)) {
      return "0";
    }
    var decimals = maxDecimals === undefined ? 1 : maxDecimals;
    var factor = Math.pow(10, decimals);
    var rounded = Math.round(num * factor) / factor;
    if (Object.is(rounded, -0)) {
      rounded = 0;
    }
    return String(rounded);
  }

  function formatQuantity(quantity, unit) {
    return formatNumber(quantity, 1) + " " + unit;
  }

  function formatMultiplier(value) {
    return formatNumber(value, 2) + "×";
  }

  function capitalise(text) {
    if (!text) {
      return "";
    }
    return text.charAt(0).toUpperCase() + text.slice(1);
  }

  function formatShortDayName(dayOfWeek) {
    if (!dayOfWeek) {
      return "";
    }
    return dayOfWeek.slice(0, 3).toUpperCase();
  }

  function formatAuDate(isoDate) {
    if (!isoDate || typeof isoDate !== "string") {
      return "";
    }
    var parts = isoDate.split("-");
    if (parts.length !== 3) {
      return isoDate;
    }
    var dayNum = parseInt(parts[2], 10);
    var monthIndex = parseInt(parts[1], 10) - 1;
    var monthName = SHORT_MONTHS[monthIndex] || parts[1];
    return dayNum + " " + monthName;
  }

  function formatAuDateWithYear(isoDate) {
    if (!isoDate || typeof isoDate !== "string") {
      return "";
    }
    var parts = isoDate.split("-");
    if (parts.length !== 3) {
      return isoDate;
    }
    return formatAuDate(isoDate) + " " + parts[0];
  }

  function formatDelta(delta, unit) {
    var num = Number(delta);
    if (!Number.isFinite(num)) {
      return "";
    }
    var rounded = Math.round(num * 10) / 10;
    var sign = rounded > 0 ? "+" : "";
    return sign + formatNumber(rounded, 1) + (unit ? " " + unit : "");
  }

  function formatTagLabel(tag) {
    return String(tag).replace(/_/g, " ");
  }

  function safeStorageGet(key) {
    try {
      return localStorage.getItem(key);
    } catch (_) {
      return null;
    }
  }

  function safeStorageSet(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch (_) {
      // Ignore storage quota / privacy mode errors.
    }
  }

  function safeStorageRemove(key) {
    try {
      localStorage.removeItem(key);
    } catch (_) {
      // Ignore storage errors in restricted contexts.
    }
  }

  function fallbackCopyText(text) {
    var textarea = document.createElement("textarea");
    textarea.value = text;
    textarea.setAttribute("readonly", "");
    textarea.setAttribute("aria-hidden", "true");
    textarea.style.position = "fixed";
    textarea.style.top = "-9999px";
    textarea.style.left = "-9999px";
    textarea.style.opacity = "0";
    textarea.style.fontSize = "16px";
    document.body.appendChild(textarea);

    var selection = document.getSelection ? document.getSelection() : null;
    var previousRange =
      selection && selection.rangeCount > 0 ? selection.getRangeAt(0) : null;

    textarea.focus();
    textarea.select();
    if (typeof textarea.setSelectionRange === "function") {
      textarea.setSelectionRange(0, textarea.value.length);
    }

    var copied = false;
    try {
      copied = document.execCommand("copy");
    } catch (_) {
      copied = false;
    }

    document.body.removeChild(textarea);

    if (previousRange && selection) {
      selection.removeAllRanges();
      selection.addRange(previousRange);
    }

    return copied;
  }

  function copyTextToClipboard(text) {
    if (
      window.isSecureContext &&
      navigator.clipboard &&
      typeof navigator.clipboard.writeText === "function"
    ) {
      return navigator.clipboard.writeText(text).then(
        function () {
          return true;
        },
        function () {
          return fallbackCopyText(text);
        }
      );
    }
    return Promise.resolve(fallbackCopyText(text));
  }

  /* ------------------------------------------------------------------------
     Theme Management
     ------------------------------------------------------------------------ */

  function getCurrentTheme() {
    return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
  }

  function applyTheme(theme) {
    var resolved = theme === "light" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", resolved);
    safeStorageSet(THEME_STORAGE_KEY, resolved);
    syncThemeButton();
  }

  function syncThemeButton() {
    var btn = document.getElementById("theme-toggle");
    if (!btn) {
      return;
    }
    var isLight = getCurrentTheme() === "light";
    btn.textContent = isLight ? "Dark" : "Light";
    btn.setAttribute(
      "aria-label",
      isLight ? "Switch to dark theme" : "Switch to light theme"
    );
  }

  /* ------------------------------------------------------------------------
     Shopping State Persistence (Keyed by week_start_date)
     ------------------------------------------------------------------------ */

  function getShoppingStorageKey() {
    var weekStart =
      state.data &&
      state.data.plan_metadata &&
      state.data.plan_metadata.week_start_date
        ? state.data.plan_metadata.week_start_date
        : "unknown";
    return SHOPPING_STORAGE_PREFIX + weekStart;
  }

  function loadShoppingCheckedState() {
    state.shoppingChecked = Object.create(null);
    var raw = safeStorageGet(getShoppingStorageKey());
    if (!raw) {
      return;
    }
    try {
      var parsed = JSON.parse(raw);
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
        var keys = Object.keys(parsed);
        for (var i = 0; i < keys.length; i++) {
          if (parsed[keys[i]]) {
            state.shoppingChecked[keys[i]] = true;
          }
        }
      }
    } catch (_) {
      // Ignore corrupt localStorage entries.
    }
  }

  function saveShoppingCheckedState() {
    safeStorageSet(getShoppingStorageKey(), JSON.stringify(state.shoppingChecked));
  }

  /* ------------------------------------------------------------------------
     Library Removal Queue Persistence & Prompt Builder
     ------------------------------------------------------------------------ */

  function loadAndPruneRemovalQueue() {
    state.removalQueue = Object.create(null);
    var raw = safeStorageGet(REMOVAL_QUEUE_STORAGE_KEY);
    if (!raw) {
      return;
    }

    var storedIds = [];
    var needsSave = false;
    try {
      var parsed = JSON.parse(raw);
      if (Array.isArray(parsed)) {
        storedIds = parsed;
      } else if (parsed && typeof parsed === "object") {
        storedIds = Object.keys(parsed).filter(function (id) {
          return Boolean(parsed[id]);
        });
        needsSave = true;
      } else {
        needsSave = true;
      }
    } catch (_) {
      safeStorageRemove(REMOVAL_QUEUE_STORAGE_KEY);
      return;
    }

    for (var i = 0; i < storedIds.length; i++) {
      var id = storedIds[i];
      if (typeof id === "string" && state.mealsById[id]) {
        if (state.removalQueue[id]) {
          needsSave = true;
        }
        state.removalQueue[id] = true;
      } else {
        needsSave = true;
      }
    }

    if (needsSave) {
      saveRemovalQueue();
    }
  }

  function saveRemovalQueue() {
    var ids = Object.keys(state.removalQueue);
    if (ids.length === 0) {
      safeStorageRemove(REMOVAL_QUEUE_STORAGE_KEY);
      return;
    }
    safeStorageSet(REMOVAL_QUEUE_STORAGE_KEY, JSON.stringify(ids));
  }

  function getQueuedRemovalMeals() {
    var meals = (state.data && state.data.meal_library) || [];
    var queued = [];
    for (var i = 0; i < meals.length; i++) {
      var meal = meals[i];
      if (meal && meal.id && state.removalQueue[meal.id]) {
        queued.push(meal);
      }
    }
    return queued;
  }

  function buildRemovalPrompt(queuedMeals) {
    var header =
      queuedMeals.length === 1
        ? "Remove this meal from my meal library:"
        : "Remove these meals from my meal library:";
    var lines = [];
    for (var i = 0; i < queuedMeals.length; i++) {
      lines.push("- " + queuedMeals[i].name + " (" + queuedMeals[i].id + ")");
    }
    return header + "\n" + lines.join("\n");
  }

  function resetRemovalCopyButton() {
    var copyBtn = document.getElementById("removal-bar-copy");
    if (!copyBtn) {
      return;
    }
    if (copyBtn._copyResetTimer) {
      clearTimeout(copyBtn._copyResetTimer);
      copyBtn._copyResetTimer = null;
    }
    copyBtn.textContent = "Copy prompt";
    copyBtn.classList.remove("is-active");
  }

  function renderRemovalBar() {
    var bar = document.getElementById("library-removal-bar");
    var countEl = document.getElementById("removal-bar-count");
    if (!bar || !countEl) {
      return;
    }
    var queuedMeals = state.activeView === "library" && state.data ? getQueuedRemovalMeals() : [];
    if (queuedMeals.length === 0) {
      bar.hidden = true;
      resetRemovalCopyButton();
      return;
    }
    countEl.textContent =
      queuedMeals.length === 1
        ? "1 meal queued for removal"
        : queuedMeals.length + " meals queued for removal";
    bar.hidden = false;
  }

  /* ------------------------------------------------------------------------
     Navigation & Routing
     ------------------------------------------------------------------------ */

  function getViewFromHash() {
    var hash = (window.location.hash || "").replace(/^#/, "").toLowerCase();
    return VALID_VIEWS.indexOf(hash) !== -1 ? hash : "today";
  }

  function setActiveView(view, updateHash) {
    if (VALID_VIEWS.indexOf(view) === -1) {
      view = "today";
    }
    state.activeView = view;
    if (updateHash !== false && window.location.hash !== "#" + view) {
      try {
        window.history.replaceState(null, "", "#" + view);
      } catch (_) {
        window.location.hash = view;
      }
    }
    syncNavTabs();
    renderRemovalBar();
    renderApp();
  }

  function syncNavTabs() {
    var tabs = document.querySelectorAll(".nav-tab");
    for (var i = 0; i < tabs.length; i++) {
      var tab = tabs[i];
      var isActive = tab.getAttribute("data-view") === state.activeView;
      tab.classList.toggle("is-active", isActive);
      if (isActive) {
        tab.setAttribute("aria-current", "page");
      } else {
        tab.removeAttribute("aria-current");
      }
    }
  }

  /* ------------------------------------------------------------------------
     Data Loading & Indexing
     ------------------------------------------------------------------------ */

  function detectInitialDayIndex(dailyMenus) {
    if (!Array.isArray(dailyMenus) || dailyMenus.length === 0) {
      return 0;
    }
    for (var i = 0; i < dailyMenus.length; i++) {
      if (dailyMenus[i].date === state.todayIsoDate) {
        return i;
      }
    }
    var weekdayNames = [
      "sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"
    ];
    var todayWeekday = weekdayNames[new Date().getDay()];
    for (var j = 0; j < dailyMenus.length; j++) {
      if (dailyMenus[j].day_of_week === todayWeekday) {
        return j;
      }
    }
    return 0;
  }

  function indexMealLibrary(mealLibrary) {
    var map = Object.create(null);
    if (!Array.isArray(mealLibrary)) {
      return map;
    }
    for (var i = 0; i < mealLibrary.length; i++) {
      var meal = mealLibrary[i];
      if (meal && meal.id) {
        map[meal.id] = meal;
      }
    }
    return map;
  }

  function loadDashboardData() {
    return fetch(DATA_URL, { cache: "no-store" })
      .then(function (response) {
        if (response.status === 404) {
          state.loadError = { type: "missing" };
          state.data = null;
          return;
        }
        if (!response.ok) {
          throw new Error("HTTP " + response.status + " " + response.statusText);
        }
        return response.json().then(function (payload) {
          state.data = payload;
          state.loadError = null;
          state.mealsById = indexMealLibrary(payload.meal_library);
          state.selectedDayIndex = detectInitialDayIndex(payload.daily_menus);
          loadShoppingCheckedState();
          loadAndPruneRemovalQueue();
        });
      })
      .catch(function (err) {
        state.data = null;
        state.loadError = {
          type: "error",
          message: err && err.message ? err.message : "Unable to load dashboard-data.json."
        };
      })
      .finally(function () {
        renderFooter();
        renderRemovalBar();
        renderApp();
      });
  }

  /* ------------------------------------------------------------------------
     Shared UI Builders
     ------------------------------------------------------------------------ */

  function renderStatusTag(status) {
    var isWarning = status === "warning";
    return el("span", {
      className: "status-tag " + (isWarning ? "status-tag--warning" : "status-tag--pass"),
      text: isWarning ? "Tolerance warning" : "On target"
    });
  }

  function renderMetricStrip(totals, targetComparison) {
    var metrics = (targetComparison && targetComparison.metrics) || {};
    var strip = el("div", { className: "metric-strip" });

    for (var i = 0; i < MACRO_SPECS.length; i++) {
      var spec = MACRO_SPECS[i];
      var metric = metrics[spec.key];
      var actualVal = metric ? metric.actual : (totals ? totals[spec.key] : 0);
      var isWarning = metric && metric.status === "warning";

      var valueText =
        spec.key === "kcal"
          ? formatNumber(actualVal, 0) + " " + spec.unit
          : formatNumber(actualVal, 1) + " " + spec.unit;

      var subNodes = [];
      if (metric) {
        var targetText =
          spec.key === "fibre_g"
            ? "min " + formatNumber(metric.min_allowed, 0) + " g (target " + formatNumber(metric.target, 0) + ")"
            : "target " + formatNumber(metric.target, 0) + " " + spec.unit;

        subNodes.push(el("div", { text: targetText }));

        var deltaStr = formatDelta(metric.delta, spec.unit);
        var directionText = "";
        if (metric.direction === "below") {
          directionText = " · below";
        } else if (metric.direction === "above") {
          directionText = " · above";
        }
        subNodes.push(
          el("div", {
            className: "metric-delta",
            text: deltaStr + directionText
          })
        );
      }

      var cell = el("div", { className: "metric-cell" + (isWarning ? " is-warning" : "") }, [
        el("div", { className: "metric-label" }, [
          el("span", { text: spec.label }),
          isWarning ? el("span", { className: "text-warning", text: "!" }) : null
        ]),
        el("div", { className: "metric-value", text: valueText }),
        subNodes.length ? el("div", { className: "metric-sub" }, subNodes) : null
      ]);

      strip.appendChild(cell);
    }

    var fragment = document.createDocumentFragment();
    fragment.appendChild(strip);

    if (
      targetComparison &&
      Array.isArray(targetComparison.warnings) &&
      targetComparison.warnings.length > 0
    ) {
      var warningList = el("ul", { className: "warning-list" });
      for (var w = 0; w < targetComparison.warnings.length; w++) {
        warningList.appendChild(
          el("li", { text: formatWarningText(targetComparison.warnings[w]) })
        );
      }
      fragment.appendChild(warningList);
    }

    return fragment;
  }

  function formatWarningText(rawMessage) {
    return String(rawMessage)
      .replace(/\bkcal\b/g, "Calories (kcal)")
      .replace(/\bprotein_g\b/g, "Protein (g)")
      .replace(/\bcarbs_g\b/g, "Carbs (g)")
      .replace(/\bfat_g\b/g, "Fat (g)")
      .replace(/\bfibre_g\b/g, "Fibre (g)");
  }

  function renderMacroCells(macros) {
    var m = macros || {};
    return [
      el("span", { className: "macro-val macro-val--primary" }, [
        el("span", { className: "macro-mobile-label", text: "kcal" }),
        formatNumber(m.kcal, 0)
      ]),
      el("span", { className: "macro-val" }, [
        el("span", { className: "macro-mobile-label", text: "P" }),
        formatNumber(m.protein_g, 1) + "g"
      ]),
      el("span", { className: "macro-val macro-val--muted" }, [
        el("span", { className: "macro-mobile-label", text: "C" }),
        formatNumber(m.carbs_g, 1) + "g"
      ]),
      el("span", { className: "macro-val macro-val--muted" }, [
        el("span", { className: "macro-mobile-label", text: "F" }),
        formatNumber(m.fat_g, 1) + "g"
      ]),
      el("span", { className: "macro-val macro-val--muted" }, [
        el("span", { className: "macro-mobile-label", text: "Fb" }),
        formatNumber(m.fibre_g, 1) + "g"
      ])
    ];
  }

  function hasIngredientMacros(ing) {
    return (
      ing &&
      typeof ing.kcal === "number" &&
      typeof ing.protein_g === "number" &&
      typeof ing.carbs_g === "number" &&
      typeof ing.fat_g === "number" &&
      typeof ing.fibre_g === "number"
    );
  }

  function formatIngredientMacros(ing) {
    return (
      formatNumber(ing.kcal, 0) +
      " kcal · " +
      formatNumber(ing.protein_g, 1) +
      "g P · " +
      formatNumber(ing.carbs_g, 1) +
      "g C · " +
      formatNumber(ing.fat_g, 1) +
      "g F · " +
      formatNumber(ing.fibre_g, 1) +
      "g fibre"
    );
  }

  function renderIngredientAttribution() {
    return el("p", {
      className: "ingredient-attribution",
      text: AFCD_ATTRIBUTION_TEXT
    });
  }

  function renderRecipeIngredients(ingredients, options) {
    var opts = options || {};
    var scale = opts.scale === undefined ? 1 : opts.scale;
    var householdScale = opts.householdScale;
    var showMacros = Boolean(opts.showMacros);
    var macroPrefix = opts.macroPrefix || "";
    var showHouseholdQty =
      typeof householdScale === "number" &&
      householdScale > 0 &&
      Math.abs(householdScale - scale) > 1e-6;

    var list = el("ul", { className: "ingredient-list" });
    for (var i = 0; i < ingredients.length; i++) {
      var ing = ingredients[i];
      var scaledQty = Number(ing.quantity) * scale;

      var noteParts = [];
      if (ing.prep_note) {
        noteParts.push(ing.prep_note);
      }
      if (ing.display_note && Math.abs(scale - 1) < 1e-6) {
        noteParts.push(ing.display_note);
      }

      var nameWrap = el("span", { className: "ingredient-name" }, [
        ing.name,
        noteParts.length
          ? el("span", { className: "ingredient-note", text: " — " + noteParts.join(", ") })
          : null
      ]);

      var qtyNodes = [formatQuantity(scaledQty, ing.unit)];
      if (showHouseholdQty) {
        var hhQty = Number(ing.quantity) * householdScale;
        var cookLabel =
          typeof opts.householdMultiplier === "number" && opts.householdMultiplier > 0
            ? "cook (" + formatMultiplier(opts.householdMultiplier) + "): "
            : "cook: ";
        qtyNodes.push(
          el("span", {
            className: "ingredient-hh-qty",
            text: cookLabel + formatQuantity(hhQty, ing.unit)
          })
        );
      }

      var qtyWrap = el("span", { className: "ingredient-qty" }, qtyNodes);

      if (showMacros && hasIngredientMacros(ing)) {
        list.appendChild(
          el("li", { className: "ingredient-row ingredient-row--with-macros" }, [
            el("div", { className: "ingredient-row-top" }, [nameWrap, qtyWrap]),
            el("div", {
              className: "ingredient-macros",
              text: macroPrefix + formatIngredientMacros(ing)
            })
          ])
        );
      } else {
        list.appendChild(
          el("li", { className: "ingredient-row" }, [nameWrap, qtyWrap])
        );
      }
    }
    return list;
  }

  function renderInstructions(instructions) {
    if (!Array.isArray(instructions) || instructions.length === 0) {
      return el("p", { className: "status-note", text: "No preparation instructions listed." });
    }
    var ol = el("ol", { className: "instruction-list" });
    for (var i = 0; i < instructions.length; i++) {
      ol.appendChild(el("li", { text: instructions[i] }));
    }
    return ol;
  }

  /* ------------------------------------------------------------------------
     Empty & Error States
     ------------------------------------------------------------------------ */

  function renderEmptyState() {
    var isMissing = state.loadError && state.loadError.type === "missing";
    var title = isMissing
      ? "No dashboard data generated yet"
      : "Could not load dashboard data";

    var content = [];
    if (isMissing) {
      content.push(
        el("p", {
          className: "empty-copy",
          text:
            "dashboard/dashboard-data.json was not found (404). Generate a weekly meal plan in data/weekly-plan.json, then run the deterministic build script to populate this dashboard:"
        }),
        el("pre", {
          className: "code-block",
          text: "python3 scripts/build_dashboard_data.py"
        }),
        el("p", {
          className: "empty-copy empty-copy--spaced",
          text: "Once generated, reload this page to view your daily targets, weekly overview, shopping list, and meal library."
        })
      );
    } else {
      content.push(
        el("p", {
          className: "empty-copy",
          text:
            (state.loadError && state.loadError.message) ||
            "An unexpected error occurred while reading dashboard/dashboard-data.json."
        }),
        el("button", {
          type: "button",
          className: "btn-outline",
          text: "Retry",
          onClick: function () {
            loadDashboardData();
          }
        })
      );
    }

    return el("section", { className: "section" }, [
      el("div", { className: "section-inner empty-state" }, [
        el("h1", { className: "empty-title", text: title }),
        content
      ])
    ]);
  }

  /* ------------------------------------------------------------------------
     View 1: Today
     ------------------------------------------------------------------------ */

  function renderTodayView() {
    var menus = state.data.daily_menus || [];
    if (menus.length === 0) {
      return el("section", { className: "section" }, [
        el("div", { className: "section-inner" }, [
          el("p", { className: "status-note", text: "No days found in the current weekly plan." })
        ])
      ]);
    }

    if (state.selectedDayIndex < 0 || state.selectedDayIndex >= menus.length) {
      state.selectedDayIndex = 0;
    }

    var activeDay = menus[state.selectedDayIndex];
    var isActualToday = activeDay.date === state.todayIsoDate;
    var planMeta = state.data.plan_metadata || {};

    var frag = document.createDocumentFragment();

    // Section 1: Day Picker Bar
    var picker = el("div", { className: "day-picker", role: "tablist", "aria-label": "Select day of week" });
    for (var i = 0; i < menus.length; i++) {
      (function (index, day) {
        var isSelected = index === state.selectedDayIndex;
        var isToday = day.date === state.todayIsoDate;
        var hasWarning = day.target_comparison && day.target_comparison.status === "warning";

        var pill = el(
          "button",
          {
            type: "button",
            role: "tab",
            "aria-selected": isSelected ? "true" : "false",
            className: "day-pill" + (isSelected ? " is-selected" : ""),
            onClick: function () {
              state.selectedDayIndex = index;
              renderApp();
            }
          },
          [
            el("span", { className: "day-pill-top" }, [
              el("span", { text: formatShortDayName(day.day_of_week) }),
              el("span", { className: "day-pill-indicators" }, [
                isToday ? el("span", { className: "day-pill-today", text: "now" }) : null,
                hasWarning
                  ? el("span", {
                      className: "day-pill-dot",
                      title: "Macro tolerance warning",
                      "aria-label": "Tolerance warning"
                    })
                  : null
              ])
            ]),
            el("span", { className: "day-pill-date", text: formatAuDate(day.date) })
          ]
        );
        picker.appendChild(pill);
      })(i, menus[i]);
    }

    var selectedHeading =
      capitalise(activeDay.day_of_week) + ", " + formatAuDateWithYear(activeDay.date) +
      (isActualToday ? " · Today" : "");

    var planRangeNote =
      planMeta.week_start_date && planMeta.week_end_date
        ? "Plan: " + formatAuDate(planMeta.week_start_date) + " – " + formatAuDateWithYear(planMeta.week_end_date)
        : "";

    frag.appendChild(
      el("section", { className: "section" }, [
        el("div", { className: "section-inner section-inner--compact" }, [
          picker,
          el("div", { className: "context-line" }, [
            el("span", { text: selectedHeading }),
            planRangeNote ? el("span", { text: planRangeNote }) : null
          ])
        ])
      ])
    );

    // Section 2: DAILY TOTALS
    frag.appendChild(
      el("section", { className: "section" }, [
        el("div", { className: "section-inner" }, [
          el("div", { className: "section-header" }, [
            el("h2", { className: "section-title", text: "DAILY TOTALS" }),
            renderStatusTag(activeDay.target_comparison && activeDay.target_comparison.status)
          ]),
          renderMetricStrip(activeDay.daily_totals, activeDay.target_comparison)
        ])
      ])
    );

    // Section 3: MEALS
    var mealsSectionContent = [
      el("div", { className: "section-header" }, [
        el("h2", { className: "section-title", text: "MEALS" }),
        el("span", {
          className: "section-meta",
          text: activeDay.meals.length + " scheduled · tap row for ingredients & instructions"
        })
      ])
    ];

    if (!activeDay.meals || activeDay.meals.length === 0) {
      mealsSectionContent.push(
        el("p", { className: "status-note", text: "No meals scheduled for this day." })
      );
    } else {
      var listWrap = el("div", { className: "row-list" });
      listWrap.appendChild(
        el("div", { className: "row-list-head", "aria-hidden": "true" }, [
          el("span", { text: "Slot" }),
          el("span", { text: "Meal" }),
          el("span", { className: "col-num", text: "kcal" }),
          el("span", { className: "col-num", text: "Prot" }),
          el("span", { className: "col-num", text: "Carb" }),
          el("span", { className: "col-num", text: "Fat" }),
          el("span", { className: "col-num", text: "Fibre" })
        ])
      );

      for (var m = 0; m < activeDay.meals.length; m++) {
        listWrap.appendChild(renderTodayMealRow(activeDay, activeDay.meals[m], m));
      }
      mealsSectionContent.push(listWrap);
    }

    frag.appendChild(
      el("section", { className: "section" }, [
        el("div", { className: "section-inner" }, mealsSectionContent)
      ])
    );

    return frag;
  }

  function renderTodayMealRow(day, mealEntry, index) {
    var rowKey = day.date + "::" + index + "::" + mealEntry.meal_id;
    var isExpanded = Boolean(state.expandedTodayKeys[rowKey]);
    var recipe = state.mealsById[mealEntry.meal_id] || null;
    var personalServings = Number(mealEntry.personal_servings || 1);
    var householdMultiplier = Number(mealEntry.household_multiplier || 0);

    var subTags = [];
    if (personalServings !== 1) {
      subTags.push(el("span", { text: "Personal " + formatMultiplier(personalServings) }));
    }
    if (mealEntry.is_leftover) {
      subTags.push(el("span", { className: "inline-tag", text: "Leftover" }));
    } else if (householdMultiplier > 0 && householdMultiplier !== personalServings) {
      subTags.push(
        el("span", {
          className: "inline-tag inline-tag--accent",
          text: "Household " + formatMultiplier(householdMultiplier)
        })
      );
    } else if (householdMultiplier === 0) {
      subTags.push(el("span", { className: "inline-tag", text: "Pre-prepped" }));
    }
    if (mealEntry.batch_friendly) {
      subTags.push(el("span", { className: "inline-tag", text: "Batch" }));
    }
    if (recipe && recipe.prep_time_min) {
      subTags.push(el("span", { text: recipe.prep_time_min + " min" }));
    }

    var trigger = el(
      "button",
      {
        type: "button",
        className: "meal-row-trigger",
        "aria-expanded": isExpanded ? "true" : "false",
        onClick: function () {
          state.expandedTodayKeys[rowKey] = !state.expandedTodayKeys[rowKey];
          renderApp();
        }
      },
      [
        el("span", { className: "meal-slot" }, [
          el("span", { className: "row-caret", "aria-hidden": "true", text: isExpanded ? "▾" : "▸" }),
          el("span", { text: mealEntry.slot })
        ]),
        el("span", { className: "meal-main" }, [
          el("span", { className: "meal-name", text: mealEntry.name }),
          subTags.length ? el("span", { className: "meal-subline" }, subTags) : null
        ])
      ].concat(renderMacroCells(mealEntry.personal_macros))
    );

    var itemChildren = [trigger];

    if (isExpanded) {
      var detailBody;
      var useDailyIngredients =
        Array.isArray(mealEntry.ingredients) && mealEntry.ingredients.length > 0;
      if (!recipe && !useDailyIngredients) {
        detailBody = el("p", {
          className: "status-note",
          text: "Recipe details for this meal were not found in meal_library."
        });
      } else {
        var defaultServings = Number((recipe && recipe.default_servings) || 1);
        var personalScale = useDailyIngredients
          ? personalServings
          : personalServings / defaultServings;
        var householdScale = useDailyIngredients
          ? householdMultiplier
          : householdMultiplier / defaultServings;
        var ingredientsSource = useDailyIngredients
          ? mealEntry.ingredients
          : ((recipe && recipe.ingredients) || []);
        var hasScaledHousehold =
          householdMultiplier > 0 && Math.abs(householdScale - personalScale) > 1e-6;
        var showServingPrefix = hasScaledHousehold || personalServings !== 1;

        var hhDescription = mealEntry.is_leftover
          ? formatMultiplier(householdMultiplier) + " (leftover)"
          : householdMultiplier === 0
            ? "0× (from batch prep)"
            : formatMultiplier(householdMultiplier);

        var metaItems = [
          el("span", null, ["Personal portion: ", el("strong", { text: formatMultiplier(personalServings) })]),
          el("span", null, ["Household multiplier: ", el("strong", { text: hhDescription })])
        ];
        if (recipe && recipe.prep_time_min !== undefined && recipe.prep_time_min !== null) {
          metaItems.push(
            el("span", null, ["Prep time: ", el("strong", { text: recipe.prep_time_min + " min" })])
          );
        }

        detailBody = [
          el("div", { className: "detail-meta-bar" }, metaItems),
          el("div", { className: "detail-grid" }, [
            el("div", null, [
              el("h3", {
                className: "detail-subheading",
                text: showServingPrefix
                  ? "Personal portion ingredients (macros per 1× serving)"
                  : "Personal portion ingredients"
              }),
              renderRecipeIngredients(ingredientsSource, {
                scale: personalScale,
                householdScale: householdMultiplier > 0 ? householdScale : null,
                householdMultiplier: householdMultiplier,
                showMacros: true,
                macroPrefix: showServingPrefix ? "1× serving: " : ""
              }),
              renderIngredientAttribution()
            ]),
            el("div", null, [
              el("h3", { className: "detail-subheading", text: "Preparation instructions" }),
              renderInstructions(recipe ? recipe.instructions : [])
            ])
          ])
        ];
      }

      itemChildren.push(el("div", { className: "meal-detail" }, detailBody));
    }

    return el("div", { className: "meal-row-item" + (isExpanded ? " is-expanded" : "") }, itemChildren);
  }

  /* ------------------------------------------------------------------------
     View 2: Week
     ------------------------------------------------------------------------ */

  function renderWeekView() {
    var summary = state.data.weekly_summary || {};
    var menus = state.data.daily_menus || [];
    var batchItems = state.data.batch_prep_summary || [];
    var meta = state.data.plan_metadata || {};

    var frag = document.createDocumentFragment();

    // Section 1: WEEKLY AVERAGE
    var statusCounts = summary.daily_status_counts || {};
    var passCount = statusCounts.pass || 0;
    var dayCount = summary.day_count || menus.length;
    var rangeLabel =
      meta.week_start_date && meta.week_end_date
        ? formatAuDate(meta.week_start_date) + " – " + formatAuDateWithYear(meta.week_end_date)
        : "";

    var weekHeaderMeta = [];
    if (rangeLabel) {
      weekHeaderMeta.push(rangeLabel);
    }
    weekHeaderMeta.push(passCount + "/" + dayCount + " days on target");
    if (meta.weekly_budget_aud !== undefined && meta.weekly_budget_aud !== null) {
      weekHeaderMeta.push("Budget: $" + formatNumber(meta.weekly_budget_aud, 0) + " AUD");
    }

    var weeklyAvgChildren = [
      el("div", { className: "section-header" }, [
        el("h2", { className: "section-title", text: "WEEKLY AVERAGE" }),
        el("div", { className: "section-controls" }, [
          el("span", { className: "section-meta", text: weekHeaderMeta.join(" · ") }),
          renderStatusTag(summary.target_comparison && summary.target_comparison.status)
        ])
      ]),
      renderMetricStrip(summary.daily_averages, summary.target_comparison)
    ];

    if (meta.notes) {
      weeklyAvgChildren.push(
        el("p", {
          className: "context-line",
          text: "Plan notes: " + meta.notes
        })
      );
    }

    frag.appendChild(
      el("section", { className: "section" }, [
        el("div", { className: "section-inner" }, weeklyAvgChildren)
      ])
    );

    // Section 2: 7-DAY OVERVIEW
    var dayList = el("div", { className: "week-day-list" });
    for (var i = 0; i < menus.length; i++) {
      (function (index, day) {
        var totals = day.daily_totals || {};
        var isWarning = day.target_comparison && day.target_comparison.status === "warning";
        var isToday = day.date === state.todayIsoDate;

        var mealsUl = el("ul", { className: "week-day-meals" });
        for (var m = 0; m < day.meals.length; m++) {
          var meal = day.meals[m];
          var suffixParts = [];
          if (meal.is_leftover) {
            suffixParts.push("leftover");
          } else if (Number(meal.household_multiplier) > 1) {
            suffixParts.push("HH " + formatMultiplier(meal.household_multiplier));
          }
          var suffixText = suffixParts.length ? " (" + suffixParts.join(", ") + ")" : "";

          mealsUl.appendChild(
            el("li", { className: "week-meal-line" }, [
              el("span", { className: "week-meal-slot", text: meal.slot }),
              el("span", null, [
                meal.name,
                suffixText ? el("span", { className: "text-muted", text: suffixText }) : null
              ])
            ])
          );
        }

        dayList.appendChild(
          el("div", { className: "week-day-row" }, [
            el("div", { className: "week-day-head" }, [
              el(
                "button",
                {
                  type: "button",
                  className: "week-day-btn",
                  title: "Open day in Today view",
                  onClick: function () {
                    state.selectedDayIndex = index;
                    setActiveView("today");
                  }
                },
                [
                  capitalise(day.day_of_week),
                  isToday ? el("span", { className: "inline-tag inline-tag--accent", text: "Today" }) : null
                ]
              ),
              el("span", { className: "week-day-date", text: formatAuDate(day.date) })
            ]),
            mealsUl,
            el("div", { className: "week-day-totals" }, [
              el("span", {
                className: "week-day-kcal" + (isWarning ? " text-warning" : ""),
                text: formatNumber(totals.kcal, 0) + " kcal"
              }),
              el("span", {
                className: "week-day-protein",
                text: formatNumber(totals.protein_g, 1) + " g protein"
              }),
              el("span", {
                className: "week-day-other-macros",
                text:
                  "C " + formatNumber(totals.carbs_g, 0) + "g · " +
                  "F " + formatNumber(totals.fat_g, 0) + "g · " +
                  "Fb " + formatNumber(totals.fibre_g, 0) + "g"
              }),
              isWarning
                ? el("span", { className: "status-tag status-tag--warning", text: "Warning" })
                : null
            ])
          ])
        );
      })(i, menus[i]);
    }

    frag.appendChild(
      el("section", { className: "section" }, [
        el("div", { className: "section-inner" }, [
          el("div", { className: "section-header" }, [
            el("h2", { className: "section-title", text: "7-DAY OVERVIEW" }),
            el("span", { className: "section-meta", text: "Select any day to inspect full recipes" })
          ]),
          dayList
        ])
      ])
    );

    // Section 3: BATCH MEAL PREP
    var batchSectionBody = [
      el("div", { className: "section-header" }, [
        el("h2", { className: "section-title", text: "BATCH MEAL PREP" }),
        el("span", {
          className: "section-meta",
          text:
            batchItems.length === 1
              ? "1 meal to prep ahead"
              : batchItems.length + " meals to prep ahead"
        })
      ])
    ];

    if (batchItems.length === 0) {
      batchSectionBody.push(
        el("p", {
          className: "status-note",
          text: "No multi-day batch-friendly meals are scheduled this week."
        })
      );
    } else {
      var batchList = el("div", { className: "batch-list" });
      for (var b = 0; b < batchItems.length; b++) {
        batchList.appendChild(renderBatchPrepItem(batchItems[b]));
      }
      batchSectionBody.push(batchList);
    }

    frag.appendChild(
      el("section", { className: "section" }, [
        el("div", { className: "section-inner" }, batchSectionBody)
      ])
    );

    return frag;
  }

  function renderBatchPrepItem(item) {
    var isOpen = !state.collapsedBatchIds[item.meal_id];

    var scheduledLabels = [];
    var days = item.scheduled_days || [];
    for (var i = 0; i < days.length; i++) {
      var d = days[i];
      scheduledLabels.push(
        formatShortDayName(d.day_of_week) + " " + formatAuDate(d.date) + " (" + d.slot + ")"
      );
    }

    var statsNodes = [
      el("span", null, [
        el("strong", { text: formatNumber(item.total_portions, 2) + " portions" })
      ]),
      el("span", { text: item.occurrences + " days" })
    ];
    if (item.prep_time_min !== undefined && item.prep_time_min !== null) {
      statsNodes.push(el("span", { text: item.prep_time_min + " min" }));
    }

    var trigger = el(
      "button",
      {
        type: "button",
        className: "batch-trigger",
        "aria-expanded": isOpen ? "true" : "false",
        onClick: function () {
          state.collapsedBatchIds[item.meal_id] = !state.collapsedBatchIds[item.meal_id];
          renderApp();
        }
      },
      [
        el("span", { className: "batch-title-wrap" }, [
          el("span", { className: "row-caret", "aria-hidden": "true", text: isOpen ? "▾" : "▸" }),
          el("span", { className: "batch-title", text: item.name }),
          el("span", { className: "inline-tag", text: item.meal_type })
        ]),
        el("span", { className: "batch-stats" }, statsNodes)
      ]
    );

    var children = [trigger];

    if (isOpen) {
      var perServing = item.per_serving_macros || {};
      var scheduleSummary =
        "Scheduled: " + scheduledLabels.join(" · ") +
        " — Per serving: " +
        formatNumber(perServing.kcal, 0) + " kcal, " +
        formatNumber(perServing.protein_g, 1) + " g P";

      children.push(
        el("div", { className: "batch-body" }, [
          el("p", { className: "batch-schedule-line", text: scheduleSummary }),
          el("div", { className: "detail-grid" }, [
            el("div", null, [
              el("h3", {
                className: "detail-subheading",
                text: "Scaled ingredients (" + formatNumber(item.total_portions, 2) + " portions)"
              }),
              renderRecipeIngredients(item.scaled_ingredients || [], { scale: 1 })
            ]),
            el("div", null, [
              el("h3", { className: "detail-subheading", text: "Preparation instructions" }),
              renderInstructions(item.instructions)
            ])
          ])
        ])
      );
    }

    return el("div", { className: "batch-item" }, children);
  }

  /* ------------------------------------------------------------------------
     View 3: Shopping
     ------------------------------------------------------------------------ */

  function renderShoppingView() {
    var shopping = state.data.shopping_list || { total_items: 0, categories: [] };
    var categories = shopping.categories || [];
    var totalItems = 0;
    var checkedCount = 0;

    for (var c = 0; c < categories.length; c++) {
      var items = categories[c].items || [];
      totalItems += items.length;
      for (var k = 0; k < items.length; k++) {
        if (state.shoppingChecked[items[k].ingredient_id]) {
          checkedCount++;
        }
      }
    }

    var meta = state.data.plan_metadata || {};
    var weekLabel = meta.week_start_date
      ? "Week starting " + formatAuDateWithYear(meta.week_start_date)
      : "";

    var headerControls = el("div", { className: "section-controls" }, [
      el("button", {
        type: "button",
        className: "btn-outline" + (state.hideChecked ? " is-active" : ""),
        "aria-pressed": state.hideChecked ? "true" : "false",
        text: state.hideChecked ? "Show checked" : "Hide checked",
        onClick: function () {
          state.hideChecked = !state.hideChecked;
          renderApp();
        }
      }),
      el("button", {
        type: "button",
        className: "btn-outline",
        disabled: checkedCount === 0,
        text: "Clear all",
        onClick: function () {
          state.shoppingChecked = Object.create(null);
          saveShoppingCheckedState();
          renderApp();
        }
      })
    ]);

    var bodyNodes = [];

    if (totalItems === 0) {
      bodyNodes.push(
        el("p", { className: "status-note", text: "No shopping items for this week." })
      );
    } else {
      var renderedAny = false;
      for (var i = 0; i < categories.length; i++) {
        var cat = categories[i];
        var catItems = cat.items || [];
        var visibleItems = [];

        for (var j = 0; j < catItems.length; j++) {
          var item = catItems[j];
          var isChecked = Boolean(state.shoppingChecked[item.ingredient_id]);
          if (state.hideChecked && isChecked) {
            continue;
          }
          visibleItems.push(item);
        }

        if (visibleItems.length === 0) {
          continue;
        }
        renderedAny = true;

        var ul = el("ul", { className: "shopping-items" });
        for (var v = 0; v < visibleItems.length; v++) {
          ul.appendChild(renderShoppingItemRow(visibleItems[v]));
        }

        bodyNodes.push(
          el("div", { className: "shopping-category" }, [
            el("div", { className: "shopping-category-head" }, [
              el("h3", {
                className: "shopping-category-title",
                text: String(cat.shopping_category || "Other").toUpperCase()
              }),
              el("span", {
                className: "section-meta",
                text: visibleItems.length + " of " + catItems.length
              })
            ]),
            ul
          ])
        );
      }

      if (!renderedAny) {
        bodyNodes.push(
          el("p", {
            className: "status-note",
            text: "All " + totalItems + " items are checked off. Toggle Show checked or Clear all to review."
          })
        );
      }
    }

    var summaryParts = [checkedCount + " / " + totalItems + " checked"];
    if (weekLabel) {
      summaryParts.unshift(weekLabel);
    }

    return el("section", { className: "section" }, [
      el("div", { className: "section-inner" }, [
        el("div", { className: "section-header" }, [
          el("div", null, [
            el("h2", { className: "section-title", text: "SHOPPING LIST" }),
            el("div", { className: "section-meta", text: summaryParts.join(" · ") })
          ]),
          headerControls
        ]),
        bodyNodes
      ])
    ]);
  }

  function renderShoppingItemRow(item) {
    var isChecked = Boolean(state.shoppingChecked[item.ingredient_id]);
    var metaText =
      Array.isArray(item.used_in_meals) && item.used_in_meals.length > 0
        ? item.used_in_meals.join(", ")
        : "";

    var checkbox = el("input", {
      type: "checkbox",
      className: "shopping-checkbox",
      checked: isChecked,
      onChange: function () {
        if (checkbox.checked) {
          state.shoppingChecked[item.ingredient_id] = true;
        } else {
          delete state.shoppingChecked[item.ingredient_id];
        }
        saveShoppingCheckedState();
        renderApp();
      }
    });

    return el("li", { className: "shopping-item" + (isChecked ? " is-checked" : "") }, [
      el("label", { className: "shopping-label" }, [
        checkbox,
        el("span", { className: "shopping-item-body" }, [
          el("span", { className: "shopping-item-name", text: item.name }),
          metaText ? el("div", { className: "shopping-item-meta", text: metaText }) : null
        ]),
        el("span", {
          className: "shopping-item-qty",
          text: formatQuantity(item.total_quantity, item.unit)
        })
      ])
    ]);
  }

  /* ------------------------------------------------------------------------
     View 4: Library
     ------------------------------------------------------------------------ */

  function renderLibraryView() {
    var meals = state.data.meal_library || [];
    var counts = { all: meals.length, breakfast: 0, lunch: 0, dinner: 0, snack: 0 };

    for (var i = 0; i < meals.length; i++) {
      var type = meals[i].meal_type;
      if (counts[type] !== undefined) {
        counts[type]++;
      }
    }

    var filtered = meals.filter(function (meal) {
      return state.libraryFilter === "all" || meal.meal_type === state.libraryFilter;
    });

    var filterBar = el("div", { className: "filter-bar", role: "tablist", "aria-label": "Filter meals by type" });
    for (var f = 0; f < LIBRARY_FILTERS.length; f++) {
      (function (filter) {
        var isActive = state.libraryFilter === filter.key;
        filterBar.appendChild(
          el("button", {
            type: "button",
            role: "tab",
            "aria-selected": isActive ? "true" : "false",
            className: "btn-outline filter-btn" + (isActive ? " is-active" : ""),
            text: filter.label + " (" + (counts[filter.key] || 0) + ")",
            onClick: function () {
              state.libraryFilter = filter.key;
              renderApp();
            }
          })
        );
      })(LIBRARY_FILTERS[f]);
    }

    var frag = document.createDocumentFragment();

    frag.appendChild(
      el("section", { className: "section" }, [
        el("div", { className: "section-inner section-inner--compact" }, [filterBar])
      ])
    );

    var sectionBody = [
      el("div", { className: "section-header" }, [
        el("h2", { className: "section-title", text: "MEAL LIBRARY" }),
        el("span", {
          className: "section-meta",
          text: "Showing " + filtered.length + " of " + meals.length + " meals · per-serving macros"
        })
      ])
    ];

    if (filtered.length === 0) {
      sectionBody.push(
        el("p", { className: "status-note", text: "No meals match this category filter." })
      );
    } else {
      var listWrap = el("div", { className: "row-list" });
      listWrap.appendChild(
        el("div", { className: "row-list-head row-list-head--library", "aria-hidden": "true" }, [
          el("span", { text: "Type" }),
          el("span", { text: "Meal" }),
          el("span", { className: "col-num", text: "kcal" }),
          el("span", { className: "col-num", text: "Prot" }),
          el("span", { className: "col-num", text: "Carb" }),
          el("span", { className: "col-num", text: "Fat" }),
          el("span", { className: "col-num", text: "Fibre" }),
          el("span", { className: "col-center", text: "Remove" })
        ])
      );

      for (var m = 0; m < filtered.length; m++) {
        listWrap.appendChild(renderLibraryMealRow(filtered[m]));
      }
      sectionBody.push(listWrap);
    }

    frag.appendChild(
      el("section", { className: "section" }, [
        el("div", { className: "section-inner" }, sectionBody)
      ])
    );

    return frag;
  }

  function renderLibraryMealRow(meal) {
    var isExpanded = Boolean(state.expandedLibraryIds[meal.id]);
    var isQueued = Boolean(state.removalQueue[meal.id]);
    var subTags = [];

    if (isQueued) {
      subTags.push(
        el("span", { className: "inline-tag inline-tag--warning", text: "Queued for removal" })
      );
    }
    if (meal.batch_friendly) {
      subTags.push(el("span", { className: "inline-tag inline-tag--accent", text: "Batch" }));
    }
    if (meal.prep_time_min !== undefined && meal.prep_time_min !== null) {
      subTags.push(el("span", { text: meal.prep_time_min + " min" }));
    }
    if (meal.season && meal.season !== "all") {
      subTags.push(el("span", { text: capitalise(meal.season) }));
    }
    if (Number(meal.default_servings) !== 1) {
      subTags.push(el("span", { text: "Serves " + formatNumber(meal.default_servings, 1) }));
    }

    var trigger = el(
      "button",
      {
        type: "button",
        className: "meal-row-trigger meal-row-trigger--library",
        "aria-expanded": isExpanded ? "true" : "false",
        onClick: function () {
          state.expandedLibraryIds[meal.id] = !state.expandedLibraryIds[meal.id];
          renderApp();
        }
      },
      [
        el("span", { className: "meal-slot" }, [
          el("span", { className: "row-caret", "aria-hidden": "true", text: isExpanded ? "▾" : "▸" }),
          el("span", { text: meal.meal_type })
        ]),
        el("span", { className: "meal-main" }, [
          el("span", { className: "meal-name", text: meal.name }),
          subTags.length ? el("span", { className: "meal-subline" }, subTags) : null
        ])
      ].concat(renderMacroCells(meal.per_serving_macros))
    );

    var removeCheckbox = el("input", {
      type: "checkbox",
      className: "library-remove-checkbox",
      checked: isQueued,
      "aria-label": "Queue " + meal.name + " for removal",
      onChange: function () {
        if (removeCheckbox.checked) {
          state.removalQueue[meal.id] = true;
        } else {
          delete state.removalQueue[meal.id];
        }
        saveRemovalQueue();
        resetRemovalCopyButton();
        renderRemovalBar();
        renderApp();
      }
    });

    var removeLabel = el(
      "label",
      {
        className: "library-remove-label",
        title: isQueued ? "Remove from deletion queue" : "Queue for removal"
      },
      [
        removeCheckbox,
        el("span", { className: "library-remove-text", "aria-hidden": "true", text: "Remove" })
      ]
    );

    var children = [el("div", { className: "library-row-bar" }, [trigger, removeLabel])];

    if (isExpanded) {
      var metaItems = [
        el("span", null, [
          "Default yield: ",
          el("strong", {
            text:
              formatNumber(meal.default_servings, 1) +
              (Number(meal.default_servings) === 1 ? " serving" : " servings")
          })
        ]),
        el("span", null, [
          "Batch friendly: ",
          el("strong", { text: meal.batch_friendly ? "Yes" : "No" })
        ])
      ];
      if (meal.prep_time_min !== undefined && meal.prep_time_min !== null) {
        metaItems.push(
          el("span", null, ["Prep time: ", el("strong", { text: meal.prep_time_min + " min" })])
        );
      }
      if (Array.isArray(meal.tags) && meal.tags.length > 0) {
        metaItems.push(
          el("span", null, [
            "Tags: ",
            el("strong", { text: meal.tags.map(formatTagLabel).join(", ") })
          ])
        );
      }

      var isMultiServe = Number(meal.default_servings) !== 1;
      var ingHeading = isMultiServe
        ? "Ingredients (" + formatNumber(meal.default_servings, 1) + " servings · macros per 1× serving)"
        : "Ingredients (1 serving)";

      children.push(
        el("div", { className: "meal-detail" }, [
          el("div", { className: "detail-meta-bar" }, metaItems),
          el("div", { className: "detail-grid" }, [
            el("div", null, [
              el("h3", { className: "detail-subheading", text: ingHeading }),
              renderRecipeIngredients(meal.ingredients || [], {
                scale: 1,
                showMacros: true,
                macroPrefix: isMultiServe ? "1× serving: " : ""
              }),
              renderIngredientAttribution()
            ]),
            el("div", null, [
              el("h3", { className: "detail-subheading", text: "Preparation instructions" }),
              renderInstructions(meal.instructions)
            ])
          ])
        ])
      );
    }

    return el(
      "div",
      {
        className:
          "meal-row-item" +
          (isExpanded ? " is-expanded" : "") +
          (isQueued ? " is-queued-removal" : "")
      },
      children
    );
  }

  /* ------------------------------------------------------------------------
     View 5: Help
     ------------------------------------------------------------------------ */

  function resolveHelpWeekPhrase() {
    var selectedDate = state.helpPlanDate;
    var parsed = parseLocalIsoDate(selectedDate);
    if (!parsed) {
      return "next week";
    }
    return parsed.getDay() === 1
      ? "the week starting Monday " + selectedDate
      : "the week starting " + selectedDate;
  }

  function resolveHelpPromptText(templateText) {
    return String(templateText || "").replace(/\{WEEK\}/g, resolveHelpWeekPhrase());
  }

  function updateHelpPromptDates(sectionEl) {
    if (!sectionEl) {
      return;
    }
    var blocks = sectionEl.querySelectorAll("[data-prompt-template]");
    for (var i = 0; i < blocks.length; i++) {
      var template = blocks[i].getAttribute("data-prompt-template");
      blocks[i].textContent = resolveHelpPromptText(template);
    }
  }

  function renderCopyButton(getText, label) {
    var btn = el("button", {
      type: "button",
      className: "btn-outline copy-btn",
      text: "Copy",
      "aria-label": "Copy " + label,
      onClick: function () {
        var textToCopy = typeof getText === "function" ? getText() : getText;
        copyTextToClipboard(textToCopy).then(function (ok) {
          if (btn._copyResetTimer) {
            clearTimeout(btn._copyResetTimer);
          }
          btn.textContent = ok ? "Copied" : "Copy failed";
          btn.classList.toggle("is-active", Boolean(ok));
          btn._copyResetTimer = setTimeout(function () {
            btn.textContent = "Copy";
            btn.classList.remove("is-active");
            btn._copyResetTimer = null;
          }, 1500);
        });
      }
    });
    return btn;
  }

  function renderHelpItem(item) {
    if (item.type === "info") {
      var infoBody = el("div", { className: "help-info-block" });
      for (var p = 0; p < item.paragraphs.length; p++) {
        infoBody.appendChild(
          el("p", { className: "help-info-text", text: item.paragraphs[p] })
        );
      }
      return el("div", { className: "help-item" }, [
        el("div", { className: "help-item-head" }, [
          el("h3", { className: "help-item-title", text: item.title })
        ]),
        infoBody
      ]);
    }

    if (item.type === "reference") {
      var cmdList = el("ul", { className: "cmd-ref-list" });
      for (var i = 0; i < item.commands.length; i++) {
        var entry = item.commands[i];
        cmdList.appendChild(
          el("li", { className: "cmd-ref-row" }, [
            el("code", { className: "cmd-ref-name", text: entry.cmd }),
            el("span", { className: "cmd-ref-desc", text: entry.desc })
          ])
        );
      }
      return el("div", { className: "help-item" }, [
        el("div", { className: "help-item-head" }, [
          el("h3", { className: "help-item-title", text: item.title })
        ]),
        cmdList
      ]);
    }

    var isCommand = item.type === "command";
    var hasWeekToken = item.text.indexOf("{WEEK}") !== -1;
    var renderedText = hasWeekToken ? resolveHelpPromptText(item.text) : item.text;

    return el("div", { className: "help-item" }, [
      el("div", { className: "help-item-head" }, [
        el("h3", { className: "help-item-title", text: item.title }),
        renderCopyButton(
          function () {
            return hasWeekToken ? resolveHelpPromptText(item.text) : item.text;
          },
          item.title
        )
      ]),
      el("pre", {
        className: "prompt-block" + (isCommand ? " prompt-block--cmd" : ""),
        "data-prompt-template": hasWeekToken ? item.text : null,
        text: renderedText
      })
    ]);
  }

  function renderHelpView() {
    var frag = document.createDocumentFragment();

    for (var s = 0; s < HELP_SECTIONS.length; s++) {
      (function (sectionDef) {
        var list = el("div", { className: "help-list" });
        for (var i = 0; i < sectionDef.items.length; i++) {
          list.appendChild(renderHelpItem(sectionDef.items[i]));
        }

        var sectionEl = el("section", { className: "section" });
        var headerRight = null;

        if (sectionDef.hasDatePicker) {
          var dateInput = el("input", {
            type: "date",
            id: "help-plan-date",
            className: "date-input",
            value: state.helpPlanDate || "",
            "aria-label": "Optional specific week start date"
          });

          var clearBtn = el("button", {
            type: "button",
            className: "btn-outline copy-btn",
            text: "Clear",
            hidden: !state.helpPlanDate,
            onClick: function () {
              state.helpPlanDate = "";
              dateInput.value = "";
              clearBtn.hidden = true;
              updateHelpPromptDates(sectionEl);
            }
          });

          var handleDateUpdate = function () {
            if (!dateInput.value) {
              state.helpPlanDate = "";
              clearBtn.hidden = true;
              updateHelpPromptDates(sectionEl);
            } else if (parseLocalIsoDate(dateInput.value)) {
              state.helpPlanDate = dateInput.value;
              clearBtn.hidden = false;
              updateHelpPromptDates(sectionEl);
            }
          };

          dateInput.addEventListener("input", handleDateUpdate);
          dateInput.addEventListener("change", handleDateUpdate);

          headerRight = el("div", { className: "section-controls help-date-control" }, [
            el("label", {
              className: "help-date-label",
              "for": "help-plan-date",
              text: "Specific week"
            }),
            dateInput,
            clearBtn
          ]);
        } else if (sectionDef.meta) {
          headerRight = el("span", { className: "section-meta", text: sectionDef.meta });
        }

        sectionEl.appendChild(
          el("div", { className: "section-inner" }, [
            el("div", {
              className:
                "section-header" + (sectionDef.hasDatePicker ? " section-header--aligned" : "")
            }, [
              el("h2", { className: "section-title", text: sectionDef.title }),
              headerRight
            ]),
            list
          ])
        );

        frag.appendChild(sectionEl);
      })(HELP_SECTIONS[s]);
    }

    return frag;
  }

  /* ------------------------------------------------------------------------
     Root Render & Footer
     ------------------------------------------------------------------------ */

  function renderFooter() {
    var footer = document.getElementById("app-footer");
    var rangeEl = document.getElementById("footer-plan-range");
    var genEl = document.getElementById("footer-generated-at");
    if (!footer || !rangeEl || !genEl) {
      return;
    }
    if (!state.data) {
      footer.hidden = true;
      return;
    }
    var meta = state.data.plan_metadata || {};
    rangeEl.textContent =
      meta.week_start_date && meta.week_end_date
        ? "Plan week: " + meta.week_start_date + " to " + meta.week_end_date
        : "Nutrition Compass";
    genEl.textContent = state.data.generated_at
      ? "Built: " + state.data.generated_at
      : "";
    footer.hidden = false;
  }

  function renderApp() {
    var root = document.getElementById("app");
    if (!root) {
      return;
    }
    root.textContent = "";

    if (state.activeView === "help") {
      root.appendChild(renderHelpView());
      return;
    }

    if (state.loadError || !state.data) {
      root.appendChild(renderEmptyState());
      return;
    }

    if (state.activeView === "week") {
      root.appendChild(renderWeekView());
    } else if (state.activeView === "shopping") {
      root.appendChild(renderShoppingView());
    } else if (state.activeView === "library") {
      root.appendChild(renderLibraryView());
    } else {
      root.appendChild(renderTodayView());
    }
  }

  /* ------------------------------------------------------------------------
     Initialisation
     ------------------------------------------------------------------------ */

  function bindEvents() {
    var themeBtn = document.getElementById("theme-toggle");
    if (themeBtn) {
      themeBtn.addEventListener("click", function () {
        applyTheme(getCurrentTheme() === "light" ? "dark" : "light");
      });
    }

    var brandLink = document.getElementById("brand-link");
    if (brandLink) {
      brandLink.addEventListener("click", function (event) {
        event.preventDefault();
        setActiveView("today");
      });
    }

    var tabs = document.querySelectorAll(".nav-tab");
    for (var i = 0; i < tabs.length; i++) {
      tabs[i].addEventListener("click", function (event) {
        var view = event.currentTarget.getAttribute("data-view");
        setActiveView(view);
      });
    }

    var removalClearBtn = document.getElementById("removal-bar-clear");
    if (removalClearBtn) {
      removalClearBtn.addEventListener("click", function () {
        state.removalQueue = Object.create(null);
        saveRemovalQueue();
        resetRemovalCopyButton();
        renderRemovalBar();
        renderApp();
      });
    }

    var removalCopyBtn = document.getElementById("removal-bar-copy");
    if (removalCopyBtn) {
      removalCopyBtn.addEventListener("click", function () {
        var queuedMeals = getQueuedRemovalMeals();
        if (queuedMeals.length === 0) {
          return;
        }
        var promptText = buildRemovalPrompt(queuedMeals);
        copyTextToClipboard(promptText).then(function (ok) {
          if (removalCopyBtn._copyResetTimer) {
            clearTimeout(removalCopyBtn._copyResetTimer);
          }
          removalCopyBtn.textContent = ok ? "Copied" : "Copy failed";
          removalCopyBtn.classList.toggle("is-active", Boolean(ok));
          removalCopyBtn._copyResetTimer = setTimeout(function () {
            removalCopyBtn.textContent = "Copy prompt";
            removalCopyBtn.classList.remove("is-active");
            removalCopyBtn._copyResetTimer = null;
          }, 1500);
        });
      });
    }

    window.addEventListener("hashchange", function () {
      var hashView = getViewFromHash();
      if (hashView !== state.activeView) {
        setActiveView(hashView, false);
      }
    });
  }

  function init() {
    syncThemeButton();
    state.activeView = getViewFromHash();
    syncNavTabs();
    bindEvents();
    if (state.activeView === "help") {
      renderApp();
    }
    loadDashboardData();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
