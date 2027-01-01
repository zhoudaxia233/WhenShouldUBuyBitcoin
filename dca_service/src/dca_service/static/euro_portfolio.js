window.renderEuroPortfolio = function (wallet) {
    const root = document.getElementById('euroPortfolio');
    if (!root || !wallet) return;
    const data = wallet.euro;
    const status = root.querySelector('[data-status]');
    const breakdown = root.querySelector('[data-breakdown]');
    const money = (value, signed = false) => new Intl.NumberFormat('en-US', {
        style: 'currency', currency: 'EUR', signDisplay: signed ? 'exceptZero' : 'auto'
    }).format(value);
    const headline = root.querySelector('[data-eur-total]');
    headline.textContent = data?.invested > 0 && !data.missing
        ? money(data.invested) : data?.missing ? 'Incomplete history' : '—';
    if (!data || data.missing || data.unpriced || !(data.rate > 0) ||
        !(wallet.current_price > 0) || !(wallet.total_btc > 0) || !(data.invested > 0)) {
        breakdown.hidden = true;
        status.hidden = false;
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
    show('invested', money(invested));
    show('value', money(value));
    show('average', money(invested / wallet.total_btc));
    const result = Math.abs(total) < 0.005 ? 0 : total;
    show('label', result > 0 ? 'Total gain' : result < 0 ? 'Total loss' : 'Break-even');
    show('total', money(result, true), result);
    show('percent', (result > 0 ? '+' : '') + (result ? 100 * total / invested : 0).toFixed(2) + '%', result);
    show('price', money(price, true), price);
    show('fx', money(fx, true), fx);
    show('weighted', '€1 = $' + (usd / invested).toFixed(4));
    show('current', '€1 = $' + rate.toFixed(4));
    status.hidden = true;
    root.querySelector('[data-source]').textContent = 'ECB · ' + data.as_of + ' · Estimated rates for ' +
        data.estimated_buys + (data.estimated_buys === 1 ? ' buy' : ' buys');
    breakdown.hidden = false;
};
