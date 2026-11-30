"""數據表模式：欄位／單位、預覽，以及用 Python 實際計算總和、平均、排名。"""
import re

_SUM_RE = re.compile(r"總和|总和|合計|合计|加總|加总|總計|总计|sum", re.I)
_AVG_RE = re.compile(r"平均|均值|平均值|average|mean", re.I)
_RANK_RE = re.compile(r"排名|排第|名次|最高|最低|最大|最小|前\s*\d+|top\s*\d*|倒數|倒数", re.I)
_TOP_RE = re.compile(r"前\s*(\d+)|top\s*(\d+)", re.I)
_TARGET_RE = re.compile(r"(.+?)(?:的)?(?:排名|排第幾|排第几|名次)")
_TARGET_POSSESSIVE_RE = re.compile(r"^(.+?)的[^的]{0,12}?(?:排名|排第幾|排第几|名次)")


def _fmt_num(value, unit="", number_format=""):
    if value is None:
        return ""
    pct = "%" in (number_format or "") or unit.strip() in ("%", "％")
    if pct and abs(value) <= 1.5:
        shown = value * 100.0
        text = ("%.2f" % shown).rstrip("0").rstrip(".")
        return text + "%"
    text = ("%.2f" % float(value)).rstrip("0").rstrip(".")
    return text + ((" " + unit) if unit else "")


def display_name(column):
    """欄名若已含單位，顯示時不要重複加上（萬元）。"""
    name = (column.get("name") or "").strip()
    return re.sub(r"\s*[（(][^）)]{1,20}[）)]\s*$", "", name).strip() or name


def _column_matches(column, message):
    name = (column.get("name") or "").strip()
    plain = display_name(column)
    if not plain:
        return False
    return plain in message or name in message


def find_column(sheet, message):
    cols = [c for c in sheet.get("columns") or [] if c.get("numeric_count", 0) > 0]
    exact = [c for c in cols if _column_matches(c, message)]
    if exact:
        return exact[0], []
    # 用「金額／成績／數量」等泛稱找名稱包含該詞的欄位。
    for word in re.findall(r"[㐀-鿿]{2,8}", message or ""):
        hits = [c for c in cols if word in (c.get("name") or "")]
        if hits:
            return hits[0], []
    if len(cols) == 1:
        return cols[0], []
    return None, cols


def _operation(message):
    if _SUM_RE.search(message or ""):
        return "sum"
    if _AVG_RE.search(message or ""):
        return "avg"
    if _RANK_RE.search(message or ""):
        return "rank"
    return ""


def _citation(sheet, column=None, cells=None):
    item = {"sheet": sheet.get("name") or ""}
    if column:
        item["column"] = column.get("name")
        item["range"] = column.get("range")
    if cells:
        item["cells"] = cells[:12]
    return item


def _values(column):
    return [v for v in column.get("values") or [] if isinstance(v.get("value"), (int, float))]


def _find_target_row(sheet, message):
    target = ""
    m = _TARGET_POSSESSIVE_RE.search(message or "") or _TARGET_RE.search(message or "")
    if m:
        target = m.group(1).strip()
    if not target:
        return None
    target = re.sub(r"^(?:請問|请问|幫我|帮我|查|看)?", "", target).strip()
    for row in sheet.get("lookup_rows") or []:
        cells = row.get("cells") or []
        if any(target and target in str(v) for v in cells):
            return row
    return None


def _rank_answer(sheet, column, message):
    values = _values(column)
    if not values:
        return None
    asc = bool(re.search(r"最低|最小|倒數|倒数", message or ""))
    top_match = _TOP_RE.search(message or "")
    n = int(next((g for g in top_match.groups() if g), 5)) if top_match else 5
    n = max(1, min(n, 20))
    target_row = _find_target_row(sheet, message)
    if target_row is not None:
        for idx, item in enumerate(values):
            if int(item.get("row") or 0) == int(target_row.get("row") or 0):
                ordered = sorted(values, key=lambda v: v["value"], reverse=not asc)
                rank = next((i + 1 for i, v in enumerate(ordered) if v is item), None)
                if rank:
                    return {
                        "direct_reply": (
                            "答案：%s 在「%s」的排名是第 %d 名（共 %d 筆），數值為 %s。\n"
                            "位置：工作表「%s」%s（第 %d 列）。"
                            % (target_row.get("label") or "這個項目", column.get("name"), rank,
                               len(values), _fmt_num(item["value"], column.get("unit"), ""),
                               sheet.get("name"), item.get("coordinate"), item.get("row"))
                        ),
                        "citations": [_citation(sheet, column, [item.get("coordinate")])],
                    }
    ordered = sorted(values, key=lambda v: v["value"], reverse=not asc)
    picked = ordered[:n]
    lines = []
    for i, item in enumerate(picked, 1):
        row = next((r for r in sheet.get("lookup_rows") or []
                    if int(r.get("row") or 0) == int(item.get("row") or 0)), None)
        label = (row or {}).get("label") or "第%d列" % item.get("row", 0)
        lines.append("%d. %s：%s（%s）" % (
            i, label, _fmt_num(item["value"], column.get("unit"), ""), item.get("coordinate")))
    direction = "最低" if asc else "最高"
    return {
        "direct_reply": (
            "答案：「%s」%s的 %d 筆如下（共 %d 筆）：\n%s\n"
            "位置：工作表「%s」%s。"
            % (column.get("name"), direction, len(picked), len(values), "\n".join(lines),
               sheet.get("name"), column.get("range"))
        ),
        "citations": [_citation(sheet, column,
                                [i.get("coordinate") for i in picked])],
    }


def answer_query(analysis, message):
    """學生問總和／平均／排名時，直接用 Python 算，不讓模型猜數字。"""
    sheets = analysis.get("sheets") or []
    if not sheets or analysis.get("mode") != "spreadsheet":
        return None
    op = _operation(message)
    if not op:
        return None
    # 先找訊息中明確提到的工作表；再找哪張工作表有被問到的欄位。
    named = [s for s in sheets if (s.get("name") or "") and (s.get("name") in (message or ""))]
    sheet = named[0] if named else None
    column = None
    candidates = []
    if sheet:
        column, candidates = find_column(sheet, message)
    if column is None:
        for candidate_sheet in ([sheet] if sheet else []) + [s for s in sheets if s is not sheet]:
            found, cand = find_column(candidate_sheet, message)
            if found:
                sheet, column, candidates = candidate_sheet, found, cand
                break
    if sheet is None:
        sheet = sheets[0]
    if column is None:
        names = "、".join("「%s」" % c.get("name") for c in candidates[:8]) or "（沒有數值欄位）"
        return {
            "direct_reply": (
                "答案：我需要知道要計算哪一個欄位。這張工作表可用的數值欄位有：%s。\n"
                "例如：「%s 的總和是多少？」" % (names, (candidates[0].get("name") if candidates else "B 欄"))
            ),
            "citations": [_citation(sheet)],
        }
    values = _values(column)
    if not values:
        return {
            "direct_reply": "答案：工作表「%s」的「%s」沒有可計算的數值。" % (
                sheet.get("name"), column.get("name")),
            "citations": [_citation(sheet, column)],
        }
    if op == "rank":
        result = _rank_answer(sheet, column, message)
        if result:
            return result
        return None
    total = sum(v["value"] for v in values)
    if op == "sum":
        answer_text = _fmt_num(total, column.get("unit"), "")
        label = "總和"
    else:
        answer_text = _fmt_num(total / len(values), column.get("unit"), "")
        label = "平均"
    return {
        "direct_reply": (
            "答案：工作表「%s」的「%s」%s是 %s（共 %d 個數值）。\n"
            "計算方式：Python 讀取 %s 的數值後%s。"
            % (sheet.get("name"), column.get("name"), label, answer_text, len(values),
               column.get("range"), "加總" if op == "sum" else "取平均")
        ),
        "citations": [_citation(sheet, column)],
    }


def _preview_payload(extracted):
    sheets = []
    for ws in extracted.get("sheets") or []:
        rows = ws.get("rows") or []
        header_row = int(ws.get("header_row") or 1)
        columns = []
        for col in ws.get("columns") or []:
            values = []
            for r in range(header_row, len(rows)):
                if col["index"] - 1 >= len(rows[r]):
                    continue
                cell = rows[r][col["index"] - 1]
                val = cell.get("value")
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    values.append({
                        "row": r + 1,
                        "coordinate": cell.get("coordinate"),
                        "value": float(val),
                    })
            columns.append({
                "index": col["index"],
                "letter": col["letter"],
                "name": col["name"],
                "unit": col.get("unit") or "",
                "range": col.get("range"),
                "numeric_count": len(values),
                "values": values,
                "sample_values": values[:8],
            })
        preview = []
        for r in range(min(len(rows), 30)):
            preview.append({
                "row": r + 1,
                "cells": [
                    str(c.get("display_value")) if c.get("display_value") is not None
                    else (str(c.get("value")) if c.get("value") is not None else "")
                    for c in rows[r]
                ],
            })
        lookup = []
        for r in range(len(rows)):
            cells = [str(c.get("value")) if c.get("value") is not None else "" for c in rows[r][:12]]
            label = next((v for v in cells if v and not re.fullmatch(r"-?\d+(?:\.\d+)?", v)), "")
            lookup.append({"row": r + 1, "cells": cells, "label": label})
        sheets.append({
            "name": ws.get("name"),
            "header_row": header_row,
            "max_row": ws.get("max_row"),
            "max_col": ws.get("max_col"),
            "columns": columns,
            "preview_rows": preview,
            "lookup_rows": lookup,
            "charts": ws.get("charts") or [],
            "merged": ws.get("merged") or [],
            "row_count": len(rows),
        })
    return sheets


def analyze(extracted):
    sheets = _preview_payload(extracted)
    all_columns = []
    for sheet in sheets:
        for col in sheet["columns"]:
            all_columns.append((sheet["name"], col))
    lines = []
    for sheet in sheets:
        cols = "、".join(
            ("%s%s" % (display_name(c), ("（%s）" % c["unit"]) if c["unit"] else ""))
            for c in sheet["columns"][:12]
        )
        lines.append("工作表「%s」：%d 列 × %d 欄；欄位：%s" % (
            sheet["name"], sheet.get("row_count") or 0, sheet.get("max_col") or 0, cols))
    overview = "\n".join(lines)
    numeric_cols = [c for _, c in all_columns if c.get("numeric_count")]
    units = []
    for sheet in sheets:
        for col in sheet["columns"]:
            units.append({
                "id": "c_%s_%s" % (sheet["name"], col["letter"]),
                "text": "%s%s" % (display_name(col), ("（%s）" % col["unit"]) if col["unit"] else ""),
                "label": "欄位",
                "labels": ["欄位"],
                "color": "",
                "highlight": False,
                "section_kind": "sheet",
                "section_label": sheet["name"],
                "sheet": sheet["name"],
                "column": col["letter"],
                "confidence": 1.0,
                "model_label": "",
                "model_confidence": 0.0,
                "label_source": "layout",
                "reason": "工作表欄位",
                "uncertain": False,
                "location": {"sheet": sheet["name"], "range": col.get("range")},
            })
    warnings = []
    if not sheets:
        warnings.append("這個 Excel 檔沒有可讀取的工作表。")
    if any(not c.get("numeric_count") for _, c in all_columns):
        warnings.append("部分欄位沒有數值，總和／平均只會使用數值儲存格。")
    return {
        "mode": "spreadsheet",
        "title": extracted.get("title") or "",
        "overview": overview,
        "sections": [],
        "sheets": sheets,
        "units": units,
        "figures": [],
        "label_counts": {"欄位": len(units)},
        "legend": [{"label": "欄位", "name": "欄位", "color": "", "count": len(units)}],
        "stats": {
            "sheets": len(sheets),
            "columns": sum(len(s["columns"]) for s in sheets),
            "numeric_columns": len(numeric_cols),
            "rows": sum(s.get("row_count") or 0 for s in sheets),
        },
        "warnings": warnings,
    }


def profile_for_ai(analysis, message="", limit=4000):
    """給文字模型的表格摘要（不含全部原始資料，避免 prompt 過長）。"""
    parts = []
    sheets = analysis.get("sheets") or []
    for sheet in sheets[:3]:
        parts.append("工作表「%s」：%d 列，欄位如下：" % (
            sheet.get("name"), sheet.get("row_count") or 0))
        for col in sheet.get("columns") or []:
            name = col.get("name")
            sample = ", ".join(str(v.get("value")) for v in (col.get("values") or [])[:6])
            parts.append("- %s（%s）：範圍 %s，數值 %d 個%s" % (
                name, col.get("unit") or "無單位", col.get("range"),
                col.get("numeric_count") or 0,
                ("，例如 " + sample) if sample else "",
            ))
        preview = sheet.get("preview_rows") or []
        if preview:
            parts.append("前幾列預覽：")
            for row in preview[:8]:
                parts.append("第%d列：%s" % (row.get("row"), " | ".join(row.get("cells") or [])))
    text = "\n".join(parts)
    if len(text) > limit:
        text = text[:limit] + "…"
    return text
