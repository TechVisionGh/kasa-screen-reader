((key, formOnly) => {
    const isProtected = element => element.matches('input[type="password"], [autocomplete="one-time-code"], '
        + '[autocomplete^="cc-"], [contenteditable]:not([contenteditable="false"])');
    const selector = 'button, a[href], select, textarea, input:not([type="hidden"]), summary, '
        + '[role="button"], [role="link"], [role="checkbox"], [role="switch"], [role="menuitem"], '
        + '[role="combobox"], [role="tab"], [role="slider"], [role="textbox"], [role="radio"], [role="spinbutton"]';
    const available = element => element.isConnected && !isProtected(element)
        && !element.matches(':disabled, [aria-disabled="true"]')
        && !element.closest('[hidden], [inert], [aria-hidden="true"]')
        && element.getClientRects().length > 0
        && element.ownerDocument.defaultView.getComputedStyle(element).visibility === 'visible';
    const clean = (text, max) => (text || '').replace(/\s+/g, ' ').trim().slice(0, max);
    const controls = [];
    const notes = new Set();
    const steps = new Set();
    const results = [];
    const seen = new Set();

    function label(element) {
        const doc = element.ownerDocument;
        const ids = (element.getAttribute('aria-labelledby') || '').trim().split(/\s+/);
        const reference = clean(ids.map(id => doc.getElementById(id)?.textContent).filter(Boolean).join(' '), 90);
        const explicitLabel = clean(element.getAttribute('aria-label'), 90);
        const nativeLabel = clean(Array.from(element.labels || []).map(label => label.textContent).join(' '), 90);
        const title = clean(element.getAttribute('title'), 90);
        const image = clean(element.querySelector('img[alt]')?.getAttribute('alt'), 90);
        const text = element.matches('button, a, summary, [role="button"], [role="link"], [role="tab"], [role="menuitem"]')
            ? clean(element.innerText, 90) : '';
        return reference || explicitLabel || nativeLabel || text || image || title;
    }

    function uploadTarget(element) {
        if (element.matches('input[type="file"]')) return element;
        if (!element.matches('button, [role="button"]')) return null;
        const ids = (element.getAttribute('aria-controls') || '').trim().split(/\s+/).slice(0, 5);
        return ids.map(id => element.ownerDocument.getElementById(id))
            .find(target => target?.matches('input[type="file"]:not(:disabled)')) || null;
    }

    function fieldInfo(element) {
        const upload = uploadTarget(element);
        const field = upload || element.matches('textarea, select, input:not([type="button"]):not([type="submit"]):not([type="reset"]):not([type="image"]), '
            + '[role="textbox"], [role="combobox"], [role="checkbox"], [role="radio"], [role="switch"], [role="spinbutton"]');
        if (!field) return {Field:false, Required:false, Issue:'', Guidance:'', DateEditable:false};
        const target = upload || element;
        const required = target.required === true || element.getAttribute('aria-required') === 'true';
        const ariaInvalid = (element.getAttribute('aria-invalid') || '').toLowerCase();
        const invalid = (ariaInvalid && ariaInvalid !== 'false')
            || (target.willValidate === true && target.validity?.valid === false);
        let issue = '';
        if (invalid) {
            // Read only the site's explicit error reference or the browser's validation message.
            const doc = element.ownerDocument;
            const ids = (element.getAttribute('aria-errormessage') || '').trim().split(/\s+/);
            issue = clean(ids.slice(0, 4).map(id => doc.getElementById(id)?.textContent).filter(Boolean).join(' '), 120)
                || clean(target.validationMessage, 120) || 'Marked invalid by the website';
        }
        let guidance = '';
        if (upload) {
            const types = clean(upload.getAttribute('accept'), 70);
            guidance = 'File upload. ' + (upload.multiple ? 'Multiple files allowed. ' : '')
                + (types ? 'Accepted types ' + types + '. ' : '')
                + 'Move focus, then use the website file picker.';
        }
        return {Field:true, Required:required, Issue:issue, Guidance:guidance,
            DateEditable:element.matches('input[type="date"]:not([readonly])')};
    }

    function describe(element) {
        const role = clean(element.getAttribute('role'), 24)
            || ({A:'link', SELECT:'list', TEXTAREA:'text field', INPUT:'form field', SUMMARY:'disclosure'}[element.tagName])
            || 'button';
        const region = element.closest('section, article, fieldset, [role="dialog"]');
        const context = region ? clean(region.querySelector('legend,h1,h2,h3,h4,h5,h6')?.textContent, 60) : '';
        const id = element.id;
        const repair = element.ownerDocument === document && location.protocol === 'https:'
            && /^[A-Za-z_][A-Za-z0-9_.:-]{0,99}$/.test(id || '') && !element.hasAttribute('aria-labelledby')
            && document.querySelectorAll('#' + CSS.escape(id)).length === 1;
        return {Role:role, Name:label(element), Context:context, Id:repair ? id : '', Tag:element.tagName,
            Type:(element.getAttribute('type') || '').toLowerCase(), ...fieldInfo(element)};
    }

    function inventory(root, depth = 0) {
        if (!root || depth > 5 || seen.has(root)) return;
        seen.add(root);
        if (formOnly) {
            for (const element of root.querySelectorAll('[aria-current="step"]')) {
                if (steps.size >= 3) break;
                const words = clean(element.getAttribute('aria-label') || element.innerText, 90);
                if (available(element) && words) steps.add(words);
            }
            for (const element of root.querySelectorAll('form [role="alert"], [role="form"] [role="alert"], [data-error-summary][role="alert"]')) {
                if (notes.size >= 8) break;
                const words = clean(element.innerText, 160);
                if (available(element) && words) notes.add(words);
            }
        }
        for (const element of root.querySelectorAll(selector)) {
            if (results.length === 150) return;
            if (!available(element)) continue;
            const info = describe(element);
            if (formOnly && !info.Field) continue;
            results.push(info);
            controls.push(element);
        }
        for (const frame of root.querySelectorAll('iframe')) {
            if (results.length === 150) return;
            if (available(frame)) inventory(frame.contentDocument, depth + 1);
        }
    }

    inventory(document);
    Object.defineProperty(window, key, {configurable:true, value:(index, inspectOnly, date) => {
        delete window[key];
        const element = controls[index];
        if (!element || !available(element) || !element.matches(selector)) return false;
        const before = results[index];
        const now = describe(element);
        if (now.Role !== before.Role || now.Name !== before.Name || now.Context !== before.Context
                || now.Id !== before.Id || now.Tag !== before.Tag || now.Type !== before.Type) return false;
        if (date !== undefined) {
            if (!now.DateEditable || !/^\d{4}-\d{2}-\d{2}$/.test(date)) return false;
            const view = element.ownerDocument.defaultView;
            const setter = Object.getOwnPropertyDescriptor(view.HTMLInputElement.prototype, 'value').set;
            const old = element.value;
            setter.call(element, date);
            if (element.value !== date || !element.validity.valid) {
                const error = element.validationMessage || 'The website does not accept that date.';
                setter.call(element, old);
                return clean(error, 160);
            }
            element.dispatchEvent(new view.Event('input', {bubbles:true, composed:true}));
            element.dispatchEvent(new view.Event('change', {bubbles:true}));
            return true;
        }
        if (inspectOnly) return Boolean(now.Id);
        element.focus();
        return element.ownerDocument.activeElement === element;
    }});
    return formOnly ? {Entries:results, Steps:Array.from(steps), Notes:Array.from(notes)} : results;
})(KASA_INSPECTION_KEY, KASA_FORM_MODE)
