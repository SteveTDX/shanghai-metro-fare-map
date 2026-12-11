# -*- coding: utf-8 -*-
"""补抓缺失站对（增强版）。

官网接口对部分站对会直接抛 ASP.NET 500（与请求参数无关，正反向都可能失败）。
依次尝试：
  1) 正向 / 反向（票价与方向无关）
  2) 换乘站改用其它地铁线路的站点编码（已验证同城轨编码票价一致；排除市域线 51xx 编码）
结果逐条写入 retry.jsonl，最后统一并入 fares.sqlite。
"""
import itertools
import json
import os
import sqlite3
import time

import requests

API = "https://m.shmetro.com/interface/plantrip/pt.aspx"
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1")
OUT = "retry.jsonl"


def one(sess, a, b):
    params = dict(func="plantrip", startId=a, endId=b, planTime="00:59",
                  week="1", ticket="oneCard", type="0")
    r = sess.get(API, params=params, timeout=25)
    if r.status_code != 200 or not r.text.strip():
        raise RuntimeError(f"HTTP {r.status_code}")
    d = r.json()
    prices = [float(p["price"]) for p in (d.get("pathList") or [])
              if isinstance(p, dict) and p.get("price") not in (None, "")]
    return (min(prices) if prices else None), prices, len(d.get("pathList") or [])


def alt_codes(station):
    """该站在各地铁(城轨)线路上的编码，排除市域线。"""
    return [c for ln, c in station["codes"].items() if ln != "51"]


def main():
    st = json.load(open("stations.json", encoding="utf-8"))
    by_id = {s["rep_id"]: s for s in st["stations"]}
    ids = [s["rep_id"] for s in st["stations"]]

    con = sqlite3.connect("fares.sqlite", timeout=60)
    have = {(a, b) for a, b in con.execute("SELECT a,b FROM fares")}
    con.close()

    todo = []
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a, b = ids[i], ids[j]
            k = (a, b) if a < b else (b, a)
            if k not in have:
                todo.append(k)

    done = set()
    if os.path.exists(OUT):
        for line in open(OUT, encoding="utf-8"):
            try:
                r = json.loads(line)
                done.add((r["a"], r["b"]))
            except Exception:
                pass
    todo = [k for k in todo if k not in done]
    print(f"待补 {len(todo)}（已补 {len(done)}）", flush=True)

    sess = requests.Session()
    sess.headers.update({"User-Agent": UA,
                         "Referer": "https://m.shmetro.com/workspace/shmetrotest/rpresult.aspx?catalogId=1277"})

    fail, t0 = 0, time.time()
    with open(OUT, "a", encoding="utf-8") as f:
        for n, (a, b) in enumerate(todo, 1):
            sa, sb = by_id[a], by_id[b]
            combos = []
            for ca, cb in itertools.product(alt_codes(sa), alt_codes(sb)):
                combos.append((ca, cb))
                combos.append((cb, ca))
            # 代表编码优先
            combos.sort(key=lambda c: (c[0] != a, c[1] != b))
            rec = None
            for x, y in combos[:8]:
                try:
                    price, prices, npaths = one(sess, x, y)
                    rec = {"a": a, "b": b, "price": price, "prices": prices, "npaths": npaths,
                           "via": [x, y]}
                    break
                except Exception:
                    time.sleep(0.4)
            if rec is None:
                fail += 1
                print(f"  FAIL {a}({sa['name']})-{b}({sb['name']})", flush=True)
            else:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()
            if n % 50 == 0:
                el = time.time() - t0
                print(f"[{el:6.0f}s] {n}/{len(todo)} fail={fail} rate={n/el:.2f}/s", flush=True)
            time.sleep(0.2)

    con = sqlite3.connect("fares.sqlite", timeout=60)
    n_ins = 0
    for line in open(OUT, encoding="utf-8"):
        r = json.loads(line)
        con.execute("INSERT OR REPLACE INTO fares(a,b,price,prices,npaths) VALUES(?,?,?,?,?)",
                    (r["a"], r["b"], r["price"], json.dumps(r["prices"]), r["npaths"]))
        n_ins += 1
    con.commit()
    total = con.execute("SELECT COUNT(*) FROM fares").fetchone()[0]
    con.close()
    print(f"入库 {n_ins} 条，fares 共 {total}，本次仍失败 {fail}", flush=True)


if __name__ == "__main__":
    main()
