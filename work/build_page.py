# -*- coding: utf-8 -*-
import json, shutil
W = "E:/agentSPACE/shmetro/work"
md = json.load(open(f"{W}/map_data.json", encoding="utf-8"))
tpl = open(f"{W}/map_template.html", encoding="utf-8").read()
html = tpl.replace("/*__DATA__*/null", json.dumps(md, ensure_ascii=False, separators=(",", ":")))
out = "E:/agentSPACE/shmetro/上海地铁票价边界示意图.html"
open(out, "w", encoding="utf-8").write(html)
shutil.copy("E:/agentSPACE/shmetro/map/shmetro-map.jpg", "E:/agentSPACE/shmetro/上海地铁官方全路网图.jpg")
print("写出", out, round(len(html)/1024), "KB")
