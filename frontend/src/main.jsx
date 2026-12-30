import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

const rupees = new Intl.NumberFormat('en-IN', {
  style: 'currency', currency: 'INR', maximumFractionDigits: 0,
});
const photos = {
  Standard: '/images/image_1.png',
  Deluxe: '/images/image_2.png',
  'Executive Family': '/images/image_3.png',
  'Temple-View Suite': '/images/image_4.png',
};

async function api(path, { method = 'GET', body, signal } = {}) {
  const timeout = AbortSignal.timeout(15000);
  const response = await fetch(path, {
    method, signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
    cache: 'no-store', credentials: 'same-origin',
    ...(body === undefined ? {} : {
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  });
  const result = await response.json().catch(() => null);
  if (!response.ok || result === null) {
    const message = typeof result?.detail === 'string' ? result.detail : 'The API could not complete the request.';
    throw Object.assign(new Error(message), { status: response.status });
  }
  return result;
}

function useSnapshot(path, revision) {
  const [state, setState] = useState({ data: null, error: '' });
  useEffect(() => {
    const controller = new AbortController();
    let timer;
    async function refresh() {
      try {
        const data = await api(path, { signal: controller.signal });
        if (!controller.signal.aborted) setState({ data, error: '' });
      } catch (error) {
        if (!controller.signal.aborted) setState(previous => ({ ...previous, error: error.message }));
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(refresh, 5000);
      }
    }
    refresh();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [path, revision]);
  return state;
}

function Admin({ data, enabled, run }) {
  const [date, setDate] = useState('');
  const dates = [...new Set(data.rows.map(row => row.date))];
  const selected = dates.includes(date) ? date : dates[0];
  const rows = data.rows.filter(row => row.date === selected);
  return <>
    <div className="section-heading">
      <h1>Rate control</h1>
      <label>Stay date <select value={selected} onChange={event => setDate(event.target.value)}>
        {dates.map(day => <option key={day}>{day}</option>)}
      </select></label>
    </div>
    <div className="table-panel"><table>
      <thead><tr><th>Room tier</th><th>Available</th><th>Published</th><th>Recommended</th><th>Actions</th></tr></thead>
      <tbody>{rows.map(row => {
        const input = { tier: row.tier, stay_date: row.date, version: row.version };
        return <tr key={row.tier}>
          <th scope="row">{row.tier}</th><td>{row.available}</td>
          <td>{rupees.format(row.live_rate)}</td><td>{rupees.format(row.recommended_rate)}</td>
          <td className="actions">
            <button disabled={!enabled || row.locked || row.live_rate === row.recommended_rate}
              onClick={() => run(() => api('/api/pricing/apply', {
                method: 'POST', body: { ...input, recommended_rate: row.recommended_rate },
              }), () => 'Rate published.')}>Apply</button>
            <button className="secondary" disabled={!enabled}
              onClick={() => run(() => api('/api/pricing/lock', {
                method: 'PATCH', body: { ...input, locked: !row.locked },
              }), result => result.locked ? 'Date locked.' : 'Date unlocked.')}>
              {row.locked ? 'Unlock' : 'Lock'}
            </button>
          </td>
        </tr>;
      })}</tbody>
    </table></div>
  </>;
}

function Booking({ data, enabled, busy, run }) {
  const [fields, setFields] = useState({ tier: 'Standard', check_in: '', check_out: '', guests: 2 });
  const [quote, setQuote] = useState(null);
  const [booking, setBooking] = useState(null);
  const dates = [...new Set(data.rows.map(row => row.date))];
  const lastCheckout = new Date(Date.parse(dates.at(-1)) + 86400000).toISOString().slice(0, 10);
  const checkIn = dates.includes(fields.check_in) ? fields.check_in : dates[0];
  const checkoutDates = [...dates, lastCheckout].filter(day => day > checkIn);
  const checkOut = checkoutDates.includes(fields.check_out) ? fields.check_out : checkoutDates[0];
  const input = { ...fields, check_in: checkIn, check_out: checkOut };
  const inputKey = JSON.stringify(input);
  const stayQuote = quote?.key === inputKey ? quote : null;
  function edit(key, value) {
    setFields(previous => ({ ...previous, [key]: value }));
    setQuote(null);
  }

  return <>
    <h1>Book a stay in Tirupati</h1>
    <div className="room-grid">{data.rows.filter(row => row.date === checkIn).map(row =>
      <button key={row.tier} className="room-card" aria-pressed={fields.tier === row.tier} disabled={busy}
        onClick={() => edit('tier', row.tier)}>
        {photos[row.tier] && <img src={photos[row.tier]} alt="" />}
        <strong>{row.tier}</strong>
        <span>{rupees.format(row.live_rate)} for check-in night</span>
        <span>{row.available} rooms available that night</span>
      </button>
    )}</div>
    <section className="panel">
      <h2>Stay details</h2>
      <form className="booking-form" onSubmit={event => {
        event.preventDefault();
        run(() => api('/api/quotes', { method: 'POST', body: input }), result => {
          setQuote({ key: inputKey, result, requestKey: crypto.randomUUID() });
          return 'Quote ready.';
        });
      }}>
        <label>Check-in <select value={checkIn} disabled={busy} onChange={event => edit('check_in', event.target.value)}>
          {dates.map(day => <option key={day}>{day}</option>)}
        </select></label>
        <label>Check-out <select value={checkOut} disabled={busy} onChange={event => edit('check_out', event.target.value)}>
          {checkoutDates.map(day => <option key={day}>{day}</option>)}
        </select></label>
        <label>Guests <input type="number" min="1" max="6" required value={fields.guests} disabled={busy}
          onChange={event => edit('guests', event.target.value === '' ? '' : Number(event.target.value))} /></label>
        <button disabled={!enabled}>Get quote</button>
      </form>
      {stayQuote && <div className="quote">
        <p>Room rates {rupees.format(stayQuote.result.room_total)} · Extra-person fees {rupees.format(stayQuote.result.extra_fee)}</p>
        <strong>Total {rupees.format(stayQuote.result.total)}</strong>
        <button disabled={!enabled} onClick={() => run(
          () => api('/api/bookings', { method: 'POST', body: {
            ...input, request_key: stayQuote.requestKey, versions: stayQuote.result.versions, total: stayQuote.result.total,
          } }),
          result => { setBooking(result); setQuote(null); return 'Booking confirmed.'; },
          error => { if (error.status === 409) setQuote(null); },
        )}>Simulate booking</button>
      </div>}
      {booking && <div className="quote">
        <p>{booking.tier} · {booking.check_in} to {booking.check_out} · {booking.status}</p>
        <strong>{rupees.format(booking.total)}</strong>
        <button className="secondary" disabled={!enabled || booking.status !== 'confirmed'} onClick={() => run(
          () => api('/api/bookings/' + encodeURIComponent(booking.id) + '/cancel', { method: 'POST', body: {} }),
          result => { setBooking(previous => ({ ...previous, status: result.status })); return 'Booking cancelled.'; },
        )}>Cancel booking</button>
      </div>}
    </section>
  </>;
}

function App() {
  const guest = window.location.pathname === '/book';
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [actionError, setActionError] = useState('');
  const { data, error } = useSnapshot(guest ? '/api/availability' : '/api/pricing', revision);
  const connected = data?.inventory_source === 'supabase';

  async function run(action, onSuccess, onError) {
    setBusy(true);
    setMessage('');
    setActionError('');
    try {
      setMessage(onSuccess(await action()));
    } catch (failure) {
      onError?.(failure);
      setActionError(failure.message);
    } finally {
      setRevision(value => value + 1);
      setBusy(false);
    }
  }

  return <>
    <header><a href={guest ? '/book' : '/admin'} className="brand">Tirupati Revenue</a>
      <nav><a href={guest ? '/admin' : '/book'}>{guest ? 'Admin portal' : 'Guest view'}</a></nav>
    </header>
    <main>
      {data && <p className="status">{error ? 'Snapshot stale' : connected ? 'Supabase connected' : 'Offline forecast'} · {data.as_of} IST</p>}
      {error && <p role="alert">{error}</p>}
      {actionError && <p role="alert">{actionError}</p>}
      <p role="status">{message || (!data && !error ? 'Loading rates…' : '')}</p>
      {data && (guest
        ? <Booking data={data} enabled={connected && !error && !busy} busy={busy} run={run} />
        : <Admin data={data} enabled={connected && !error && !busy} run={run} />)}
    </main>
  </>;
}

createRoot(document.getElementById('root')).render(<App />);
