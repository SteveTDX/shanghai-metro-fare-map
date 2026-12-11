# -*- coding: utf-8 -*-
"""抽检：随机取若干站对，重新请求官网接口，与 fares.sqlite 中缓存的票价比对。"""
import json
import random
import sqlite3
import time

import requests

API = "https://m.shmetro.com/interface/plantrip/pt.aspx"
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1")


def live(sess, a, b):
    for _ in range(4):
        try:
            r = sess.get(API, params=dict(func="plantrip", startId=a, endId=b, planTime="00:59",
                                          week="1", ticket="oneCard", type="0"), timeout=25)
            d = r.json()
            ps = [float(p["price"]) for p in (d.get("pathList") or []) if p.get("price") not in (None, "")]
            if ps:
                return min(ps)
        except Exception:
            time.sleep(1.5)
    return None


def main(n=60):
    st = json.load(open("stations.json", encoding="utf-8"))
    ids = [s["rep_id"] for s in st["stations"]]
    name = {s["rep_id"]: s["name"] for s in st["stations"]}
    con = sqlite3.connect("fares.sqlite")
    cached = {(a, b): p for a, b, p in con.execute("SELECT a,b,price FROM fares")}
    keys = random.Random(7).sample(sorted(cached), min(n, len(cached)))

    sess = requests.Session()
    sess.headers.update({"User-Agent": UA})
    bad, miss = [], 0
    for a, b in keys:
        v = live(sess, a, b)
        if v is None:
            miss += 1
            continue
        if abs(v - cached[(a, b)]) > 1e-6:
            bad.append((name[a], name[b], cached[(a, b)], v))
        time.sleep(0.25)

    print(f"抽检 {len(keys)} 对：一致 {len(keys)-len(bad)-miss}，不一致 {len(bad)}，接口无返回 {miss}")
    for x in bad[:20]:
        print("  不一致:", x)


if __name__ == "__main__":
    main()
