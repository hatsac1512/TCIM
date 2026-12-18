/* ─────────────────────────── LIVE (Google Sheets) ───────────────────────────
   Google Sheets build only (python build.py glass feedback v1 sheets): build.py puts this block in place of
   the Supabase REST block of common.js. The data sit in a Google Sheet; the Apps Script web app in
   google_sheets_apps_script.gs reads and writes it and applies the rules (15 countries, required fields before
   submit; submitting again replaces the earlier version). CFG.SHEETS_URL is the web app address. */
async function gs(body) {
  const url = String(CFG.SHEETS_URL || '');
  if (!/^https?:\/\/\S+$/.test(url)) throw new Error('Not connected: the Google Sheets web app address (SHEETS_URL) is missing in this file.');
  let r;
  try {
    r = body
      ? await fetch(url, { method: 'POST', body: JSON.stringify(body) })   // sent as text/plain, which Apps Script accepts from any page
      : await fetch(url + (url.indexOf('?') < 0 ? '?' : '&') + 'action=list', { cache: 'no-store' });
  } catch (e) { throw new Error('Network error reaching Google Sheets. Check the internet connection, and that the web app is deployed with access "Anyone".'); }
  if (!r.ok) throw new Error('HTTP ' + r.status + ' from Google Sheets.');
  let j;
  try { j = await r.json(); } catch (e) { throw new Error('Google Sheets did not answer with data. Check that the web app is deployed with access "Anyone".'); }
  if (!j || !j.ok) throw new Error((j && j.error) || 'Google Sheets refused the request.');
  return j.data;
}
const toRec = w => Object.assign({ confirmedType: null, comment: '' }, w, { code: codeOf(w.iso3, w.year) });
/* The dashboard asks for validated records and for all records one after the other: one read serves both. */
let lastList = null;
async function listAll() {
  if (!lastList || Date.now() - lastList.t > 3000) lastList = { t: Date.now(), p: gs(null) };
  try { return (await lastList.p).map(toRec); } catch (e) { lastList = null; throw e; }
}
const sheetsApi = {
  async regional() { return (await listAll()).filter(s => s.status === 'validated'); },
  async workspace() { return listAll(); },
  async save(iso3, year, parts) { lastList = null; return toRec(await gs({ action: 'save', country: iso3, year, code: codeOf(iso3, year), data: parts })); },
  async submit(iso3, year, parts) { lastList = null; return toRec(await gs({ action: 'submit', country: iso3, year, code: codeOf(iso3, year), data: parts })); },   // one step; replaces an earlier version
  async audit() { return []; },
  reset() {}
};
