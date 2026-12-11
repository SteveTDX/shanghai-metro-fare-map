# -*- coding: utf-8 -*-
"""从上海地铁官网站点接口生成规范化站点清单 stations.json。

规则：
- 站点按「首次出现的线路」归组，组内按该线路站序排列 -> 表格横纵轴的分组顺序
- 同一物理站（同名）在多条线上出现时只保留一行，记录其全部所属线路
- 4号线的「内圈/外圈/内圈(宜山路)/外圈(宜山路)」是环线方向占位，不是车站，剔除
"""
import collections
import json

SRC = "allst.html"
PSEUDO = {"内圈", "外圈", "内圈(宜山路)", "外圈(宜山路)"}
LINE_NAMES = {
    "1": "1号线", "2": "2号线", "3": "3号线", "4": "4号线", "5": "5号线",
    "6": "6号线", "7": "7号线", "8": "8号线", "9": "9号线", "10": "10号线",
    "11": "11号线", "12": "12号线", "13": "13号线", "14": "14号线", "15": "15号线",
    "16": "16号线", "17": "17号线", "18": "18号线", "41": "浦江线", "51": "市域机场线",
}


def line_of(code):
    return code[:2].lstrip("0") if code[0] == "0" else code[:2]


def main():
    raw = json.load(open(SRC, encoding="utf-8"))

    lines = collections.OrderedDict()
    for d in raw:
        ln = line_of(d["key"])
        lines.setdefault(ln, []).append((d["key"], d["value"].strip()))

    # 每条线路的有序站名（去重保序）
    line_seq = {ln: [n for _, n in v if n not in PSEUDO] for ln, v in lines.items()}
    # 站点 -> 所属线路（按线路顺序）
    station_lines = collections.defaultdict(list)
    for ln, seq in line_seq.items():
        for n in seq:
            if ln not in station_lines[n]:
                station_lines[n].append(ln)

    # 站点 -> 各线路对应的站点编码
    station_codes = collections.defaultdict(dict)
    for ln, v in lines.items():
        for code, name in v:
            if name in PSEUDO:
                continue
            station_codes[name].setdefault(ln, code)

    stations = []
    added = set()
    for ln, seq in line_seq.items():
        for idx, name in enumerate(seq, 1):
            if name in added:
                continue
            added.add(name)
            codes = station_codes[name]
            rep_line = station_lines[name][0]
            stations.append({
                "name": name,
                "primary_line": ln,
                "primary_line_name": LINE_NAMES[ln],
                "order_in_line": idx,
                "lines": station_lines[name],
                "line_names": [LINE_NAMES[x] for x in station_lines[name]],
                "rep_line": rep_line,
                "rep_id": codes[rep_line],
                "codes": codes,
            })

    out = {
        "source": "https://m.shmetro.com/core/shmetro/mdstationinfoback_new.ashx?act=getAllStations",
        "line_order": list(line_seq.keys()),
        "line_names": LINE_NAMES,
        "line_stations": {ln: seq for ln, seq in line_seq.items()},
        "stations": stations,
    }
    json.dump(out, open("stations.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print("线路数:", len(line_seq), " 唯一车站数:", len(stations))
    cnt = collections.Counter(s["primary_line"] for s in stations)
    for ln in line_seq:
        print(f"  {LINE_NAMES[ln]:<8} 线路站数 {len(line_seq[ln]):>3}  归属该线(首次出现) {cnt[ln]:>3}")
    multi = [s for s in stations if len(s["lines"]) > 1]
    print("换乘站(多线):", len(multi))


if __name__ == "__main__":
    main()
