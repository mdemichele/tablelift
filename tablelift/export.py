import csv
import io
import re


def one_line(s):
    return re.sub(r"\s*\n\s*", " ", s or "").strip()


def to_grid(table):
    g = [[""] * table["cols"] for _ in range(table["rows"])]
    for c in table["cells"]:
        g[c["r"]][c["c"]] = one_line(c["text"])
    return g


def to_csv(table):
    f = io.StringIO()
    csv.writer(f).writerows(to_grid(table))
    return ("\ufeff" + f.getvalue()).encode("utf-8")  # the mark makes Excel read accents correctly


NUMBER = re.compile(r"^\(?-?(0|[1-9]\d{0,2}(,\d{3})+|[1-9]\d{0,14})(\.\d+)?\)?$")


def number(s):
    """A plain number, or None. IDs with leading zeros, dates and codes stay as text."""
    if not NUMBER.match(s) or s.startswith("(") != s.endswith(")") or len(re.sub(r"\D", "", s)) > 15:
        return None
    v = float(s.strip("()").replace(",", ""))
    return -v if s.startswith("(") else v


def to_xlsx(tables, numbers=True):
    import xlsxwriter
    f = io.BytesIO()
    book = xlsxwriter.Workbook(f, {"in_memory": True})
    used = set()
    for i, t in enumerate(tables):
        base = re.sub(r"[\[\]:*?/\\]", " ", t.get("name") or f"Table {i + 1}").strip(" '")[:28] or f"Table {i + 1}"
        name, k = base, 2
        while name.lower() in used:
            name, k = f"{base[:25]} {k}", k + 1
        used.add(name.lower())
        sheet = book.add_worksheet(name)
        styles = {}

        def style(text, merged):
            digits = len(text.strip("()").partition(".")[2])
            fmt = ("#,##0" if "," in text else "0") + ("." + "0" * digits if digits else "") if number(text) is not None and numbers else None
            key = (fmt, merged)
            if key not in styles:
                d = {"valign": "top"}
                if fmt:
                    d["num_format"] = fmt
                if merged:
                    d["align"] = "center"
                styles[key] = book.add_format(d)
            return styles[key]

        width = [8] * t["cols"]
        for c in t["cells"]:
            text = one_line(c["text"])
            merged = c["rs"] > 1 or c["cs"] > 1
            fmt = style(text, merged)
            if merged:
                sheet.merge_range(c["r"], c["c"], c["r"] + c["rs"] - 1, c["c"] + c["cs"] - 1, "", fmt)
            else:
                width[c["c"]] = min(50, max(width[c["c"]], len(text) + 1))
            v = number(text) if numbers else None
            if v is not None:
                sheet.write_number(c["r"], c["c"], v, fmt)
            elif text:
                sheet.write_string(c["r"], c["c"], text, fmt)  # never as a formula
        for j, w in enumerate(width):
            sheet.set_column(j, j, w)
    book.close()
    return f.getvalue()
