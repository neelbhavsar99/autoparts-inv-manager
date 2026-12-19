import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api, invoicesAPI } from './api';
import { clearToken, setToken } from './authStorage';

describe('API auth token headers', () => {
  beforeEach(() => {
    clearToken();
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ ok: true }),
      })
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('sends a Bearer token header on authenticated JSON requests', async () => {
    setToken('header.jwt.token');

    await api.get('/auth/me');

    expect(fetch).toHaveBeenCalledTimes(1);
    const [, options] = vi.mocked(fetch).mock.calls[0];
    expect(options?.headers).toMatchObject({
      Authorization: 'Bearer header.jwt.token',
      'Content-Type': 'application/json',
    });
  });

  it('omits the Authorization header when no token is stored', async () => {
    await invoicesAPI.list();

    const [, options] = vi.mocked(fetch).mock.calls[0];
    const headers = options?.headers as Record<string, string>;
    expect(headers.Authorization).toBeUndefined();
  });

  it('includes the Bearer token on invoice PDF downloads', async () => {
    setToken('pdf.jwt.token');
    vi.mocked(fetch).mockResolvedValue({
      ok: true,
      blob: async () => new Blob(['pdf']),
    } as Response);

    const createObjectURL = vi.fn(() => 'blob:invoice');
    const revokeObjectURL = vi.fn();
    vi.stubGlobal('URL', {
      createObjectURL,
      revokeObjectURL,
    });

    const click = vi.fn();
    const originalCreateElement = document.createElement.bind(document);
    vi.spyOn(document, 'createElement').mockImplementation((tagName: string) => {
      const element = originalCreateElement(tagName);
      if (tagName === 'a') {
        element.click = click;
      }
      return element;
    });

    await invoicesAPI.downloadPDF(42);

    const [, options] = vi.mocked(fetch).mock.calls[0];
    expect(options?.headers).toEqual({
      Authorization: 'Bearer pdf.jwt.token',
    });
    expect(click).toHaveBeenCalled();
  });
});
