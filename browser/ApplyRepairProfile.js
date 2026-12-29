((profile) => {
    const slot = Symbol.for('kasa.labelProfile');
    if (typeof window[slot] === 'function') window[slot]();
    if (!profile || location.origin + location.pathname !== profile.Page) return 0;
    const changed = new Map();
    const selector = 'button, a[href], select, textarea, input, summary, '
        + '[role="button"], [role="link"], [role="checkbox"], [role="switch"], [role="menuitem"], '
        + '[role="combobox"], [role="tab"], [role="slider"]';
    const authorChanged = new WeakSet();
    let scheduled = false;
    let active = true;

    function restore(element, record) {
        if (element.getAttribute('aria-label') !== record.label) return;
        if (record.original === null) element.removeAttribute('aria-label');
        else element.setAttribute('aria-label', record.original);
    }

    function eligible(element, rule) {
        const tokens = (element.getAttribute('autocomplete') || '').toLowerCase().trim().split(/\s+/);
        return element.isConnected && element.id === rule.Id && element.tagName === rule.Tag
            && (element.getAttribute('type') || '').toLowerCase() === rule.Type && element.matches(selector)
            && !element.matches('[aria-labelledby], input[type=password], input[type=hidden]')
            && !element.closest('[hidden], [inert], [aria-hidden="true"], [contenteditable]:not([contenteditable="false"])')
            && !tokens.some(token => token === 'one-time-code' || token === 'current-password'
                || token === 'new-password' || token.startsWith('cc-'))
            && document.querySelectorAll('#' + CSS.escape(rule.Id)).length === 1;
    }

    function apply() {
        scheduled = false;
        if (!active) return;
        if (location.origin + location.pathname !== profile.Page) {
            window[slot]?.();
            return;
        }
        for (const [element, record] of changed) {
            if (element.getAttribute('aria-label') !== record.label) {
                // Do not repeatedly override a fresh author-supplied label on an existing element.
                authorChanged.add(element);
                changed.delete(element);
            } else if (!eligible(element, record.rule)) {
                restore(element, record);
                changed.delete(element);
            }
        }
        for (const rule of profile.Rules) {
            const matches = document.querySelectorAll('#' + CSS.escape(rule.Id));
            if (matches.length !== 1) continue;
            const element = matches[0];
            if (changed.has(element) || authorChanged.has(element) || !eligible(element, rule)) continue;
            changed.set(element, {original:element.getAttribute('aria-label'), label:rule.Label, rule});
            element.setAttribute('aria-label', rule.Label);
        }
    }

    const observer = new MutationObserver(records => {
        if (scheduled || records.every(record => record.type === 'attributes'
                && record.attributeName === 'aria-label'
                && changed.get(record.target)?.label === record.target.getAttribute('aria-label'))) return;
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
    observer.observe(document.documentElement, {childList:true, subtree:true, attributes:true,
        attributeFilter:['aria-label', 'aria-labelledby', 'type', 'autocomplete', 'contenteditable',
            'hidden', 'inert', 'aria-hidden', 'id', 'role', 'href']});
    return changed.size;
})(KASA_PROFILE_DATA)
