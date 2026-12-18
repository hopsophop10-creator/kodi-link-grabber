import sys, types
xb=types.ModuleType("xbmc"); xb.log=lambda *a:None; xb.LOGINFO=1; xb.LOGWARNING=2
x=types.ModuleType("xbmcaddon")
class A:
    def getSetting(s,k): return ""
    def getSettingBool(s,k): return True
x.Addon=A
sys.modules.update(xbmc=xb,xbmcaddon=x,xbmcgui=types.ModuleType("xbmcgui"),xbmcplugin=types.ModuleType("xbmcplugin"))
LIST=sys.argv[-1]; sys.argv=["p","1","?"]; sys.path.insert(0,"C:/Users/hopso/kodi-link-grabber/plugin.video.linkgrabber")
import default
default.resolver=lambda: False
for u in open(LIST).read().split():
    try:
        t,m,h,e,p,f=default.get_links(u)
        print("OK  %-65s videos=%-3d players=%-3d pages=%-4d e.g. %s" % (u,len(m),len(e),len(p), m[0][1][:40] if m else ""))
    except Exception as err:
        print("BAD %-65s %s" % (u,err))
