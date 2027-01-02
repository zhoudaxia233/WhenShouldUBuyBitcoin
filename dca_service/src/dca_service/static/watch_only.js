(() => {
    const field = name => document.getElementById('watch' + name);
    const form = field('Form');
    const status = field('Status');
    const url = '/api/watch-holding';
    let holding, timer, request;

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
        field('Price').textContent = money(data.price);
        field('Time').textContent = data.updated_at ?
            (data.currency === 'EUR' ? 'BTC/EUR' : 'BTC/USDC ≈ USD') + ' · Updated ' + new Date(data.updated_at).toLocaleTimeString() :
            'Live price unavailable. Retrying…';
    }

    async function refresh() {
        pause();
        if (document.hidden) return;
        const controller = new AbortController();
        request = controller;
        status.textContent = holding ? '' : 'Loading…';
        try {
            const response = await fetch(url, {signal: controller.signal, cache:'no-store'});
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
        timer = setTimeout(refresh, 5000);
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
