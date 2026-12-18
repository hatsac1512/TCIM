"""Build ../index.html — same mechanism as the K-PaF sample:
a shell page + embedded tool pages (JSON strings in window.TM1_EMBEDDED_PAGES)
that the shell loads into iframes (srcdoc) after login.

Usage:  python build.py         → ../index.html        (current design)
        python build.py glass   → ../index_glass.html  (Liquid Glass preview: adds theme_glass.css,
                                   theme_glass_shell.css and glass_bubbles.js on top of the same code)
        add "demo" (python build.py demo / python build.py glass demo) → ../index_demo.html /
        ../index_glass_demo.html: the same pages without the Supabase connection (illustrative mock-up)
        add "feedback" (python build.py glass feedback) → ../index_glass_feedback.html: draft page for
        feedback from 15 countries. No login; the 15 sample countries appear as "Country 1–15"; entries
        are saved as drafts to Supabase (tm1_feedback_test_access.sql must be applied)
        add "v1" (python build.py glass feedback v1) -> "../dashboard for TCIM_version 1.html": the feedback page
        with the version-1 changes (V1_CHANGES below): no "Include drafts" switch, the entry form opens empty,
        Submit only (no Save draft). The other builds are not affected.
        add "sheets" (python build.py glass feedback v1 sheets) -> "../dashboard for TCIM_version 2_Google Sheets.html":
        the same page, with the data in a Google Sheet instead of Supabase (sheets_api.js + the Apps Script in
        ../google_sheets_apps_script.gs). The web app address is read from sheets_url.txt (empty → "not connected").
        It also offers the form as an Excel file (excel_template.py, needs openpyxl): download it, fill it in offline,
        upload it; the page reads it (excel_form.js) and submits it to the Google Sheet.
        In this build a submitted record can be submitted again (web form or Excel): the latest submission replaces
        the earlier one. Required fields that are still empty are marked in orange (web form and Excel).
Edit the files in src/, never the built .html files directly.
"""
import base64, io, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ARGS = sys.argv[1:]
DEMO = "demo" in ARGS
FEEDBACK = "feedback" in ARGS
V1 = "v1" in ARGS
SHEETS = "sheets" in ARGS
VARIANT = "glass" if "glass" in ARGS else ""
if any(a not in ("glass", "demo", "feedback", "v1", "sheets") for a in ARGS) or (DEMO and FEEDBACK) or (V1 and not (FEEDBACK and VARIANT == "glass")) or (SHEETS and not V1):
    sys.exit("usage: python build.py [glass] [demo | feedback]   |   python build.py glass feedback v1 [sheets]")
OUT = os.path.join(os.path.dirname(HERE), ("index_glass" if VARIANT == "glass" else "index") + ("_demo" if DEMO else "_feedback" if FEEDBACK else "") + ".html")
if V1:
    OUT = os.path.join(os.path.dirname(HERE), "dashboard for TCIM_version 1.html")
if SHEETS:
    OUT = os.path.join(os.path.dirname(HERE), "dashboard for TCIM_version 2_Google Sheets.html")
    _url_file = os.path.join(HERE, "sheets_url.txt")
    SHEETS_URL = open(_url_file, encoding="utf-8").read().strip() if os.path.exists(_url_file) else ""
    assert SHEETS_URL == "" or re.fullmatch(r"https://script\.google\.com/macros/s/[\w-]+/exec", SHEETS_URL), "sheets_url.txt: not an Apps Script web app URL"
# Feedback draft: the 15 countries with sample data, numbered in a fixed random order (not alphabetical).
# The mapping is kept internal (feedback_mapping_INTERNAL.txt); do not change it between builds.
FEEDBACK_ORDER = ["CHN", "WSM", "MYS", "MNG", "SGP", "TON", "VNM", "KOR", "JPN", "AUS", "SLB", "FJI", "PHL", "LAO", "KHM"]
FEEDBACK_CFG = {"countries": [[iso, f"Country {n}"] for n, iso in enumerate(FEEDBACK_ORDER, 1)],
                "num": {iso: f"{n:02d}" for n, iso in enumerate(FEEDBACK_ORDER, 1)}}
LOGO = os.path.join(os.path.dirname(HERE), "who-wpro-logo-new.png")   # new WHO Western Pacific Region logo (transparent PNG)

def read(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return f.read()

def logo_data_uri():
    from PIL import Image
    im = Image.open(LOGO).convert("RGBA")
    h = 200   # sharp on high-density screens at the larger glass sidebar size
    im = im.resize((round(im.width * h / im.height), h), Image.LANCZOS)
    im = im.quantize(colors=48, method=Image.FASTOCTREE)   # one-colour logo: a small palette keeps it sharp at ~1/4 the size
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

def js_string(html):
    """JSON string that is safe inside an inline <script> block."""
    return json.dumps(html, ensure_ascii=False).replace("</", "<\\/").replace("<!--", "<\\!--")

def add_head(html, extra):
    """Insert before the document's own </head> (the first one; later ones are inside JS strings)."""
    i = html.index("</head>")
    return html[:i] + extra + "\n" + html[i:]

def add_body_end(html, extra):
    """Insert before the document's own </body> (the last one)."""
    i = html.rindex("</body>")
    return html[:i] + extra + "\n" + html[i:]

css, js = read("common.css"), read("common.js")
if FEEDBACK:   # the full country list (real names) must not reach the draft file; the 15 numbered countries come from FEEDBACK_CFG
    import re as _re
    js, _n = _re.subn(r"const COUNTRIES = \[[\s\S]*?\];", "const COUNTRIES = [];", js, count=1)
    assert _n == 1, "COUNTRIES list in common.js"
    # the draft page has no WHO review: no sample figures in the file, no validation functions
    def strip(text, pattern, expected=1):
        text, n = re.subn(pattern, "", text)
        assert n == expected, (n, pattern[:70])
        return text
    def once(text, old, new):
        assert text.count(old) == 1, old[:70]
        return text.replace(old, new)
    js, _n3 = re.subn(r"function seedDB\(\) \{[\s\S]*?\n\}\n", "function seedDB() {\n  return { v: 1, seq: 0, subs: [], audit: [] };\n}\n", js, count=1)
    assert _n3 == 1, "seedDB in common.js"
    js = strip(js, r"  decide: st => isWHO\(\) && st === 'submitted',\n  unlock: st => sess\.role === 'admin' && st === 'validated'\n")
    js = strip(js, r"  async setStatus\(id, action, o\) \{ o = o \|\| \{\}; return fromRow[^\n]*\n")
    js = strip(js, r"  async setStatus\(id, action, o\) \{\n[\s\S]*?\n  \},\n")
    js = strip(js, r"  unlock: '<rect[^\n]*\n")   # icon of the admin-only unlock action
if SHEETS:   # Google Sheets build: always live; the Supabase REST block is replaced by sheets_api.js
    js = once(js, "const LIVE = !!(CFG.SUPABASE_URL && CFG.SUPABASE_ANON);", "const LIVE = true;   // Google Sheets build: data always come from the web app (CFG.SHEETS_URL)")
    js, _n4 = re.subn(r"/\* ─+ LIVE \(Supabase REST\) ─+ \*/\n[\s\S]*?\n  reset\(\) \{\}\n\};\n", lambda m: read("sheets_api.js"), js, count=1)
    assert _n4 == 1, "Supabase REST block in common.js"
    js = once(js, "api: LIVE ? liveApi : demoApi", "api: LIVE ? sheetsApi : demoApi")
    js = once(js, "'Live · Supabase'", "'Live · Google Sheets'")
    js = once(js, "'Connected to Supabase'", "'Connected to Google Sheets'")
    js = once(js, "if (sess.role === 'feedback') return !st || ['prefilled', 'draft', 'returned'].includes(st);",
              "if (sess.role === 'feedback') return !st || ['prefilled', 'draft', 'returned', 'submitted'].includes(st);   // Google Sheets: a submitted record can be submitted again (the latest version counts)")
pages = {}
for key, fname in [("dashboard", "dashboard.html"), ("submission", "submission.html"), ("review", "review.html")]:
    if FEEDBACK and key == "review":   # the draft page has no Review & Validation tool
        continue
    p = read(fname)
    assert "/*__COMMON_CSS__*/" in p and "/*__COMMON_JS__*/" in p, fname
    pages[key] = p.replace("/*__COMMON_CSS__*/", css).replace("/*__COMMON_JS__*/", js)

if VARIANT == "glass":
    gcss, gjs = read("theme_glass.css"), read("glass_bubbles.js") + "\n" + read("glass_liquid.js")
    for key in pages:
        pages[key] = add_body_end(add_head(pages[key], "<style>\n" + gcss + "</style>"), "<script>\n" + gjs + "</script>")

shell = read("shell.html")
if FEEDBACK:   # no WHO review tab, view, badge or preload in the draft page; no WHO workflow banners or Submit button
    shell = strip(shell, r"    <button id=\"tabRev\"[^\n]*\n")
    shell = strip(shell, r"    <iframe id=\"frmRev\"[^\n]*\n")
    shell = once(shell, "  review: { frame: 'frmRev', tab: 'tabRev', page: 'review', title: 'Review & Validation' } };\n", "};\n")
    shell = once(shell, "const loaded = { dash: false, entry: false, review: false };", "const loaded = { dash: false, entry: false };")
    shell = once(shell, "  preloadReview();\n", "")
    shell = once(shell, "showView(sessionStorage.getItem(SK_VIEW) || 'dash'); preloadReview(); }", "showView(sessionStorage.getItem(SK_VIEW) || 'dash'); }")
    shell = strip(shell, r"/\* WHO roles: load Review in the background[^\n]*\n[^\n]*\n")
    shell = strip(shell, r"addEventListener\('message', e => \{   // badge from the Review tool[\s\S]*?\n\}\);\n")
    assert shell.count("['dash', 'entry', 'review']") == 2, "ROLE_VIEWS review entries"
    shell = shell.replace("['dash', 'entry', 'review']", "['dash', 'entry']")
if FEEDBACK:
    # text that would name the sample-data numbering or the submit flow, replaced for the draft page only;
    # the Submit button is kept (it submits the draft to Supabase, see tm1_feedback_submit.sql); no WHO return/validation banners
    pages["submission"] = strip(pages["submission"], r"  if \(st === '(returned|validated)'\) b\.push\(.*\n", 2)
    pages["submission"] = strip(pages["submission"], r"  else if \(s\.comment && st !== 'validated'\) b\.push\(.*\n")
    for key, pairs in {
        "dashboard": [("Member States are listed alphabetically", "Member States are listed by number"),
                      ("Rows marked DRAFT have not been validated by WHO and are visible only to you. Viewers see validated data only.",
                       "Rows marked DRAFT are not submitted yet. Rows marked SUBMITTED have been submitted and are locked. Everyone with this page sees both.")],
        "submission": [("<b>Save draft</b> at any time; <b>Submit to WHO</b> when every required field (<span class=\"req\">*</span>) is complete.",
                        "Fill in every required field (<span class=\"req\">*</span>), then click <b>Submit</b>. A submitted record is locked on this page. The Regional Dashboard refreshes by itself.")] if V1 else
                      [("<b>Save draft</b> at any time; <b>Submit to WHO</b> when every required field (<span class=\"req\">*</span>) is complete.",
                        "<b>Save draft</b> at any time. <b>Submit to WHO</b> when every required field (<span class=\"req\">*</span>) is complete; a submitted record is locked on this page. The Regional Dashboard refreshes by itself."),
                       ("Clear the figures inside your Ministry before you submit.", "Clear the figures inside your Ministry before you save.")],
    }.items():
        for a, b in pairs:
            assert pages[key].count(a) == 1, (key, a[:60]); pages[key] = pages[key].replace(a, b)
if V1:   # version 1 of the feedback page: changes that apply to this file only (original text, new text)
    V1_CHANGES = {'dashboard.html': [("$('draftWrap').hidden = !TM1.can.seeDrafts();", "$('draftWrap').hidden = !TM1.can.seeDrafts() || TM1.FEEDBACK;   // feedback page: no switch, drafts are always included")], 'submission.html': [("function openSel(force) {\n  const yr = $('sYear').value.trim();\n", "function openSel(force) {\n  const yr = $('sYear').value.trim();\n  if (TM1.FEEDBACK && (!$('sMS').value || !yr)) {   // feedback page: nothing chosen yet → a new, empty form\n    if (!force && dirty && !confirm('You have unsaved changes. Discard them?')) { if (CUR) { $('sMS').value = CUR.iso3; $('sYear').value = CUR.year; } return; }\n    return newForm();\n  }\n"), ('}\nfunction applyState() {', '}\nfunction newForm() {\n  CUR = null; fillForm(null);\n  $(\'msg\').textContent = \'\'; $(\'msg\').className = \'msg\';\n  document.querySelectorAll(\'.miss\').forEach(e => e.classList.remove(\'miss\'));\n  $(\'sCode\').textContent = \'—\'; $(\'sStatus\').innerHTML = \'\';\n  $(\'fs\').disabled = true; updType();\n  $(\'bSave\').hidden = $(\'bSubmit\').hidden = $(\'bPrint\').hidden = true;\n  $(\'bnr\').innerHTML = \'<div class="bnr">\' + TM1.icon(\'plus\') + \'<span><b>New form.</b> Choose the Member State and type the reporting year to start. If a record already exists for that country and year, it opens instead.</span></div>\';\n}\nfunction applyState() {'), ('$(\'sMS\').innerHTML = cl.map(([k, n]) => \'<option value="\' + k + \'">\' + esc(n) + \'</option>\').join(\'\');', '$(\'sMS\').innerHTML = (TM1.FEEDBACK ? \'<option value="">— Choose —</option>\' : \'\') + cl.map(([k, n]) => \'<option value="\' + k + \'">\' + esc(n) + \'</option>\').join(\'\');'), ("$('sYear').value = new Date().getFullYear();", "$('sYear').value = TM1.FEEDBACK ? '' : new Date().getFullYear();   // feedback page: opens on a new, empty form"), ('<span data-ic="send"></span>Submit to WHO</button>', '<span data-ic="send"></span><span id="bSubmitTxt">Submit to WHO</span></button>'), ("  $('bSave').hidden = !editable;\n", "  $('bSave').hidden = !editable || TM1.FEEDBACK;   // feedback page: Submit only\n"), ("'Fill in the form and click Save draft.')", "(TM1.FEEDBACK ? 'Fill in the form and click Submit.' : 'Fill in the form and click Save draft.'))"), ("'<span><b>Submitted to WHO</b> on '", "'<span><b>' + (TM1.FEEDBACK ? 'Submitted' : 'Submitted to WHO') + '</b> on '"), ("TM1.toast('✓ Submitted to WHO');", "TM1.toast(TM1.FEEDBACK ? '✓ Submitted' : '✓ Submitted to WHO');"), ("$('sMS').disabled = sess.role === 'country_focal_point';\n", "$('sMS').disabled = sess.role === 'country_focal_point';\nif (TM1.FEEDBACK) $('bSubmitTxt').textContent = 'Submit';\n")]}
    for key, fname in (("dashboard", "dashboard.html"), ("submission", "submission.html")):
        for old, new in V1_CHANGES[fname]:
            pages[key] = once(pages[key], old, new)
    # Country Submission opens on a short introduction box (what the form collects, why) with a
    # "Start a new submission" button; the page behind it stays visible but blurred.
    V1_INTRO_CSS = """
.intro-ov{position:fixed;inset:0;z-index:60;display:grid;place-items:center;padding:16px;overflow:auto;
  background:color-mix(in srgb,var(--bg) 35%,transparent);backdrop-filter:blur(9px) saturate(1.1);-webkit-backdrop-filter:blur(9px) saturate(1.1)}
.intro-ov[hidden]{display:none}
#sYear{width:96px}   /* room for the example 'e.g. 2026' */
.intro-box{width:100%;max-width:640px;background:var(--sf);border:1px solid var(--bd);border-radius:var(--r);box-shadow:var(--sh-lg);padding:28px 28px 24px;color:var(--tx)}
.intro-box .eyebrow{font-size:.7rem;font-weight:600;letter-spacing:.6px;text-transform:uppercase;color:var(--pri);margin-bottom:8px}
.intro-box h2{margin:0 0 10px;font-size:1.35rem;font-weight:600;color:var(--hl);letter-spacing:-.2px}
.intro-box .lead{margin:0 0 18px;font-size:.9rem;line-height:1.6}
.intro-box h4{margin:0 0 10px;font-size:.7rem;font-weight:600;letter-spacing:.7px;text-transform:uppercase;color:var(--mu)}
.intro-box ol{list-style:none;margin:0 0 16px;padding:0;display:grid;gap:10px}
.intro-box li{display:flex;gap:12px;align-items:flex-start;border:1px solid var(--bd);border-radius:12px;padding:10px 12px;background:var(--sf2)}
.intro-box li .n{flex:none;display:grid;place-items:center;width:24px;height:24px;border-radius:50%;border:1px solid var(--bd2);font-size:.76rem;font-weight:600;color:var(--hl)}
.intro-box li b{display:block;color:var(--hl);font-size:.86rem;margin-bottom:2px}
.intro-box li span.t{font-size:.8rem;line-height:1.5;color:var(--mu)}
.intro-box .foot{font-size:.76rem;color:var(--mu);margin:0 0 18px;line-height:1.5}
.intro-box .go{display:flex;justify-content:flex-end}
.intro-box .go .btn{font-size:.92rem;padding:10px 18px}
"""
    V1_INTRO_HTML = """<div class="intro-ov" id="introOv" role="dialog" aria-modal="true" aria-labelledby="introTtl">
  <div class="intro-box">
    <div class="eyebrow">Country Submission · ICD-11 TM1 minimum data set</div>
    <h2 id="introTtl">Report your country's data</h2>
    <p class="lead">One submission covers <b>one Member State and one reporting year</b>. The answers feed the Regional Dashboard: they are used for <b>reporting</b>, for <b>tracking and monitoring</b> progress year by year, and for <b>planning improvements</b>.</p>
    <h4>What the form collects</h4>
    <ol>
      <li><span class="n">1</span><div><b>Readiness</b><span class="t">Five questions on how ready the country is to produce ICD-11 TM1 data.</span></div></li>
      <li><span class="n">2</span><div><b>Data available now</b><span class="t">Which of the 12 minimum data set items the country can report today, and from which source.</span></div></li>
      <li><span class="n">3</span><div><b>Indicators</b><span class="t">Six aggregate indicators, each with its source, coverage and coding method.</span></div></li>
    </ol>
    <p class="foot">Aggregate national figures only. Never enter names or personal details, also not in notes.</p>
    <div class="go"><button class="btn" id="introGo" onclick="startNew()"><span data-ic="plus"></span>Start a new submission</button></div>
  </div>
</div>
<script>
/* version 1: the introduction box opens with the page and each time the tab is shown again (unless there are unsaved changes) */
function startNew() { $('introOv').hidden = true; $('sMS').focus(); }
function showIntro() { $('sMS').value = ''; $('sYear').value = ''; $('introOv').hidden = false; $('introGo').focus(); }
$('introGo').querySelector('[data-ic]').innerHTML = TM1.icon('plus');
window.addEventListener('tm1-data', () => { if (!dirty) showIntro(); });
</script>"""
    if SHEETS:   # Google Sheets build: the introduction box also offers the Excel form (excel_template.py, excel_form.js)
        V1_INTRO_CSS += """.intro-box .xl{margin:0 0 18px;padding:12px 14px;border:1px dashed var(--bd2);border-radius:12px}
.intro-box .xl p{margin:0 0 10px;font-size:.8rem;line-height:1.5;color:var(--mu)}
.intro-box .xl p b{color:var(--hl)}
.intro-box .xl-b{display:flex;gap:8px;flex-wrap:wrap}
.xl-msg{margin-top:10px;font-size:.8rem;line-height:1.5;color:var(--tx)}
.xl-msg:empty{display:none}
.xl-msg.bad{color:var(--rd)}
.xl-msg b{color:inherit}
.xl-msg ul{margin:6px 0 0 18px}
.intro-box .xl-msg li{display:list-item;border:0;border-radius:0;padding:0;margin:2px 0;background:none}   /* not the cards of the list above */
"""
        V1_INTRO_HTML = once(V1_INTRO_HTML, '    <div class="go">', """    <div class="xl">
      <p><b>Working offline?</b> Download the Excel form, fill it in, then upload it here. The file is checked and, after you confirm, submitted at once. A new file for the same Member State and year replaces the earlier submission.</p>
      <div class="xl-b">
        <button class="btn btn-out" onclick="xlDownload()"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v11"/><path d="m7 10 5 5 5-5"/><path d="M5 20h14"/></svg>Download Excel form</button>
        <button class="btn btn-out" id="xlUp" onclick="$('xlFile').click()"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20V9"/><path d="m7 14 5-5 5 5"/><path d="M5 4h14"/></svg>Upload completed form</button>
        <input type="file" id="xlFile" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" hidden onchange="xlUpload(this)">
      </div>
      <div id="xlMsg" class="xl-msg" role="status" aria-live="polite"></div>
    </div>
    <div class="go">""")
        V1_INTRO_HTML = once(V1_INTRO_HTML, "function showIntro() { ", "function showIntro() { $('xlMsg').innerHTML = ''; ")
    pages["submission"] = once(pages["submission"], 'placeholder="2026"', 'placeholder="e.g. 2026"')   # reporting year: an example, not a bare year
    pages["submission"] = add_head(pages["submission"], "<style>" + V1_INTRO_CSS + "</style>")
    pages["submission"] = add_body_end(pages["submission"], V1_INTRO_HTML)
if SHEETS:   # the Excel form: the empty workbook and its cell map, then the code that downloads it and reads a completed copy
    from excel_template import make_form, SHEET as XL_SHEET
    _xl, _cells, _alias = make_form(read("common.js"), FEEDBACK_CFG["countries"])
    pages["submission"] = add_body_end(pages["submission"], "<script>\nconst XL_B64 = " + json.dumps(base64.b64encode(_xl).decode()) +
        ", XL_CELLS = " + json.dumps(_cells, ensure_ascii=False) + ", XL_ALIAS = " + json.dumps(_alias) + ", XL_SHEET = " + json.dumps(XL_SHEET) + ";\n" +
        read("excel_form.js") + "</script>")
if SHEETS:   # submitting again replaces the earlier version (the latest submission counts): texts and the one-step submit
    for key, old, new in (
        ("submission", "A submitted record is locked on this page.",
         "To update a submitted record, choose its Member State and year, change the answers and click <b>Submit</b> again: the latest submission replaces the earlier one."),
        ("submission", "If a record already exists for that country and year, it opens instead.",
         "If a record already exists for that country and year, it opens instead, and you can update it."),
        ("submission", "' — this record is locked on this page. The WHO Regional Office can correct it if needed.'",
         "'. To update it, change the answers and click <b>Submit</b> again: the new version replaces this one.'"),
        ("submission", "'Submit ' + CUR.code + '?\\n\\nAfter submitting, the record is locked on this page.'",
         "'Submit ' + CUR.code + '?' + (CUR.status === 'submitted' ? '\\n\\nThis replaces the version submitted on ' + TM1.fmtDT(CUR.submittedAt) + '.' : '')"),
        ("submission", "    const saved = await save(true); if (!saved) return;\n    const s = TM1.FEEDBACK ? await TM1.api.submitDraft(saved.iso3, saved.year) : await TM1.api.setStatus(saved.id, 'submit');\n",
         "    const s = await TM1.api.submit(CUR.iso3, CUR.year, readForm());   // one step; replaces an earlier version, also a submitted one\n"),
        ("submission", "'✓ Submitted (' + esc(s.code) + '). The record is now locked on this page.'", "'✓ Submitted (' + esc(s.code) + ').'"),
        ("dashboard", "Rows marked SUBMITTED have been submitted and are locked.",
         "Rows marked SUBMITTED have been submitted; a new submission for the same country and year replaces the earlier one.")):
        pages[key] = once(pages[key], old, new)
    # required fields that are still empty: orange dashed outline, and their number next to Submit (click: go to the first one)
    pages["submission"] = once(pages["submission"], "Fill in every required field (<span class=\"req\">*</span>), then click <b>Submit</b>.",
        "Fill in every required field (<span class=\"req\">*</span>), then click <b>Submit</b>. Required fields that are still empty have an <span class=\"todo-key\">orange outline</span>; the count is shown next to Submit.")
    pages["submission"] = once(pages["submission"], '<span id="msg" class="msg"></span>\n',
        '<span id="msg" class="msg"></span>\n  <button type="button" id="reqLeft" class="req-left" hidden onclick="const e = document.querySelector(\'.todo\'); if (e) e.scrollIntoView({ behavior: \'smooth\', block: \'center\' })"></button>\n')
    pages["submission"] = add_head(pages["submission"], """<style>
.req{font-weight:700}
.todo,input[type].todo{outline:2px dashed var(--or);outline-offset:2px}   /* inputs: beats the outline:none of common.css */
.seg.todo,select.todo,input.todo{background:var(--or-soft)}
.todo-key{outline:2px dashed var(--or);outline-offset:1px;border-radius:6px;padding:0 4px;margin:0 4px;white-space:nowrap}
.req-left{border:0;background:var(--or-soft);color:var(--hl);font:inherit;font-size:.8rem;font-weight:600;padding:6px 12px;border-radius:999px;cursor:pointer}
.req-left::before{content:'';display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--or);margin-right:7px;vertical-align:1px}
.req-left.ok{background:var(--gn-soft);cursor:default}
.req-left.ok::before{background:var(--gn)}
</style>""")
    pages["submission"] = add_body_end(pages["submission"], """<script>
/* Google Sheets build: required fields that are still empty get an orange outline (the same rules as Submit),
   their number is shown next to Submit, and a red mark from Submit goes once the field is filled in */
function markTodo() {
  document.querySelectorAll('.todo').forEach(e => e.classList.remove('todo'));
  const on = !!CUR && !$('fs').disabled, miss = on ? TM1.missingForSubmit(readForm()) : [];
  miss.forEach(m => {
    let e = $('g_' + m.f) || $(m.f) || $('iv_' + m.f.slice(3) + '_w');
    if (e && e.id.endsWith('_w') && e.querySelectorAll('input, textarea').length === 1) e = e.querySelector('input');   // one value box: mark the box itself
    if (e) e.classList.add('todo');
  });
  document.querySelectorAll('.miss').forEach(e => { if (!e.classList.contains('todo') && !e.querySelector('.todo')) e.classList.remove('miss'); });
  const r = $('reqLeft'); r.hidden = !on; r.classList.toggle('ok', !miss.length);
  r.textContent = miss.length ? miss.length + (miss.length > 1 ? ' required fields' : ' required field') + ' still empty' : 'All required fields filled in';
}
$('f').addEventListener('input', markTodo); $('f').addEventListener('change', markTodo);
const applyState0 = applyState; applyState = function () { applyState0(); markTodo(); };
const newForm0 = newForm; newForm = function () { newForm0(); markTodo(); };
markTodo();
</script>""")
if SHEETS:   # Google Sheets: each refresh is one run of the Apps Script (daily quotas), so refresh every 60 s instead of 15 s
    pages["dashboard"] = once(pages["dashboard"], "if (!document.hidden) load(); }, 15000); }   // feedback draft: drafts shown; refresh every 15 s (live update)",
                              "if (!document.hidden) load(); }, 60000); }   // feedback draft: drafts shown; refresh every 60 s (Google Sheets)")
if DEMO:   # no Supabase connection → DEMO mode with the illustrative data kept in the browser
    import re
    shell, n = re.subn(r'(SUPABASE_URL:\s*)"[^"]*"', lambda m: m.group(1) + '""', shell, count=1)
    assert n == 1, "SUPABASE_URL in TM1_CONFIG"
assert "/*__EMBEDDED_PAGES__*/" in shell and "/*__WPRO_LOGO__*/" in shell
if VARIANT == "glass":
    # swap the shell's bubble background (canvas + script between the BUBBLES markers) for the glass droplets
    parts = shell.split("<!--BUBBLES-->")
    assert len(parts) == 3 and all("<!--/BUBBLES-->" in p for p in parts[1:]), "BUBBLES markers"
    shell = parts[0] + parts[1].split("<!--/BUBBLES-->", 1)[1] + "<script>\n" + read("glass_bubbles.js") + "\n" + read("glass_liquid.js") + "</script>" + parts[2].split("<!--/BUBBLES-->", 1)[1]
    shell = add_head(shell, "<style>\n" + read("theme_glass_shell.css") + "</style>")
    shell = shell.replace("<title>TM1 MDS Dashboard · Western Pacific Region</title>", "<title>TM1 MDS Dashboard · Western Pacific Region (Liquid Glass preview)</title>", 1)
embedded = "window.TM1_EMBEDDED_PAGES = {\n" + ",\n".join(f"  {k}: {js_string(v)}" for k, v in pages.items()) + "\n};"
shell = shell.replace("/*__EMBEDDED_PAGES__*/", embedded).replace("/*__WPRO_LOGO__*/", logo_data_uri())

if FEEDBACK:   # demo-account labels (they name countries) are not used by the draft page
    import re as _re2
    shell, _n2 = _re2.subn(r"const DEMO_ACCOUNTS = \[[\s\S]*?\];", "const DEMO_ACCOUNTS = [];", shell, count=1)
    assert _n2 == 1, "DEMO_ACCOUNTS in shell.html"
    shell = shell.replace("const DEMO_ACCOUNTS = [];", "const DEMO_ACCOUNTS = [];", 1)
if FEEDBACK:   # the config the shell reads (15 countries, numbering) and a title that says what the file is
    import re
    assert shell.count("window.TM1_FEEDBACK = null;") == 1
    shell = shell.replace("window.TM1_FEEDBACK = null;", "window.TM1_FEEDBACK = " + json.dumps(FEEDBACK_CFG, ensure_ascii=False) + ";", 1)
    shell = re.sub(r"<title>[^<]*</title>", "<title>TM1 MDS · draft for feedback</title>", shell, count=1)
if SHEETS:
    shell, _n5 = re.subn(r"/\* ═+\n   ⚙️ CONFIGURATION[\s\S]*?═+ \*/\n", lambda m:
        "/* ═══════════════════════════════════════════════════════════════════\n"
        "   ⚙️ CONFIGURATION: Google Sheets build.\n"
        "   SHEETS_URL = the Web app URL of the Apps Script (google_sheets_apps_script.gs):\n"
        "   Apps Script → Deploy → New deployment → Web app (Execute as: Me, Who has access: Anyone).\n"
        "   Empty → the page says \"Not connected\". Steps: hướng dẫn Google Sheets.txt\n"
        "   ═══════════════════════════════════════════════════════════════════ */\n", shell, count=1)
    assert _n5 == 1, "CONFIGURATION comment in shell.html"
    shell, _n5 = re.subn(r'  SUPABASE_URL:[^\n]*\n  SAMPLE_DATA:[^\n]*\n  SUPABASE_ANON:[^\n]*\n', lambda m:
        "  SAMPLE_DATA:   true,   // draft for feedback → the DRAFT ribbon on every page\n"
        "  SHEETS_URL:    " + json.dumps(SHEETS_URL) + "\n", shell, count=1)
    assert _n5 == 1, "TM1_CONFIG block in shell.html"
    shell = once(shell, '<script src="https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.45.4/dist/umd/supabase.min.js"></script>\n', "")
    shell = once(shell, "const LIVE = !!(CFG.SUPABASE_URL && CFG.SUPABASE_ANON);\nconst sb = (LIVE && window.supabase) ? supabase.createClient(CFG.SUPABASE_URL, CFG.SUPABASE_ANON) : null;",
                 "const LIVE = true;   // Google Sheets build: the data come from the Apps Script web app (CFG.SHEETS_URL)\nconst sb = null;     // no login on this page")
    shell = once(shell, "sessionStorage.setItem(SK_TOKEN, CFG.SUPABASE_ANON);", "sessionStorage.setItem(SK_TOKEN, 'google-sheets');")
    shell = strip(shell, r"  if \(LIVE && !sb\) \{ \$\('modeTag'\)\.textContent = 'Supabase library did not load[^\n]*\n")
    shell = re.sub(r"<title>[^<]*</title>", "<title>TM1 MDS · draft for feedback (Google Sheets)</title>", shell, count=1)
with open(OUT, "w", encoding="utf-8", newline="\n") as f:
    f.write(shell)
print("built", OUT, f"{os.path.getsize(OUT)/1024:.0f} KB")
