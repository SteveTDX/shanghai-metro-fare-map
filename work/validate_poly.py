# -*- coding: utf-8 -*-
"""几何校验：边界站连线成闭合框，不得自交；并统计框是否包住同价位车站、相邻档位是否嵌套。"""
import json
import math

from faremap import load_fares, line_paths

WORK = "E:/agentSPACE/shmetro/work"


def boundary_idx(fares, paths, idx_of, level):
    """与 faremap.boundary_stations 相同，但返回站点下标（去重）。"""
    out = []
    for p in paths:
        names = p["names"]
        seq = [idx_of[n] for n in names]
        f = [fares.get(x) for x in seq]
        n = len(seq)
        if p["loop"]:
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
            eq = [x for x in range(i, j + 1) if f[order[x]] == level]
            if eq:
                lo, hi2 = min(eq), max(eq)
                if lo == i:
                    out.append(seq[order[lo]])
                if hi2 == j and not (hi2 == lo and lo == i):
                    out.append(seq[order[hi2]])
            i = j + 1
    return sorted(set(out))


def ang_sort_poly(pts, origin):
    """按绕起点的极角排序 -> 星形多边形，保证不自交。"""
    ox, oy = origin
    arr = []
    for p in pts:
        if p == origin:
            continue
        a = math.atan2(p[1] - oy, p[0] - ox)
        r = math.hypot(p[1] - oy, p[0] - ox)
        arr.append((a, r, p))
    if len(arr) < 2:
        return [p for _, _, p in arr]
    arr.sort(key=lambda t: (t[0], t[1]))
    # 最大角间隙 > 180° 时起点在多边形外，把起点插进这个缺口
    gaps = []
    for i in range(len(arr)):
        a1 = arr[i][0]
        a2 = arr[(i + 1) % len(arr)][0]
        g = (a2 - a1) % (2 * math.pi)
        gaps.append((g, i))
    g, i = max(gaps)
    poly = [p for _, _, p in arr]
    if g > math.pi:
        poly.insert(i + 1, origin)
    return poly


def convex_hull(pts):
    pts = sorted(set(pts))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def seg_cross(p1, p2, p3, p4):
    def d(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    d1, d2 = d(p3, p4, p1), d(p3, p4, p2)
    d3, d4 = d(p1, p2, p3), d(p1, p2, p4)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)):
        return True
    return False


def self_intersect(poly):
    n = len(poly)
    cnt = 0
    for i in range(n):
        a1, a2 = poly[i], poly[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            b1, b2 = poly[j], poly[(j + 1) % n]
            if seg_cross(a1, a2, b1, b2):
                cnt += 1
    return cnt


def on_edge(pt, poly, tol=0.8):
    x, y = pt
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy) or 1e-9
        t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (L * L)))
        if math.hypot(x - (x1 + t * dx), y - (y1 + t * dy)) <= tol:
            return True
    return False


def inside(pt, poly):
    return pip(pt, poly) or on_edge(pt, poly)


def pip(pt, poly):
    x, y = pt
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            if x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                inside = not inside
    return inside


def main():
    md = json.load(open(f"{WORK}/map_data.json", encoding="utf-8"))
    st, price, _ = load_fares()
    stations = st["stations"]
    idx_of = {s["name"]: i for i, s in enumerate(stations)}
    paths = line_paths()
    P = [(s["x"], s["y"]) for s in md["stations"]]
    N = len(P)
    ALPHA = "0123456789abcdefghijklmnopqrstuvwxyz"

    def fare(i, j):
        c = md["fare"][i][j]
        return None if c == "." else ALPHA.index(c)

    stats = {"ang": [0, 0, 0, 0], "hull": [0, 0, 0, 0]}
    # [自交数, 未包住同价位站数, 档位嵌套破坏数, 多边形数]
    for o in range(N):
        prev = {}
        for lv in (4, 5, 6):
            fares = {i: fare(o, i) for i in range(N)}
            fares[o] = 0
            b = boundary_idx(fares, paths, idx_of, lv)
            if len(b) < 3:
                continue
            for tag, poly in (("ang", ang_sort_poly([P[i] for i in b], P[o])),
                              ("hull", convex_hull([P[i] for i in b] + [P[o]]))):
                if len(poly) < 3:
                    continue
                stats[tag][3] += 1
                stats[tag][0] += self_intersect(poly)
                # 同价位（<=lv）的站是否都在框内
                for i in range(N):
                    fv = fare(o, i)
                    if fv is not None and fv <= lv and not inside(P[i], poly):
                        stats[tag][1] += 1
                # 与上一档是否嵌套：上一档的顶点是否都在本档框内
                if tag in prev:
                    for q in prev[tag]:
                        if not inside(q, poly):
                            stats[tag][2] += 1
                prev[tag] = poly
    for tag in ("ang", "hull"):
        s = stats[tag]
        print(f"{tag}: 多边形{s[3]}个 自交{s[0]} 框外同价站{s[1]} 嵌套破坏{s[2]}")


if __name__ == "__main__":
    main()
