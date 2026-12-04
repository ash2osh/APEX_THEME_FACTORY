/* APEX Theme Factory — application JavaScript entry point (#APP_FILES#js/app.js).
   Alpine.js is loaded once (application-level file URL); components register on 'alpine:init'.
   Never call Alpine.start() again after region refresh (spec §33). */
window.App = window.App || {};
window.App.apex = window.App.apex || {};

/* Theme packages: delegate to ApexThemeFactory (theme-factory-runtime.js).
   App.theme is retained for compatibility with navigation list entries (lists.apx) and page 405. */
window.App.theme = {
    current: function () {
        if (window.ApexThemeFactory) {
            var cur = window.ApexThemeFactory.current();
            return cur === "iris" ? null : cur;
        }
        var m = /(?:^| )app-theme-([a-z0-9-]+)/.exec(document.documentElement.className);
        return m ? m[1] : null;
    },
    appDefault: function () {
        return document.documentElement.dataset.appThemeDefault || null;
    },
    use: function (name) {
        var target = name === "none" ? "iris" : name;
        if (window.ApexThemeFactory) {
            return window.ApexThemeFactory.use(target);
        }
        return false;
    }
};

/* Themes gallery (page 405, Cards region #theme_packages_cards): the cards carry app-theme-card--<name>;
   mark the active one so its "Current" badge shows (static-files/css/pages/themes.css). Cards render after
   page load and again on every data page / refresh, so hook the widget's page-change event (it bubbles). */
apex.jQuery(document).on('tablemodelviewpagechange', '#theme_packages_cards', function (event) {
    var current = App.theme.current() || 'none';
    event.currentTarget.querySelectorAll('.app-theme-card--' + current).forEach(function (card) {
        card.classList.add('is-current');
    });
});

/* Each specimen uses its own document so the package's html-scoped rules apply
   independently of the gallery theme. Only the real Preview link is interactive. */
apex.jQuery(document).on('tablemodelviewpagechange', '#theme_packages_cards', function (event) {
    var stylesheet = document.querySelector('link[href*="/css/app.css"]');
    if (!stylesheet) { return; }

    var sheets = Array.from(document.querySelectorAll('link[rel="stylesheet"]'))
        .filter(function (link) { return link.href !== stylesheet.href; })
        .map(function (link) { return link.cloneNode(false).outerHTML; }).join('');
    var names = window.APEX_THEME_FACTORY_CONFIG.themes.map(function (theme) { return theme.name; });

    function localSheet(path) {
        var link = document.createElement('link');
        link.rel = 'stylesheet';
        link.href = new URL(path, stylesheet.href).href;
        return link.outerHTML;
    }

    event.currentTarget.querySelectorAll('.app-theme-card').forEach(function (card) {
        var name = names.find(function (id) { return card.classList.contains('app-theme-card--' + id); });
        if (!name && !card.classList.contains('app-theme-card--none')) { return; }
        if (card.querySelector('.app-gallery-specimen')) { return; }
        var frame = document.createElement('iframe');
        frame.className = 'app-gallery-specimen';
        frame.title = 'Component preview';
        frame.loading = 'lazy';
        frame.tabIndex = -1;
        frame.inert = true;
        frame.setAttribute('aria-hidden', 'true');
        var packageClass = name ? 'app-theme-' + name : '';
        frame.srcdoc = '<!doctype html><html class="' + packageClass + '"><head>' + sheets +
            localSheet('foundation/tokens.css') + (name ? localSheet('themes/' + name + '/theme.css') : '') +
            localSheet('pages/gallery-specimen.css') + '</head><body class="apex-theme-iris">' +
            '<div class="t-Report"><table class="t-Report-report"><thead><tr>' +
            '<th class="t-Report-colHead">Project</th><th class="t-Report-colHead">Status</th></tr></thead>' +
            '<tbody><tr><td class="t-Report-cell">Website</td><td class="t-Report-cell">Active</td></tr></tbody></table></div>' +
            '<div class="sample-controls"><input class="apex-item-text" aria-label="Project" value="Website" readonly>' +
            '<button type="button" class="t-Button t-Button--hot">Save</button></div></body></html>';
        card.querySelector('.a-CardView-body').appendChild(frame);
    });
});
