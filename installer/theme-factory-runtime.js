/* Oracle APEX Theme Factory - Runtime Switcher and Persistence
   Bound to Universal Theme 42 (Iris). Namespaced per application. */
(function (window, document, apex) {
  "use strict";

  var config = window.APEX_THEME_FACTORY_CONFIG || {
    appId: 0,
    defaultTheme: "iris",
    switcherEnabled: false,
    themes: []
  };

  var key = "apex.themeFactory." + config.appId;
  var allowed = ["iris"].concat(config.themes.map(function (t) { return t.name; }));

  /* User-visible text comes from APEX Text Messages marked "Used in JavaScript" (see docs/GET_STARTED.md,
     "Translating the switcher"). Without a message the English fallback is used. */
  function msg(key, fallback) {
    try {
      if (apex && apex.lang && apex.lang.getMessage) {
        var text = apex.lang.getMessage(key);
        if (text && text !== key) { return text; }
      }
    } catch (e) {}
    return fallback;
  }

  /* Optional server-side preference (config.serverPreference, set in applications/ut/theme-factory.json): the choice
     is also saved per user through the THEME_FACTORY_SAVE_PREFERENCE application process. The default is sent as an
     empty value so the server forgets the choice, like the browser does. Returns the request, or null when off. */
  function savePreference(selected) {
    if (config.serverPreference !== true || !apex || !apex.server) {
      return null;
    }
    return apex.server.process("THEME_FACTORY_SAVE_PREFERENCE",
      { x01: selected === config.defaultTheme ? "" : selected }, { dataType: "text" });
  }

  function reloadPage() {
    window.location.reload();
  }

  window.ApexThemeFactory = Object.freeze({
    current: function () {
      return document.documentElement.dataset.appThemeCurrent || config.defaultTheme;
    },
    choices: function () {
      var list = config.themes.map(function (theme) {
        return { label: theme.title, value: theme.name };
      });
      return list.concat([{ label: msg("THEME_FACTORY.IRIS", "Iris"), value: "iris" }]);
    },
    use: function (name) {
      if (!config.switcherEnabled) {
        return false;
      }
      var selected = name === "default" ? config.defaultTheme : name;
      if (allowed.indexOf(selected) === -1) {
        return false;
      }
      try {
        if (selected === config.defaultTheme) {
          window.localStorage.removeItem(key);
        } else {
          window.localStorage.setItem(key, selected);
        }
      } catch (e) {
        var root = document.documentElement;
        allowed.forEach(function (theme) { root.classList.remove("app-theme-" + theme); });
        if (selected !== "iris") { root.classList.add("app-theme-" + selected); }
        root.dataset.appThemeCurrent = selected;
        document.dispatchEvent(new CustomEvent("apexthemechange"));
        savePreference(selected);
        var message = msg("THEME_FACTORY.APPLIED_NOT_SAVED", "Theme applied to this page. Your browser could not save the choice.");
        if (apex && apex.message && apex.message.alert) {
          apex.message.alert(message);
        } else {
          window.alert(message);
        }
        return true;
      }
      if (/(?:^#|&)theme=/.test(window.location.hash)) {
        try {
          window.history.replaceState(null, "", window.location.pathname + window.location.search);
        } catch (e) {}
      }
      var saving = savePreference(selected);
      if (saving) {
        /* reload only after the server has answered, so the save is not cut short by the navigation */
        saving.then(reloadPage, reloadPage);
        return true;
      }
      window.location.reload();
      return true;
    }
  });

  if (apex && apex.jQuery) {
    apex.jQuery(window)
      .off("theme42ready.apexThemeFactory")
      .on("theme42ready.apexThemeFactory", function () {
        var $ = apex.jQuery;
        var button = $(".t-NavigationBar-item.theme-factory-managed-switcher [data-menu], .t-NavigationBar-item.app-theme-switcher [data-menu]").first();
        var menu = button.length ? $("#" + button.attr("data-menu")) : $();
        if (!menu.length) {
          return;
        }
        try {
          var items = [{
            type: "radioGroup",
            get: window.ApexThemeFactory.current,
            set: window.ApexThemeFactory.use,
            choices: window.ApexThemeFactory.choices()
          }];
          var patterns = window.ApexThemePatterns;
          if (patterns && patterns.getPreference) {
            items.push({ type: "separator" }, {
              type: "subMenu",
              label: msg("THEME_FACTORY.BACKGROUND_PATTERN", "Background pattern"),
              menu: { items: [{
                type: "radioGroup",
                get: patterns.getPreference,
                set: function (choice) {
                  patterns.setEnabled(choice === "default" ? null : choice === "on");
                },
                choices: [
                  { label: msg("THEME_FACTORY.APP_DEFAULT", "App default"), value: "default" },
                  { label: msg("THEME_FACTORY.ON", "On"), value: "on" },
                  { label: msg("THEME_FACTORY.OFF", "Off"), value: "off" }
                ]
              }] }
            });
          }
          menu.menu("option", "items", items);
        } catch (e) {
          /* menu widget not created on this page (e.g. a dialog); the plain list entries still work */
        }
      });
  }
}(window, document, window.apex));
