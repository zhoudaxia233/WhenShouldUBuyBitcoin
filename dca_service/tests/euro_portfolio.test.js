// @vitest-environment happy-dom
import {readFileSync} from 'node:fs';
import {beforeEach, expect, test} from 'vitest';
import '../src/dca_service/static/euro_portfolio.js';

const template = readFileSync('dca_service/src/dca_service/templates/_euro_portfolio.html', 'utf8');
const wallet = {total_btc:0.04, current_price:68000,
    euro:{invested:3000, usd:3400, rate:1, estimated_buys:3, as_of:'2026-12-31'}};
const read = key => document.querySelector('[data-eur="'+key+'"]').textContent;

beforeEach(() => {
    document.body.innerHTML = template.split('<script')[0];
    window.renderEuroPortfolio(wallet);
});

test('the EUR summary starts collapsed and respects the user choice across ticks', () => {
    const section = document.querySelector('#euroPortfolio');
    expect(section.hasAttribute('open')).toBe(false);
    expect(section.querySelector('summary').textContent.trim()).toBe('Invested in EUR €3,000.00');
    for (const expanded of [true, false]) {
        section.toggleAttribute('open', expanded);
        window.renderEuroPortfolio({...wallet, current_price:75000});
        expect(section.hasAttribute('open')).toBe(expanded);
    }
});

test('EUR statement separates the result from its components and optional rates', () => {
    expect(read('label')).toBe('Total loss');
    expect(read('total')).toBe('-€280.00');
    expect(read('percent')).toBe('-9.33%');
    expect([...document.querySelectorAll('.eur-statement dd')].map(el => el.textContent))
        .toEqual(['€3,000.00', '-€680.00', '+€400.00', '€2,720.00']);
    expect(read('average')).toBe('€75,000.00');
    expect(read('weighted')).toBe('€1 = $1.1333');
    expect(read('current')).toBe('€1 = $1.0000');
    expect(document.querySelector('[data-eur="average"]').closest('details').hasAttribute('open')).toBe(false);
    expect(document.querySelector('[data-source]').textContent).toContain('Estimated rates for 3 buys');
});

test('price ticks update direction and keep expanded rates open', () => {
    const details = document.querySelector('[data-eur="average"]').closest('details');
    details.setAttribute('open', '');
    window.renderEuroPortfolio({...wallet,current_price:75000});
    expect(read('label')).toBe('Break-even');
    expect(read('total')).toBe('€0.00');
    expect(read('percent')).toBe('0.00%');
    window.renderEuroPortfolio({...wallet,current_price:82500});
    expect(read('label')).toBe('Total gain');
    expect(read('total')).toBe('+€300.00');
    expect(read('percent')).toBe('+10.00%');
    expect(details.hasAttribute('open')).toBe(true);
});

test('missing history hides all stale amounts and recovers', () => {
    window.renderEuroPortfolio({...wallet,euro:{...wallet.euro,missing:1}});
    expect(document.querySelector('[data-breakdown]').hidden).toBe(true);
    expect(document.querySelector('[data-status]').textContent).toContain('Incomplete history');
    window.renderEuroPortfolio(wallet);
    expect(document.querySelector('[data-breakdown]').hidden).toBe(false);
});

test('all EUR figures use the light Bitcoin held typography', () => {
    // Happy DOM misreads selector lists split across lines.
    const css = readFileSync('dca_service/src/dca_service/static/app.css', 'utf8');
    document.body.insertAdjacentHTML('beforeend',
        '<style>' + css.replace(/,\s+/g, ', ') + '</style><span class="reserve-readout-btc">0.04</span>');
    const btc = getComputedStyle(document.querySelector('.reserve-readout-btc'));
    expect(btc.fontWeight).toBe('300');
    for (const figure of document.querySelectorAll('#euroPortfolio [data-eur-total], [data-eur]:not([data-eur="label"]), [data-source]')) {
        const style = getComputedStyle(figure);
        expect(style.fontWeight, figure.textContent).toBe(btc.fontWeight);
    }
});
