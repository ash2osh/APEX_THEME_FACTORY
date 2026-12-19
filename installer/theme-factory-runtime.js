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
  var themes = Array.isArray(config.themes) ? config.themes : [];
  var allowed = ["iris"].concat(themes.map(function (t) { return t.name; }));

  /* User-visible text comes from APEX Text Messages marked "Used in JavaScript" (see docs/GET_STARTED.md,
     "Translating the switcher"). Without a message the English fallback is used. */
  function msg(messageKey, fallback) {
    try {
      if (apex && apex.lang && apex.lang.getMessage) {
        var text = apex.lang.getMessage(messageKey);
        if (text && text !== messageKey) { return text; }
      }
    } catch (e) {}
    return fallback;
  }

  /* Optional server-side preference (config.serverPreference, set in applications/ut/theme-factory.json): the choice
     is also kept per user in the hidden Page 0 item config.serverItem, whose Storage is "Per User (Persistent)".
     Submitting the item with any Ajax request makes APEX store it as a user preference; the process named here does
     not need to exist. The item is only rendered for signed-in users, so nothing is saved for the public user.
     The app default is saved as "default". Returns the request, or null when there is nothing to save. */
  function savePreference(selected) {
    if (config.serverPreference !== true || !config.serverItem || !apex || !apex.server || !apex.item
        || !document.getElementById(config.serverItem)) {
      return null;
    }
    apex.item(config.serverItem).setValue(selected === config.defaultTheme ? "default" : selected);
    return apex.server.process("THEME_FACTORY_SAVE_PREFERENCE",
      { pageItems: [config.serverItem] }, { dataType: "text" });
  }

  function clearThemeHash() {
    if (/(?:^#|&)theme=/.test(window.location.hash)) {
      try {
        var rest = window.location.hash.slice(1).split("&").filter(function (part) {
          return part && part.indexOf("theme=") !== 0;
        });
        var nextHash = rest.length ? "#" + rest.join("&") : "";
        window.history.replaceState(null, "", window.location.pathname + window.location.search + nextHash);
      } catch (e) {}
    }
  }

  function notifyNotSaved() {
    var message = msg("THEME_FACTORY.APPLIED_NOT_SAVED", "Theme applied to this page. Your browser could not save the choice.");
    if (apex && apex.message && apex.message.alert) {
      apex.message.alert(message);
    } else {
      window.alert(message);
    }
  }

  function reloadPage() {
    window.location.reload();
  }

  window.ApexThemeFactory = Object.freeze({
    current: function () {
      return document.documentElement.dataset.appThemeCurrent || config.defaultTheme;
    },
    choices: function () {
      var list = themes.map(function (theme) {
        return { label: theme.title, value: theme.name };
      });
      return list.concat([{ label: msg("THEME_FACTORY.IRIS", "Iris"), value: "iris" }]);
    },
    use: function (name) {
      if (!config.switcherEnabled) {
        return false;
      }
      var selected = name === "default" ? config.defaultTheme : (name === "none" ? "iris" : name);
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
        clearThemeHash();
        var savedOnServer = savePreference(selected);
        if (savedOnServer && typeof savedOnServer.then === "function") {
          savedOnServer.then(function () {}, notifyNotSaved);
        } else {
          notifyNotSaved();
        }
        return true;
      }
      clearThemeHash();
      if (apex && apex.page && apex.page.isChanged && apex.page.isChanged()) {
        var rootEl = document.documentElement;
        allowed.forEach(function (theme) { rootEl.classList.remove("app-theme-" + theme); });
        if (selected !== "iris") { rootEl.classList.add("app-theme-" + selected); }
        rootEl.dataset.appThemeCurrent = selected;
        document.dispatchEvent(new CustomEvent("apexthemechange"));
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

  /* A #theme= link chose a theme in the page 0 bootstrap: save it for the signed-in user too, without a reload */
  if (config.serverPreference === true && config.hashTheme) {
    var autoSave = savePreference(config.hashTheme === "default" ? config.defaultTheme : config.hashTheme);
    if (autoSave && typeof autoSave.then === "function") {
      autoSave.then(function () {}, function () {});
    }
  }

  if (apex && apex.jQuery) {
    apex.jQuery(window)
      .off("theme42ready.apexThemeFactory")
      .on("theme42ready.apexThemeFactory", function () {
        if (document.body && !document.body.classList.contains("apex-theme-iris")
            && window.console && window.console.warn) {
          window.console.warn(
            "APEX Theme Factory: current Universal Theme style is not Iris (body is missing .apex-theme-iris). " +
            "Theme Factory CSS overrides will not apply until the user/app theme style is reset to Iris."
          );
        }
        var $ = apex.jQuery;
        var button = $(".t-NavigationBar-item.theme-factory-managed-switcher [data-menu], .t-NavigationBar-item.app-theme-switcher [data-menu]").first();
        var menuId = button.length ? button.attr("data-menu") : "";
        var menu = menuId ? $(document.getElementById(menuId)) : $();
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
