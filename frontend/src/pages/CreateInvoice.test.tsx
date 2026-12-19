import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import CreateInvoice from './CreateInvoice';

vi.mock('../services/api', () => ({
  customersAPI: {
    list: vi.fn(),
    create: vi.fn(),
  },
  invoicesAPI: {
    create: vi.fn(),
  },
}));

import { customersAPI, invoicesAPI } from '../services/api';

describe('CreateInvoice calculations and validation', () => {
  beforeEach(() => {
    vi.mocked(customersAPI.list).mockResolvedValue([
      { id: 1, name: 'Raj Motors', address: '', phone: '', email: '' },
    ]);
    vi.mocked(invoicesAPI.create).mockReset();
  });

  it('shows subtotal, 13% tax, and total for entered line items', async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <CreateInvoice />
      </MemoryRouter>
    );

    await screen.findByRole('option', { name: 'Raj Motors' });

    await user.clear(screen.getByPlaceholderText('Brake Pads'));
    await user.type(screen.getByPlaceholderText('Brake Pads'), 'Brake Pads');

    const quantity = screen.getByDisplayValue('1');
    await user.clear(quantity);
    await user.type(quantity, '2');

    const price = screen.getByDisplayValue('0');
    await user.clear(price);
    await user.type(price, '40');

    expect(await screen.findAllByText('$80.00')).toHaveLength(2);
    expect(screen.getByText('$10.40')).toBeInTheDocument();
    expect(screen.getByText('$90.40')).toBeInTheDocument();
  });

  it('blocks submit when quantity is not greater than zero', async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <CreateInvoice />
      </MemoryRouter>
    );

    await screen.findByRole('option', { name: 'Raj Motors' });
    await user.selectOptions(screen.getAllByRole('combobox')[0], '1');
    await user.type(screen.getByPlaceholderText('Brake Pads'), 'Brake Pads');

    const quantity = screen.getByDisplayValue('1');
    await user.clear(quantity);
    await user.type(quantity, '0');

    fireEvent.submit(screen.getByRole('button', { name: /create invoice/i }).closest('form')!);

    expect(
      await screen.findByText('Quantity must be a finite number greater than 0')
    ).toBeInTheDocument();
    expect(invoicesAPI.create).not.toHaveBeenCalled();
  });

  it('submits a valid invoice payload', async () => {
    const user = userEvent.setup();
    vi.mocked(invoicesAPI.create).mockResolvedValue({
      data: { id: 99 },
    });

    render(
      <MemoryRouter>
        <CreateInvoice />
      </MemoryRouter>
    );

    await screen.findByRole('option', { name: 'Raj Motors' });
    await user.selectOptions(screen.getAllByRole('combobox')[0], '1');
    await user.type(screen.getByPlaceholderText('Brake Pads'), 'Brake Pads');

    const price = screen.getByDisplayValue('0');
    await user.clear(price);
    await user.type(price, '25');

    await user.click(screen.getByRole('button', { name: /create invoice/i }));

    await waitFor(() => {
      expect(invoicesAPI.create).toHaveBeenCalled();
    });

    const payload = vi.mocked(invoicesAPI.create).mock.calls[0][0];
    expect(payload.customer_id).toBe(1);
    expect(payload.line_items[0]).toMatchObject({
      product_name: 'Brake Pads',
      quantity: 1,
      unit_price: 25,
    });
  });
});
