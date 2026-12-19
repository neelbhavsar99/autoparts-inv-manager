import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import Login from './Login';
import { getToken } from '../services/authStorage';

vi.mock('../services/api', () => ({
  authAPI: {
    login: vi.fn(),
  },
}));

import { authAPI } from '../services/api';

describe('Login token storage', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.mocked(authAPI.login).mockReset();
  });

  it('stores the JWT returned by login', async () => {
    const user = userEvent.setup();
    const onLogin = vi.fn();
    vi.mocked(authAPI.login).mockResolvedValue({
      token: 'login.jwt.token',
      user: { id: 1, email: 'admin@autoparts.com', name: 'Admin User' },
    });

    render(<Login onLogin={onLogin} />);

    await user.type(screen.getByLabelText(/email address/i), 'admin@autoparts.com');
    await user.type(screen.getByLabelText(/password/i), 'admin1234');
    await user.click(screen.getByRole('button', { name: /sign in/i }));

    expect(authAPI.login).toHaveBeenCalledWith('admin@autoparts.com', 'admin1234');
    expect(getToken()).toBe('login.jwt.token');
    expect(onLogin).toHaveBeenCalledWith({
      id: 1,
      email: 'admin@autoparts.com',
      name: 'Admin User',
    });
  });

  it('does not store a token when login fails', async () => {
    const user = userEvent.setup();
    vi.mocked(authAPI.login).mockRejectedValue(new Error('Invalid credentials'));

    render(<Login onLogin={vi.fn()} />);

    await user.type(screen.getByLabelText(/email address/i), 'admin@autoparts.com');
    await user.type(screen.getByLabelText(/password/i), 'wrongpass');
    await user.click(screen.getByRole('button', { name: /sign in/i }));

    expect(await screen.findByText('Invalid credentials')).toBeInTheDocument();
    expect(getToken()).toBeNull();
  });
});
