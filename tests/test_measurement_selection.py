"""Exercise the actual JS form functions and request payload, without a live API."""
import subprocess
from pathlib import Path


def test_selected_measurement_controls_form_and_payload():
    source = Path('webapp/static/app.js').read_text()
    functions = source[source.index('const MEASUREMENT_INPUTS ='):source.index('async function uploadPhoto')]
    script = r'''
const assert = require('node:assert/strict');
const ids = ['m-weight', 'm-waist', 'm-hips', 'm-thigh', 'm-chest', 'm-arm'];
const elements = Object.fromEntries(ids.map(id => [id, {id, value: ''}]));
const heading = {};
const form = {querySelector: () => heading};
const extra = {hidden: true, parentElement: form,
  before(input) {input.parentElement = form;},
  appendChild(input) {input.parentElement = this;}};
elements['measure-extra'] = extra;
elements['measure-more'] = {};
elements['m-save'] = {disabled: false};
const document = {getElementById: id => elements[id]};
let requests = [], failure = false;
async function api(url, options) {
  requests.push(JSON.parse(options.body));
  if (failure) throw Error('offline');
  return {norms_updated: false};
}
const haptic = () => {}, toast = () => {}, showArrival = () => {};
const refreshProgress = async () => {}, refresh = async () => {};
'''+functions+r'''
(async () => {
  const expected = [
    ['weight','m-weight','weight_kg','62'],
    ['waist','m-waist','waist_cm','72'],
    ['hips','m-hips','hips_cm','94'],
    ['thigh','m-thigh','thigh_cm','54'],
    ['chest','m-chest','chest_cm','90'],
    ['arm','m-arm','arm_cm','28'],
  ];
  for (const [metric, id, key, value] of expected) {
    for (const other of ids) elements[other].value = '60';
    syncMeasurementInput(metric);
    assert.equal(elements[id].parentElement, form);
    for (const other of ids.filter(x => x !== id)) assert.equal(elements[other].parentElement, extra);
    elements[id].value = value;
    await saveMeasurement();
    assert.deepEqual(requests.at(-1), {[key]: value});
    assert.equal(elements[id].value, '');
    if (metric !== 'weight') assert.equal(elements['m-weight'].value, '60');
    assert.equal(elements['m-save'].disabled, false);
  }
  // Expanded form still supports multiple existing measurements.
  for (const id of ids) elements[id].value = '';
  syncMeasurementInput('waist');
  extra.hidden = false;
  elements['m-weight'].value = '61.5';
  elements['m-waist'].value = '71,5';
  await saveMeasurement();
  assert.deepEqual(requests.at(-1), {weight_kg:'61.5',waist_cm:'71.5'});
  extra.hidden = true;
  elements['m-waist'].value = '70';
  failure = true;
  await saveMeasurement();
  assert.equal(elements['m-waist'].value, '70');
  assert.equal(elements['m-save'].disabled, false);
  // Calories has no measurement field: retain explicit weight units.
  syncMeasurementInput('calories');
  assert.equal(elements['m-weight'].parentElement, form);
  assert.match(heading.textContent, /Вес, кг/);
})().catch(error => { console.error(error); process.exitCode = 1; });
'''
    result = subprocess.run(['node', '-e', script], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
