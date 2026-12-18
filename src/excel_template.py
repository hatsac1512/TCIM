"""Excel version of the Country Submission form (Google Sheets build only).

build.py calls make_form() and embeds the workbook in the page: "Download Excel form" saves it, and
excel_form.js reads a completed copy back and submits it. Every input cell has an Excel name f_<field>,
where <field> is the name of the same field in the web form (r_c1, a_sex, iv_i1 ...), so the page still
finds the cells if rows are moved; the returned map also keeps each cell's address as a fall-back.
The criteria, items, indicators and choice lists are read from common.js, so both forms always match.
"""
import io, math, re
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Protection, Side
from openpyxl.formatting.rule import FormulaRule
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

SHEET = "TM1 form"
REPORTED = {"yes": "Reported", "nr": "Not reported"}   # the two choices of the web form's Part 3 switch


def _obj(js, name):
    m = re.search(r"const " + name + r" = \{([\s\S]*?)\};", js)
    assert m, name
    pairs = re.findall(r"(\w+): '([^']*)'", m.group(1))
    assert pairs, name
    return dict(pairs)


def _arr(js, name, n):
    m = re.search(r"const " + name + r" = \[([\s\S]*?)\n\];", js)
    assert m, name
    items = [dict(re.findall(r"(\w+): '([^']*)'", o)) for o in re.findall(r"\{([^{}]*)\}", m.group(1))]
    assert len(items) == n and all("k" in i and "label" in i for i in items), (name, len(items))
    return items


def make_form(js, countries):
    """js: text of common.js; countries: [[iso3, label], ...] of the page.
    Returns (xlsx bytes, {field: [cell, kind, label]}, {alias field: field})."""
    L = {n: _obj(js, n) for n in ("ANSWERS", "AVAIL", "SOURCES", "COVERAGE", "METHODS", "FAC_CATS", "PROV_CATS", "AGE_CATS", "TIERS")}
    L["REPORTED"] = REPORTED
    crit, items, inds = _arr(js, "CRITERIA", 5), _arr(js, "MDS_ITEMS", 12), _arr(js, "INDICATORS", 6)

    wb = Workbook()
    ws = wb.active
    ws.title = SHEET
    wb.properties.creator = "TM1 MDS dashboard"
    wb.properties.title = "ICD-11 TM1 minimum data set: country submission form"
    ws.sheet_view.showGridLines = False
    for col, w in zip("ABCDE", (10, 50, 30, 30, 26)):
        ws.column_dimensions[col].width = w

    navy, ink, mute = "1F3A5F", "1D2433", "6B7280"
    line = Side(style="thin", color="B8C2D1")
    box = Border(left=line, right=line, top=line, bottom=line)
    f_inp = PatternFill("solid", fgColor="FFF6CC")
    f_sec = PatternFill("solid", fgColor=navy)
    f_hdr = PatternFill("solid", fgColor="E3E9F2")
    wrap = Alignment(wrap_text=True, vertical="center")
    top = Alignment(wrap_text=True, vertical="top")

    cells, alias = {}, {}
    dvs = {}

    def dv(key, **kw):
        if key not in dvs:
            dvs[key] = DataValidation(allow_blank=True, showErrorMessage=True, **kw)
            ws.add_data_validation(dvs[key])
        return dvs[key]

    def lst(name):
        text = ",".join(L[name].values())
        assert len(text) <= 250 and '"' not in text, name   # Excel limit for a list typed in the validation rule
        return dv(name, type="list", formula1='"' + text + '"', errorTitle="Choose from the list", error="Choose one of the values in the drop-down list.")

    def put(r, c, v, font=None, fill=None, align=wrap, merge_to=None):
        cell = ws.cell(row=r, column=c, value=v)
        cell.alignment = align
        if font: cell.font = font
        if fill: cell.fill = fill
        if merge_to:
            ws.merge_cells(start_row=r, start_column=c, end_row=r, end_column=merge_to)
            if fill:
                for cc in range(c + 1, merge_to + 1): ws.cell(row=r, column=cc).fill = fill
        return cell

    def height(r, text, width):   # wrapped text: Excel does not grow the row by itself
        ws.row_dimensions[r].height = max(18, 15 * math.ceil(len(text) / (width * 1.15)) + 3)

    def inp(field, r, c, kind, label, merge_to=None):
        cell = ws.cell(row=r, column=c)
        for cc in range(c, (merge_to or c) + 1):
            x = ws.cell(row=r, column=cc)
            x.fill, x.border, x.protection = f_inp, box, Protection(locked=False)
            x.alignment = wrap
        if merge_to:
            ws.merge_cells(start_row=r, start_column=c, end_row=r, end_column=merge_to)
        if kind in ("text", "pct", "country"):
            cell.number_format = "@"   # kept as typed: "45%" or "1/2" stays text, not a number or a date
        if kind in L:
            lst(kind).add(cell)
        elif kind == "country":
            text = ",".join(n for _, n in countries)
            assert len(text) <= 250
            dv("country", type="list", formula1='"' + text + '"', errorTitle="Choose from the list", error="Choose the Member State from the drop-down list.").add(cell)
        elif kind == "year":
            dv("year", type="whole", operator="between", formula1="2000", formula2="2100", errorTitle="Reporting year", error="Enter the year as four digits, for example 2026.").add(cell)
        elif kind == "num":
            dv("num", type="decimal", operator="greaterThanOrEqual", formula1="0", errorTitle="Number", error="Enter a number (0 or more).").add(cell)
        elif kind == "pct":
            dv("pct", type="textLength", operator="lessThanOrEqual", formula1="80", showInputMessage=True, promptTitle="Percentage",
               prompt="A number such as 45 or 45%, or a short text if the exact share is not known (e.g. about half).").add(cell)
        else:
            dv("text", type="textLength", operator="lessThanOrEqual", formula1="400", errorTitle="Too long", error="Keep it to 400 characters or fewer.").add(cell)
        ref = cell.coordinate
        cells[field] = [ref, kind, label]
        wb.defined_names["f_" + field] = DefinedName("f_" + field, attr_text="'" + SHEET + "'!$" + re.sub(r"(\d+)", r"$\1", ref))
        return cell

    def section(r, title):
        put(r, 1, title, Font(bold=True, color="FFFFFF", size=12), f_sec, merge_to=5)
        ws.row_dimensions[r].height = 22

    def desc(r, text):
        put(r, 1, text, Font(italic=True, color=mute, size=10), merge_to=5)
        height(r, text, 140)

    def header(r, *titles):
        for c, t in enumerate(titles, 1):
            put(r, c, t, Font(bold=True, color=ink, size=10), f_hdr)

    # ── Title and instructions ──
    put(1, 1, "ICD-11 TM1 minimum data set · Country submission form", Font(bold=True, size=15, color=navy), merge_to=5)
    ws.row_dimensions[1].height = 26
    intro = ("One form = one Member State and one reporting year. Fill in the yellow cells; where a cell has a drop-down list, choose from it. "
             "Fields marked * are required: a required cell that is still empty is orange, and the colour goes when you fill it in. "
             "Aggregate national figures only: never enter names or personal details, also not in notes. "
             "When you have finished, save the file and upload it on the Country Submission page of the dashboard (Upload completed form). "
             "The record is checked and submitted after you confirm. A new file for the same Member State and year replaces the earlier submission.")
    put(2, 1, intro, Font(size=10, color=ink), align=top, merge_to=5)
    height(2, intro, 140)

    r = 4
    section(r, "Member State and reporting year"); r += 1
    put(r, 2, "Member State *", Font(bold=True, color=ink)); inp("country", r, 3, "country", "Member State"); r += 1
    put(r, 2, "Reporting year *", Font(bold=True, color=ink)); inp("year", r, 3, "year", "Reporting year")
    put(r, 4, "four digits, e.g. 2026", Font(italic=True, color=mute, size=10)); r += 2

    # ── Part 1 ──
    section(r, "Part 1 · Data readiness (5 criteria)"); r += 1
    desc(r, "Answer each criterion for the reporting year: No, Partially or Fully, and give a short evidence note or source (law, regulation, survey, report)."); r += 1
    header(r, "#", "Criterion", "Answer *", "Evidence note or source (optional)", ""); ws.merge_cells(start_row=r, start_column=4, end_row=r, end_column=5); r += 1
    for i, c in enumerate(crit, 1):
        put(r, 1, "%d." % i, Font(bold=True, color=navy)); put(r, 2, c["label"], Font(color=ink)); height(r, c["label"], 50)
        inp("r_" + c["k"], r, 3, "ANSWERS", "Part 1 · criterion %d" % i)
        inp("rn_" + c["k"], r, 4, "text", "Part 1 · criterion %d: evidence note" % i, merge_to=5)
        r += 1
    r += 1

    # ── Part 2 ──
    section(r, "Part 2 · MDS availability (12 items)"); r += 1
    desc(r, "For each item: can your country report it now at national level? If Available or Partly, name the main data source (leave it empty when Not available). "
            "Gaps are information, not failure: choose Not available rather than guessing."); r += 1
    header(r, "Tier", "MDS item", "Availability *", "Main data source *", "If Other: specify"); r += 1
    for it in items:
        put(r, 1, L["TIERS"][it["tier"]], Font(size=9, color=mute)); put(r, 2, it["label"], Font(bold=True, color=ink))
        inp("a_" + it["k"], r, 3, "AVAIL", "Part 2 · " + it["label"])
        inp("as_" + it["k"], r, 4, "SOURCES", "Part 2 · " + it["label"] + ": data source")
        inp("aso_" + it["k"], r, 5, "text", "Part 2 · " + it["label"] + ": other data source")
        r += 1
    r += 1

    # ── Part 3 ──
    section(r, "Part 3 · Aggregate indicators (6 indicators)"); r += 1
    desc(r, "For each indicator choose Reported or Not reported. A reported value needs its source, coverage and coding method. "
            "Percentages: a number (45 or 45%) or, if the exact share is not known, a short text (e.g. about half)."); r += 1
    for i, ind in enumerate(inds, 1):
        k, name = ind["k"], ind["label"]
        for c in range(1, 6): ws.cell(row=r, column=c).fill = f_hdr
        put(r, 1, "%d." % i, Font(bold=True, color=navy), f_hdr); put(r, 2, name + " *", Font(bold=True, color=ink), f_hdr)
        inp("ir_" + k, r, 3, "REPORTED", "Part 3 · " + name + ": Reported / Not reported")
        put(r, 4, "Reported or Not reported", Font(italic=True, color=mute, size=10), f_hdr); r += 1
        p = "Part 3 · " + name + ": "
        if ind["kind"] == "num":
            put(r, 2, "Value (" + ind["unit"] + ") *", Font(color=ink)); inp("iv_" + k, r, 3, "num", p + "value"); r += 1
        elif ind["kind"] == "dist2":
            put(r, 4, "Give at least one share.", Font(italic=True, color=mute, size=10))
            for j, (ck, cl) in enumerate(list(L["FAC_CATS"].items())):
                put(r, 2, "Facility · " + cl + " (%)", Font(color=ink)); inp("ivf_" + ck, r, 3, "pct", p + "facility · " + cl)
                if j == 0: alias["iv_" + k] = "ivf_" + ck
                r += 1
            for ck, cl in L["PROV_CATS"].items():
                put(r, 2, "Provider · " + cl + " (%)", Font(color=ink)); inp("ivp_" + ck, r, 3, "pct", p + "provider · " + cl); r += 1
        elif ind["kind"] == "agesex":
            put(r, 4, "Give at least one share.", Font(italic=True, color=mute, size=10))
            put(r, 2, "Female (%)", Font(color=ink)); inp("iv_female", r, 3, "pct", p + "female"); alias["iv_" + k] = "iv_female"; r += 1
            for ck, cl in L["AGE_CATS"].items():
                put(r, 2, "Age " + cl + " (%)", Font(color=ink)); inp("iva_" + ck, r, 3, "pct", p + "age " + cl); r += 1
        elif ind["kind"] == "top10":
            header(r, "", "Rank (give at least one disorder or pattern)", "TM1 disorder (code + title)", "TM1 pattern (code + title)", "")
            ws.merge_cells(start_row=r, start_column=4, end_row=r, end_column=5); r += 1
            for n in range(1, 11):
                put(r, 2, n, Font(color=ink), align=Alignment(horizontal="left", vertical="center"))
                inp("ivt_d%d" % n, r, 3, "text", p + "disorder %d" % n)
                inp("ivt_p%d" % n, r, 4, "text", p + "pattern %d" % n, merge_to=5)
                if n == 1: alias["iv_" + k] = "ivt_d1"
                r += 1
        else:
            raise AssertionError("indicator kind " + ind["kind"])
        for label, field, kind, what in (("Source *", "is_", "SOURCES", "source"), ("Source, if Other: specify", "iso_", "text", "other source"),
                                         ("Coverage *", "ic_", "COVERAGE", "coverage"), ("Coverage detail (optional, e.g. 12 sentinel facilities)", "icn_", "text", "coverage detail"),
                                         ("Coding method *", "im_", "METHODS", "coding method"), ("Coding method, if Other: specify", "imo_", "text", "other coding method")):
            put(r, 2, label, Font(color=ink)); inp(field + k, r, 3, kind, p + what); r += 1
        r += 1

    put(r, 1, "End of the form. Save the file, then upload it on the Country Submission page of the dashboard (Upload completed form).",
        Font(italic=True, color=mute, size=10), merge_to=5)

    # required cells that are still empty are orange, with the same rules as the web form (a data source only when the
    # item is available; indicator details only when Reported; at least one value per reported indicator)
    f_need = PatternFill("solid", start_color="FDBA74", end_color="FDBA74")
    need = lambda rng, cond: ws.conditional_formatting.add(rng, FormulaRule(formula=[cond], fill=f_need))
    ab = lambda f: "$" + re.sub(r"(\d+)", r"$\1", cells[f][0])
    empty = lambda f: "LEN(TRIM(%s))=0" % ab(f)
    for f in ["country", "year"] + ["r_" + c["k"] for c in crit] + ["a_" + it["k"] for it in items] + ["ir_" + ind["k"] for ind in inds]:
        need(cells[f][0], empty(f))
    for it in items:
        a = ab("a_" + it["k"])
        need(cells["as_" + it["k"]][0], 'AND(LEN(TRIM(%s))>0,%s<>"%s",%s)' % (a, a, L["AVAIL"]["not_available"], empty("as_" + it["k"])))
    for ind in inds:
        k, kind = ind["k"], ind["kind"]
        rep_ = '%s="%s"' % (ab("ir_" + k), REPORTED["yes"])
        vf = (["iv_" + k] if kind == "num" else
              ["ivf_" + c for c in L["FAC_CATS"]] + ["ivp_" + c for c in L["PROV_CATS"]] if kind == "dist2" else
              ["iv_female"] + ["iva_" + c for c in L["AGE_CATS"]] if kind == "agesex" else
              ["ivt_d%d" % n for n in range(1, 11)] + ["ivt_p%d" % n for n in range(1, 11)])
        rows = [int(re.sub(r"\D", "", cells[f][0])) for f in vf]
        last = "E" if kind == "top10" else "C"   # top 10: disorders in C, patterns in D:E
        need("C%d:%s%d" % (min(rows), last, max(rows)), "AND(%s,COUNTA($C$%d:$%s$%d)=0)" % (rep_, min(rows), last, max(rows)))
        for f in ("is_", "ic_", "im_"):
            need(cells[f + k][0], "AND(%s,%s)" % (rep_, empty(f + k)))

    # labels and keys cannot be changed by accident; the yellow cells stay open. No password: anyone can lift it (Review → Unprotect Sheet).
    ws.protection.sheet = True
    ws.protection.formatColumns = False
    ws.protection.formatRows = False
    ws.sheet_view.selection[0].activeCell = cells["country"][0]
    ws.sheet_view.selection[0].sqref = cells["country"][0]

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue(), cells, alias
