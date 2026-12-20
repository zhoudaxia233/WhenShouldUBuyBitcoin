window.renderEuroPortfolio = function (wallet) {
    const root = document.getElementById('euroPortfolio');
    if (!root || !wallet) return;
    const data = wallet.euro;
    const status = root.querySelector('[data-status]');
    const list = root.querySelector('dl');
    const note = root.querySelector('small');
    const money = (value, signed = false) => new Intl.NumberFormat('en-US', {
        style: 'currency', currency: 'EUR', signDisplay: signed ? 'exceptZero' : 'auto'
    }).format(value);
    const headline = root.querySelector('[data-eur-total]');
    headline.textContent = data?.invested > 0 && !data.missing
        ? money(data.invested) : data?.missing ? 'Incomplete history' : '—';
    list.hidden = note.hidden = true;
    if (!data || data.missing || data.unpriced || !(data.rate > 0) ||
        !(wallet.current_price > 0) || !(wallet.total_btc > 0) || !(data.invested > 0)) {
        status.textContent = data?.missing ? 'Incomplete history · Missing exchange rates for ' + data.missing + ' purchases.'
            : data?.unpriced ? 'Some holdings have no recorded purchase cost.'
            : data && !wallet.total_btc ? 'No current holdings.'
            : 'Euro performance unavailable. Check prices, rates and purchase history.';
        return;
    }
    const show = (key, text, amount = 0) => {
        const node = root.querySelector('[data-eur="' + key + '"]');
        node.textContent = text;
        node.className = amount > 0 ? 'gain' : amount < 0 ? 'loss' : '';
    };
    const {rate, invested, usd} = data;
    const value = wallet.total_btc * wallet.current_price / rate;
    const total = value - invested;
    const price = value - usd / rate;
    const fx = usd / rate - invested;
    show('value', money(value));
    show('average', money(invested / wallet.total_btc));
    show('total', money(total, true) + ' (' + (100 * total / invested).toFixed(2) + '%)', total);
    show('price', money(price, true), price);
    show('fx', money(fx, true), fx);
    show('weighted', (usd / invested).toFixed(4));
    show('current', rate.toFixed(4));
    status.textContent = 'ECB · ' + data.as_of + ' · Buys using estimated rates: ' + data.estimated_buys;
    list.hidden = note.hidden = false;
};
