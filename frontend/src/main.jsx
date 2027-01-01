import React, { useContext, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import templates from 'virtual:stitch-templates';
import { RealtimeRefresh, RefreshContext } from './realtime';
import PricingCalendar from './components/PricingCalendar';
import '@fontsource/red-hat-display/600.css';
import '@fontsource/red-hat-display/700.css';
import '@fontsource/commissioner/400.css';
import '@fontsource/commissioner/600.css';
import '@fontsource/source-code-pro/600.css';
import 'material-symbols/outlined.css';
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
const tiers = Object.keys(photos);
const hillView = ['/images/image_7.png', 'Tirumala Hills Morning'];
const marbleBath = '/images/image_6.png';
const galleries = {
  Standard: [[photos.Standard, 'Queen Bedroom'], hillView],
  Deluxe: [[photos.Deluxe, 'King Bedroom'], ['/images/image_5.png', 'Private Balcony'],
    [marbleBath, 'Marble Rain Bath'], hillView],
  'Executive Family': [[photos['Executive Family'], 'Two Queen Beds'], [marbleBath, 'Marble Family Bath'], hillView],
  'Temple-View Suite': [[photos['Temple-View Suite'], 'Panoramic Suite Lounge'], hillView],
};
const names = { Standard: 'Standard Room', Deluxe: 'Deluxe Room' };
const display = name => names[name] || name;
const money = (value) => value == null ? '—' : rupees.format(value);
const percent = (value) => value == null ? '—' : `${(value * 100).toFixed(1)}%`;
const dateLabel = new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' });
const showDate = date => date ? dateLabel.format(new Date(date)) : '—';
const nextDay = date => new Date(Date.parse(date) + 86400000).toISOString().slice(0, 10);
const active = (className, enabled) => className.replace(/\b(?:bg-obsidian|text-on-obsidian|text-light-on-surface-variant)\b/g, '') +
  (enabled ? ' bg-obsidian text-on-obsidian' : ' text-light-on-surface-variant');
const statusClasses = 'fixed bottom-6 left-1/2 -translate-x-1/2 z-40 rounded-full bg-obsidian px-gutter-lg py-gutter-sm font-body text-body-sm text-on-obsidian shadow-lg';

function Stitch({ page, slots = {} }) {
  const template = templates[page];
  const [help, setHelp] = useState(false);
  useEffect(() => {
    document.title = template.title;
    document.body.className = template.body;
  }, [template]);
  function render(node, key) {
    if (typeof node === 'string') return node;
    const prop = node.props;
    const marker = prop['data-ui'] || prop.id;
    let slot = slots[marker];
    if (marker === 'help-button') {
      slot = { 'aria-expanded': help, onClick: () => setHelp(open => !open) };
    } else if (marker === 'help-panel' && help) {
      slot = { className: prop.className.replace('opacity-0 translate-y-2 pointer-events-none', '') };
    }
    if (typeof slot === 'function') return slot(prop, key, () => node.children.map(render));
    if (slot?.children !== undefined) {
      const { children, ...override } = slot;
      return React.createElement(node.tag, { ...prop, ...override, key }, children);
    }
    const merged = { ...prop, ...slot, key };
    if (node.tag === 'button' && !merged.onClick) merged.disabled = true;
    if (node.tag === 'input' && merged.value !== undefined) delete merged.defaultValue;
    if ((node.tag === 'input' || node.tag === 'img')) return React.createElement(node.tag, merged);
    const children = node.children.map(render);
    return React.createElement(node.tag, merged, children);
  }
  return template.nodes.map(render);
}

function notice(text) {
  return text && <p role="status" className={statusClasses}>{text}</p>;
}

async function api(path, { method = 'GET', body, signal, timeoutMs = 15000 } = {}) {
  const timeout = AbortSignal.timeout(timeoutMs);
  const response = await fetch(path, {
    method, signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
    cache: 'no-store', credentials: 'same-origin',
    ...(body === undefined ? {} : body instanceof FormData ? { body } : {
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  });
  const result = await response.json().catch(() => null);
  if (!response.ok || result === null) {
    const message = typeof result?.detail === 'string' ? result.detail : result?.detail?.message || 'The API could not complete the request.';
    throw Object.assign(new Error(message), { status: response.status, details: result?.detail });
  }
  return result;
}

function useSnapshot(path, revision) {
  const { revision: liveRevision, connected } = useContext(RefreshContext);
  const [state, setState] = useState({ data: null, error: '' });
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    let timer;
    async function refresh() {
      try {
        const data = await api(path, { signal: controller.signal });
        if (!controller.signal.aborted) setState({ path, data, error: '' });
      } catch (error) {
        if (!controller.signal.aborted) setState(previous => ({
          path, data: previous.path === path ? previous.data : null, error: error.message,
        }));
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(refresh, connected ? 30000 : 5000);
      }
    }
    refresh();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [path, revision, liveRevision, connected]);
  return state.path === path ? state : { data: null, error: '' };
}

function Guest() {
  const [revision, refresh] = useState(0);
  const { data, error } = useSnapshot('/api/availability', revision);
  const [tier, setTier] = useState('Deluxe');
  const [first, setFirst] = useState('');
  const [last, setLast] = useState('');
  const [guests, setGuests] = useState(3);
  const [season, setSeason] = useState('peak');
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [confirmation, setConfirmation] = useState(null);
  const [pending, setPending] = useState(null);
  const [guestName, setGuestName] = useState('');
  const [guestPhone, setGuestPhone] = useState('');
  const [calendarOpen, setCalendarOpen] = useState(true);
  const calendar = useSnapshot(calendarOpen ? `/api/calendar-prices?tier=${encodeURIComponent(tier)}` : null, revision);
  const rows = data?.rows || [];
  const dates = [...new Set(rows.map(row => row.date))];
  const checkIn = dates.includes(first) ? first : dates[0];
  const latest = dates.length ? nextDay(dates.at(-1)) : undefined;
  const checkOut = last > checkIn && last <= latest ? last : checkIn && (
    nextDay(nextDay(checkIn)) <= latest ? nextDay(nextDay(checkIn)) : nextDay(checkIn)
  );
  const nights = rows.filter(row => row.tier === tier && row.date >= checkIn && row.date < checkOut);
  const available = nights.length ? Math.min(...nights.map(row => row.available)) : 0;
  const { included = 2, fee = 0, maximum = 6 } = data?.room_tiers?.[tier] || {};
  const extraGuests = Math.max(0, guests - included);
  const roomTotal = nights.reduce((sum, row) => sum + row.live_rate, 0);
  const total = roomTotal + extraGuests * fee * nights.length;
  const combinations = dates.slice(0, -1).map(day => ({
    start: day, end: nextDay(nextDay(day)),
    cost: rows.filter(row => row.tier === tier && (row.date === day || row.date === nextDay(day)))
      .reduce((sum, row) => sum + row.live_rate, 0),
  })).sort((a, b) => a.cost - b.cost);
  const chooseSeason = (label, combination) => {
    if (combination) { setFirst(combination.start); setLast(combination.end); }
    setSeason(label);
  };
  async function book() {
    setBusy(true);
    setMessage('');
    try {
      const input = { tier, check_in: checkIn, check_out: checkOut, guests };
      const key = JSON.stringify(input);
      let attempt = pending?.key === key ? pending : null;
      if (!attempt) {
        const quote = await api('/api/quotes', { method: 'POST', body: input });
        if (quote.total !== total) throw new Error('The nightly rate changed. Review the updated Booking Summary.');
        attempt = { key, body: { ...input, versions: quote.versions, total: quote.total, request_key: crypto.randomUUID() } };
        setPending(attempt);
      }
      const result = await api('/api/bookings', { method: 'POST', body: attempt.body });
      setConfirmation({ ...result, guestName: guestName.trim(), guestPhone: guestPhone.trim() });
      setPending(null);
    } catch (failure) {
      if (failure.status === 409) setPending(null);
      setMessage(failure.message);
    } finally {
      setBusy(false);
      refresh(value => value + 1);
    }
  }
  const scroll = direction => document.getElementById('room-gallery-strip')?.scrollBy({ top: direction * 168, behavior: 'smooth' });
  const gallery = galleries[tier];
  useEffect(() => {
    const strip = document.getElementById('room-gallery-strip');
    if (strip) strip.scrollTop = 0;
  }, [tier]);
  const presets = [['peak', combinations.at(-1), 'Peak'], ['offpeak', combinations[0], 'Off-Peak']];
  const slots = {
    'guest-date-controls': (prop, key, children) => <React.Fragment key={key}>
      <section {...prop}>{children()}</section>
      <details open={calendarOpen} className="rounded-2xl border border-light-outline-variant/60 bg-light-surface-container-lowest/80 p-gutter-sm"
        onToggle={event => setCalendarOpen(event.currentTarget.open)}>
        <summary className="cursor-pointer font-label text-label-lg">30-Day Dynamic Pricing Calendar</summary>
        {calendarOpen && <div className="mt-gutter-sm"><PricingCalendar key={tier}
          data={calendar.data} error={calendar.error} checkIn={checkIn} checkOut={checkOut}
          formatRate={money} onSelect={(start, end) => { setFirst(start); setLast(end); }} /></div>}
      </details>
    </React.Fragment>,
    'guest-up': { onClick: () => setGuests(value => Math.min(maximum, value + 1)), disabled: busy || guests >= maximum },
    'guest-down': { onClick: () => setGuests(value => Math.max(1, value - 1)), disabled: busy || guests <= 1 },
    'guest-display': { children: `${guests} Guests${extraGuests ? ` (+${extraGuests} extra)` : ''}` },
    'checkin-date': { min: dates[0], max: dates.at(-1), value: checkIn || '', onChange: event => setFirst(event.target.value), disabled: busy },
    'checkout-date': { min: checkIn && nextDay(checkIn), max: latest, value: checkOut || '', onChange: event => setLast(event.target.value), disabled: busy },
    'checkout-label': { children: `Check-Out (${nights.length} Nights)` },
    'summary-room': { children: `${display(tier)} · ${nights.length} Nights` },
    'summary-badge': { children: available <= 4 && available > 0 ? 'Limited Rooms' : season === 'offpeak' ? 'Off-Peak' : 'Peak Season' },
    'summary-avg': { children: money(nights.length ? roomTotal / nights.length : null) },
    'summary-nights': { children: nights.length },
    'summary-nightly': { children: money(nights.length ? roomTotal : null) },
    'summary-extra-label': { children: `Fixed Extra-Person Fee (${extraGuests} × ${money(fee)}/night)` },
    'summary-extra': { children: money(extraGuests * fee * nights.length) },
    'summary-total': { children: money(nights.length ? total : null) },
    'breakdown-list': { children: nights.map(row => <div className="flex justify-between" key={row.date}><span>{showDate(row.date)}</span><span>{money(row.live_rate)}</span></div>) },
    'guest-name': { maxLength: 60, value: guestName, disabled: busy, onChange: event => setGuestName(event.target.value) },
    'guest-phone': { maxLength: 20, value: guestPhone, disabled: busy, onChange: event => setGuestPhone(event.target.value) },
    'gallery-up': { onClick: () => scroll(-1) },
    'gallery-down': { onClick: () => scroll(1) },
    'help-step': { children: `1. Pick dates and adjust the guest count to see the fixed ${money(fee)}/night extra-person fee.` },
    'help-step-3': { children: '4. Use Cancel Booking on the confirmation to restore availability.' },
    'gallery-room-name': { children: `${display(tier)} · ${gallery.length} photos (scroll)` },
    book: { onClick: book, disabled: busy || !!error || data?.inventory_source !== 'supabase' || available < 1 },
    'booking-confirm': { hidden: !confirmation },
    'confirm-id': { children: confirmation?.id || '' },
    'confirm-guest': { children: confirmation?.status === 'cancelled' ? 'Booking cancelled · Inventory updated.' : <>
      {confirmation?.guestName && `Booked by ${confirmation.guestName}${confirmation.guestPhone ? ` (${confirmation.guestPhone})` : ''} · `}
      Inventory updated. <button className="underline" disabled={busy} onClick={async () => {
        setBusy(true);
        try {
          const result = await api(`/api/bookings/${encodeURIComponent(confirmation.id)}/cancel`, { method: 'POST', body: {} });
          setConfirmation(previous => ({ ...previous, status: result.status }));
        } catch (failure) { setMessage(failure.message); }
        finally { setBusy(false); refresh(value => value + 1); }
      }}>Cancel Booking</button>
    </> },
  };
  for (let index = 0; index < galleries.Deluxe.length; index++) {
    const suffix = index ? `-${index}` : '';
    const photo = gallery[index];
    slots[`gallery-item${suffix}`] = { hidden: !photo };
    if (photo) {
      const [src, caption] = photo;
      slots[`gallery-photo${suffix}`] = { src, alt: caption };
      slots[`gallery-caption${suffix}`] = { children: caption };
    }
  }
  for (const [value, choice, label] of presets) {
    slots[`season-${value}`] = (prop, key) => <button key={key} {...prop} className={active(prop.className, season === value)}
      onClick={() => chooseSeason(value, choice)} disabled={busy || !choice}>{choice ? `${showDate(choice.start)} – ${showDate(choice.end)} (${label})` : label}</button>;
  }
  tiers.forEach((name, index) => {
    const select = () => { setTier(name); setGuests(value => Math.min(value, data?.room_tiers?.[name]?.maximum || 6)); };
    const row = rows.find(item => item.tier === name && item.date === checkIn);
    slots[index ? `room-${index}` : 'room'] = (prop, key, children) => {
      const base = prop.className.split(' ').filter(value =>
        !['border', 'border-2', 'border-obsidian', 'border-light-surface-container-lowest/90', 'shadow-md', 'shadow-sm'].includes(value)).join(' ');
      return <div {...prop} key={key} className={base + (tier === name ? ' border-2 border-obsidian shadow-md' : ' border border-light-surface-container-lowest/90 shadow-sm')}
        aria-pressed={tier === name} onClick={() => { if (!busy) select(); }}
        onKeyDown={event => { if (!busy && ['Enter', ' '].includes(event.key)) { event.preventDefault(); select(); } }}>
        {children()}
      </div>;
    };
    slots[`room-price-${index}`] = { children: <>{money(row?.live_rate)} <span className="font-body text-body-sm text-light-on-surface-variant">/ night</span></> };
    slots[`room-stock-${index}`] = { children: row ? `${row.available} rooms left` : '—' };
    slots[`room-description-${index}`] = (prop, key, children) => <p {...prop} key={key}>
      {children().map(value => typeof value === 'string' && data?.room_tiers?.[name]
        ? value.replace(/Up to \d+ guests/, `Up to ${data.room_tiers[name].maximum} guests`) : value)}
    </p>;
    slots[`room-tag-${index}`] = { children: row?.available === 0 ? 'Sold Out' : row && row.available <= 4 ? 'Limited Rooms' : season === 'offpeak' ? 'Off-Peak' : 'Peak Season' };
  });
  return <><Stitch page="guest" slots={slots} />{notice(error || message || (data?.inventory_source === 'offline' ? 'Offline forecast · Booking unavailable' : ''))}</>;
}

const cell = 'py-gutter-sm px-gutter-md font-mono text-mono-md text-right tabular-nums';
const pill = 'px-gutter-md py-gutter-xs rounded-full bg-obsidian text-on-obsidian font-label text-label-sm';
const operationCell = 'py-gutter-sm px-gutter-md font-body text-body-sm whitespace-nowrap';
const pageSize = 25;
const statusLabels = { confirmed: 'Confirmed', checked_in: 'Checked In', cancelled: 'Cancelled' };
const auditLabels = {
  booking: 'Booking Confirmed', cancellation: 'Booking Cancelled', check_in: 'Guest Checked In',
  manual_apply: 'AI Rate Applied', rate_lock: 'Rate Locked', rate_unlock: 'Rate Unlocked',
  sync_all: 'Sync All to AI Recommended',
  auto_pilot_apply: 'Auto-Pilot rate published',
  pricing_mode_changed: 'Pricing mode changed',
  flash_rush: 'Simulate Flash Rush',
  demo_reset: 'Reset Demo Data',
  rate_undo: 'Rate publication undone',
  event_added: 'Local Event Added', event_removed: 'Local Event Removed',
  competitor_change: 'Competitor Rate Updated',
};
const istTimestamp = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata', dateStyle: 'short', timeStyle: 'short',
});
const driverLabels = {
  forecast: 'Forecast Occupancy', occupancy: 'On-the-Books Occupancy', spillover: 'Room Tier Spillover',
  local_event: 'Local Event Boost',
  competitor: 'Competitor Rates', velocity: 'Booking Velocity', early_pickup: 'Early Booking Pickup',
  damping: 'Conflict Override', late_shortfall: 'Late Booking Shortfall',
  floor: 'Floor Guardrail Protection', bounds: 'Rate Guardrail Protection', rounding: 'Rate Rounding',
  tier_ladder: 'Room Tier Price Ladder', shock: 'Demand Shock', dynamic_cap: 'Demand Adjustment Cap',
};
const signed = value => `${value > 0 ? '+' : ''}${percent(value)}`;
const rateDelta = row => row ? row.recommended_rate / row.base_rate - 1 : 0;
const rateBadge = row => row ? `${rateDelta(row) < 0 ? '↓' : '↑'} ${signed(rateDelta(row))}` : '—';
function DriverBar({ name, value, base }) {
  const share = base ? value / base : 0;
  const color = share < 0 ? 'bg-discount' : 'bg-surge';
  return <div className="flex flex-col gap-1">
    <div className="flex justify-between font-body text-body-sm">
      <span className="text-light-on-surface">{driverLabels[name] || name.replaceAll('_', ' ')}</span>
      <span className={`font-mono tabular-nums ${share < 0 ? 'text-discount' : 'text-surge'}`}>{signed(share)}</span>
    </div>
    <div className="w-full h-2.5 rounded-full bg-light-surface-container-high overflow-hidden">
      <div className={`h-full rounded-full ${color}`} style={{ width: `${Math.min(100, Math.abs(share) * 300)}%` }} />
    </div>
  </div>;
}

function useBookingActions(refresh) {
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState(null);
  async function run(id, action) {
    setBusy(true);
    setOutcome(null);
    try {
      await api(`/api/bookings/${encodeURIComponent(id)}/${action}`, { method: 'POST', body: {} });
      setOutcome({ success: true, message: action === 'check-in'
        ? 'Checked in · Audit log updated.' : 'Booking cancelled · Inventory updated.' });
    } catch (error) {
      setOutcome({ success: false, message: error.message });
    } finally {
      setBusy(false);
      refresh(value => value + 1);
    }
  }
  return { busy, message: outcome?.message, success: outcome?.success, dismiss: () => setOutcome(null), run };
}

function BookingActions({ booking, businessDate, actions, error, cancelLabel = 'Cancel Booking' }) {
  if (booking.status !== 'confirmed') return '—';
  return <div className="inline-flex gap-gutter-xs">
    <button className={pill} disabled={!!error || actions.busy || booking.check_in !== businessDate}
      onClick={() => actions.run(booking.id, 'check-in')}>Check In</button>
    <button className="px-gutter-sm py-gutter-xs rounded-full border border-light-outline-variant font-label text-label-sm"
      disabled={!!error || actions.busy} onClick={() => actions.run(booking.id, 'cancel')}>{cancelLabel}</button>
  </div>;
}

function BookingStatus({ status }) {
  const color = status === 'checked_in' ? 'bg-surge-container text-on-surge-container'
    : status === 'cancelled' ? 'bg-discount-container text-on-discount-container'
      : 'bg-light-surface-container text-light-on-surface';
  return <span className={`rounded-full px-gutter-sm py-gutter-xs font-label text-label-sm ${color}`}>{statusLabels[status] || status}</span>;
}

function EmptyRow({ columns, children }) {
  return <tr><td colSpan={columns} className="p-gutter-md font-body text-body-sm text-light-on-surface-variant">{children}</td></tr>;
}

function PageRow({ columns, offset, setOffset, next }) {
  if (!offset && !next) return null;
  return <tr><td colSpan={columns} className="p-gutter-md">
    <div className="flex items-center gap-gutter-sm">
      <button className={pill} disabled={!offset} onClick={() => setOffset(offset - pageSize)}>Previous</button>
      <span className="font-mono text-mono-sm">Page {offset / pageSize + 1}</span>
      <button className={pill} disabled={!next} onClick={() => setOffset(offset + pageSize)}>Next</button>
    </div>
  </td></tr>;
}

function HistoricalUpload({ design, children, activeVersion, refresh }) {
  const picker = useRef(null);
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState(null);
  const [failure, setFailure] = useState(null);
  const [message, setMessage] = useState('');

  async function upload(file) {
    if (!file || busy) return;
    setPreview(null);
    setFailure(null);
    setMessage('');
    if (!file.name.toLowerCase().endsWith('.csv') || file.size > 2 * 1024 * 1024) {
      setFailure({ message: 'Choose one CSV file of at most 2 MiB.' });
      return;
    }
    const form = new FormData();
    form.append('file', file);
    setBusy(true);
    try {
      setPreview(await api('/api/upload-csv', { method: 'POST', body: form, timeoutMs: 120000 }));
      setMessage('Candidate trained. Review the validation results before activating.');
    } catch (error) {
      setFailure(typeof error.details === 'object' && error.details ? error.details : { message: error.message });
    } finally {
      setBusy(false);
    }
  }

  async function activate() {
    setBusy(true);
    setFailure(null);
    setMessage('');
    try {
      await api('/api/model-runs/' + encodeURIComponent(preview.version) + '/activate', { method: 'POST' });
      setMessage('Model activated · Recommendations refreshed.');
      refresh(value => value + 1);
    } catch (error) {
      setFailure({ message: error.message });
    } finally {
      setBusy(false);
    }
  }

  const metrics = preview?.metrics;
  const coverage = metrics?.coverage || failure?.coverage;
  return <div {...design} onDragOver={event => event.preventDefault()} onDrop={event => {
    event.preventDefault();
    if (event.dataTransfer.files.length === 1) upload(event.dataTransfer.files[0]);
    else setFailure({ message: 'Drop one CSV file at a time.' });
  }}>
    {children}
    <input type="file" ref={picker} accept=".csv,text/csv" className="hidden" onChange={event => {
      const file = event.target.files[0];
      event.target.value = '';
      upload(file);
    }} />
    <button type="button" className={pill} disabled={busy} onClick={() => picker.current?.click()}>
      {busy ? 'Processing…' : 'Choose CSV'}
    </button>
    {failure && <div role="alert" className="w-full text-left font-body text-body-sm text-light-error">
      <p>{failure.message}</p>
      <ul>{failure.errors?.slice(0, 8).map(item => <li key={item.row}>Row {item.row}: {item.message}</li>)}</ul>
    </div>}
    {message && <p role="status" className="font-body text-body-sm text-light-on-surface">{message}</p>}
    {metrics && <div className="w-full text-left font-body text-body-sm">
      <p className="font-title text-title-sm">Validation and forecast preview</p>
      <p>History: {metrics.history_start} – {metrics.history_end}</p>
      <p>XGBoost MAE: {metrics.xgboost.mae_rooms.toFixed(2)} rooms · WAPE: {percent(metrics.xgboost.wape)}</p>
      <p>Weekday baseline MAE: {metrics.weekday_baseline.mae_rooms.toFixed(2)} rooms</p>
    </div>}
    {coverage && <div className="w-full overflow-x-auto text-left"><table className="w-full font-body text-body-sm">
      <thead><tr><th>Tier</th><th>Days</th><th>Gaps</th><th>Train / validation / test</th>{metrics && <th>Forecast occupancy</th>}</tr></thead>
      <tbody>{Object.entries(coverage).map(([name, item]) => {
        const projection = preview?.forecast_preview?.[name];
        return <tr key={name}><td>{display(name)}</td><td>{item.days}</td><td>{item.gaps}</td>
          <td>{item.train} / {item.validation} / {item.test}</td>
          {metrics && <td>{percent(projection ? projection.room_nights / projection.capacity : null)}</td>}
        </tr>;
      })}</tbody>
    </table></div>}
    {preview && <button type="button" className={pill} disabled={busy || activeVersion === preview.version}
      onClick={activate}>{activeVersion === preview.version ? 'Active model' : 'Activate Model'}</button>}
  </div>;
}

function Admin({ explain = false }) {
  const [revision, refresh] = useState(0);
  const { data, error } = useSnapshot('/api/pricing', revision);
  const pilot = useSnapshot(!explain ? '/api/admin/pricing-mode' : null, revision);
  const params = new URLSearchParams(window.location.search);
  const [tier, setTier] = useState(tiers.includes(params.get('tier')) ? params.get('tier') : 'Deluxe');
  const [tab, setTab] = useState('bookings');
  const [bookingOffset, setBookingOffset] = useState(0);
  const [auditOffset, setAuditOffset] = useState(0);
  const roster = useSnapshot(!explain && tab === 'bookings'
    ? `/api/bookings?limit=${pageSize}&offset=${bookingOffset}` : null, revision);
  const audit = useSnapshot(!explain && tab === 'audit'
    ? `/api/audit-logs?limit=${pageSize + 1}&offset=${auditOffset}` : null, revision);
  const bookingActions = useBookingActions(refresh);
  const [message, setMessage] = useState('');
  const [undo, setUndo] = useState(null);
  const [busy, setBusy] = useState(false);
  const [eventForm, setEventForm] = useState(false);
  const [marketDate, setMarketDate] = useState('');
  const [rushDate, setRushDate] = useState('');
  const pendingRush = useRef(null);
  const pendingReset = useRef(null);
  const [drafts, setDrafts] = useState({});
  const rows = data?.rows.filter(row => row.tier === tier) || [];
  const pending = data?.rows.filter(row => row.sync_pending).length || 0;
  const rushRow = rows.find(row => row.date === rushDate) || rows[0];
  const enabled = data?.inventory_source === 'supabase' && !error && !busy;
  const marketDays = [...new Set(rows.map(row => row.date))];
  const selectedMarketDate = marketDays.includes(marketDate) ? marketDate : marketDays[0];
  const marketConnected = !explain && data?.inventory_source === 'supabase';
  const events = useSnapshot(marketConnected ? '/api/events' : null, revision);
  const marketRates = useSnapshot(marketConnected && selectedMarketDate
    ? `/api/competitors?${new URLSearchParams({ tier, stay_date: selectedMarketDate })}` : null, revision);

  async function editMarket(path, options, success) {
    setBusy(true);
    setMessage('');
    setUndo(null);
    try {
      await api(path, options);
      setMessage(success);
      return true;
    } catch (failure) {
      setMessage(failure.message);
      return false;
    } finally {
      setBusy(false);
      refresh(value => value + 1);
    }
  }
  async function simulateRush() {
    if (!rushRow || !enabled) return;
    const sameTarget = pendingRush.current?.tier === tier && pendingRush.current?.stay_date === rushRow.date;
    const body = sameTarget ? pendingRush.current : {
      tier, stay_date: rushRow.date, version: rushRow.version, request_key: crypto.randomUUID(),
    };
    pendingRush.current = body;
    setBusy(true);
    setMessage('');
    setUndo(null);
    try {
      const result = await api('/api/admin/flash-rush', { method: 'POST', body });
      pendingRush.current = null;
      const rooms = result.added === 1 ? 'room' : 'rooms';
      setMessage(result.added
        ? `${display(result.tier)} · ${showDate(result.date)} · ${result.added} simulated ${rooms} booked · ${result.available} available`
        : `${display(result.tier)} · ${showDate(result.date)} · No rooms available for Flash Rush`);
    } catch (failure) {
      if (failure.status >= 400 && failure.status < 500) pendingRush.current = null;
      setMessage(failure.message);
    } finally {
      setBusy(false);
      refresh(value => value + 1);
    }
  }
  async function resetDemo() {
    if (!enabled || !pilot.data?.epoch || pilot.error) return;
    if (!window.confirm('Reset demo bookings, rates, and market inputs? Audit history will be preserved.')) return;
    const body = pendingReset.current ?? { generation: crypto.randomUUID(), epoch: pilot.data.epoch };
    pendingReset.current = body;
    setBusy(true);
    setMessage('');
    setUndo(null);
    try {
      const result = await api('/api/admin/reset-demo', { method: 'POST', body });
      pendingReset.current = null;
      pendingRush.current = null;
      setBookingOffset(0);
      setAuditOffset(0);
      setDrafts({});
      setEventForm(false);
      setTier('Standard');
      setRushDate(result.flash_rush_date);
      setMessage('Demo data reset');
    } catch (failure) {
      if (failure.status >= 400 && failure.status < 500) pendingReset.current = null;
      setMessage(failure.message);
    } finally {
      setBusy(false);
      refresh(value => value + 1);
    }
  }
  async function update(row, lock) {
    setBusy(true);
    setUndo(null);
    try {
      const result = await api(lock ? '/api/pricing/lock' : '/api/pricing/apply', {
        method: lock ? 'PATCH' : 'POST',
        body: { tier, stay_date: row.date, version: row.version,
          ...(lock ? { locked: !row.locked } : { recommended_rate: row.recommended_rate }) },
      });
      setMessage(lock ? (row.locked ? 'Rate unlocked' : 'Rate locked') : 'Rate published');
      if (!lock && result.audit_id) {
        setUndo({ id: result.audit_id, tier: row.tier, stay_date: row.date,
          old_rate: row.live_rate, new_rate: result.live_rate });
        if (!explain) setMessage('');
      }
    } catch (failure) {
      setMessage(failure.message);
    } finally {
      setBusy(false);
      refresh(value => value + 1);
    }
  }
  async function syncAll() {
    setBusy(true);
    setMessage('');
    setUndo(null);
    try {
      const candidates = data.rows.filter(row => row.live_rate !== row.recommended_rate || row.sync_pending);
      const result = await api('/api/pricing/sync-all', {
        method: 'POST',
        body: { rows: candidates.map(row => ({
          tier: row.tier, stay_date: row.date, version: row.version, recommended_rate: row.recommended_rate,
        })) },
      });
      const counts = {};
      for (const row of result.rows) {
        if (row.status !== 'published') counts[row.status] = (counts[row.status] || 0) + 1;
      }
      const skipped = Object.entries(counts).map(([reason, count]) => `${count} ${reason.replaceAll('_', ' ')}`).join(', ');
      const label = result.published === 1 ? 'rate' : 'rates';
      setMessage(`${result.published} ${label} published${result.capped ? ` · ${result.capped} capped` : ''}${result.skipped ? ` · ${result.skipped} skipped (${skipped})` : ''}`);
    } catch (failure) {
      setMessage(failure.message);
    } finally {
      setBusy(false);
      refresh(value => value + 1);
    }
  }
  async function undoRate() {
    if (!undo || !enabled) return;
    setBusy(true);
    try {
      const result = await api(`/api/audit-logs/${encodeURIComponent(undo.id)}/undo`, { method: 'POST' });
      setUndo(null);
      setMessage(result.already_undone ? 'Rate publication already undone' : `Rate restored to ${money(result.live_rate)}`);
    } catch (failure) {
      if (failure.status >= 400 && failure.status < 500) setUndo(null);
      setMessage(failure.message);
    } finally {
      setBusy(false);
      refresh(value => value + 1);
    }
  }
  const row = rows.find(item => item.date === params.get('date')) || rows[0];
  useEffect(() => {
    if (!explain) return;
    const drawer = document.querySelector('[data-ui="rate-drawer"]');
    drawer.querySelector('[aria-label="Close drawer"]').focus();
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const handleKey = event => {
      if (event.key === 'Escape') window.location.assign('/admin');
      if (event.key !== 'Tab') return;
      const controls = [...drawer.querySelectorAll('a[href], button:not(:disabled)')];
      const first = controls[0];
      const last = controls.at(-1);
      if (event.shiftKey ? document.activeElement === first : document.activeElement === last) {
        event.preventDefault();
        (event.shiftKey ? last : first).focus();
      }
    };
    window.addEventListener('keydown', handleKey);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener('keydown', handleKey);
    };
  }, [explain]);
  if (explain) {
    const drivers = Object.entries(row?.adjustments_inr || {}).filter(([, value]) => value !== 0);
    const upward = drivers.reduce((sum, [, value]) => sum + Math.max(value, 0), 0);
    const downward = drivers.reduce((sum, [, value]) => sum + Math.min(value, 0), 0);
    const total = upward - downward || 1;
    const trough = rows.reduce((lowest, candidate) => rateDelta(candidate) < rateDelta(lowest) ? candidate : lowest, null);
    const troughDrivers = Object.entries(trough?.adjustments_inr || {})
      .filter(([, value]) => value !== 0).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
    const modelDrivers = Object.entries(row?.shap_rooms || {})
      .filter(([, value]) => Math.abs(value) >= 0.01)
      .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).slice(0, 5);
    const background = {};
    for (let index = 0; index < 6; index++) {
      const preview = rows[Math.floor(index / 2)];
      background[index ? `drawer-background-value-${index}` : 'drawer-background-value'] = {
        children: preview ? (index % 2
          ? `${percent(preview.booked_rooms / preview.capacity)} Occ · ${money(preview.recommended_rate)}`
          : `${showDate(preview.date)} · ${display(tier)}`) : '—',
      };
    }
    return <><Stitch page="drawer" slots={{
    ...background,
    'rate-drawer': { style: { width: 'calc(100% - 2rem)' } },
    'drawer-background-nav': { inert: true },
    'drawer-content': (prop, key, children) => <div {...prop} key={key}>{children()}
      {modelDrivers.length > 0 && <details className="rounded-xl border border-light-outline-variant/60 p-gutter-md">
        <summary className="cursor-pointer font-title text-title-sm">Model forecast factors</summary>
        <p className="mt-gutter-xs font-body text-body-sm text-light-on-surface-variant">
          Largest contributions to predicted rooms at the model input rate
        </p>
        <dl className="mt-gutter-sm grid grid-cols-[1fr_auto] gap-gutter-xs font-body text-body-sm">
          {modelDrivers.map(([name, value]) => <React.Fragment key={name}>
            <dt className="capitalize">{name.replaceAll('_', ' ')}</dt>
            <dd className="font-mono tabular-nums">{value > 0 ? '+' : ''}{value.toFixed(2)} rooms</dd>
          </React.Fragment>)}
        </dl>
      </details>}
    </div>,
    'drawer-title': { children: `${showDate(row?.date)} · ${display(tier)}` },
    'drawer-rate': { children: <>Base {money(row?.base_rate)} → AI Suggested <span className="font-mono font-semibold text-light-on-surface tabular-nums">{money(row?.recommended_rate)}</span></> },
    'drawer-delta': { children: rateBadge(row) },
    'drawer-action': (prop, key) => <button key={key} className={prop.className} disabled={!enabled || !row}
      onClick={() => update(row, true)}>{row?.locked ? 'Unlock Current Rate' : 'Lock Current Rate'}</button>,
    'drawer-action-1': (prop, key) => <button key={key} className={prop.className}
      disabled={!enabled || !row || row.locked || row.live_rate === row.recommended_rate}
      onClick={() => update(row, false)}>Apply AI Rate ({money(row?.recommended_rate)})</button>,
    'net-delta': { children: `Net Delta: ${row ? signed(rateDelta(row)) : '—'}` },
    'pressure-bar': { style: { width: `${upward / total * 100}%` } },
    'pressure-bar-1': { style: { width: `${-downward / total * 100}%` } },
    'pressure-total': { children: `Upward Drivers: ${row ? signed(upward / row.base_rate) : '—'}` },
    'pressure-total-1': { children: `Downward Drivers: ${row ? signed(downward / row.base_rate) : '—'}` },
    conflict: { hidden: !row?.adjustments_inr.damping },
    'peak-drivers': { children: drivers.map(([name, value]) => <DriverBar key={name} name={name} value={value} base={row.base_rate} />) },
    'trough-delta': { children: rateBadge(trough) },
    'trough-caption': { children: trough ? `${showDate(trough.date)} · ${display(tier)} (${money(trough.base_rate)} → ${money(trough.recommended_rate)})` : 'No lower-rate date in this forecast.' },
    'trough-driver': (prop, key) => troughDrivers[0] && <DriverBar key={key} name={troughDrivers[0][0]} value={troughDrivers[0][1]} base={trough.base_rate} />,
    'trough-driver-1': (prop, key) => troughDrivers[1] && <DriverBar key={key} name={troughDrivers[1][0]} value={troughDrivers[1][1]} base={trough.base_rate} />,
    }} />{notice(error || message)}</>;
  }
  const slots = {
    ...Object.fromEntries([
      ['mode-copilot', 'co_pilot', 'Co-Pilot'],
      ['mode-autopilot', 'auto_pilot', 'Auto-Pilot'],
    ].map(([id, mode, label]) => [id, (prop, key, children) => {
      const selected = (pilot.data?.mode ?? 'co_pilot') === mode;
      return <button {...prop} key={key} className={active(prop.className, selected)}
        aria-pressed={selected} disabled={!enabled || !pilot.data?.epoch || Boolean(pilot.error)}
        onClick={() => !selected && editMarket('/api/admin/pricing-mode', {
          method: 'PATCH', body: { mode, epoch: pilot.data.epoch },
        }, `${label} enabled`)}>{children()}</button>;
    }])),
    'flash-rush': (prop, key, children) => <React.Fragment key={key}>
      <label className="inline-flex items-center gap-gutter-xs font-label text-label-sm">
        Flash Rush date
        <select className="rounded-full font-mono text-mono-sm" value={rushRow?.date || ''}
          disabled={!enabled || !rows.length} onChange={change => setRushDate(change.target.value)}>
          {rows.map(row => <option key={row.date} value={row.date}>{showDate(row.date)}</option>)}
        </select>
      </label>
      <button {...prop} onClick={simulateRush} disabled={!enabled || !rushRow}>{children()}</button>
    </React.Fragment>,
    'add-event': { onClick: () => setEventForm(open => !open), disabled: !enabled, 'aria-expanded': eventForm },
    'event-list': { children: <>
      {eventForm && <form className="flex flex-col gap-gutter-sm p-gutter-sm rounded-md bg-light-surface-container-low border border-light-outline-variant/50"
        onSubmit={async change => {
          change.preventDefault();
          const fields = new FormData(change.currentTarget);
          if (await editMarket('/api/events', { method: 'POST', body: {
            title: fields.get('title'), start: fields.get('start'), end: fields.get('end'), boost: Number(fields.get('boost')),
          } }, 'Event added · Recommendations refreshed.')) setEventForm(false);
        }}>
        <label className="flex flex-col font-label text-label-sm">Event name
          <input name="title" type="text" required maxLength={80} className="mt-1 rounded-sm" disabled={!enabled} />
        </label>
        <div className="grid grid-cols-2 gap-gutter-sm">
          <label className="flex flex-col font-label text-label-sm">Start date
            <input name="start" type="date" defaultValue={selectedMarketDate} min={marketDays[0]} max={marketDays.at(-1)}
              required className="mt-1 w-full rounded-sm" disabled={!enabled} />
          </label>
          <label className="flex flex-col font-label text-label-sm">End date
            <input name="end" type="date" defaultValue={selectedMarketDate} min={marketDays[0]} max={marketDays.at(-1)}
              required className="mt-1 w-full rounded-sm" disabled={!enabled} />
          </label>
        </div>
        <label className="flex flex-col font-label text-label-sm">Demand boost (%)
          <input name="boost" type="number" min="1" max="100" required defaultValue={20} className="mt-1 rounded-sm" disabled={!enabled} />
        </label>
        <div className="flex gap-gutter-xs">
          <button className={pill} disabled={!enabled}>Add Event</button>
          <button type="button" className="px-gutter-sm font-label text-label-sm" onClick={() => setEventForm(false)}>Cancel</button>
        </div>
      </form>}
      {events.data?.map(item => <div key={item.id} className="flex items-center justify-between p-gutter-sm rounded-md bg-light-surface-container-low border border-light-outline-variant/50">
        <div>
          <p className="font-label text-label-lg text-light-on-surface">{item.title}</p>
          <p className="font-body text-body-sm text-light-on-surface-variant">{showDate(item.start_date)} – {showDate(item.end_date)} · {item.start_date <= data.as_of ? 'Active' : 'Scheduled'}</p>
        </div>
        <div className="flex items-center gap-gutter-xs">
          <span className="px-gutter-sm py-gutter-xs rounded-full bg-surge-container text-on-surge-container font-mono text-mono-sm tabular-nums">+{item.demand_boost_pct}%</span>
          <button type="button" aria-label="Remove event" title={item.title} disabled={!enabled}
            className="w-7 h-7 rounded-full text-light-on-surface-variant hover:text-light-on-surface hover:bg-light-surface-container inline-flex items-center justify-center"
            onClick={() => editMarket('/api/events/' + encodeURIComponent(item.id), { method: 'DELETE' }, 'Event removed · Recommendations refreshed.')}>
            <span className="material-symbols-outlined text-body-md" aria-hidden="true">close</span>
          </button>
        </div>
      </div>)}
      {!events.data?.length && !eventForm && <p className="font-body text-body-sm text-light-on-surface-variant">{events.error || (marketConnected ? 'No active or scheduled events.' : 'Connect Supabase to manage events.')}</p>}
    </> },
    'competitor-caption': { children: <>Nearby Tirupati comp-set live ADR
      <label className="mt-gutter-xs flex items-center justify-between gap-gutter-xs">Stay date
        <select className="rounded-sm font-mono text-mono-sm" value={selectedMarketDate || ''}
          disabled={!marketDays.length || busy} onChange={change => setMarketDate(change.target.value)}>
          {marketDays.map(day => <option key={day} value={day}>{showDate(day)}</option>)}
        </select>
      </label>
      {marketRates.error && <span role="status">{marketRates.error}</span>}
    </> },
    'sync-all': { onClick: syncAll, disabled: !enabled || !pending },
    'reset-demo': { onClick: resetDemo, disabled: !enabled || !pilot.data?.epoch || Boolean(pilot.error) },
    'sync-all-label': { children: `Sync All to AI Recommended (${pending} pending)` },
    'tier-picker': { children: <label><span className="sr-only">Room tier</span><select value={tier} onChange={event => setTier(event.target.value)}>{tiers.map(name => <option key={name} value={name}>{display(name)}</option>)}</select> · Base {money(rows[0]?.base_rate)}</label> },
    'guardrail-fee': { children: `Fixed Extra-Person Fee: ${money(data?.room_tiers?.[tier]?.fee)} / night (Flat)` },
    'guardrail-rows': { children: Object.entries(data?.room_tiers || {}).map(([name, rule]) =>
      <tr key={name}><th scope="row" className="py-gutter-sm px-gutter-sm text-left">{name}</th>
        {[money(rule.base), money(rule.floor), money(rule.ceiling), `${rule.rooms} keys`, `${rule.included} / ${rule.maximum}`, `${rule.cancellation_pct}%`, `${money(rule.fee)} / night`]
          .map((value, index) => <td key={index} className={cell}>{value}</td>)}
      </tr>) },
    'pricing-rows': { children: rows.map(row => <tr key={row.date} className="hover:bg-light-surface-container-low/80">
      <td className="py-gutter-sm px-gutter-md font-body text-body-md"><a className="hover:underline" href={`/admin/explainability?${new URLSearchParams({ tier, date: row.date })}`}>{showDate(row.date)}</a></td>
      <td className="py-gutter-sm px-gutter-md"><span className="rounded-full bg-light-surface-container px-gutter-sm py-gutter-xs font-label text-label-sm whitespace-nowrap">{row.available === 0 ? 'Sold Out' : (row.adjustments_inr.early_pickup > 0 || row.adjustments_inr.velocity > 0) ? 'Booking Rush' : row.event_boost_pct > 0 ? 'Local Event' : 'Forecast'}</span></td>
      <td className={cell}>{percent(row.booked_rooms / row.capacity)}</td>
      <td className={cell}>{money(row.live_rate)}</td>
      <td className={cell}>{money(row.recommended_rate)} <span className="rounded-full bg-surge-container px-gutter-sm py-gutter-xs">{percent(row.recommended_rate / row.live_rate - 1)}</span></td>
      <td className={cell}><div className="inline-flex items-center gap-gutter-xs">
        <button className={pill} disabled={!enabled || row.locked || row.live_rate === row.recommended_rate} onClick={() => update(row, false)}>Apply</button>
        <button className="w-8 h-8 rounded-full border border-light-outline-variant/70 inline-flex items-center justify-center" aria-label={row.locked ? 'Unlock rate' : 'Lock rate'} disabled={!enabled} onClick={() => update(row, true)}><span className="material-symbols-outlined" aria-hidden="true">{row.locked ? 'lock' : 'lock_open'}</span></button>
      </div></td>
    </tr>) },
    'pricing-scroll': { tabIndex: 0, role: 'region', 'aria-label': 'Nightly rates',
      className: 'w-full max-h-60 overflow-auto outline-offset-[-2px]' },
    'pricing-head': { className: 'sticky top-0 z-10 bg-light-surface-container' },
    'sample-csv': { onClick: () => window.location.assign('/api/sample-csv') },
    'csv-caption': { children: 'Preview a 30-day demand model' },
    'csv-dropzone': (prop, key, children) => <HistoricalUpload key={key} design={prop}
      activeVersion={data?.model_version} refresh={refresh}>{children()}</HistoricalUpload>,
    'tab-btn-bookings': (prop, key) => <button {...prop} key={key} className={active(prop.className, tab === 'bookings')} aria-selected={tab === 'bookings'} onClick={() => setTab('bookings')}>Live Bookings{roster.data ? ` (${roster.data.total})` : ''}</button>,
    'tab-btn-audit': (prop, key) => <button {...prop} key={key} className={active(prop.className, tab === 'audit')} aria-selected={tab === 'audit'} onClick={() => setTab('audit')}>Immutable Audit Log</button>,
    'panel-bookings': { hidden: tab !== 'bookings' },
    'panel-audit': { hidden: tab !== 'audit' },
    'booking-rows': { children: <>
      {roster.data?.rows.map(booking => <tr key={booking.id}>
        <td className={operationCell}><span className="font-mono" title={booking.id}>#{booking.id.slice(0, 8)}</span></td>
        <td className={operationCell}>{booking.simulated_rush ? 'Flash Rush' : 'Demo guest'}</td>
        <td className={operationCell}>{display(booking.tier)}<br />{showDate(booking.check_in)} – {showDate(booking.check_out)}</td>
        <td className={operationCell}>{booking.guests}</td>
        <td className={operationCell}>{money(booking.fee_total)}</td>
        <td className={operationCell}>{money(booking.total_amount)}</td>
        <td className={operationCell}><BookingStatus status={booking.status} /></td>
        <td className={operationCell}><BookingActions booking={booking}
          businessDate={roster.data.business_date} error={roster.error} actions={bookingActions} /></td>
      </tr>)}
      {!roster.data?.rows.length && <EmptyRow columns={8}>{roster.error || (roster.data ? 'No bookings to show.' : 'Loading bookings…')}</EmptyRow>}
      <PageRow columns={8} offset={bookingOffset} setOffset={setBookingOffset}
        next={bookingOffset + pageSize < (roster.data?.total || 0)} />
    </> },
    'audit-rows': { children: <>
      {audit.data?.slice(0, pageSize).map(entry => <tr key={entry.id}>
        <td className={operationCell}>{istTimestamp.format(new Date(entry.created_at))} IST</td>
        <td className={operationCell}>{auditLabels[entry.trigger_event] || entry.trigger_event}<br />{display(entry.tier)}{entry.stay_date && ` · ${showDate(entry.stay_date)}`}</td>
        <td className={operationCell}>{entry.can_undo
          ? <button type="button" title="Select this rate change to undo" disabled={!enabled}
              aria-label={`Select rate change for ${display(entry.tier)} on ${showDate(entry.stay_date)} to undo`}
              className="underline decoration-dotted underline-offset-4"
              onClick={() => { setMessage(''); setUndo(entry); }}>
              {money(entry.old_rate)} → {money(entry.new_rate)}
            </button>
          : entry.old_rate == null || entry.new_rate == null ? '—' : `${money(entry.old_rate)} → ${money(entry.new_rate)}`}</td>
        <td className={operationCell}>{entry.old_rate > 0 && entry.new_rate != null ? percent(entry.new_rate / entry.old_rate - 1) : '—'}</td>
        <td className={operationCell}>{entry.mode === 'co_pilot' ? 'Co-Pilot' : entry.mode === 'auto_pilot' ? 'Auto-Pilot' : '—'}</td>
        <td className="py-gutter-sm px-gutter-md font-body text-body-sm">{Object.entries(entry.driver_summary || {})
          .map(([name, value]) => `${name.replaceAll('_', ' ')}: ${String(value)}`).join(' · ') || '—'}</td>
      </tr>)}
      {!audit.data?.length && <EmptyRow columns={6}>{audit.error || (audit.data ? 'No audit entries to show.' : 'Loading audit log…')}</EmptyRow>}
      <PageRow columns={6} offset={auditOffset} setOffset={setAuditOffset} next={audit.data?.length > pageSize} />
    </> },
    'floating-toast': undo ? {} : { hidden: true, style: { display: 'none' } },
    'toast-message': { children: undo
      ? error || message || `${display(undo.tier)} · ${showDate(undo.stay_date)} · ${money(undo.old_rate)} → ${money(undo.new_rate)}`
      : '' },
    'undo-rate': { onClick: undoRate, disabled: !enabled },
  };
  ['Marasa Sarovar Premiere', 'Fortune Select Grand Ridge', 'Taj Tirupati'].forEach((competitor, index) => {
    const observation = marketRates.data?.find(item => item.competitor === competitor);
    const key = JSON.stringify([tier, selectedMarketDate, competitor]);
    const draft = drafts[key];
    const clear = () => setDrafts(previous => {
      const next = { ...previous };
      delete next[key];
      return next;
    });
    const save = async () => {
      if (!draft || busy) return;
      const rate = Number(draft.value);
      if (rate === observation?.rate) { clear(); return; }
      if (!Number.isInteger(rate) || rate < 1 || rate > 100000) {
        setMessage('Enter a competitor rate between ₹1 and ₹100,000.');
        return;
      }
      await editMarket('/api/competitors', { method: 'PUT', body: {
        tier, stay_date: selectedMarketDate, competitor, rate, observed_at: draft.observedAt,
      } }, 'Competitor rate saved · Recommendations refreshed.');
      clear();
    };
    slots[index ? `competitor-${index}` : 'competitor'] = {
      inputMode: 'numeric', maxLength: 6, placeholder: '—',
      disabled: !enabled || !marketRates.data || !!marketRates.error,
      value: draft?.value ?? (observation ? String(observation.rate) : ''),
      onChange: change => {
        const value = change.target.value;
        setDrafts(previous => ({ ...previous, [key]: {
          value, observedAt: previous[key] ? previous[key].observedAt : observation?.observed_at ?? null,
        } }));
      },
      onBlur: save,
      onKeyDown: change => {
        if (change.key === 'Enter') { change.preventDefault(); change.target.blur(); }
        if (change.key === 'Escape') { change.preventDefault(); clear(); }
      },
    };
  });
  return <><Stitch page="admin" slots={slots} />{!undo && notice(error || message || bookingActions.message || pilot.error || (data?.inventory_source === 'offline' ? 'Offline forecast · Rate updates unavailable' : ''))}</>;
}

function Overview() {
  const [tier, setTier] = useState('all');
  const [mode, setMode] = useState('dynamic');
  const [competitor, setCompetitor] = useState(5);
  const [event, setEvent] = useState(20);
  const [hovered, setHovered] = useState(null);
  const scenarioQuery = new URLSearchParams({
    tier, competitor_delta: competitor, event_boost: event,
  });
  const { data, error } = useSnapshot(`/api/overview?${scenarioQuery}`, 0);
  const values = data ? Object.values(Object.groupBy(data.rows, row => row.date)).map(rows => ({
    date: rows[0].date,
    live: rows.reduce((sum, row) => sum + (mode === 'dynamic' ? row.recommended_rate : row.base_rate), 0) / rows.length,
    base: rows.reduce((sum, row) => sum + row.base_rate, 0) / rows.length,
    occupancy: rows.reduce((sum, row) => sum + row.forecast_rooms, 0) / rows.reduce((sum, row) => sum + row.capacity, 0),
  })) : [];
  const maxRate = Math.ceil(Math.max(1, ...values.map(row => Math.max(row.live, row.base))) / 1000) * 1000;
  const step = 644 / Math.max(1, values.length - 1);
  const x = index => 67 + step * index;
  const y = rate => 245 - rate / maxRate * 215;
  function curve(field) {
    if (!values.length) return '';
    return values.slice(1).reduce((path, row, index) => {
      const midpoint = x(index) + step / 2;
      return `${path} C ${midpoint} ${y(values[index][field])}, ${midpoint} ${y(row[field])}, ${x(index + 1)} ${y(row[field])}`;
    }, `M ${x(0)} ${y(values[0][field])}`);
  }
  const dynamicCurve = curve('live');
  const hoveredRow = hovered == null ? null : values[hovered];
  const ranked = values.map((row, index) => ({ ...row, index })).sort((a, b) => a.live - b.live);
  const callouts = [ranked.at(-1), ranked[0], ranked.at(-2)];
  const capacity = data?.rows.reduce((sum, row) => sum + row.capacity, 0) || 0;
  const keys = capacity / 30;
  const staticRevpar = data && capacity ? data.static_revenue / capacity : null;
  const staticAdr = data?.static_occupancy && capacity ? data.static_revenue / (data.static_occupancy * capacity) : null;
  const relative = (value, baseline) => value == null || !baseline ? '—' : signed(value / baseline - 1);
  const occDifference = data ? (data.occupancy - data.static_occupancy) * 100 : null;
  const slots = {
    'overview-subtitle': { children: `Tirupati Flagship · ${keys || '—'} Keys · 30-Day Dynamic Revenue Forecast` },
    'overview-actions': (prop, key, children) => <div {...prop} key={key}
      className={`${prop.className} min-w-0 max-w-full flex-wrap`}>{children()}</div>,
    'engine-label': { children: `IST (Asia/Kolkata) · ${error ? 'Connection interrupted' : data?.inventory_source === 'supabase' ? 'Engine Live' : 'Offline forecast'}` },
    'kpi-uplift': { children: mode === 'dynamic' && data?.uplift > 0 ? `+${money(data.uplift)}` : money(mode === 'dynamic' ? data?.uplift : 0) },
    'kpi-revpar': { children: money(mode === 'dynamic' ? data?.revpar : staticRevpar) },
    'kpi-adr': { children: money(mode === 'dynamic' ? data?.adr : staticAdr) },
    'kpi-occ': { children: percent(mode === 'dynamic' ? data?.occupancy : data?.static_occupancy) },
    'kpi-uplift-badge': { children: data?.uplift_pct == null ? '—' : signed(data.uplift_pct / 100) },
    'kpi-revpar-badge': { children: relative(data?.revpar, staticRevpar) },
    'kpi-adr-badge': { children: relative(data?.adr, staticAdr) },
    'kpi-occ-badge': { children: occDifference == null ? '—' : `${occDifference > 0 ? '+' : ''}${occDifference.toFixed(1)} pts` },
    'kpi-revpar-note': { children: `Static baseline: ${money(staticRevpar)} / key` },
    'kpi-adr-note': { children: `Static baseline: ${money(staticAdr)}` },
    'kpi-occ-note': { children: data ? `${Math.round((mode === 'dynamic' ? data.occupancy : data.static_occupancy) * keys)} of ${keys} keys avg booked / night` : '—' },
    'chart-bars': { children: values.map((row, index) => <rect key={row.date}
      x={x(index) - 7} y={245 - row.occupancy * 145} width="14" height={row.occupancy * 145} rx="3"
      fill={row.occupancy < .45 ? '#B45309' : '#047857'}
      fillOpacity={row.occupancy < .45 ? '.32' : row.occupancy > .80 ? '.55' : '.22'} />) },
    'dynamic-curve': { d: dynamicCurve },
    'chart-area': { d: dynamicCurve ? `${dynamicCurve} L ${x(values.length - 1)} 245 L ${x(0)} 245 Z` : '' },
    'chart-baseline': { d: curve('base') },
    'demand-svg': {
      tabIndex: 0,
      onPointerMove: change => {
        if (!values.length) return;
        const bounds = change.currentTarget.getBoundingClientRect();
        const chartX = (change.clientX - bounds.left) / bounds.width * 760;
        setHovered(Math.min(values.length - 1, Math.max(0, Math.round((chartX - 67) / step))));
      },
      onPointerLeave: () => setHovered(null),
      onBlur: () => setHovered(null),
      onKeyDown: event => {
        if (!values.length || !['ArrowLeft', 'ArrowRight', 'Escape'].includes(event.key)) return;
        event.preventDefault();
        if (event.key === 'Escape') { setHovered(null); return; }
        const offset = event.key === 'ArrowRight' ? 1 : -1;
        setHovered(current => current == null ? 0 : Math.min(values.length - 1, Math.max(0, current + offset)));
      },
    },
    'chart-tooltip': { hidden: !hoveredRow, style: hoveredRow
      ? { left: `clamp(0px, ${x(hovered) / 760 * 100}%, calc(100% - 11rem))` } : undefined },
    'tt-date': { children: showDate(hoveredRow?.date) },
    'tt-rate': { children: hoveredRow && <>{money(hoveredRow.live)}{' '}
      <span className={hoveredRow.live >= hoveredRow.base ? 'text-surge-container' : 'text-discount-container'}>
        {signed(hoveredRow.live / hoveredRow.base - 1)}
      </span></> },
    'tt-occ': { children: percent(hoveredRow?.occupancy) },
    export: { disabled: !data || Boolean(error),
      onClick: () => window.location.assign(`/api/export.csv?${scenarioQuery}`) },
    'slider-comp': { value: competitor, onChange: change => setCompetitor(Number(change.target.value)) },
    'slider-event': { value: event, onChange: change => setEvent(Number(change.target.value)) },
    'val-comp': { children: `${competitor >= 0 ? '+' : ''}${competitor}%` }, 'val-event': { children: `+${event}%` },
    'sim-badge': { children: data?.scenario.uplift_pct == null ? '—' : percent(data.scenario.uplift_pct / 100) },
    'sim-revenue': { children: money(data?.scenario.uplift) }, 'sim-revpar': { children: money(data?.scenario.revpar) },
  };
  [30, 90, 150, 210].forEach((plotY, index) => {
    slots[index ? `chart-y-${index}` : 'chart-y'] = { children: values.length ? money(maxRate * (245 - plotY) / 215) : '—' };
  });
  [0, 5, 11, 17, 23, 29].forEach((dayIndex, index) => {
    slots[index ? `chart-x-${index}` : 'chart-x'] = { children: showDate(values[dayIndex]?.date) };
  });
  callouts.forEach((row, index) => {
    slots[index ? `chart-dot-${index}` : 'chart-dot'] = { cx: row && x(row.index), cy: row && y(row.live), hidden: !row };
  });
  ['all', ...tiers].forEach((name, index) => {
    slots[index ? `tier-${index}` : 'tier'] = (prop, key) => <button {...prop} key={key} className={active(prop.className, tier === name)} aria-selected={tier === name} onClick={() => setTier(name)}>{name === 'all' ? 'All' : name}</button>;
  });
  for (const value of ['static', 'dynamic']) slots[`btn-mode-${value}`] = (prop, key) =>
    <button {...prop} key={key} className={active(prop.className, mode === value)} onClick={() => setMode(value)}>{value === 'static' ? 'Static vs. Dynamic' : 'Dynamic AI'}</button>;
  return <><Stitch page="overview" slots={slots} />{notice(error)}</>;
}

function Calendar() {
  const { data, error } = useSnapshot('/api/availability', 0);
  const [date, setDate] = useState('');
  const [offset, setOffset] = useState(0);
  const [revision, refresh] = useState(0);
  const selected = date === 'all' ? '' : date || data?.as_of;
  const params = new URLSearchParams({ limit: pageSize, offset });
  if (selected) params.set('check_in', selected);
  const roster = useSnapshot(data ? `/api/bookings?${params}` : null, revision);
  const actions = useBookingActions(refresh);
  const select = value => { setDate(value); setOffset(0); };
  const slots = {
    'calendar-date-jump': { value: selected || '', onChange: event => select(event.target.value || 'all') },
    'stat-date-label': { children: selected ? showDate(selected) : 'All Dates' },
    'stat-event-tag': { children: roster.error ? 'Arrival roster unavailable' : 'Arrival roster · IST' },
    'stat-arrivals': { children: roster.data?.arrivals ?? '—' },
    'stat-pending': { children: roster.data?.confirmed ?? '—' },
    'stat-checkedin': { children: roster.data?.checked_in ?? '—' },
    'roster-heading': { children: `Arrivals & Check-In List · ${selected ? showDate(selected) : 'All Dates'}` },
    'roster-count-pill': { children: roster.data ? `Showing ${roster.data.rows.length} of ${roster.data.total} bookings` : '—' },
    'floating-toast': { hidden: !actions.success },
    'toast-message': { children: actions.message || '' },
    'close-arrival-toast': { onClick: actions.dismiss },
    'checkin-roster-body': { children: <>
      {roster.data?.rows.map(booking => <tr key={booking.id}>
        <td className={operationCell}>{showDate(booking.check_in)}</td>
        <td className={operationCell}>{booking.simulated_rush ? 'Flash Rush' : 'Demo guest'}</td>
        <td className={operationCell}><span className="font-mono" title={booking.id}>#{booking.id.slice(0, 8)}</span></td>
        <td className={operationCell}>{display(booking.tier)}<br />—</td>
        <td className={operationCell}>{booking.guests} guests<br />{showDate(booking.check_in)} – {showDate(booking.check_out)}</td>
        <td className={operationCell}><BookingStatus status={booking.status} /></td>
        <td className={operationCell}><BookingActions booking={booking} cancelLabel="Cancel"
          businessDate={roster.data.business_date} error={roster.error} actions={actions} /></td>
      </tr>)}
      {!roster.data?.rows.length && <EmptyRow columns={7}>{roster.error || (roster.data ? 'No bookings for the selected dates.' : 'Loading arrivals…')}</EmptyRow>}
      <PageRow columns={7} offset={offset} setOffset={setOffset} next={offset + pageSize < (roster.data?.total || 0)} />
    </> },
  };
  const dates = [...new Set(data?.rows.map(row => row.date))];
  const selectedIndex = dates.indexOf(selected);
  const start = selectedIndex < 4 ? 0 : Math.min(selectedIndex, dates.length - 4);
  for (let index = 0; index < 5; index++) {
    const option = index ? dates[start + index - 1] : '';
    const pressed = index ? Boolean(option && selected === option) : date === 'all';
    slots[index ? `calendar-day-${index}` : 'calendar-day'] = (prop, key) => <button {...prop} key={key}
      className={active(prop.className, pressed)} aria-pressed={pressed} disabled={index > 0 && !option}
      onClick={() => select(option || 'all')}>{index ? showDate(option) : 'All Dates'}</button>;
  }
  return <><Stitch page="calendar" slots={slots} />{notice(error || (!actions.success && actions.message))}</>;
}

const page = window.location.pathname;
createRoot(document.getElementById('root')).render(
  <RealtimeRefresh>
    {page === '/book' ? <Guest /> :
      page === '/admin/check-in' ? <Calendar /> :
      page === '/admin/explainability' ? <Admin explain /> :
      page === '/admin' ? <Admin /> : <Overview />}
  </RealtimeRefresh>,
);
