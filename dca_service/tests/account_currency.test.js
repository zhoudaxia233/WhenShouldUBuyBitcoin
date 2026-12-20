// @vitest-environment happy-dom
import {afterEach, expect, test, vi} from 'vitest';

afterEach(() => vi.unstubAllGlobals());

test('currency edits are staged, discarded on dismiss and retryable on failure', async () => {
    document.body.innerHTML = `<div id="accountSettings"><form id="accountForm">
        <select id="fundingCurrency"><option selected>EUR</option><option>USD</option></select>
        <div role="alert"></div><button type="button" data-bs-dismiss="modal"></button>
        <button type="submit" disabled>Save</button></form></div>`;
    const modal = document.querySelector('#accountSettings');
    const select = document.querySelector('select');
    const save = document.querySelector('[type=submit]');
    const change = () => {
        select.value = 'USD';
        select.dispatchEvent(new Event('change'));
    };
    const hide = vi.fn();
    vi.stubGlobal('bootstrap', {Modal:{getInstance: () => ({hide})}});
    const request = vi.fn().mockResolvedValueOnce({ok:false})
        .mockResolvedValueOnce({ok:true,json:async () => ({currency:'USD'})});
    vi.stubGlobal('fetch', request);
    await import('../src/dca_service/static/account_currency.js');
    modal.dispatchEvent(new Event('shown.bs.modal'));
    expect(document.activeElement).toBe(select);
    change();
    expect(save.disabled).toBe(false);
    expect(request).not.toHaveBeenCalled();
    modal.dispatchEvent(new Event('hidden.bs.modal'));
    expect(select.value).toBe('EUR');
    expect(save.disabled).toBe(true);
    change();
    save.click();
    expect(select.disabled).toBe(true);
    await vi.waitFor(() => expect(save.disabled).toBe(false));
    expect(modal.querySelector('[role=alert]').textContent).toMatch(/try again/i);
    expect(select.value).toBe('USD');
    save.click();
    await vi.waitFor(() => expect(hide).toHaveBeenCalledOnce());
    expect(request).toHaveBeenCalledWith('/api/auth/funding-currency',
        expect.objectContaining({method:'PUT', body:'{"currency":"USD"}'}));
    modal.dispatchEvent(new Event('hidden.bs.modal'));
    expect(select.value).toBe('USD');
});
