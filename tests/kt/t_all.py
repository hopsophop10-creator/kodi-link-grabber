import sys; sys.path.insert(0,"kt"); from fake import *
# Needs the pretend website running:  cd tests/mocksite && python -m http.server 8765
B="plugin://plugin.video.linkgrabber/"
SITE="http://127.0.0.1:8765/"
# 1 type an address -> saved + opened
import lghistory; saved=[]; lghistory.remember_site=lambda url,*a,**k: saved.append(url)   # leave the test profile alone
STATE["input"]=SITE
r=run(B+"?mode=type"); show("TYPE ADDRESS", r); print("   saved:", saved)
target=r[-1][1].split("Container.Update(")[1][:-1]
r=run(target); show("OPEN typed site", r, 6)
r=run(B+"?mode=menu"); show("MAIN MENU", r)
# 2 click a film -> autoplay
r=run(B+"?"+urllib.parse.urlencode({"mode":"auto","url":SITE+"movie/plan-9/","title":"Plan 9 from Outer Space"}))
show("CLICK a film -> autoplay", r)
# 3 click a show -> its episode list
r=run(B+"?"+urllib.parse.urlencode({"mode":"auto","url":SITE+"show/space-patrol/","title":"Space Patrol"}))
show("CLICK a show -> episode list", r)
# 4 page without video -> list
r=run(B+"?"+urllib.parse.urlencode({"mode":"auto","url":SITE,"title":"x"}))
show("CLICK page with no video", r)
print("helper message:", STATE["props"].get("LinkGrabber.now", "")[:160])
