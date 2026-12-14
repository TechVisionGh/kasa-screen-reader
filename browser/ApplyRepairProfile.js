((profile) => {
    const slot = Symbol.for('kasa.labelProfile');
    if (typeof window[slot] === 'function') window[slot]();
    if (!profile || location.origin + location.pathname !== profile.Page) return 0;
    const changed = new Map();
    const selector = 'button, a[href], select, textarea, input, summary, '
        + '[role="button"], [role="link"], [role="checkbox"], [role="switch"], [role="menuitem"], '
        + '[role="combobox"], [role="tab"], [role="slider"]';
    let scheduled = false;
    let active = true;

    function restore(element, record) {
        if (element.getAttribute('aria-label') !== record.label) return;
        if (record.original === null) element.removeAttribute('aria-label');
        else element.setAttribute('aria-label', record.original);
    }

    function apply() {
        scheduled = false;
        if (!active) return;
        if (location.origin + location.pathname !== profile.Page) {
            window[slot]?.();
            return;
        }
        for (const [element, record] of changed) {
            if (!element.isConnected) {
                restore(element, record);
                changed.delete(element);
            }
        }
        for (const rule of profile.Rules) {
            const matches = document.querySelectorAll('#' + CSS.escape(rule.Id));
            if (matches.length !== 1) continue;
            const element = matches[0];
            if (changed.has(element) || element.tagName !== rule.Tag
                    || (element.getAttribute('type') || '').toLowerCase() !== rule.Type
                    || !element.matches(selector)
                    || element.matches('[aria-labelledby], input[type=password], input[type=hidden], '
                        + '[autocomplete="one-time-code"], [autocomplete^="cc-"], [contenteditable]')
                    || element.closest('[hidden], [inert], [aria-hidden="true"]')) continue;
            changed.set(element, {original:element.getAttribute('aria-label'), label:rule.Label});
            element.setAttribute('aria-label', rule.Label);
        }
    }

    const observer = new MutationObserver(() => {
        if (scheduled) return;
        scheduled = true;
        setTimeout(apply, 120);
    });
    window[slot] = () => {
        active = false;
        observer.disconnect();
        for (const [element, record] of changed) restore(element, record);
        changed.clear();
        delete window[slot];
    };
    apply();
    observer.observe(document.documentElement, {childList:true, subtree:true});
    return changed.size;
})(KASA_PROFILE_DATA)
