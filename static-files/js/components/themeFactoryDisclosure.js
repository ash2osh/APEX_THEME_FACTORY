(function () {
    'use strict';
    document.addEventListener('alpine:init', function () {
        Alpine.data('themeFactoryDisclosure', function (itemName) {
            return {
                open: false,
                init: function () {
                    if (!itemName || !window.apex || !apex.item || !document.getElementById(itemName)) { return; }
                    this.open = apex.item(itemName).getValue() === 'Y';
                    this.$watch('open', function (value) {
                        if (!document.getElementById(itemName)) { return; }
                        apex.item(itemName).setValue(value ? 'Y' : 'N');
                    });
                },
                toggle: function () { this.open = !this.open; }
            };
        });
    }, { once: true });
}());
