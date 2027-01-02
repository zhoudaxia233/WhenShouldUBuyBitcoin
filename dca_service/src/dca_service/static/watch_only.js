(() => {
    const field = name => document.getElementById('watch' + name);
    const form = field('Form');
    const status = field('Status');
    const url = '/api/watch-holding';
    let holding, timer, request;
    const preference = 'watch_display_currency';
    let currency = localStorage.getItem(preference) === 'EUR' ? 'EUR' : 'USD';
    const switches = field('Display').querySelectorAll('button');
    for (const button of switches) {
        button.onclick = () => {
            if (button.value === currency) return;
            currency = button.value;
            localStorage.setItem(preference, currency);
            refresh();
        };
    }

    function pause() {
        clearTimeout(timer);
        request?.abort();
    }

    function edit() {
        pause();
        field('Summary').hidden = field('Edit').hidden = true;
        field('Heading').textContent = holding ? 'Edit watch-only' : 'Set up watch-only';
        field('Remove').hidden = !holding;
        field('Invested').value = holding?.cost ?? '';
        field('Amount').value = holding ? holding.btc.toFixed(8).replace(/\.?0+$/, '') : '';
        field('Currency').value = holding?.currency ?? 'EUR';
        status.textContent = '';
        form.hidden = false;
    }

    function display(data) {
        const money = (value, signed = false) => value == null ? '—' :
            value.toLocaleString('en-US', {style:'currency', currency:data.display_currency, signDisplay:signed ? 'exceptZero' : 'auto'});
        form.hidden = true;
        field('Summary').hidden = field('Edit').hidden = false;
        for (const button of switches) {
            button.setAttribute('aria-pressed', String(button.value === data.display_currency));
        }
        field('Pnl').textContent = money(data.pnl, true);
        field('Gain').style.color = data.pnl ? 'var(--dashboard-' + (data.pnl > 0 ? 'success' : 'danger') + ')' : '';
        field('Percent').hidden = data.percent == null;
        field('Percent').textContent = data.percent?.toLocaleString('en-US', {signDisplay:'exceptZero', maximumFractionDigits:2}) + '%';
        field('Value').textContent = money(data.value);
        field('Btc').textContent = data.btc.toLocaleString('en-US', {maximumFractionDigits:8}) + ' BTC';
        const converted = data.currency !== data.display_currency;
        field('Original').textContent = data.cost.toLocaleString('en-US', {style:'currency', currency:data.currency});
        field('Equivalent').textContent = converted && data.display_cost != null ? '(≈ ' + money(data.display_cost) + ')' : '';
        field('Average').textContent = (data.fx_date ? '≈ ' : '') + money(data.average);
        field('Fx').hidden = !converted;
        field('Fx').textContent = data.fx_date
            ? 'ECB · ' + data.fx_date
            : 'Exchange rate unavailable. Select ' + data.currency + ' to see your average cost and P&L.';
        field('Price').textContent = money(data.price);
        field('Time').textContent = data.updated_at ?
            (data.display_currency === 'EUR' ? 'BTC/EUR' : 'BTC/USDC ≈ USD') + ' · Updated ' + new Date(data.updated_at).toLocaleTimeString() :
            'Live price unavailable. Retrying…';
    }

    async function refresh(forceFx = true) {
        pause();
        if (document.hidden) return;
        const controller = new AbortController();
        request = controller;
        status.textContent = holding ? '' : 'Loading…';
        try {
            const params = new URLSearchParams({display_currency: currency, refresh_fx: forceFx});
            const response = await fetch(url + '?' + params, {signal: controller.signal, cache:'no-store'});
            if (response.redirected) return location.replace(response.url);
            if (!response.ok) throw Error();
            const data = await response.json();
            if (controller.signal.aborted) return;
            holding = data;
            status.textContent = '';
            if (!data) return edit();
            display(data);
        } catch {
            if (controller.signal.aborted) return;
            field('Summary').hidden = field('Edit').hidden = true;
            status.textContent = 'Could not load portfolio. Retrying…';
        }
        timer = setTimeout(() => refresh(false), 5000);
    }

    async function save(method, data) {
        for (const control of form.elements) control.disabled = true;
        status.textContent = 'Saving…';
        try {
            const response = await fetch(url, {
                method, headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)
            });
            if (response.redirected) return location.replace(response.url);
            if (response.status === 422) {
                status.textContent = 'Enter a positive cost with up to 2 decimal places and BTC with up to 8.';
                return;
            }
            if (response.status !== 204) throw Error();
            holding = null;
            form.hidden = true;
            refresh();
        } catch {
            status.textContent = 'Could not confirm changes. Please try again.';
        } finally {
            for (const control of form.elements) control.disabled = false;
        }
    }

    field('Edit').onclick = edit;
    field('Cancel').onclick = () => {
        if (!holding) return location.assign('/');
        form.hidden = true;
        refresh();
    };
    field('Remove').onclick = () => {
        if (confirm('Remove this watch-only portfolio? Your own holdings stay unchanged.')) save('DELETE');
    };
    form.onsubmit = event => {
        event.preventDefault();
        if (DecimalInput.reportProblem(form)) return;
        save('PUT', {currency:field('Currency').value, cost:DecimalInput.parse(field('Invested').value),
            btc:DecimalInput.parse(field('Amount').value)});
    };
    document.addEventListener('visibilitychange', () => {
        if (document.hidden) pause();
        else if (form.hidden) refresh();
    });
    refresh();
})();
