# -*- coding: utf-8 -*-
"""抓取上海地铁官网路径与票价接口，构建全网两两票价缓存（SQLite，可断点续抓）。

数据源（官方、公开、无需登录）：
  https://m.shmetro.com/interface/plantrip/pt.aspx?func=plantrip&startId=..&endId=..
口径：起讫站均取该站在「地铁(城轨)线路」上的站点编码；仅市域机场线独有车站取市域线编码。
"""
import json
import os
import random
import sqlite3
import sys
import threading
import time

import requests

API = "https://m.shmetro.com/interface/plantrip/pt.aspx"
DB = "fares.sqlite"
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1")

WORKERS = int(os.environ.get("WORKERS", "6"))
RATE = float(os.environ.get("RATE", "8"))       # 全局每秒请求上限
MAX_PAIRS = int(os.environ.get("MAX_PAIRS", "0"))  # 0 = 不限

lock = threading.Lock()
db_lock = threading.Lock()
state = {"done": 0, "fail": 0, "start": time.time()}
_last = [0.0]
_rate_lock = threading.Lock()
db_lock = threading.Lock()


def throttle():
    """全局令牌桶：保证整体速率不超过 RATE req/s。"""
    while True:
        with _rate_lock:
            now = time.time()
            wait = _last[0] + 1.0 / RATE - now
            if wait <= 0:
                _last[0] = now
                return
        time.sleep(min(wait, 0.05))


def init_db():
    con = sqlite3.connect(DB, check_same_thread=False)
    con.execute("""CREATE TABLE IF NOT EXISTS fares(
        a TEXT NOT NULL, b TEXT NOT NULL,
        price REAL, prices TEXT, npaths INTEGER,
        PRIMARY KEY(a,b))""")
    con.execute("""CREATE TABLE IF NOT EXISTS errors(
        a TEXT, b TEXT, msg TEXT, ts REAL)""")
    con.commit()
    return con


def fetch(sess, a, b):
    params = dict(func="plantrip", startId=a, endId=b,
                  planTime="00:59", week="1", ticket="oneCard", type="0")
    r = sess.get(API, params=params, timeout=25)
    if r.status_code != 200 or not r.text.strip():
        raise RuntimeError(f"HTTP {r.status_code} len={len(r.text)} head={r.text[:120]!r}")
    try:
        d = r.json()
    except Exception:
        raise RuntimeError(f"BADJSON HTTP {r.status_code} head={r.text[:200]!r}")
    pl = d.get("pathList") or []
    prices = []
    for p in pl:
        v = p.get("price")
        if v not in (None, ""):
            try:
                prices.append(float(v))
            except ValueError:
                pass
    return (min(prices) if prices else None), prices, len(pl)


def worker(tid, pairs, con):
    sess = requests.Session()
    sess.headers.update({"User-Agent": UA, "Accept": "application/json, text/plain, */*",
                         "Referer": "https://m.shmetro.com/workspace/shmetrotest/rpresult.aspx?catalogId=1277"})
    cur = con.cursor()
    for a, b in pairs:
        ok = False
        msg = ""
        for attempt in range(5):
            try:
                throttle()
                price, prices, n = fetch(sess, a, b)
                with db_lock:
                    cur.execute("INSERT OR REPLACE INTO fares(a,b,price,prices,npaths) VALUES(?,?,?,?,?)",
                                (a, b, price, json.dumps(prices), n))
                ok = True
                break
            except Exception as e:  # noqa
                msg = f"{type(e).__name__}: {e}"
                time.sleep(min(30, (2 ** attempt) * 0.6) + random.random())
        if not ok:
            with db_lock:
                cur.execute("INSERT INTO errors(a,b,msg,ts) VALUES(?,?,?,?)", (a, b, msg, time.time()))
            with lock:
                state["fail"] += 1
        with lock:
            state["done"] += 1
            n_done = state["done"]
        if n_done % 200 == 0:
            with db_lock:
                con.commit()
            el = time.time() - state["start"]
            print(f"[{el:7.0f}s] done={n_done} fail={state['fail']} rate={n_done/el:.2f}/s", flush=True)
    con.commit()


def main():
    st = json.load(open("stations.json", encoding="utf-8"))
    ids = [s["rep_id"] for s in st["stations"]]
    names = {s["rep_id"]: s["name"] for s in st["stations"]}
    assert len(set(ids)) == len(ids)

    con = init_db()
    have = set()
    for a, b in con.execute("SELECT a,b FROM fares"):
        have.add((a, b))

    pairs = []
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            a, b = ids[i], ids[j]
            key = (a, b) if a < b else (b, a)
            if key in have:
                continue
            pairs.append(key)
    total = len(ids) * (len(ids) - 1) // 2
    print(f"站点 {len(ids)}，需查 {total} 对，已缓存 {len(have)}，待抓 {len(pairs)}", flush=True)
    if MAX_PAIRS:
        pairs = pairs[:MAX_PAIRS]
        print(f"本次仅抓 {len(pairs)} 对", flush=True)
    if not pairs:
        return

    # 交错打散，避免连续请求集中在同一区间
    random.Random(20261210).shuffle(pairs)

    chunk = (len(pairs) + WORKERS - 1) // WORKERS
    threads = []
    for t in range(WORKERS):
        part = pairs[t * chunk:(t + 1) * chunk]
        if not part:
            continue
        th = threading.Thread(target=worker, args=(t, part, con), daemon=True)
        th.start()
        threads.append(th)
    for th in threads:
        th.join()
    with db_lock:
        con.commit()
    el = time.time() - state["start"]
    print(f"完成：done={state['done']} fail={state['fail']} 用时 {el:.0f}s", flush=True)


if __name__ == "__main__":
    main()
