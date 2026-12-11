# -*- coding: utf-8 -*-
"""全量校验：416 个起始站 × 4/5/6 元三档，闭合框不自交、严格嵌套。"""
import json

from faremap import load_fares, line_paths
from validate_poly import boundary_idx, ang_sort_poly, inside, self_intersect

W = "E:/agentSPACE/shmetro/work"
ALPHA = "0123456789abcdefghijklmnopqrstuvwxyz"


def main():
    md = json.load(open(f"{W}/map_data.json", encoding="utf-8"))
    st, price, _ = load_fares()
    stations = st["stations"]
    idx_of = {s["name"]: i for i, s in enumerate(stations)}
    paths = line_paths()
    P = [(s["x"], s["y"]) for s in md["stations"]]
    N = len(P)
    pidx = {p: i for i, p in enumerate(P)}

    def fare(i, j):
        c = md["fare"][i][j]
        return None if c == "." else ALPHA.index(c)

    tot = dict(polys=0, self=0, nest=0, out=0, extra=[])
    for o in range(N):
        fares = {i: fare(o, i) for i in range(N)}
        fares[o] = 0
        prev = None
        for lv in (4, 5, 6):
            verts = set(boundary_idx(fares, paths, idx_of, lv))
            poly, extra = [], 0
            for _ in range(12):
                poly = ang_sort_poly([P[i] for i in verts], P[o])
                if not prev or len(poly) < 3:
                    break
                outv = [q for q in prev if q != P[o] and not inside(q, poly)]
                if not outv:
                    break
                extra += len(outv)
                verts |= {pidx[q] for q in outv}
            if len(poly) < 3:
                continue
            tot["polys"] += 1
            tot["self"] += self_intersect(poly)
            tot["extra"].append(extra)
            for i in range(N):
                fv = fares[i]
                if fv is not None and fv <= lv and not inside(P[i], poly):
                    tot["out"] += 1
            if prev is not None:
                for q in prev:
                    if not inside(q, poly):
                        tot["nest"] += 1
            prev = poly

    e = tot["extra"]
    print(f"闭合框 {tot['polys']} 个")
    print(f"同价位连线自交 {tot['self']} 处  ← 必须为 0")
    print(f"相邻档位嵌套破坏 {tot['nest']} 处  ← 必须为 0")
    print(f"框外同价站 {tot['out']} 处（平均每框 {tot['out']/tot['polys']:.2f}）")
    print(f"为保证嵌套额外补入顶点：平均 {sum(e)/len(e):.2f}，最多 {max(e)}，"
          f"{100*sum(1 for x in e if x)/len(e):.1f}% 的框有补入")


if __name__ == "__main__":
    main()
