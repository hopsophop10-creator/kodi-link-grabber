import sys, types, urllib.parse
out=[]; WORDS={"v":""}
xb=types.ModuleType("xbmc"); xb.log=lambda *a:None; xb.LOGINFO=1; xb.LOGWARNING=2
xb.executebuiltin=lambda c: out.append(("GOTO", urllib.parse.unquote_plus(c)))
x=types.ModuleType("xbmcaddon")
class A:
    def getSetting(s,k): return ""
    def getSettingBool(s,k): return True
x.Addon=A
g=types.ModuleType("xbmcgui")
class LI:
    def __init__(s,label="",path=""): s.label=label
    def __getattr__(s,n): return lambda *a,**k:None
class DP:
    def __getattr__(s,n): return lambda *a,**k: False
g.ListItem=LI; g.DialogProgress=DP; g.NOTIFICATION_INFO=g.NOTIFICATION_WARNING=0
g.Dialog=lambda: types.SimpleNamespace(input=lambda *a: WORDS["v"], notification=lambda *a: out.append(("NOTE",a[1])), ok=lambda *a: out.append(("OK",a[1])))
p=types.ModuleType("xbmcplugin")
p.addDirectoryItem=lambda h,u,i,isFolder: out.append((i.label,u))
p.endOfDirectory=lambda *a,**k:None; p.setPluginCategory=lambda *a:None
sys.modules.update(xbmc=xb,xbmcaddon=x,xbmcgui=g,xbmcplugin=p)
sys.argv=["plugin://plugin.video.linkgrabber/","1","?"]; sys.path.insert(0,"C:/Users/hopso/kodi-link-grabber/plugin.video.linkgrabber")
import default; default.resolver=lambda: False
def run(q): out.clear(); default.router(q.split("?",1)[1] if "?" in q else q); return list(out)
def show(title, rows, n=6):
    print("==",title); [print("   ",r[0][:80]) for r in rows[:n]]
for site, words in [("https://publicdomainmovie.net/","western"),("https://wordpress.org/news/","release")]:
    rows=run(default.build_url(mode="browse",url=site)); show("OPEN "+site, rows, 2)
    WORDS["v"]=words
    act=run(rows[0][1]); print("   search ->", act[0][1][:150])
    target=act[0][1].split("Container.Update(")[1].rstrip(")")
    rows=run(default.build_url(**dict(urllib.parse.parse_qsl(target.split("?",1)[1]))))
    show("RESULTS for '%s' (%d items)"%(words,len(rows)), rows)
