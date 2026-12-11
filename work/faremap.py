# -*- coding: utf-8 -*-
"""票价边界计算核心：给定起始站与票价档位，求每条线路上「最后一个同档票价」的边界站。

规则（按用户口径）：
  对某一条线路（支线单独算），把该线各站按线路顺序排列，取票价 <= 档位 的连续区段；
  在区段内找到票价 == 档位 的最外侧站，若它紧邻更高票价（或位于线路端点），
  则它就是这条线路在这个方向上的「最远站点边界」。
  也就是：这条线该价位档次的站点中，距离下一档价位（数值+1）最近的一站。
"""
import json
import sqlite3
from collections import defaultdict

WORK = "E:/agentSPACE/shmetro/work"
MAP = "E:/agentSPACE/shmetro/map"


def load_fares():
    """返回 {rep_id: {rep_id: price}}，缺失站对用邻近站推算补齐。"""
    st = json.load(open(f"{WORK}/stations.json", encoding="utf-8"))
    con = sqlite3.connect(f"{WORK}/fares.sqlite")
    price = {}
    for a, b, p in con.execute("SELECT a,b,price FROM fares"):
        price[(a, b)] = p
    con.close()

    stations = st["stations"]
    ids = [s["rep_id"] for s in stations]
    name_of = {s["rep_id"]: s["name"] for s in stations}
    id_of = {s["name"]: s["rep_id"] for s in stations}

    neigh = defaultdict(set)
    for ln, seq in st["line_stations"].items():
        for i, nm in enumerate(seq):
            for j in (i - 1, i + 1):
                if 0 <= j < len(seq) and seq[j] != nm:
                    neigh[id_of[nm]].add(id_of[seq[j]])

    def get(a, b):
        k = (a, b) if a < b else (b, a)
        return price.get(k)

    missing = []
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            if get(ids[i], ids[j]) is None:
                missing.append((ids[i], ids[j]))

    # 缺失站对：用「起点换邻近站」或「终点换邻近站」的票价中位数推算
    for a, b in missing:
        cand = []
        for na in neigh[a]:
            v = get(na, b)
            if v is not None:
                cand.append(v)
        for nb in neigh[b]:
            v = get(a, nb)
            if v is not None:
                cand.append(v)
        if cand:
            cand.sort()
            est = cand[len(cand) // 2]
            price[(a, b) if a < b else (b, a)] = est
    return st, price, missing


def line_paths():
    """用高德线路数据得到每条线路（含支线）的站序；站名映射到官方站名。"""
    d = json.load(open(f"{MAP}/amap_sub.json", encoding="utf-8"))
    alias = {
        "国家会展中心(2号线)": "国家会展中心",
        "国家会展中心(17号线)": "国家会展中心",
        "浦东南路(原东昌路)": "浦东南路",
    }
    paths = []
    for L in d["l"]:
        if L["ln"] == "磁浮线":
            continue
        names = [alias.get(s["n"], s["n"]) for s in L["st"]]
        paths.append({"line": L["ln"], "names": names, "loop": L["ln"] == "4号线"})
    return paths


def boundary_stations(fares, paths, id_of, level):
    """fares: {rep_id: price}；返回 [(line, 方向, 站名)] 边界站列表。"""
    out = []
    for p in paths:
        names = p["names"]
        seq = [id_of[n] for n in names]
        f = [fares.get(x) for x in seq]
        n = len(seq)
        if p["loop"]:
            # 环线：把一个「票价 > 档位」的站转到首位，避免区段跨界
            hi = [i for i, v in enumerate(f) if v is not None and v > level]
            if not hi:
                continue
            k = hi[0]
            order = [(k + i) % n for i in range(n)]
        else:
            order = list(range(n))

        i = 0
        while i < n:
            if f[order[i]] is None or f[order[i]] > level:
                i += 1
                continue
            j = i
            while j + 1 < n and f[order[j + 1]] is not None and f[order[j + 1]] <= level:
                j += 1
            # 区段 [i, j]
            eq = [x for x in range(i, j + 1) if f[order[x]] == level]
            if eq:
                lo, hi2 = min(eq), max(eq)
                if lo == i:
                    out.append((p["line"], names[order[lo]]))
                if hi2 == j and not (hi2 == lo and lo == i):
                    out.append((p["line"], names[order[hi2]]))
            i = j + 1
    return out


if __name__ == "__main__":
    st, price, missing = load_fares()
    id_of = {s["name"]: s["rep_id"] for s in st["stations"]}
    paths = line_paths()
    # 校验：所有线路站名都在官方清单里
    allnames = set(id_of)
    bad = [n for p in paths for n in p["names"] if n not in allnames]
    print("线路支线数", len(paths), "站名对不上:", bad)
    print("补齐的缺失站对", len(missing))

    o = id_of["杨高中路"]
    for lv in (4, 5, 6):
        fares = {}
        for s in st["stations"]:
            k = (o, s["rep_id"])
            fares[s["rep_id"]] = price.get(k) if k in price else price.get((s["rep_id"], o))
        bs = boundary_stations(fares, paths, id_of, lv)
        byline = defaultdict(list)
        for ln, nm in bs:
            byline[ln].append(nm)
        print(f"\n=== 杨高中路 {lv}元 边界站（{len(bs)}个） ===")
        for ln, nms in byline.items():
            print(" ", ln, nms)
