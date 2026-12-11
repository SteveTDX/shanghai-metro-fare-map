# -*- coding: utf-8 -*-
"""探测上海地铁官网(m.shmetro.com)路径与票价查询页的 WebForms 回发查询。"""
import re
import sys
import requests

UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1")
URL = "https://m.shmetro.com/workspace/shmetrotest/rpresult.aspx?catalogId=1277"
PREFIX = "ctl_shmetro_shmetroroutepriceform2025simple"


def get_hidden(html):
    fields = {}
    for m in re.finditer(r'<input[^>]*type="hidden"[^>]*>', html, re.I):
        tag = m.group(0)
        name = re.search(r'name="([^"]*)"', tag)
        value = re.search(r'value="([^"]*)"', tag)
        if name:
            fields[name.group(1)] = value.group(1) if value else ""
    return fields


def query(ss_code, ss_name, ds_code, ds_name, sess=None):
    sess = sess or requests.Session()
    sess.headers.update({"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"})
    r = sess.get(URL, timeout=20)
    r.encoding = "utf-8"
    html = r.text
    data = get_hidden(html)
    data.update({
        "__EVENTTARGET": PREFIX + "$btnDoSearch",
        "__EVENTARGUMENT": "",
        PREFIX + "$hdf_ss": ss_code,
        PREFIX + "$tb_ss": ss_name,
        PREFIX + "$hdf_ds": ds_code,
        PREFIX + "$tb_ds": ds_name,
        PREFIX + "$ddltt": "0",
        PREFIX + "$ddlwd": "1",
        PREFIX + "$ddl_sl": "",
        PREFIX + "$ddl_ss": "",
        PREFIX + "$ddl_dl": "",
        PREFIX + "$ddl_ds": "",
    })
    r2 = sess.post(URL, data=data, timeout=25,
                   headers={"Referer": URL, "Content-Type": "application/x-www-form-urlencoded"})
    r2.encoding = "utf-8"
    return r2.text


def text_of(html):
    t = re.sub(r"<script[\s\S]*?</script>", " ", html)
    t = re.sub(r"<style[\s\S]*?</style>", " ", t)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", t)


if __name__ == "__main__":
    ss, ssn, ds, dsn = sys.argv[1:5]
    html = query(ss, ssn, ds, dsn)
    open("probe_out.html", "w", encoding="utf-8").write(html)
    t = text_of(html)
    i = t.find("票价")
    print("LEN", len(html))
    print(t[max(0, i - 1200): i + 1500] if i >= 0 else t[:2000])
