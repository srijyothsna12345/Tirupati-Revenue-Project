import snapshot from './demo-snapshot.json' with { type: 'json' };

const tiers = snapshot.room_tiers;
const source = { ...snapshot, inventory_source: 'offline' };
const csvFields = ['date', 'tier', 'capacity', 'available', 'live_rate', 'base_rate', 'recommended_rate',
  'competitor_delta_pct', 'event_boost_pct', 'scenario_rate', 'static_revenue', 'dynamic_revenue',
  'scenario_revenue', 'scenario_uplift'];

export default function handler(req, res) {
  res.setHeader('Cache-Control', 'no-store');
  if (req.method !== 'GET') return res.status(405).json({ detail: 'The hosted demo is read-only.' });
  const { resource, tier = 'all' } = req.query;
  if (tier !== 'all' && !Object.hasOwn(tiers, tier)) return res.status(422).json({ detail: 'Unknown room tier.' });
  const rows = source.rows.filter(row => tier === 'all' || row.tier === tier);
  if (resource === 'health') return res.json({ status: 'ready', as_of: source.as_of, inventory_source: 'offline' });
  if (resource === 'pricing-mode') return res.json({ mode: 'co_pilot', epoch: null });
  if (resource === 'pricing') return res.json({ ...source, room_tiers: tiers });
  if (resource === 'availability') return res.json({ ...source, room_tiers: tiers });
  if (resource === 'bookings') return res.json({ business_date: source.as_of, rows: [], total: 0, arrivals: 0, confirmed: 0, checked_in: 0 });
  if (resource === 'audit-logs' || resource === 'events' || resource === 'competitors') return res.json([]);
  if (resource === 'calendar-prices' && tier !== 'all') {
    const days = rows.map(row => ({ ...row, band: row.live_rate < row.base_rate ? 'low' : 'mid' }));
    const windows = days.slice(0, -2).map((day, index) => ({
      check_in: day.date,
      check_out: new Date(Date.parse(day.date) + 3 * 86400000).toISOString().slice(0, 10),
      room_total: days.slice(index, index + 3).reduce((sum, night) => sum + night.live_rate, 0),
    }));
    return res.json({ tier, days, best_value_window: windows.sort((a, b) => a.room_total - b.room_total)[0] });
  }
  if (resource !== 'overview' && resource !== 'export.csv') return res.status(404).json({ detail: 'Demo endpoint unavailable.' });
  const competitor = Number(req.query.competitor_delta ?? 0);
  const event = Number(req.query.event_boost ?? 0);
  if (!Number.isInteger(competitor) || competitor < -20 || competitor > 20 ||
      !Number.isInteger(event) || event < 0 || event > 40) {
    return res.status(422).json({ detail: 'Scenario inputs are outside their allowed ranges.' });
  }
  const scenarios = rows.map(row => {
    const { floor, ceiling } = tiers[row.tier];
    const rate = Math.min(ceiling, Math.max(floor, Math.round(row.recommended_rate * (1 + competitor / 200))));
    const pickup = (price, boost = 1) => Math.min(row.available, row.forecast_rooms * boost * (price / row.base_rate) ** -1.2);
    const staticRooms = pickup(row.base_rate);
    const dynamicRooms = pickup(row.recommended_rate);
    const scenarioRevenue = rate * pickup(rate, 1 + event / 100);
    return { ...row, staticRooms, dynamicRooms, competitor_delta_pct: competitor, event_boost_pct: event,
      scenario_rate: rate, static_revenue: staticRooms * row.base_rate, dynamic_revenue: dynamicRooms * row.recommended_rate,
      scenario_revenue: scenarioRevenue, scenario_uplift: scenarioRevenue - staticRooms * row.base_rate };
  });
  if (resource === 'export.csv') {
    res.setHeader('Content-Disposition', 'attachment; filename="forecast.csv"');
    res.setHeader('Content-Type', 'text/csv; charset=utf-8');
    return res.send([csvFields.join(','), ...scenarios.map(row => csvFields.map(key => row[key]).join(','))].join('\n'));
  }
  const sum = key => scenarios.reduce((total, row) => total + row[key], 0);
  const capacity = sum('capacity');
  const staticRevenue = sum('static_revenue');
  const revenue = sum('dynamic_revenue');
  const occupied = sum('dynamicRooms');
  const scenarioRevenue = sum('scenario_revenue');
  return res.json({ ...source, rows, tier, simulation: true, static_revenue: staticRevenue, dynamic_revenue: revenue,
    uplift: revenue - staticRevenue, uplift_pct: 100 * (revenue - staticRevenue) / staticRevenue,
    revpar: revenue / capacity, adr: revenue / occupied, occupancy: occupied / capacity,
    static_occupancy: sum('staticRooms') / capacity,
    scenario: { uplift: scenarioRevenue - staticRevenue, uplift_pct: 100 * (scenarioRevenue - staticRevenue) / staticRevenue,
      revpar: scenarioRevenue / capacity } });
}
