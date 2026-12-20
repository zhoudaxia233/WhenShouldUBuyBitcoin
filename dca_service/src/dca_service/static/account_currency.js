document.querySelectorAll('.account-currency select').forEach(select => {
    select.addEventListener('change', async () => {
        select.disabled = true;
        try {
            const response = await fetch('/api/auth/funding-currency', {
                method: 'PUT', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({currency: select.value})
            });
            if (!response.ok || (await response.json()).currency !== select.value) throw new Error();
            location.reload();
        } catch {
            select.value = select.dataset.currency;
            select.disabled = false;
            select.closest('details').querySelector('[role=alert]').textContent = 'Could not save currency. Try again.';
        }
    });
});
