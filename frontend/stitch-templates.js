import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { parse } from 'parse5';

const folders = {
  guest: 'guest_booking_simulator_book',
  admin: 'admin_control_center_admin',
  overview: 'executive_overview',
  calendar: 'check_in_calendar_admin_check_in',
  drawer: 'explainability_slide_over_drawer',
};
const routes = {
  'ExecutiveOverview.html': '/',
  'AdminControlCenter.html': '/admin',
  'CheckInCalendar.html': '/admin/check-in',
  'ExplainabilityDrawer.html': '/admin/explainability',
  'GuestBookingSimulator.html': '/book',
};
const tags = new Set(('a article aside button circle defs details div figcaption figure footer g h1 h2 h3 h4 header ' +
  'img input label li line linearGradient main nav ol option p path polyline rect section select small span stop strong ' +
  'summary svg table tbody td text th thead tr ul').split(' '));
const attributes = {
  class: 'className', for: 'htmlFor', tabindex: 'tabIndex', viewBox: 'viewBox', viewbox: 'viewBox',
  'stroke-width': 'strokeWidth', 'stroke-dasharray': 'strokeDasharray', 'stroke-linecap': 'strokeLinecap',
  'fill-opacity': 'fillOpacity', 'stroke-opacity': 'strokeOpacity', 'stop-color': 'stopColor',
  'stop-opacity': 'stopOpacity', 'text-anchor': 'textAnchor', 'font-size': 'fontSize', 'font-family': 'fontFamily',
};
const allowed = new Set(('id role title type min max step placeholder alt scope accept colspan width height x y x1 x2 y1 y2 ' +
  'cx cy r rx ry d points fill stroke offset hidden href src value checked').split(' '));

function compile(file, page) {
  const document = parse(readFileSync(file, 'utf8'));
  const attr = (node, name) => node.attrs?.find(item => item.name === name)?.value;
  const children = node => node.childNodes?.filter(child => child.tagName) || [];
  function find(node, matches) {
    return children(node).flatMap(child => [...(matches(child) ? [child] : []), ...find(child, matches)]);
  }
  const body = find(document, node => node.tagName === 'body')[0];
  const by = (name, value, root = body) => find(root, node => attr(node, name) === value);
  const tag = (name, root = body) => find(root, node => node.tagName === name);
  const mark = (nodes, name) => nodes.forEach((node, index) => {
    if (node) node.attrs.push({ name: 'data-ui', value: index ? `${name}-${index}` : name });
  });
  const action = name => find(body, node => attr(node, 'onclick')?.startsWith(name));
  const help = by('aria-label', 'Quick help')[0];
  if (help) {
    mark([help], 'help-button');
    mark([children(help.parentNode)[0]], 'help-panel');
  }
  if (page === 'guest') {
    const checkIn = by('id', 'checkin-date')[0];
    mark([checkIn.parentNode.parentNode], 'guest-date-controls');
    const hasClass = (node, name) => attr(node, 'class')?.split(/\s+/).includes(name);
    const cards = find(body, node => hasClass(node, 'room-card'));
    mark(cards, 'room');
    cards.forEach((card, i) => {
      mark(find(card, node => hasClass(node, 'room-price')), `room-price-${i}`);
      mark(find(card, node => hasClass(node, 'room-tag')), `room-tag-${i}`);
      mark(tag('p', card).slice(0, 1), `room-description-${i}`);
      mark([children(children(card).at(-1)).at(-1)], `room-stock-${i}`);
    });
    mark(by('aria-label', 'Add guest'), 'guest-up');
    mark(by('aria-label', 'Remove guest'), 'guest-down');
    mark(by('aria-label', 'Scroll photos up'), 'gallery-up');
    mark(by('aria-label', 'Scroll photos down'), 'gallery-down');
    mark(tag('li', children(help.parentNode)[0]), 'help-step');
    mark(action('simulateBooking'), 'book');
    const gallery = by('id', 'room-gallery-strip')[0];
    mark(children(gallery), 'gallery-item');
    mark(tag('img', gallery), 'gallery-photo');
    mark(tag('span', gallery), 'gallery-caption');
  } else if (page === 'admin') {
    const pricing = by('aria-label', '30-Day Dynamic Pricing Table')[0];
    const guardrails = by('aria-label', 'Room Tier Guardrails')[0];
    mark(tag('tbody', pricing), 'pricing-rows');
    mark([tag('table', pricing)[0].parentNode], 'pricing-scroll');
    mark(tag('thead', pricing), 'pricing-head');
    mark(tag('tbody', guardrails), 'guardrail-rows');
    mark(tag('span', tag('header', guardrails)[0]), 'guardrail-fee');
    mark(children(tag('header', pricing)[0]).filter(node => node.tagName === 'span'), 'tier-picker');
    mark(action('showToast'), 'sample-csv');
    const uploadLabel = find(body, node => node.tagName === 'p'
      && node.childNodes[0]?.value === 'Drop PMS booking export (.csv)')[0];
    mark([uploadLabel.parentNode], 'csv-dropzone');
    mark([uploadLabel], 'csv-picker-label');
    mark(tag('p', uploadLabel.parentNode).slice(1), 'csv-caption');
    mark(action('addEventRow'), 'add-event');
    mark(action('simulateFlashRush'), 'flash-rush');
    mark(tag('button', by('id', 'floating-toast')[0]), 'undo-rate');
    const competitorInputs = find(body, node =>
      node.tagName === 'input' && /^(Marasa Sarovar Premiere|Fortune Select Grand Ridge|Taj Tirupati) rate$/.test(attr(node, 'aria-label')));
    mark(competitorInputs, 'competitor');
    mark(tag('p', competitorInputs[0].parentNode.parentNode.parentNode).slice(0, 1), 'competitor-caption');
    const syncLabel = find(body, node => node.tagName === 'span'
      && node.childNodes[0]?.value?.startsWith('Sync All to AI Recommended'));
    mark(syncLabel, 'sync-all-label');
    mark(syncLabel.map(node => node.parentNode), 'sync-all');
    const resetLabel = find(body, node => node.tagName === 'span'
      && node.childNodes[0]?.value === 'Reset Demo Data');
    mark(resetLabel.map(node => node.parentNode), 'reset-demo');
    mark(tag('tbody', by('id', 'panel-bookings')[0]), 'booking-rows');
    mark(tag('tbody', by('id', 'panel-audit')[0]), 'audit-rows');
    for (const node of [...by('id', 'event-list'), ...tag('tbody', by('id', 'panel-bookings')[0]),
      ...tag('tbody', by('id', 'panel-audit')[0])]) node.childNodes = [];
  } else if (page === 'calendar') {
    by('id', 'checkin-roster-body')[0].childNodes = [];
    mark(action('filterByDate'), 'calendar-day');
    mark(tag('button', by('id', 'floating-toast')[0]), 'close-arrival-toast');
  } else if (page === 'overview') {
    mark(action('exportCsvNotice').map(node => node.parentNode), 'overview-actions');
    mark(action('export'), 'export');
    mark(action('selectTier'), 'tier');
    mark(tag('p', tag('header', tag('main')[0])[0]).slice(0, 1), 'overview-subtitle');
    mark(find(body, node => node.tagName === 'span' && node.childNodes[0]?.value?.includes('Engine Live')), 'engine-label');
    ['uplift', 'revpar', 'adr', 'occ'].forEach(name => {
      const value = by('id', `kpi-${name}`)[0];
      const card = value.parentNode.parentNode;
      const badge = find(children(card)[0], node => attr(node, 'data-design-text-token') === 'mono-sm');
      mark(badge, `kpi-${name}-badge`);
      if (name !== 'uplift') mark(children(value.parentNode).slice(1), `kpi-${name}-note`);
    });
    const chart = by('id', 'demand-svg')[0];
    mark(by('fill', 'url(#priceArea)', chart), 'chart-area');
    mark(by('stroke-dasharray', '6 5', chart), 'chart-baseline');
    mark(tag('circle', chart), 'chart-dot');
    mark(tag('text', chart).slice(0, 4), 'chart-y');
    mark(tag('text', chart).slice(4), 'chart-x');
  } else if (page === 'drawer') {
    const drawer = by('role', 'dialog')[0];
    mark([drawer], 'rate-drawer');
    mark(by('aria-label', 'Primary navigation'), 'drawer-background-nav');
    const backdropRows = tag('span', tag('main')[0]);
    mark(backdropRows, 'drawer-background-value');
    const header = tag('header', drawer)[0];
    const content = children(drawer).find(node => node.tagName === 'div');
    mark([content], 'drawer-content');
    const [summary, peak, trough] = children(content);
    const [summaryHeader, summaryBar, summaryTotals, conflict] = children(summary);
    mark(tag('span', summaryHeader).slice(1), 'net-delta');
    mark(children(summaryBar), 'pressure-bar');
    mark(tag('span', summaryTotals), 'pressure-total');
    mark([conflict], 'conflict');
    mark([children(peak)[1]], 'peak-drivers');
    const [troughHeader, troughBody] = children(trough);
    mark(tag('span', troughHeader), 'trough-delta');
    mark(tag('p', troughBody), 'trough-caption');
    mark(children(troughBody).filter(node => node.tagName === 'div'), 'trough-driver');
    mark(tag('p', header), 'drawer-rate');
    mark(tag('span', children(header)[1]).slice(0, 1), 'drawer-delta');
    mark(tag('a', tag('footer', drawer)[0]), 'drawer-action');
  }

  function element(node) {
    if (node.nodeName === '#text') return node.value;
    if (!tags.has(node.tagName)) return null;
    const props = {};
    for (const { name: key, value } of node.attrs) {
      if (key === 'href') {
        props.href = routes[value.split('/').at(-1)];
      } else if (key === 'src') {
        if (/^images\/image_[1-7]\.png$/.test(value)) props.src = '/' + value;
      } else if (key === 'style') {
        const width = /^\s*width:\s*(\d{1,3}%)\s*;?\s*$/.exec(value);
        if (width) props.style = { width: width[1] };
      } else if (key === 'value') {
        props.defaultValue = value;
      } else if (key === 'checked' || key === 'hidden') {
        props[key === 'checked' ? 'defaultChecked' : key] = true;
      } else if (attributes[key] || allowed.has(key) || key.startsWith('aria-') || key.startsWith('data-')) {
        props[attributes[key] || (key === 'colspan' ? 'colSpan' : key)] = value;
      }
    }
    return { tag: node.tagName, props, children: node.childNodes.map(element).filter(x => x !== null) };
  }
  return { title: tag('title', document)[0].childNodes[0].value, body: attr(body, 'class'),
    nodes: body.childNodes.map(element).filter(x => x !== null) };
}

export function stitchTemplates() {
  return {
    name: 'stitch-templates',
    resolveId(id) { if (id === 'virtual:stitch-templates') return '\0' + id; },
    load(id) {
      if (id !== '\0virtual:stitch-templates') return;
      const templates = Object.fromEntries(Object.entries(folders).map(([page, folder]) => {
        const file = new URL(`../design/${folder}/code.html`, import.meta.url);
        this.addWatchFile(fileURLToPath(file));
        return [page, compile(file, page)];
      }));
      return 'export default ' + JSON.stringify(templates);
    },
  };
}
