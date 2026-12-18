/**
 * TM1 MDS Dashboard: Google Sheets backend (Google Apps Script web app).
 *
 * The file "dashboard for TCIM_version 2_Google Sheets.html" reads and writes the sheet "Records"
 * through this script. One row per record (one country, one reporting year). Every answer has its own column.
 *
 * Set-up, once (step by step in "hướng dẫn Google Sheets.txt"):
 *   1. Paste this file into Extensions → Apps Script of an empty Google Sheet, save it.
 *   2. Run setup() once. It creates the sheet "Records" with the header row and checks that text is stored as typed.
 *   3. Deploy → New deployment → Web app. Execute as: Me. Who has access: Anyone. Copy the web app URL.
 *
 * Rules:
 *   - only the 15 countries of the feedback page; reporting year 2000–2100;
 *   - "submit" sends the whole record and works only when every required field is complete. It creates the record
 *     or replaces the earlier version, also a submitted one: the latest submission counts. No history is kept
 *     (File → Version history in Google Sheets still shows earlier values);
 *   - "save" creates or replaces a draft; it cannot turn a submitted record back into a draft.
 * Columns are found by their header text: you may reorder them or add your own columns,
 * but do not rename the headers this script writes.
 *
 * @OnlyCurrentDoc  (the script may open only the spreadsheet it is attached to, no other file in Drive)
 */

const SHEET = 'Records';
const COUNTRIES = ['AUS', 'CHN', 'FJI', 'JPN', 'KHM', 'KOR', 'LAO', 'MNG', 'MYS', 'PHL', 'SGP', 'SLB', 'TON', 'VNM', 'WSM'];
const MAX_TEXT = 5000;

/* Code lists: the dashboard uses the codes, the sheet shows the labels */
const STATUS = { draft: 'Draft', submitted: 'Submitted' };
const ANSWERS = { no: 'No', partial: 'Partially', full: 'Fully' };
const AVAIL = { available: 'Available', partly: 'Partly', not_available: 'Not available' };
const REPORTED = { 'true': 'Reported', 'false': 'Not reported' };
const SOURCES = { claims: 'Insurance claims', his: 'Hospital information system', sentinel: 'Sentinel facilities',
  hh_survey: 'Household survey', fac_survey: 'Facility survey', registry: 'Practitioner registry', other: 'Other' };
const COVERAGE = { national: 'National', subnational: 'Subnational', sentinel: 'Sentinel sites', other: 'Other' };
const METHODS = { direct: 'Direct TM1 coding', mapped: 'Mapped from national classification', mixed: 'Mixed (direct + mapped)', other: 'Other' };
const TYPES = { A: 'A', B: 'B', C: 'C' };

const CRITERIA = [['c1', 'Providers licensed'], ['c2', 'Public facilities'], ['c3', 'Public insurance'],
  ['c4', 'TM codes in classification'], ['c5', 'Routine capture']];
const MDS_ITEMS = [['reporting_year', 'Reporting year'], ['facility_type', 'Facility type'], ['provider_type', 'Provider type'],
  ['encounter_type', 'Encounter type'], ['age_group', 'Age group'], ['sex', 'Sex'], ['tm1_disorder', 'TM1 disorder code'],
  ['tm1_pattern', 'TM1 pattern code'], ['icd11_dx', 'ICD-11 diagnosis'], ['intervention', 'Intervention'],
  ['payment', 'Payment source'], ['coding_method', 'Coding method']];
const INDICATORS = [['i1', 'num', 'I1 Encounters per 1000'], ['i2', 'dist2', 'I2 Facility and provider type'],
  ['i3', 'agesex', 'I3 Age and sex'], ['i4', 'top10', 'I4 Top 10 disorders and patterns'],
  ['i5', 'num', 'I5 Pattern-code proportion (%)'], ['i6', 'num', 'I6 Dual-coding rate (%)']];
const FAC = { hospital: 'Hospital', primary: 'Primary care', private: 'Private TM clinic', other: 'Other' };
const PROV = { tm_phys: 'TM physician', dual: 'Dual-qualified physician', other_tm: 'Other TM practitioner', other: 'Other' };
const AGE = { a0_14: '0–14', a15_44: '15–44', a45_64: '45–64', a65: '65+' };

/* The columns: header text, place in the record, and how the value is stored
   (map: a code list; num: a number; pct: a percentage or a short text; date; text) */
function columns_() {
  const c = [], add = (h, path, kind, map) => c.push({ h, path, kind, map });
  add('Page code', ['pageCode'], 'text');
  add('Country (ISO3)', ['iso3'], 'text');
  add('Reporting year', ['year'], 'num');
  add('Status', ['status'], 'map', STATUS);
  add('Proposed type', ['proposedType'], 'map', TYPES);
  add('Created', ['createdAt'], 'date');
  add('Last updated', ['updatedAt'], 'date');
  add('Submitted', ['submittedAt'], 'date');
  CRITERIA.forEach(([k, name], i) => {
    add('P1 C' + (i + 1) + ' ' + name + ': answer', ['readiness', k, 'v'], 'map', ANSWERS);
    add('P1 C' + (i + 1) + ' ' + name + ': evidence', ['readiness', k, 'note'], 'text');
  });
  MDS_ITEMS.forEach(([k, name]) => {
    add('P2 ' + name + ': availability', ['availability', k, 'v'], 'map', AVAIL);
    add('P2 ' + name + ': source', ['availability', k, 'src'], 'map', SOURCES);
    add('P2 ' + name + ': source (other)', ['availability', k, 'srcOther'], 'text');
  });
  INDICATORS.forEach(([k, kind, name]) => {
    add(name + ': reported', ['indicators', k, 'reported'], 'map', REPORTED);
    if (kind === 'num') add(name + ': value', ['indicators', k, 'value'], 'num');
    if (kind === 'dist2') {
      Object.keys(FAC).forEach(f => add(name + ': facility ' + FAC[f] + ' %', ['indicators', k, 'data', 'fac', f], 'pct'));
      Object.keys(PROV).forEach(p => add(name + ': provider ' + PROV[p] + ' %', ['indicators', k, 'data', 'prov', p], 'pct'));
    }
    if (kind === 'agesex') {
      add(name + ': female %', ['indicators', k, 'data', 'female'], 'pct');
      Object.keys(AGE).forEach(a => add(name + ': age ' + AGE[a] + ' %', ['indicators', k, 'data', 'age', a], 'pct'));
    }
    if (kind === 'top10') {
      add(name + ': disorders', ['indicators', k, 'data', 'disorders'], 'text');
      add(name + ': patterns', ['indicators', k, 'data', 'patterns'], 'text');
    }
    add(name + ': source', ['indicators', k, 'src'], 'map', SOURCES);
    add(name + ': source (other)', ['indicators', k, 'srcOther'], 'text');
    add(name + ': coverage', ['indicators', k, 'cov'], 'map', COVERAGE);
    add(name + ': coverage note', ['indicators', k, 'covNote'], 'text');
    add(name + ': coding method', ['indicators', k, 'method'], 'map', METHODS);
    add(name + ': coding method (other)', ['indicators', k, 'methodOther'], 'text');
  });
  return c;
}
const COLS = columns_();

/* ─────────────── Web app entry points ─────────────── */
function doGet() {
  return run_(() => readAll_().map(r => r.rec));
}
function doPost(e) {
  return run_(() => {
    const b = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    const lock = LockService.getScriptLock();
    lock.waitLock(20000);
    try {
      if (b.action === 'save') return save_(b);
      if (b.action === 'submit') return submit_(b);
      throw new Error('Unknown action.');
    } finally { lock.releaseLock(); }
  });
}
function run_(fn) {
  let out;
  try { out = { ok: true, data: fn() }; } catch (err) { out = { ok: false, error: String(err && err.message || err) }; }
  return ContentService.createTextOutput(JSON.stringify(out)).setMimeType(ContentService.MimeType.JSON);
}

/* ─────────────── Actions ─────────────── */
function checkKey_(b) {
  if (COUNTRIES.indexOf(b.country) < 0) throw new Error('Not a country of this page.');
  const y = Number(b.year);
  if (!Number.isInteger(y) || y < 2000 || y > 2100) throw new Error('The reporting year must be a year from 2000 to 2100.');
  return y;
}
function save_(b) {
  const year = checkKey_(b);
  const found = readAll_().find(r => r.rec.iso3 === b.country && r.rec.year === year);
  if (found && found.rec.status !== 'draft') throw new Error('This record is locked (status: ' + (STATUS[found.rec.status] || found.rec.status) + ').');
  const rec = record_(b, year, found);
  write_(found ? found.row : null, rec);
  return out_(rec);
}
function submit_(b) {
  const year = checkKey_(b);
  const found = readAll_().find(r => r.rec.iso3 === b.country && r.rec.year === year);
  let rec;
  if (b.data) rec = record_(b, year, found);   // the whole record: a new one, or the latest version replacing the earlier one (draft or submitted)
  else {   // pages built before 18 Dec 2026 save a draft first, then submit it
    if (!found) throw new Error('Save the record before you submit it.');
    if (found.rec.status !== 'draft') throw new Error('This record is locked (status: ' + (STATUS[found.rec.status] || found.rec.status) + ').');
    rec = found.rec;
  }
  const miss = missing_(rec);
  if (miss.length) throw new Error('Incomplete submission. Missing: ' + miss.join('; '));
  const now = new Date().toISOString();
  Object.assign(rec, { status: 'submitted', submittedAt: now, updatedAt: now });
  write_(found ? found.row : null, rec);
  return out_(rec);
}
/* The record from the data the page sent, as a draft; "Created" is kept when it replaces an earlier version */
function record_(b, year, found) {
  const d = b.data || {}, now = new Date().toISOString();
  const rec = clean_({ readiness: d.readiness, availability: d.availability, indicators: d.indicators });
  return Object.assign(rec, {
    pageCode: /^TM1-[A-Z0-9]{2,4}-\d{4}$/.test(b.code || '') ? b.code : '',
    iso3: b.country, year, status: 'draft', proposedType: readinessType_(rec.readiness),
    createdAt: found ? found.rec.createdAt : now, updatedAt: now, submittedAt: null
  });
}
const out_ = rec => Object.assign({ id: rec.iso3 + '-' + rec.year }, rec);

/* Keep only known answers, with the same rules as the database version:
   a source only when the item is available, "other" text only with Other, indicator details only when reported. */
function clean_(p) {
  const pick = (map, v) => (v != null && Object.prototype.hasOwnProperty.call(map, v)) ? v : null;
  const txt = v => (typeof v === 'string' && v.trim()) ? v.trim().slice(0, MAX_TEXT) : null;
  const pct = v => (typeof v === 'number' && isFinite(v)) ? v : txt(v);
  const out = { readiness: {}, availability: {}, indicators: {} };
  CRITERIA.forEach(([k]) => {
    const r = (p.readiness || {})[k] || {};
    out.readiness[k] = { v: pick(ANSWERS, r.v), note: txt(r.note) };
  });
  MDS_ITEMS.forEach(([k]) => {
    const a = (p.availability || {})[k] || {}, v = pick(AVAIL, a.v);
    const src = v && v !== 'not_available' ? pick(SOURCES, a.src) : null;
    out.availability[k] = { v, src, srcOther: src === 'other' ? txt(a.srcOther) : null };
  });
  INDICATORS.forEach(([k, kind]) => {
    const x = (p.indicators || {})[k] || {};
    if (x.reported !== true) { out.indicators[k] = { reported: x.reported === false ? false : null }; return; }
    const src = pick(SOURCES, x.src), method = pick(METHODS, x.method), d = x.data || {};
    const y = { reported: true, src, srcOther: src === 'other' ? txt(x.srcOther) : null, cov: pick(COVERAGE, x.cov),
      covNote: txt(x.covNote), method, methodOther: method === 'other' ? txt(x.methodOther) : null };
    const cats = (map, o) => Object.keys(map).reduce((acc, c) => { acc[c] = pct((o || {})[c]); return acc; }, {});
    if (kind === 'num') y.value = (typeof x.value === 'number' && isFinite(x.value)) ? x.value : null;
    if (kind === 'dist2') y.data = { fac: cats(FAC, d.fac), prov: cats(PROV, d.prov) };
    if (kind === 'agesex') y.data = { female: pct(d.female), age: cats(AGE, d.age) };
    if (kind === 'top10') y.data = { disorders: txt(d.disorders), patterns: txt(d.patterns) };
    out.indicators[k] = y;
  });
  return out;
}

/* Readiness type, DRAFT rule (the same as the dashboard):
   A = all five "Fully"; C = criterion 5 "No" and criterion 1 not "Fully"; B = all other answers. */
function readinessType_(r) {
  const v = CRITERIA.map(([k]) => ((r || {})[k] || {}).v);
  if (v.some(x => !x)) return null;
  if (v.every(x => x === 'full')) return 'A';
  if (v[4] === 'no' && v[0] !== 'full') return 'C';
  return 'B';
}
/* Required fields before submit (the same check as the dashboard and the database version) */
function missing_(s) {
  const m = [], has = v => (typeof v === 'number' && isFinite(v)) || (typeof v === 'string' && v.trim() !== '');
  CRITERIA.forEach(([k], i) => { if (!((s.readiness || {})[k] || {}).v) m.push('Part 1 criterion ' + (i + 1)); });
  MDS_ITEMS.forEach(([k, name]) => {
    const a = (s.availability || {})[k] || {};
    if (!a.v) m.push('Part 2 ' + name);
    else if (a.v !== 'not_available' && !a.src) m.push('Part 2 ' + name + ': data source');
  });
  INDICATORS.forEach(([k, kind, name]) => {
    const x = (s.indicators || {})[k] || {}, d = x.data || {};
    if (x.reported !== true && x.reported !== false) { m.push(name + ': Reported / Not reported'); return; }
    if (!x.reported) return;
    const vals = o => Object.keys(o || {}).map(c => o[c]);
    const ok = kind === 'num' ? has(x.value)
      : kind === 'dist2' ? vals(d.fac).concat(vals(d.prov)).some(has)
      : kind === 'agesex' ? has(d.female) || vals(d.age).some(has)
      : has(d.disorders) || has(d.patterns);
    if (!ok) m.push(name + ': value');
    if (!x.src) m.push(name + ': source');
    if (!x.cov) m.push(name + ': coverage');
    if (!x.method) m.push(name + ': coding method');
  });
  return m;
}

/* ─────────────── Sheet ⇄ record ─────────────── */
function sheet_() {
  const sh = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(SHEET);
  if (!sh) throw new Error('The sheet "' + SHEET + '" is missing. Open Apps Script and run setup() once.');
  return sh;
}
/* Column number (0-based) of every header this script needs */
function index_(sh) {
  const head = sh.getRange(1, 1, 1, Math.max(sh.getLastColumn(), 1)).getValues()[0].map(h => String(h).trim());
  const idx = {};
  COLS.forEach(c => {
    const i = head.indexOf(c.h);
    if (i < 0) throw new Error('Column "' + c.h + '" is missing in the sheet "' + SHEET + '". Run setup() again (it adds missing columns).');
    idx[c.h] = i;
  });
  return { idx, width: head.length };
}
function readAll_() {
  const sh = sheet_(), { idx, width } = index_(sh), n = sh.getLastRow() - 1;
  if (n < 1) return [];
  const rows = sh.getRange(2, 1, n, width).getValues();
  const out = [];
  rows.forEach((row, i) => {
    const rec = { readiness: {}, availability: {}, indicators: {} };
    COLS.forEach(c => {
      const v = fromCell_(c, row[idx[c.h]]);
      if (v === null) return;
      let o = rec;
      for (let j = 0; j < c.path.length - 1; j++) o = o[c.path[j]] = o[c.path[j]] || {};
      o[c.path[c.path.length - 1]] = v;
    });
    if (!rec.status) rec.status = 'draft';   // an empty Status cell counts as a draft
    if (rec.iso3 && rec.year) out.push({ row: i + 2, rec: out_(rec) });   // rows without country and year are ignored
  });
  return out;
}
function fromCell_(c, v) {
  if (v === '' || v === null || v === undefined) return null;
  if (c.kind === 'date') return v instanceof Date ? v.toISOString() : String(v);
  if (c.kind === 'num') return typeof v === 'number' ? v : (isNaN(Number(v)) ? null : Number(v));
  if (c.kind === 'map') {
    const code = Object.keys(c.map).find(k => c.map[k].toLowerCase() === String(v).trim().toLowerCase());
    if (code === undefined) return null;
    return c.map === REPORTED ? code === 'true' : code;
  }
  if (v instanceof Date) return Utilities.formatDate(v, Session.getScriptTimeZone(), 'yyyy-MM-dd');   // a cell the owner typed as a date
  return v;   // text, or a number in a percentage column
}
function toCell_(c, v) {
  if (v === null || v === undefined || v === '') return '';
  if (c.kind === 'date') return new Date(v);
  if (c.kind === 'num') return v;
  if (c.kind === 'map') return c.map[String(v)] || '';
  if (typeof v === 'number') return v;
  return "'" + v;   // the apostrophe keeps text exactly as typed (no formula, date or % conversion); it is not part of the value
}
function write_(rowNo, rec) {
  const sh = sheet_(), { idx, width } = index_(sh);
  const row = rowNo ? sh.getRange(rowNo, 1, 1, width).getValues()[0] : new Array(width).fill('');   // keeps the owner's own columns
  COLS.forEach(c => {
    let v = rec;
    for (let j = 0; j < c.path.length && v != null; j++) v = v[c.path[j]];
    row[idx[c.h]] = toCell_(c, v);
  });
  if (rowNo) { sh.getRange(rowNo, 1, 1, width).setValues([row]); return; }
  sh.appendRow(row);
  const r = sh.getLastRow();   // appendRow gives dates the sheet's default format: use the same format in every date column
  COLS.filter(c => c.kind === 'date').forEach(c => sh.getRange(r, idx[c.h] + 1).setNumberFormat('yyyy-mm-dd hh:mm'));
}

/* ─────────────── Set-up (run once from the Apps Script editor) ─────────────── */
function setup() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const sh = ss.getSheetByName(SHEET) || ss.insertSheet(SHEET, 0);
  const have = sh.getLastColumn() ? sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0].map(h => String(h).trim()) : [];
  const add = COLS.map(c => c.h).filter(h => have.indexOf(h) < 0);
  if (add.length) sh.getRange(1, have.length + 1, 1, add.length).setValues([add]);
  const width = sh.getLastColumn();
  sh.getRange(1, 1, 1, width).setFontWeight('bold').setBackground('#E3E9F2').setWrap(true).setVerticalAlignment('top');
  sh.setFrozenRows(1);
  sh.setFrozenColumns(3);
  const head = sh.getRange(1, 1, 1, width).getValues()[0];
  COLS.filter(c => c.kind === 'date').forEach(c => sh.getRange(2, head.indexOf(c.h) + 1, sh.getMaxRows() - 1, 1).setNumberFormat('yyyy-mm-dd hh:mm'));
  selfTest_(ss);
  Logger.log('Set-up done: sheet "' + SHEET + '" has ' + COLS.length + ' columns (' + add.length + ' added now). Self-test passed.');
}
/* Checks on a temporary sheet that text comes back exactly as written (it is deleted afterwards). */
function selfTest_(ss) {
  const tricky = ['45%', '1/2', '=1+1', '007', '-', '2026-01-01', 'TRUE'];
  const t = ss.insertSheet('selftest_tmp');
  try {
    t.getRange(1, 1, 1, tricky.length).setValues([tricky.map(v => toCell_({ kind: 'text' }, v))]);
    SpreadsheetApp.flush();
    const back = t.getRange(1, 1, 1, tricky.length).getValues()[0];
    const bad = tricky.filter((v, i) => back[i] !== v);
    if (bad.length) throw new Error('Self-test failed: these texts did not come back as written: ' + bad.join(', ') + '. Please tell the developer.');
  } finally { ss.deleteSheet(t); }
}
