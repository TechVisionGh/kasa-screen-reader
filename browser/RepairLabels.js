// Recover author-supplied names on icon controls without changing their behavior.
(() => {
    if (!/^https?:$/.test(location.protocol)) return;

    const selector = 'button, a[href], select, textarea, input:not([type="hidden"]):not([type="password"]), '
        + '[role="button"], [role="link"], [role="checkbox"], [role="switch"], [role="menuitem"], '
        + '[role="combobox"], [role="tab"], [role="dialog"]';
    const candidates = `:is(${selector}):is([title], [data-tooltip], [data-tooltip-content], :has(img[alt], svg > title))`;
    const repaired = new Map();
    let enabled = INITIAL_REPAIR_STATE;
    let timer = 0;
    let lastScan = -Infinity;
    let observer;
    const clean = value => (value || '').replace(/\s+/g, ' ').trim();

    function protectedControl(control) {
        const tokens = (control.getAttribute('autocomplete') || '').toLowerCase().trim().split(/\s+/);
        return control.matches('input[type="password"], input[type="hidden"]')
            || Boolean(control.closest('[contenteditable]:not([contenteditable="false"])'))
            || tokens.some(token => token === 'one-time-code' || token === 'current-password'
                || token === 'new-password' || token.startsWith('cc-'));
    }

    function suggestedName(control) {
        if (protectedControl(control)) return '';
        // Standard naming wins, including references the page intends to populate later.
        if (control.hasAttribute('aria-labelledby') || control.querySelector('[aria-label], [aria-labelledby]')
                || control.labels?.length || hasText(control)) return '';
        if (control.matches('input[type="submit"], input[type="reset"], input[type="button"]')) return '';
        if (control.closest('[hidden],[inert],[aria-hidden="true"]')) return '';
        const sources = [
            control.getAttribute('title'),
            control.querySelector('img[alt]:not([aria-hidden="true"])')?.getAttribute('alt'),
            control.querySelector('svg:not([aria-hidden="true"]) > title')?.textContent,
            control.getAttribute('data-tooltip'),
            control.getAttribute('data-tooltip-content')
        ];
        const name = sources.map(clean).find(Boolean);
        return name && name.length <= 100 ? name : '';
    }

    function hasText(control) {
        // Ignore SVG titles here, and avoid layout or cloning a potentially large subtree.
        const walker = document.createTreeWalker(control, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
            acceptNode(node) {
                if (node.nodeType === Node.TEXT_NODE) return NodeFilter.FILTER_ACCEPT;
                return node.matches('svg, [hidden], [aria-hidden="true"], script, style')
                    ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT;
            }
        });
        let remaining = 80;
        for (let node = walker.nextNode(); node; node = walker.nextNode()) {
            if (--remaining === 0 || (node.nodeType === Node.TEXT_NODE && clean(node.nodeValue))) return true;
        }
        return false;
    }

    function restore(control, previous) {
        if (control.getAttribute('aria-label') !== previous.label) return;
        if (previous.original === null) control.removeAttribute('aria-label');
        else control.setAttribute('aria-label', previous.original);
    }

    function revalidate(control) {
        const previous = repaired.get(control);
        if (previous && (!control.isConnected || !control.matches(selector)
                || control.getAttribute('aria-label') !== previous.label
                || suggestedName(control) !== previous.label)) {
            restore(control, previous);
            repaired.delete(control);
        }
    }

    function repairOne(control, prioritizedFocus = false) {
        if (!enabled || !control?.isConnected || !control.matches(selector)) return;
        revalidate(control);
        const existing = repaired.get(control);
        if (existing) {
            // Keep recently visited controls at the end of the bounded pool.
            if (prioritizedFocus) {
                repaired.delete(control);
                repaired.set(control, existing);
            }
            return;
        }
        const original = control.getAttribute('aria-label');
        if (clean(original)) return;
        const label = suggestedName(control);
        if (!label) return;
        if (repaired.size >= 250) {
            if (!prioritizedFocus) return;
            // A full background-repair pool must not block the control the
            // user actually focused. Retire one older Kasa label without
            // modifying a website-provided name or any focus/activation state.
            const victim = [...repaired.keys()].find(other =>
                other !== control && !other.contains(control) && !control.contains(other));
            if (!victim) return;
            restore(victim, repaired.get(victim));
            repaired.delete(victim);
        }
        control.setAttribute('aria-label', label);
        repaired.set(control, {label, original});
    }

    function scan() {
        timer = 0;
        if (!enabled) return;
        lastScan = performance.now();
        for (const control of repaired.keys()) revalidate(control);
        // A focused control can gain or change its tooltip without another
        // focus event. Recover its name before background candidates take
        // the available slot, even on a page with more than 250 controls.
        repairFocusTarget(document.activeElement);
        // Bound work spent examining controls on unusually large pages. A newly focused
        // control is independently considered, even if it lies beyond this initial scan.
        let budget = 1200;
        for (const control of document.querySelectorAll(candidates)) {
            if (repaired.size >= 250 || budget-- <= 0) break;
            if (!repaired.has(control)) repairOne(control);
        }
    }

    function repairFocusTarget(target) {
        if (!enabled || !(target instanceof Element)) return;
        const control = target.closest(selector);
        if (control) repairOne(control, true);
        else if (repaired.has(target)) revalidate(target);
    }

    function onFocus(event) {
        repairFocusTarget(event.target);
    }

    function schedule() {
        if (!enabled || timer) return;
        // Coalesce mutation storms and limit expensive whole-page scans, especially in background tabs.
        const interval = document.hidden ? 1500 : 400;
        timer = setTimeout(scan, Math.max(120, interval - (performance.now() - lastScan)));
    }

    function start() {
        if (!document.documentElement) return;
        if (enabled) {
            observer ??= new MutationObserver(records => {
                // Kasa's own label writes do not justify a second full document scan.
                if (records.some(record => record.type !== 'attributes' || record.attributeName !== 'aria-label'
                    || repaired.get(record.target)?.label !== record.target.getAttribute('aria-label'))) schedule();
            });
            observer.observe(document.documentElement, {
                childList: true, subtree: true, characterData: true, attributes: true,
                attributeFilter: ['aria-label', 'aria-labelledby', 'aria-hidden', 'title',
                    'alt', 'data-tooltip', 'data-tooltip-content', 'hidden', 'inert', 'href', 'role',
                    'type', 'autocomplete', 'contenteditable', 'id', 'for']
            });
            document.addEventListener('focusin', onFocus, true);
            schedule();
        } else {
            observer?.disconnect();
            document.removeEventListener('focusin', onFocus, true);
            if (timer) { clearTimeout(timer); timer = 0; }
            for (const [control, previous] of repaired) restore(control, previous);
            repaired.clear();
        }
    }

    function setEnabled(value) {
        enabled = value;
        start();
        for (let i = 0; i < window.frames.length; i++) {
            window.frames[i].postMessage({kasaFrameLabelRepair: enabled}, '*');
        }
    }
    addEventListener('message', event => {
        if (window.parent !== window && event.source === window.parent
                && typeof event.data?.kasaFrameLabelRepair === 'boolean')
            setEnabled(event.data.kasaFrameLabelRepair);
        if (event.data?.kasaFrameLabelReady === true) {
            for (let i = 0; i < window.frames.length; i++) {
                if (window.frames[i] === event.source)
                    event.source.postMessage({kasaFrameLabelRepair: enabled}, '*');
            }
        }
    });
    addEventListener('kasa-label-repair', event => {
        if (window.top === window) setEnabled(event.detail === true);
    });
    document.addEventListener('visibilitychange', () => {
        if (!document.hidden && enabled) {
            if (timer) { clearTimeout(timer); timer = 0; }
            schedule();
        }
    });
    if (window.parent !== window) window.parent.postMessage({kasaFrameLabelReady: true}, '*');
    if (document.readyState === 'loading') addEventListener('DOMContentLoaded', start, {once: true});
    else start();
})();
