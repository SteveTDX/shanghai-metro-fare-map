# -*- coding: utf-8 -*-
"""生成示意图页面所需的数据：站点坐标、线路路径、票价矩阵。"""
import json
import math

from faremap import load_fares, line_paths

WORK = "E:/agentSPACE/shmetro/work"
MAP = "E:/agentSPACE/shmetro/map"

LINE_COLORS = {
    "1": "E4002B", "2": "97D700", "3": "FFD100", "4": "5F259F", "5": "823094",
    "6": "D40068", "7": "FF6900", "8": "009EDB", "9": "71C5E8", "10": "C1A7E2",
    "11": "76232F", "12": "007B5F", "13": "EF95CF", "14": "827A04", "15": "BCA886",
    "16": "2CD5C4", "17": "B67770", "18": "C09453", "41": "8C8C8C", "51": "008B95",
}

ALIAS = {
    "国家会展中心(2号线)": "国家会展中心",
    "国家会展中心(17号线)": "国家会展中心",
    "浦东南路(原东昌路)": "浦东南路",
}

# 高德线路名 -> 官方线路号
AMAP_LINE = {
    "1号线": "1", "2号线": "2", "3号线": "3", "4号线": "4", "5号线": "5",
    "6号线": "6", "7号线": "7", "8号线": "8", "9号线": "9", "10号线": "10",
    "11号线": "11", "12号线": "12", "13号线": "13", "14号线": "14", "15号线": "15",
    "16号线": "16", "17号线": "17", "18号线": "18", "浦江线": "41", "市域机场线": "51",
}

ALPHA = "0123456789abcdefghijklmnopqrstuvwxyz"


def mercator(lon, lat):
    x = math.radians(lon)
    y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
    return x, y


def main():
    st, price, missing = load_fares()
    stations = st["stations"]
    N = len(stations)
    idx_of = {s["name"]: i for i, s in enumerate(stations)}

    # ---------- 坐标 ----------
    d = json.load(open(f"{MAP}/amap_sub.json", encoding="utf-8"))
    cand = {}
    for L in d["l"]:
        ln = AMAP_LINE.get(L["ln"])
        if ln is None:
            continue
        for s in L["st"]:
            nm = ALIAS.get(s["n"], s["n"])
            lon, lat = s["sl"].split(",")
            cand.setdefault(nm, []).append((ln, float(lon), float(lat)))

    coords = []
    for s in stations:
        c = cand[s["name"]]
        # 优先取该站「代表线路」上的坐标
        pick = [v for v in c if v[0] == s["rep_line"]] or c
        lon = sum(v[1] for v in pick) / len(pick)
        lat = sum(v[2] for v in pick) / len(pick)
        coords.append((lon, lat))

    xs, ys = zip(*[mercator(lo, la) for lo, la in coords])
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    W, H, PAD = 1680, 1060, 46
    sc = min((W - 2 * PAD) / (x1 - x0), (H - 2 * PAD) / (y1 - y0))
    ox = (W - sc * (x1 - x0)) / 2
    oy = (H - sc * (y1 - y0)) / 2
    px = [round(ox + sc * (x - x0), 1) for x in xs]
    py = [round(oy + sc * (y1 - y), 1) for y in ys]

    # ---------- 线路路径（高德支线） ----------
    paths = line_paths()
    lines = []
    for ln in st["line_order"]:
        entry = {
            "id": ln,
            "name": st["line_names"][ln],
            "color": "#" + LINE_COLORS[ln],
            "paths": [],
            "loop": False,
        }
        for p in paths:
            if AMAP_LINE.get(p["line"]) == ln:
                entry["paths"].append([idx_of[n] for n in p["names"]])
                if p["loop"]:
                    entry["loop"] = True
        lines.append(entry)

    # ---------- 官方站序（用于下拉框） ----------
    line_stations = {ln: [idx_of[n] for n in seq] for ln, seq in st["line_stations"].items()}

    # ---------- 票价矩阵 ----------
    fare = []
    est = []
    for i in range(N):
        a = stations[i]["rep_id"]
        row = []
        for j in range(N):
            b = stations[j]["rep_id"]
            k = (a, b) if a < b else (b, a)
            v = price.get(k)
            row.append(ALPHA[int(v)] if v is not None else ".")
        fare.append("".join(row))
    est_pairs = sorted({(min(a, b), max(a, b)) for a, b in missing})
    rep_of = [s["rep_id"] for s in stations]
    est_idx = []
    for a, b in est_pairs:
        i, j = rep_of.index(a), rep_of.index(b)
        est_idx.append([i, j])

    out = {
        "stations": [
            {"n": s["name"], "x": px[i], "y": py[i], "l": s["lines"], "p": s["rep_line"]}
            for i, s in enumerate(stations)
        ],
        "lines": lines,
        "lineStations": line_stations,
        "fare": fare,
        "estimated": est_idx,
        "meta": {
            "w": W, "h": H,
            "source": "上海地铁官网路径票价接口 m.shmetro.com/interface/plantrip/pt.aspx",
            "coordSource": "高德地铁线路数据 map.amap.com/service/subway（站点经纬度）",
            "nStations": N,
            "nPairs": N * (N - 1) // 2,
            "nEstimated": len(est_pairs),
        },
    }
    json.dump(out, open(f"{WORK}/map_data.json", "w", encoding="utf-8"), ensure_ascii=False)
    print("站点", N, "线路", len(lines), "估算站对", len(est_pairs))
    print("画布", W, H, "缩放", round(sc, 1))
    print("文件大小", round(len(json.dumps(out, ensure_ascii=False)) / 1024), "KB")


if __name__ == "__main__":
    main()
