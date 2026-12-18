import sys, types, urllib.parse
xb=types.ModuleType("xbmc"); xb.log=lambda *a:None; xb.LOGINFO=1; xb.LOGWARNING=2
x=types.ModuleType("xbmcaddon")
class A:
    def getSetting(s,k): return ""
    def getSettingBool(s,k): return True
x.Addon=A
sys.modules.update(xbmc=xb,xbmcaddon=x,xbmcgui=types.ModuleType("g"),xbmcplugin=types.ModuleType("p"))
sys.argv=["p","1","?"]; sys.path.insert(0,"C:/Users/hopso/kodi-link-grabber/plugin.video.linkgrabber")
import default; default.resolver=lambda: False
for site,words in [("https://publicdomainmovie.net/","western"),("https://www.publicdomaintorrents.info/","zombie"),("https://wordpress.org/news/","release"),("https://download.blender.org/demo/movies/","x")]:
    try:
        t,m,h,e,p,f,tm=default.get_links(site)
        u=tm.replace(default.Q_MARK, urllib.parse.quote_plus(words))
        t2,m2,h2,e2,p2,f2,_=default.get_links(u)
        print("SITE %s\n  search address: %s\n  results page: media=%d pages=%d  e.g. %s" % (site,u,len(m2),len(p2),[l for _,l in p2[:4]]))
    except Exception as err: print("SITE",site,"ERR",err)
