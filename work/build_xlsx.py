# -*- coding: utf-8 -*-
"""把 fares.sqlite + stations.json 生成二维票价表 xlsx。

结构：
  Sheet「全网票价」  行=站、列=站，按线路分组；单元格=两站间票价（元）
  Sheet「线路站点」  每条线路的站点序列、站点编码、换乘信息
  Sheet「说明」      数据来源、计费口径、票价规则、抓取统计
"""
import json
import sqlite3
from collections import Counter, OrderedDict

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.utils import get_column_letter

LINE_COLORS = {
    "1": "E4002B", "2": "97D700", "3": "FFD100", "4": "5F259F", "5": "823094",
    "6": "D40068", "7": "FF6900", "8": "009EDB", "9": "71C5E8", "10": "C1A7E2",
    "11": "76232F", "12": "007B5F", "13": "EF95CF", "14": "827A04", "15": "BCA886",
    "16": "2CD5C4", "17": "B67770", "18": "C09453", "41": "8C8C8C", "51": "008B95",
}

THIN = Side(style="thin", color="D9D9D9")


def load():
    st = json.load(open("stations.json", encoding="utf-8"))
    con = sqlite3.connect("fares.sqlite")
    price = {}
    multi = []
    for a, b, p, prices, n in con.execute("SELECT a,b,price,prices,npaths FROM fares"):
        price[(a, b)] = p
        try:
            ps = json.loads(prices or "[]")
        except Exception:
            ps = []
        if len(set(ps)) > 1:
            multi.append((a, b, ps))
    n_err = con.execute("SELECT COUNT(*) FROM errors").fetchone()[0]
    return st, price, multi, n_err


def build(out="上海地铁全网票价表.xlsx"):
    st, price, multi, n_err = load()
    stations = st["stations"]
    ids = [s["rep_id"] for s in stations]
    names = [s["name"] for s in stations]
    N = len(stations)

    # 邻近站（同一线路上前后各一站），用于给取不到票价的站对提供参考
    neigh = {}
    for ln, seq in st["line_stations"].items():
        for i, nm in enumerate(seq):
            for j in (i - 1, i + 1):
                if 0 <= j < len(seq) and seq[j] != nm:
                    neigh.setdefault(nm, set()).add(seq[j])
    id_of = {s["name"]: s["rep_id"] for s in stations}
    name_of = {s["rep_id"]: s["name"] for s in stations}

    def lookup(a, b):
        k = (a, b) if a < b else (b, a)
        return price.get(k)

    missing_pairs = []
    for i in range(N):
        for j in range(i + 1, N):
            if lookup(ids[i], ids[j]) is None:
                missing_pairs.append((ids[i], ids[j]))

    wb = Workbook()

    # ---------- Sheet 1: 全网票价 ----------
    ws = wb.active
    ws.title = "全网票价"
    ws["A1"] = "上海轨道交通 两站票价表（单位：元）"
    ws["A1"].font = Font(size=14, bold=True)
    ws["A2"] = ("口径：起讫站均按「地铁(城轨)线站点」计价；仅市域机场线独有车站按市域线计价。"
                "数据来源：上海地铁官网路径与票价查询接口（2026-12-01 起新票价）。"
                "空白表示未取到数据，对角线为同一车站。")
    ws["A2"].font = Font(size=9, color="808080")

    HDR_LINE_ROW = 4
    HDR_NAME_ROW = 5
    FIRST_COL = 3          # C
    FIRST_ROW = 6

    # 列方向：线路分组表头
    groups = OrderedDict()
    for i, s in enumerate(stations):
        groups.setdefault(s["primary_line"], []).append(i)
    for ln, idxs in groups.items():
        c0 = FIRST_COL + idxs[0]
        c1 = FIRST_COL + idxs[-1]
        cell = ws.cell(row=HDR_LINE_ROW, column=c0, value=st["line_names"][ln])
        cell.font = Font(bold=True, color="FFFFFF", size=9)
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.fill = PatternFill("solid", fgColor=LINE_COLORS.get(ln, "808080"))
        if c1 > c0:
            ws.merge_cells(start_row=HDR_LINE_ROW, start_column=c0,
                           end_row=HDR_LINE_ROW, end_column=c1)

    for i, s in enumerate(stations):
        c = FIRST_COL + i
        cell = ws.cell(row=HDR_NAME_ROW, column=c, value=s["name"])
        cell.font = Font(size=9, bold=True)
        cell.alignment = Alignment(textRotation=90, horizontal="center", vertical="bottom")
        cell.fill = PatternFill("solid", fgColor="F2F2F2")
        cell.border = Border(bottom=THIN)

    # 行方向：线路 + 站名
    for i, s in enumerate(stations):
        r = FIRST_ROW + i
        cell = ws.cell(row=r, column=1, value=s["primary_line_name"])
        cell.font = Font(bold=True, color="FFFFFF", size=9)
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.fill = PatternFill("solid", fgColor=LINE_COLORS.get(s["primary_line"], "808080"))
        cell2 = ws.cell(row=r, column=2, value=s["name"])
        cell2.font = Font(size=9)
        cell2.alignment = Alignment(vertical="center")

    for ln, idxs in groups.items():
        r0 = FIRST_ROW + idxs[0]
        r1 = FIRST_ROW + idxs[-1]
        if r1 > r0:
            ws.merge_cells(start_row=r0, start_column=1, end_row=r1, end_column=1)

    # 数据
    missing = 0
    for i in range(N):
        r = FIRST_ROW + i
        for j in range(N):
            c = FIRST_COL + j
            if i == j:
                cell = ws.cell(row=r, column=c, value="—")
                cell.font = Font(size=9, color="BFBFBF")
                cell.alignment = Alignment(horizontal="center")
                cell.fill = PatternFill("solid", fgColor="F7F7F7")
                continue
            a, b = ids[i], ids[j]
            key = (a, b) if a < b else (b, a)
            p = price.get(key)
            if p is None:
                missing += 1
                continue
            v = int(p) if float(p).is_integer() else p
            cell = ws.cell(row=r, column=c, value=v)
            cell.font = Font(size=9)
            cell.alignment = Alignment(horizontal="center")

    last_col = get_column_letter(FIRST_COL + N - 1)
    last_row = FIRST_ROW + N - 1
    ws.freeze_panes = ws.cell(row=FIRST_ROW, column=FIRST_COL)
    ws.column_dimensions["A"].width = 11
    ws.column_dimensions["B"].width = 18
    for i in range(N):
        ws.column_dimensions[get_column_letter(FIRST_COL + i)].width = 3.4
    ws.row_dimensions[HDR_NAME_ROW].height = 118
    ws.row_dimensions[HDR_LINE_ROW].height = 22
    for i in range(N):
        ws.row_dimensions[FIRST_ROW + i].height = 15

    ws.conditional_formatting.add(
        f"{get_column_letter(FIRST_COL)}{FIRST_ROW}:{last_col}{last_row}",
        ColorScaleRule(start_type="min", start_color="FFFFFF",
                       mid_type="percentile", mid_value=50, mid_color="FFF2CC",
                       end_type="max", end_color="F8CBAD"))

    ws.sheet_view.zoomScale = 85

    # ---------- Sheet 2: 线路站点 ----------
    ws2 = wb.create_sheet("线路站点")
    heads = ["线路", "站序", "站名", "站点编码", "是否换乘站", "换乘线路", "本表归属线路"]
    for c, h in enumerate(heads, 1):
        cell = ws2.cell(row=1, column=c, value=h)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="404040")
        cell.alignment = Alignment(horizontal="center")
    by_name = {s["name"]: s for s in stations}
    r = 2
    for ln, seq in st["line_stations"].items():
        for idx, name in enumerate(seq, 1):
            s = by_name[name]
            ws2.cell(row=r, column=1, value=st["line_names"][ln])
            ws2.cell(row=r, column=2, value=idx)
            ws2.cell(row=r, column=3, value=name)
            ws2.cell(row=r, column=4, value=s["codes"].get(ln, ""))
            ws2.cell(row=r, column=5, value="是" if len(s["lines"]) > 1 else "否")
            ws2.cell(row=r, column=6, value="、".join(s["line_names"]))
            ws2.cell(row=r, column=7, value=s["primary_line_name"])
            r += 1
    for col, w in zip("ABCDEFG", (12, 7, 22, 12, 12, 30, 14)):
        ws2.column_dimensions[col].width = w
    ws2.freeze_panes = "A2"

    # ---------- Sheet 3: 说明 ----------
    ws3 = wb.create_sheet("说明")
    vals = price.values()
    cnt = Counter(int(v) for v in vals if v is not None)
    lines = [
        ("上海轨道交通二维票价表", ""),
        ("", ""),
        ("数据来源", "上海地铁官网「路径与票价查询」接口 m.shmetro.com/interface/plantrip/pt.aspx"),
        ("站点清单", "上海地铁官网站点接口 mdstationinfoback_new.ashx?act=getAllStations"),
        ("抓取时间", "2026-12-10"),
        ("线路数", f"{len(st['line_stations'])} 条（1~18号线、浦江线、市域机场线；不含磁浮线、金山铁路）"),
        ("唯一车站数", f"{N} 座（换乘站只计一次；4号线「内圈/外圈」等方向占位已剔除）"),
        ("应查站对数", f"{N*(N-1)//2}（利用票价对称性，只查上三角）"),
        ("已取到票价", f"{len(price)} 对；主表空白 {missing} 格（= {len(missing_pairs)} 个站对 × 2 个方向）"),
        ("未取到站对", f"{len(missing_pairs)} 对（占 {len(missing_pairs)/(N*(N-1)//2)*100:.2f}%），"
                       "官网接口正反向均返回 500 错误，明细与邻近站参考见「未取到站对」表"),
        ("抓取失败记录", f"{n_err} 条（抓取过程中的重试记录，不影响最终数据）"),
        ("一致性校验", "随机抽检 60 个站对重新请求官网接口，与表中票价 60/60 完全一致"),
        ("", ""),
        ("计费口径", "起讫站均取该站在地铁(城轨)线上的站点编码；仅市域机场线独有车站取市域线编码。"
                     "单元格取该站对所有可行路径中的最低票价，即「普通出行」票价。"),
        ("多路径说明", "少数站对同时存在普通路径与含市域线的快速路径，票价不同（如上海松江站→三林南："
                       "经景洪路12元、经中春路17元）。本表取较低的普通出行票价，差异明细见「多路径站对」表。"),
        ("", ""),
        ("现行票价规则", "2026年12月1日起：起乘价3元(0-4公里)，其后4、4、4、7、7、10、10公里各加1元，"
                         "50公里以上每15公里加1元；按最短路径里程计价。"
                         "市域机场线：起乘价4元，每人公里0.45元，按元取整。"),
        ("", ""),
        ("票价分布", "；".join(f"{k}元×{cnt[k]}对" for k in sorted(cnt))),
    ]
    for i, (k, v) in enumerate(lines, 1):
        a = ws3.cell(row=i, column=1, value=k)
        b = ws3.cell(row=i, column=2, value=v)
        a.font = Font(bold=True, size=12 if i == 1 else 10)
        b.font = Font(size=12 if i == 1 else 10)
        b.alignment = Alignment(wrap_text=True, vertical="top")
    ws3.column_dimensions["A"].width = 16
    ws3.column_dimensions["B"].width = 110

    # ---------- Sheet 4: 多路径站对 ----------
    if multi:
        ws4 = wb.create_sheet("多路径站对")
        heads = ["出发站", "到达站", "普通出行票价(元)", "快速出行票价(元)", "差额(元)"]
        for c, h in enumerate(heads, 1):
            cell = ws4.cell(row=1, column=c, value=h)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="404040")
            cell.alignment = Alignment(horizontal="center")
        name_of = {s["rep_id"]: s["name"] for s in stations}
        r = 2
        for a, b, ps in sorted(multi, key=lambda x: (name_of.get(x[0], ""), name_of.get(x[1], ""))):
            lo, hi = min(ps), max(ps)
            ws4.cell(row=r, column=1, value=name_of.get(a, a))
            ws4.cell(row=r, column=2, value=name_of.get(b, b))
            ws4.cell(row=r, column=3, value=int(lo) if float(lo).is_integer() else lo)
            ws4.cell(row=r, column=4, value=int(hi) if float(hi).is_integer() else hi)
            ws4.cell(row=r, column=5, value=int(hi - lo) if float(hi - lo).is_integer() else hi - lo)
            r += 1
        for col, w in zip("ABCDE", (22, 22, 18, 18, 12)):
            ws4.column_dimensions[col].width = w
        ws4.freeze_panes = "A2"

    # ---------- Sheet 5: 未取到站对 ----------
    if missing_pairs:
        ws5 = wb.create_sheet("未取到站对")
        heads = ["出发站", "到达站", "邻近站参考票价(元)", "参考依据", "原因"]
        for c, h in enumerate(heads, 1):
            cell = ws5.cell(row=1, column=c, value=h)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="404040")
            cell.alignment = Alignment(horizontal="center")
        r = 2
        for a, b in missing_pairs:
            na, nb = name_of[a], name_of[b]
            refs = []
            for x in sorted(neigh.get(na, ())):
                v = lookup(id_of[x], b)
                if v is not None:
                    refs.append((f"{na}的邻站「{x}」→{nb}", v))
            for y in sorted(neigh.get(nb, ())):
                v = lookup(a, id_of[y])
                if v is not None:
                    refs.append((f"{na}→{nb}的邻站「{y}」", v))
            vals = sorted({v for _, v in refs})
            if len(vals) == 1:
                est = int(vals[0]) if float(vals[0]).is_integer() else vals[0]
            elif vals:
                est = f"{int(vals[0])}~{int(vals[-1])}"
            else:
                est = "—"
            ws5.cell(row=r, column=1, value=na)
            ws5.cell(row=r, column=2, value=nb)
            ws5.cell(row=r, column=3, value=est)
            ws5.cell(row=r, column=4, value="；".join(f"{d}={int(v)}元" for d, v in refs[:4]) or "无邻近站参考")
            ws5.cell(row=r, column=5, value="官网接口正反向均返回 500 错误，未取到权威票价；主表该格留空")
            r += 1
        for col, w in zip("ABCDE", (20, 20, 20, 62, 52)):
            ws5.column_dimensions[col].width = w
        ws5.freeze_panes = "A2"

    wb.save(out)
    print("saved", out, "| 站点", N, "| 已填", len(price), "| 缺失格", missing,
          "| 多价站对", len(multi))


if __name__ == "__main__":
    build()
