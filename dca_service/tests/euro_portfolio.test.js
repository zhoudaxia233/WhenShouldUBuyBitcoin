// @vitest-environment happy-dom
import {expect, test} from 'vitest';
import '../src/dca_service/static/euro_portfolio.js';

test('EUR attribution reconciles and revalues on a price tick', () => {
    document.body.innerHTML = '<section id="euroPortfolio"><strong data-eur-total></strong><p data-status></p><small></small><dl>' +
        ['value','average','total','price','fx','weighted','current']
            .map(key => '<dd data-eur="'+key+'"></dd>').join('') + '</dl></section>';
    const wallet = {total_btc:0.04, current_price:68000, euro:{invested:3000,usd:3400,rate:1}};
    const read = key => document.querySelector('[data-eur="'+key+'"]').textContent;
    window.renderEuroPortfolio(wallet);
    expect(read('total')).toBe('-€280.00 (-9.33%)');
    expect(document.querySelector('[data-eur-total]').textContent).toBe('€3,000.00');
    expect(read('price')).toBe('-€680.00');
    expect(read('fx')).toBe('+€400.00');
    expect(read('average')).toBe('€75,000.00');
    window.renderEuroPortfolio({...wallet,current_price:75000});
    expect(read('total')).toBe('€0.00 (0.00%)');
    wallet.euro.missing = 1;
    window.renderEuroPortfolio(wallet);
    expect(document.querySelector('dl').hidden).toBe(true);
});
