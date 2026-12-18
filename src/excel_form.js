/* ─────────────────────────── Excel form ───────────────────────────
   Google Sheets build only: build.py adds this script to the Country Submission page, after the constants
   XL_B64 (the empty workbook), XL_CELLS (web-form field → [cell, kind, label]), XL_ALIAS and XL_SHEET made by
   excel_template.py.
   Download: saves the empty workbook. Upload: opens the completed .xlsx in the browser (a zip of XML files,
   read with DecompressionStream; no library, nothing leaves the browser except the record itself), takes each
   field from its named cell f_<field>, checks it with the rules of the web form and, after one confirmation,
   submits it to the Google Sheet. A new file for the same country and year replaces the earlier submission. */
const XL_LISTS = { ANSWERS, AVAIL, SOURCES, COVERAGE, METHODS, REPORTED: { yes: 'Reported', nr: 'Not reported' } };
const XL_NOT = 'This file is not the TM1 Excel form. Download the form with “Download Excel form”, fill it in, save it as an Excel workbook (.xlsx) and upload it again.';
const xlNum = n => String(+n.toPrecision(15));   // 0.45 * 100 → "45", not "45.00000000000001"

function xlDownload() {
  const bin = atob(XL_B64), u8 = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([u8], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' }));
  a.download = 'TM1 MDS form.xlsx';
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}

/* .xlsx = zip: list the entries from the central directory, inflate one when asked */
function xlZip(buf) {
  const dv = new DataView(buf), u8 = new Uint8Array(buf), dec = new TextDecoder(), files = {};
  let e = -1;
  for (let i = buf.byteLength - 22; i >= Math.max(0, buf.byteLength - 65558); i--) if (dv.getUint32(i, true) === 0x06054b50) { e = i; break; }
  if (e < 0) throw new Error(XL_NOT);
  for (let i = 0, p = dv.getUint32(e + 16, true), n = dv.getUint16(e + 10, true); i < n; i++) {
    if (dv.getUint32(p, true) !== 0x02014b50) throw new Error(XL_NOT);
    const nl = dv.getUint16(p + 28, true);
    files[dec.decode(u8.subarray(p + 46, p + 46 + nl))] = { m: dv.getUint16(p + 10, true), size: dv.getUint32(p + 20, true), off: dv.getUint32(p + 42, true) };
    p += 46 + nl + dv.getUint16(p + 30, true) + dv.getUint16(p + 32, true);
  }
  return async name => {
    const f = files[name]; if (!f) return '';
    const at = f.off + 30 + dv.getUint16(f.off + 26, true) + dv.getUint16(f.off + 28, true), data = u8.subarray(at, at + f.size);
    if (f.m === 0) return dec.decode(data);
    if (f.m !== 8) throw new Error(XL_NOT);
    return new Response(new Blob([data]).stream().pipeThrough(new DecompressionStream('deflate-raw'))).text();
  };
}
const xlXml = t => new DOMParser().parseFromString(t || '<x/>', 'application/xml');
const xlTags = (d, n) => Array.from(d.getElementsByTagNameNS('*', n));

/* field → { at: cell address, cell: { s: text } | { n: number, pct: shown as a percentage } | null } */
async function xlRead(buf) {
  const get = xlZip(buf), R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships';
  const wb = xlXml(await get('xl/workbook.xml')), rels = {}, paths = {}, names = {};
  xlTags(xlXml(await get('xl/_rels/workbook.xml.rels')), 'Relationship').forEach(r => { const t = r.getAttribute('Target') || ''; rels[r.getAttribute('Id')] = t.startsWith('/') ? t.slice(1) : 'xl/' + t; });
  xlTags(wb, 'sheet').forEach(s => { paths[s.getAttribute('name')] = rels[s.getAttributeNS(R, 'id')]; });
  xlTags(wb, 'definedName').forEach(d => {   // f_<field> → 'TM1 form'!$C$11
    const n = (d.getAttribute('name') || '').toLowerCase(), m = /^(?:'((?:[^']|'')+)'|([^'!]+))!\$?([A-Z]{1,3})\$?(\d+)$/.exec(d.textContent.trim());
    if (m && n.startsWith('f_')) names[n.slice(2)] = [m[1] ? m[1].replace(/''/g, "'") : m[2], m[3] + m[4]];
  });
  if (!names.country && !paths[XL_SHEET]) throw new Error(XL_NOT);
  const sst = xlTags(xlXml(await get('xl/sharedStrings.xml')), 'si').map(si => xlTags(si, 't').filter(t => t.parentNode.localName !== 'rPh').map(t => t.textContent).join(''));
  const st = xlXml(await get('xl/styles.xml')), pctFmt = new Set(['9', '10']);   // 9, 10: Excel's built-in 0% and 0.00%
  xlTags(st, 'numFmt').forEach(f => { if ((f.getAttribute('formatCode') || '').replace(/"[^"]*"|\\./g, '').includes('%')) pctFmt.add(f.getAttribute('numFmtId')); });
  const xfPct = xlTags(st, 'cellXfs').slice(0, 1).flatMap(x => Array.from(x.children).filter(c => c.localName === 'xf')).map(x => pctFmt.has(x.getAttribute('numFmtId') || '0'));
  const sheets = {};
  async function sheet(name) {
    if (sheets[name]) return sheets[name];
    const out = {};
    xlTags(xlXml(paths[name] ? await get(paths[name]) : ''), 'c').forEach(c => {
      const r = c.getAttribute('r'), t = c.getAttribute('t') || 'n', v = (xlTags(c, 'v')[0] || {}).textContent;
      if (!r) return;
      if (t === 's') out[r] = { s: sst[+v] ?? '' };
      else if (t === 'inlineStr') out[r] = { s: xlTags(c, 't').map(x => x.textContent).join('') };
      else if (t === 'str' || t === 'd') out[r] = { s: v ?? '' };
      else if (t === 'b') out[r] = { s: v === '1' ? 'TRUE' : 'FALSE' };
      else if (t === 'n' && v != null && v.trim() !== '' && !isNaN(+v)) out[r] = { n: +v, pct: !!xfPct[+(c.getAttribute('s') || 0)] };
      // t = 'e' (an error such as #VALUE!) or no value: empty
    });
    return (sheets[name] = out);
  }
  const res = {};
  for (const f of Object.keys(XL_CELLS)) {
    const [sh, at] = names[f] || [XL_SHEET, XL_CELLS[f][0]];
    res[f] = { at, cell: (await sheet(sh))[at] || null };
  }
  return res;
}

/* the values as the web form would hold them (field name → text), and the problems found */
function xlValues(raw) {
  const vals = {}, errs = [];
  const bad = (f, msg) => errs.push(XL_CELLS[f][2] + ' (cell ' + raw[f].at + '): ' + msg);
  for (const [f, [, kind]] of Object.entries(XL_CELLS)) {
    const c = raw[f].cell, s = c && c.s != null ? String(c.s).trim() : '', n = c && c.n != null ? (c.pct ? c.n * 100 : c.n) : null;
    if (kind === 'text' || kind === 'pct') vals[f] = n != null ? xlNum(n) : s;
    else if (kind === 'num') {
      const x = n != null ? n : s === '' ? null : +s.replace(/%$/, '').trim();
      if (x === null) vals[f] = '';
      else if (isNaN(x)) bad(f, '“' + s + '” is not a number.');
      else if (x < 0) bad(f, 'the value must be 0 or more.');
      else vals[f] = xlNum(x);
    } else if (kind === 'year') {
      const y = n != null ? n : s === '' ? null : +s;
      if (y === null) bad(f, 'enter the year, for example 2026.');
      else if (!Number.isInteger(y) || y < 2000 || y > 2100) bad(f, 'enter the year as four digits, for example 2026.');
      else vals[f] = String(y);
    } else {   // a choice from a drop-down list: the label shown in Excel → the code of the web form
      const list = kind === 'country' ? CNAME : XL_LISTS[kind], t = n != null ? xlNum(n) : s;
      const code = Object.keys(list).find(k => list[k].toLowerCase() === t.toLowerCase());
      if (!t && kind === 'country') bad(f, 'choose the Member State.');
      else if (t && !code) bad(f, '“' + t + '” is not in the list. ' + (kind === 'country' ? 'Choose the Member State from the drop-down list.' : 'Choose one of: ' + Object.values(list).join(', ') + '.'));
      else vals[f] = code || '';
    }
  }
  ['disorders', 'patterns'].forEach(w => {   // ten rows in Excel → one line each in the web form
    const lines = [];
    for (let i = 1; i <= 10; i++) { const k = 'ivt_' + w[0] + i; if (vals[k]) lines.push(vals[k]); delete vals[k]; }
    vals['ivt_' + w] = lines.join('\n');
  });
  return { vals, errs };
}

/* the record exactly as the web form would send it: the values pass through the form (readForm), then the
   form is put back as it was (the box with the upload button is shown only when there are no unsaved edits) */
function xlParts(vals) {
  $('f').reset();
  Object.entries(vals).forEach(([f, v]) => setv(f, v));
  const p = readForm();
  fillForm(CUR);
  return p;
}

function xlSay(html, cls) { const m = $('xlMsg'); m.className = 'xl-msg' + (cls ? ' ' + cls : ''); m.innerHTML = html; }
const xlList = items => '<ul>' + items.slice(0, 12).map(t => '<li>' + esc(t) + '</li>').join('') + (items.length > 12 ? '<li>… and ' + (items.length - 12) + ' more</li>' : '') + '</ul>';

async function xlUpload(input) {
  const file = input.files && input.files[0];
  input.value = '';   // the same file can be chosen again after a correction
  if (!file) return;
  const btn = $('xlUp'); btn.disabled = true;
  try {
    if (typeof DecompressionStream === 'undefined') return xlSay('This browser cannot read Excel files. Use a current version of Edge, Chrome, Firefox or Safari.', 'bad');
    xlSay('Reading “' + esc(file.name) + '”…');
    let raw;
    try { if (file.size > 5e6) throw new Error('too large'); raw = await xlRead(await file.arrayBuffer()); }
    catch (e) { console.warn('Excel form:', e); return xlSay(esc(XL_NOT), 'bad'); }
    const { vals, errs } = xlValues(raw);
    if (errs.length) return xlSay('<b>Not submitted.</b> Correct these cells in the Excel file, save it and upload it again:' + xlList(errs), 'bad');
    const iso3 = vals.country, year = +vals.year, code = TM1.codeOf(iso3, year), parts = xlParts(vals);
    const miss = TM1.missingForSubmit(parts);
    if (miss.length) return xlSay('<b>Not submitted.</b> ' + miss.length + ' required field(s) are empty in the file. Fill them in, save the file and upload it again:' +
      xlList(miss.map(m => { const f = XL_ALIAS[m.f] || m.f; return m.t + (raw[f] ? ' (cell ' + raw[f].at + ')' : ''); })), 'bad');
    const prev = WS.find(s => s.iso3 === iso3 && s.year === year);
    const type = TM1.readinessType(parts.readiness);
    if (!confirm('Submit ' + code + ' (' + CNAME[iso3] + ' · ' + year + ') from the file “' + file.name + '”?\n\nProposed readiness type: ' + type + ' (' + TYPES[type] + ').' +
      (prev ? '\n\nThis replaces the ' + (prev.status === 'submitted' ? 'version submitted on ' + TM1.fmtDT(prev.submittedAt) : 'draft saved on ' + TM1.fmtDT(prev.updatedAt)) + '.' : ''))) return xlSay('Not submitted: cancelled.');
    xlSay('Submitting ' + esc(code) + '… this takes a few seconds.');
    try {
      const s = await TM1.api.submit(iso3, year, parts);   // replaces an earlier version, also a submitted one
      WS = WS.filter(x => x.code !== s.code).concat([s]); CUR = s;
      $('sMS').value = iso3; $('sYear').value = year;
      fillForm(s); document.querySelectorAll('.miss').forEach(e => e.classList.remove('miss')); applyState();
      $('introOv').hidden = true; xlSay('');
      say('✓ Submitted from the Excel file (' + esc(s.code) + ').'); TM1.toast('✓ Submitted');
    } catch (e) {
      xlSay('<b>Not submitted:</b> ' + esc(e.message), 'bad');
    }
  } finally { btn.disabled = false; }
}
