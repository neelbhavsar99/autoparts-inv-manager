import { beforeEach, describe, expect, it } from 'vitest';
import { clearToken, getAuthHeaders, getToken, setToken } from './authStorage';

describe('auth token storage', () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it('stores and reads the JWT from localStorage', () => {
    expect(getToken()).toBeNull();

    setToken('signed.jwt.token');

    expect(getToken()).toBe('signed.jwt.token');
    expect(localStorage.getItem('token')).toBe('signed.jwt.token');
  });

  it('clears the stored token', () => {
    setToken('signed.jwt.token');
    clearToken();

    expect(getToken()).toBeNull();
    expect(localStorage.getItem('token')).toBeNull();
  });

  it('returns a Bearer Authorization header when a token is stored', () => {
    setToken('abc.def.ghi');

    expect(getAuthHeaders()).toEqual({
      Authorization: 'Bearer abc.def.ghi',
    });
  });

  it('returns no Authorization header when no token is stored', () => {
    expect(getAuthHeaders()).toEqual({});
  });
});
