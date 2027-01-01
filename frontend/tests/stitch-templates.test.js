import assert from 'node:assert/strict';
import test from 'node:test';
import { stitchTemplates } from '../stitch-templates.js';

const plugin = stitchTemplates();
const serialized = plugin.load.call({ addWatchFile() {} }, plugin.resolveId('virtual:stitch-templates'));
const screens = JSON.parse(serialized.slice('export default '.length));

function elements(nodes) {
  return nodes.flatMap(node => typeof node === 'string' ? [] : [node, ...elements(node.children)]);
}

test('Stitch chart keeps the source axes, gradient, tooltip and data slots', () => {
  const chart = elements(screens.overview.nodes).find(node => node.props.id === 'demand-svg');
  assert.equal(chart.props.viewBox, '0 0 760 280');
  const nodes = elements(chart.children);
  assert.equal(nodes.filter(node => node.tag === 'line').length, 5);
  assert.equal(nodes.filter(node => node.tag === 'text').length, 10);
  assert.equal(nodes.filter(node => node.tag === 'circle').length, 3);
  assert.ok(nodes.some(node => node.props.id === 'priceArea'));
  assert.ok(nodes.some(node => node.props['data-ui'] === 'chart-area'));
  assert.ok(elements(screens.overview.nodes).some(node => node.props.id === 'chart-tooltip'));
});

test('Stitch drawer and gallery retain their original composition', () => {
  const drawer = elements(screens.drawer.nodes).find(node => node.props.role === 'dialog');
  assert.equal(drawer.props['aria-labelledby'], 'drawer-title');
  assert.equal(drawer.props['data-ui'], 'rate-drawer');
  for (const marker of ['pressure-bar', 'pressure-bar-1', 'peak-drivers', 'trough-caption', 'drawer-action-1']) {
    assert.ok(elements(drawer.children).some(node => node.props['data-ui'] === marker), marker);
  }
  const gallery = elements(screens.guest.nodes).find(node => node.props.id === 'room-gallery-strip');
  assert.equal(elements(gallery.children).filter(node => node.tag === 'img').length, 4);
  assert.equal(elements(gallery.children).filter(node => node.props['data-ui']?.startsWith('gallery-item')).length, 4);
  assert.ok(JSON.stringify(gallery).includes('Private Balcony'));
  assert.ok(JSON.stringify(gallery).includes('Tirumala Hills Morning'));
});

test('the original Admin table exposes its scroll region and header separately', () => {
  const nodes = elements(screens.admin.nodes);
  const scroll = nodes.find(node => node.props['data-ui'] === 'pricing-scroll');
  assert.equal(scroll.props['data-component-type'], 'table');
  assert.ok(elements(scroll.children).some(node => node.tag === 'thead' && node.props['data-ui'] === 'pricing-head'));
});

test('compiled screens contain no scripts or source event handlers', () => {
  for (const screen of Object.values(screens)) {
    for (const node of elements(screen.nodes)) {
      assert.notEqual(node.tag, 'script');
      assert.ok(Object.keys(node.props).every(name => !/^on/i.test(name)));
    }
  }
});

test('Sync All uses the original Stitch action and label', () => {
  const button = elements(screens.admin.nodes).find(node => node.props['data-ui'] === 'sync-all');
  assert.equal(button.tag, 'button');
  assert.ok(button.props.className.includes('bg-obsidian'));
  const label = elements(button.children).find(node => node.props['data-ui'] === 'sync-all-label');
  assert.match(label.children.join(''), /^Sync All to AI Recommended/);
});

test('market editor bindings retain the original competitor names and Add Event action', () => {
  const nodes = elements(screens.admin.nodes);
  assert.ok(nodes.some(node => node.props['data-ui'] === 'add-event'));
  assert.deepEqual(nodes.filter(node => /^competitor(?:-\d+)?$/.test(node.props['data-ui']))
    .map(node => node.props['aria-label']), [
      'Marasa Sarovar Premiere rate', 'Fortune Select Grand Ridge rate', 'Taj Tirupati rate',
    ]);
});

test('historical upload keeps the Stitch drop area and sample download placement', () => {
  const nodes = elements(screens.admin.nodes);
  const dropzone = nodes.find(node => node.props['data-ui'] === 'csv-dropzone');
  assert.ok(dropzone.props.className.includes('border-dashed'));
  assert.ok(JSON.stringify(dropzone).includes('Drop PMS booking export (.csv)'));
  const download = nodes.find(node => node.props['data-ui'] === 'sample-csv');
  assert.ok(JSON.stringify(download).includes('Download Sample CSV'));
});

test('Flash Rush retains its original Stitch action and label', () => {
  const button = elements(screens.admin.nodes).find(node => node.props['data-ui'] === 'flash-rush');
  assert.equal(button.tag, 'button');
  assert.ok(JSON.stringify(button).includes('Simulate Flash Rush (+25% Bookings)'));
});

test('Reset Demo Data retains its original Stitch button and label', () => {
  const button = elements(screens.admin.nodes).find(node => node.props['data-ui'] === 'reset-demo');
  assert.equal(button.tag, 'button');
  assert.equal(button.props['data-component-variant'], 'secondary');
  assert.ok(JSON.stringify(button).includes('Reset Demo Data'));
});

test('Undo uses the original Stitch toast control', () => {
  const toast = elements(screens.admin.nodes).find(node => node.props.id === 'floating-toast');
  const undo = elements(toast.children).find(node => node.props['data-ui'] === 'undo-rate');
  assert.equal(toast.props.role, 'status');
  assert.equal(undo.tag, 'button');
  assert.ok(JSON.stringify(undo).includes('Undo'));
});
