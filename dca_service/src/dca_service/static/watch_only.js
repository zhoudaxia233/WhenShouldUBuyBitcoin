(() => {
    const field = name => document.getElementById('watch' + name);
    const form = field('Form');
    const status = field('Status');
    const url = '/api/watch-holding';
    let holding, timer, request;
    let nextFxCheck = 0;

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
            value.toLocaleString('en-US', {style:'currency', currency:data.currency, signDisplay:signed ? 'exceptZero' : 'auto'});
        form.hidden = true;
        field('Summary').hidden = field('Edit').hidden = false;
        field('Pnl').textContent = money(data.pnl, true);
        field('Gain').style.color = data.pnl ? 'var(--dashboard-' + (data.pnl > 0 ? 'success' : 'danger') + ')' : '';
        field('Percent').hidden = data.percent == null;
        field('Percent').textContent = data.percent?.toLocaleString('en-US', {signDisplay:'exceptZero', maximumFractionDigits:2}) + '%';
        field('Value').textContent = money(data.value);
        field('Cost').textContent = money(data.cost);
        field('Btc').textContent = data.btc.toLocaleString('en-US', {maximumFractionDigits:8}) + ' BTC';
        field('Average').textContent = money(data.average);
        const converted = data.currency === 'EUR' && data.average_usd != null;
        field('AverageUsd').hidden = !converted;
        field('Fx').hidden = data.currency !== 'EUR';
        field('Fx').textContent = converted ? 'ECB · ' + data.fx_date : 'USD rate unavailable';
        field('AverageUsd').textContent = converted
            ? '≈ ' + data.average_usd.toLocaleString('en-US', {style:'currency', currency:'USD'}) : '';
        field('Price').textContent = money(data.price);
        field('Time').textContent = data.updated_at ?
            (data.currency === 'EUR' ? 'BTC/EUR' : 'BTC/USDC ≈ USD') + ' · Updated ' + new Date(data.updated_at).toLocaleTimeString() :
            'Live price unavailable. Retrying…';
    }

    async function refresh(forceFx = true) {
        pause();
        if (document.hidden) return;
        const controller = new AbortController();
        request = controller;
        status.textContent = holding ? '' : 'Loading…';
        try {
            // Refresh FX on open and resume. Five-second BTC polls reuse only this view's estimate.
            const includeFx = forceFx || Date.now() >= nextFxCheck;
            const response = await fetch(includeFx ? url : url + '?include_fx=false',
                {signal: controller.signal, cache:'no-store'});
            if (response.redirected) return location.replace(response.url);
            if (!response.ok) throw Error();
            const data = await response.json();
            if (controller.signal.aborted) return;
            if (data?.currency === 'EUR') {
                if (includeFx) {
                    nextFxCheck = Date.now() + (data.average_usd == null ? 1 : 15) * 60000;
                } else if (holding?.currency === 'EUR' && holding.average === data.average) {
                    data.average_usd = holding.average_usd;
                    data.fx_date = holding.fx_date;
                } else {
                    nextFxCheck = 0;
                }
            }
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
