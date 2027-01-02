// @vitest-environment happy-dom
import {readFileSync} from 'node:fs';
import {afterEach, expect, test, vi} from 'vitest';

const page = readFileSync('dca_service/src/dca_service/templates/watch_only.html', 'utf8');

afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
    localStorage.clear();
});

test('Invested keeps the original amount when switching currency or losing the FX quote', async () => {
    vi.useFakeTimers();
    document.body.innerHTML = page.slice(page.indexOf('<main'), page.indexOf('</main>') + 7);
    const position = {currency:'EUR', cost:5000, btc:0.1, display_currency:'USD', display_cost:5500};
    position.updated_at = '2027-01-02T10:46:05Z';
    const updated = 'Updated ' + new Date(position.updated_at).toLocaleTimeString();
    vi.stubGlobal('fetch', async () => ({ok:true, json:async () => position}));
    await import('../src/dca_service/static/watch_only.js');
    const invested = () => document.querySelector('#watchCost').textContent.trim();
    await vi.advanceTimersByTimeAsync(0);
    expect(document.querySelector('#watchTime').textContent).toBe(updated);
    expect(invested()).toBe('€5,000.00 (≈ $5,500.00)');

    Object.assign(position, {display_currency:'EUR', display_cost:5000});
    document.querySelector('#watchDisplay [value="EUR"]').click();
    await vi.advanceTimersByTimeAsync(0);
    expect(document.querySelector('#watchTime').textContent).toBe(updated);
    expect(invested()).toBe('€5,000.00');

    Object.assign(position, {currency:'USD', cost:5500});
    await vi.advanceTimersByTimeAsync(5000);
    expect(invested()).toBe('$5,500.00 (≈ €5,000.00)');
    delete position.display_cost;
    await vi.advanceTimersByTimeAsync(5000);
    expect(invested()).toBe('$5,500.00');
});
