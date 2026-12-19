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
function markCurrentGalleryTheme() {
    var current = App.theme.current() || 'none';
    document.querySelectorAll('#theme_packages_cards .app-theme-card').forEach(function (card) {
        card.classList.toggle('is-current', card.classList.contains('app-theme-card--' + current));
    });
}
document.addEventListener('apexthemechange', markCurrentGalleryTheme);

/* Each specimen uses its own document so the package's html-scoped rules apply
   independently of the gallery theme. The Use theme link applies the package. */
function syncGalleryDirection(frame) {
    var root = frame.contentDocument && frame.contentDocument.documentElement;
    if (root) { root.dir = getComputedStyle(frame).direction; }
}

if (window.apex && apex.jQuery) {
    apex.jQuery(document).on('tablemodelviewpagechange', '#theme_packages_cards', markCurrentGalleryTheme);

    apex.jQuery(function () {
        var gallery = document.getElementById('theme_packages_cards');
        if (!gallery) { return; }
        var observer = new MutationObserver(function () {
            gallery.querySelectorAll('.app-gallery-specimen').forEach(syncGalleryDirection);
        });
        var options = { attributes: true, attributeFilter: ['dir'] };
        observer.observe(document.documentElement, options);
        observer.observe(document.body, options);
    });

    apex.jQuery(document).on('tablemodelviewpagechange', '#theme_packages_cards', function (event) {
        var appSheetSelector = 'link[href*="/css/app.bundle.css"], link[href*="/css/app.css"]';
        var stylesheet = document.querySelector(appSheetSelector);
        if (!stylesheet) { return; }

        var appSheetHrefs = new Set(Array.from(document.querySelectorAll(appSheetSelector)).map(function (link) {
            return link.href;
        }));
        var sheets = Array.from(document.querySelectorAll('link[rel="stylesheet"]'))
            .filter(function (link) { return !appSheetHrefs.has(link.href); })
            .map(function (link) { return link.cloneNode(false).outerHTML; }).join('');
        if (!window.APEX_THEME_FACTORY_CONFIG || !Array.isArray(window.APEX_THEME_FACTORY_CONFIG.themes)) { return; }
        var safeThemeName = /^[a-z0-9-]+$/;
        var themes = window.APEX_THEME_FACTORY_CONFIG.themes.filter(function (theme) {
            return theme && typeof theme.name === 'string' && safeThemeName.test(theme.name);
        });

        function localSheet(path) {
            var link = document.createElement('link');
            link.rel = 'stylesheet';
            link.href = new URL(path, stylesheet.href).href;
            return link.outerHTML;
        }

        event.currentTarget.querySelectorAll('.app-theme-card').forEach(function (card) {
            var theme = themes.find(function (item) { return card.classList.contains('app-theme-card--' + item.name); });
            var name = theme ? theme.name : '';
            if (!name && !card.classList.contains('app-theme-card--none')) { return; }
            if (card.querySelector('.app-gallery-specimen')) { return; }
            var frame = document.createElement('iframe');
            frame.className = 'app-gallery-specimen';
            frame.title = (theme ? (theme.title || theme.name) : 'Iris') + ' component preview';
            frame.loading = 'lazy';
            frame.tabIndex = -1;
            frame.inert = true;
            frame.setAttribute('aria-hidden', 'true');
            var resizeObserver = null;
            var mutationObserver = null;
            frame.addEventListener('load', function () {
                if (resizeObserver) { resizeObserver.disconnect(); resizeObserver = null; }
                if (mutationObserver) { mutationObserver.disconnect(); mutationObserver = null; }
                var doc = frame.contentDocument;
                var win = frame.contentWindow;
                if (!doc || !win) { return; }
                var content = doc.querySelector('.sample-content');
                if (!content) { return; }
                syncGalleryDirection(frame);
                function resize() {
                    frame.style.height = Math.ceil(content.getBoundingClientRect().height) + 'px';
                }
                resize();
                if (win.ResizeObserver) {
                    resizeObserver = new win.ResizeObserver(resize);
                    resizeObserver.observe(content, { box: 'border-box' });
                }
                // Track root typography and direction even while an offscreen frame defers painting.
                if (win.MutationObserver) {
                    mutationObserver = new win.MutationObserver(resize);
                    mutationObserver.observe(doc.documentElement, {
                        attributes: true, attributeFilter: ['dir', 'class', 'style']
                    });
                }
            });
            var packageClass = name ? 'app-theme-' + name : '';
            frame.srcdoc = '<!doctype html><html class="' + packageClass + '"><head>' + sheets +
                localSheet('foundation/tokens.css') + (name ? localSheet('themes/' + name + '/theme.css') : '') +
                localSheet('pages/gallery-specimen.css') + '</head><body class="apex-theme-iris">' +
                '<div class="sample-content"><div class="t-Report"><table class="t-Report-report"><thead><tr>' +
                '<th class="t-Report-colHead">Project</th><th class="t-Report-colHead">Status</th></tr></thead>' +
                '<tbody><tr><td class="t-Report-cell">Website</td><td class="t-Report-cell">Active</td></tr></tbody></table></div>' +
                '<div class="sample-controls"><input class="apex-item-text" aria-label="Project" value="Website" readonly>' +
                '<button type="button" class="t-Button t-Button--hot">Save</button></div></div></body></html>';
            var cardBody = card.querySelector('.a-CardView-body');
            if (cardBody) { cardBody.appendChild(frame); }
        });
    });
}
