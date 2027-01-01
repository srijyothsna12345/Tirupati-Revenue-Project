import React, { useState } from 'react';

const bandStyles = {
  low: 'bg-surge-container text-on-surge-container',
  mid: 'bg-light-surface-container-low text-light-on-surface',
  peak: 'bg-discount-container text-on-discount-container',
  sold_out: 'bg-light-surface-container text-light-on-surface-variant',
};
const weekdays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const dayAfter = date => new Date(Date.parse(date) + 86400000).toISOString().slice(0, 10);

export default function PricingCalendar({ data, error, checkIn, checkOut, onSelect, formatRate }) {
  const [anchor, setAnchor] = useState('');
  const [message, setMessage] = useState('');
  const days = data?.days || [];
  const best = data?.best_value_window;
  const last = days.at(-1)?.date;
  const dates = last ? [...days, { date: dayAfter(last) }] : [];
  const leading = days.length ? (new Date(days[0].date).getUTCDay() + 6) % 7 : 0;
  const choosingCheckout = Boolean(anchor && anchor === checkIn);

  function choose(day) {
    setMessage('');
    if (choosingCheckout && day.date > anchor) {
      const nights = days.filter(night => night.date >= anchor && night.date < day.date);
      const expected = (Date.parse(day.date) - Date.parse(anchor)) / 86400000;
      if (nights.length !== expected || nights.some(night => !night.available)) {
        setMessage('That stay includes a sold-out night. Choose a different checkout.');
        return;
      }
      onSelect(anchor, day.date);
      setAnchor('');
    } else if (day.available) {
      onSelect(day.date, dayAfter(day.date));
      setAnchor(day.date);
    } else {
      setMessage(day.band ? 'Choose an available night for check-in.' : 'Choose check-in before checkout.');
    }
  }

  return <section aria-label="30-Day Dynamic Pricing Calendar" className="grid gap-gutter-sm">
    <p className="font-body text-body-sm">{choosingCheckout ? 'Choose your checkout date. Checkout night is excluded.' : 'Choose check-in, then checkout.'}</p>
    {error && <p role="status">{error}</p>}
    {!data && !error && <p role="status">Loading calendar prices…</p>}
    {best && <button type="button" className="justify-self-start rounded-full bg-surge-container px-3 py-2 text-on-surge-container"
      onClick={() => { onSelect(best.check_in, best.check_out); setAnchor(''); setMessage(''); }}>
      Best Value 3-Night Stay · {best.check_in} · {formatRate(best.room_total)}
    </button>}
    {dates.length > 0 && <div className="grid grid-cols-7 gap-1">
      {weekdays.map(day => <span key={day} className="text-center text-xs font-semibold">{day}</span>)}
      {Array.from({ length: leading }, (_, index) => <span key={index} />)}
      {dates.map(day => {
        const selected = day.date >= checkIn && day.date < checkOut;
        const checkoutOnly = choosingCheckout && day.date > anchor && !day.available;
        const label = checkoutOnly || !day.band ? 'Checkout' : day.available ? formatRate(day.live_rate) : 'Sold out';
        return <button key={day.date} type="button" aria-pressed={selected}
          aria-label={`${day.date}, ${label}${day.available ? `, ${day.available} rooms left` : ''}`}
          className={`min-w-0 rounded-md px-0.5 py-2 text-center text-xs leading-tight ${selected
            ? 'bg-obsidian text-on-obsidian' : bandStyles[day.band] || bandStyles.mid}`}
          onClick={() => choose(day)}>
          <span className="block font-semibold">{Number(day.date.slice(-2))}</span>
          <span className="block break-words">{label}</span>
        </button>;
      })}
    </div>}
    {message && <p role="status" className="text-discount">{message}</p>}
  </section>;
}
