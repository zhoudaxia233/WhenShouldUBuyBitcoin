(() => {
    const modal = document.getElementById('accountSettings');
    if (!modal) return;
    // Keep the dialog outside the sidebar and any page stacking context.
    document.body.append(modal);
    const form = modal.querySelector('form');
    const select = form.querySelector('select');
    const save = form.querySelector('[type="submit"]');
    const error = form.querySelector('[role="alert"]');
    let saved = select.value;
    let saving = false;
    let fromMore = false;

    function update() {
        select.disabled = saving;
        save.disabled = saving || select.value === saved;
        save.textContent = saving ? 'Saving…' : 'Save';
        form.querySelectorAll('[data-bs-dismiss]').forEach(button => button.disabled = saving);
    }

    modal.addEventListener('show.bs.modal', event => {
        fromMore = Boolean(event.relatedTarget?.closest('.mobile-bottom-more'));
    });
    modal.addEventListener('shown.bs.modal', () => select.focus());
    modal.addEventListener('hide.bs.modal', event => {
        if (saving) event.preventDefault();
    });
    modal.addEventListener('hidden.bs.modal', () => {
        select.value = saved;
        error.hidden = true;
        update();
        // The original dropdown item is hidden after selection.
        if (fromMore) document.getElementById('mobileMoreDropdown')?.focus();
    });
    select.addEventListener('change', () => {
        error.hidden = true;
        update();
    });
    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (saving || select.value === saved) return;
        saving = true;
        update();
        error.hidden = true;
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 12000);
        try {
            const response = await fetch('/api/auth/funding-currency', {
                method: 'PUT', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({currency: select.value}),
                signal: controller.signal
            });
            if (!response.ok || (await response.json()).currency !== select.value) throw new Error();
            saved = select.value;
        } catch {
            error.textContent = 'Could not confirm your change. Try again.';
            error.hidden = false;
        } finally {
            clearTimeout(timeout);
            saving = false;
            update();
        }
        if (!error.hidden) {
            save.focus();
            return;
        }
        bootstrap.Modal.getInstance(modal).hide();
        // Other pages may contain unsaved edits.
        if (document.getElementById('reserveChart')) location.reload();
    });
})();
