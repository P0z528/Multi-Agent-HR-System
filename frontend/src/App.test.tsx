import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import App from './App';

describe('App', () => {
  it('pokazuje licznik i zwiększa go po kliknięciu', async () => {
    const user = userEvent.setup();
    render(<App />);

    const button = screen.getByRole('button', { name: 'Count is 0' });
    await user.click(button);

    expect(screen.getByRole('button', { name: 'Count is 1' })).toBeInTheDocument();
  });
});
