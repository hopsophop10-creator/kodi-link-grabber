import sys, types, io
added=[]
x=types.ModuleType("xbmcaddon")
class A:
    def getSetting(s,k): return {"site1_url":"example.com","site1_name":"Test"}.get(k,"")
    def getSettingBool(s,k): return True
x.Addon=A
g=types.ModuleType("xbmcgui")
class LI:
    def __init__(s,label="",path=""): s.label=label; s.path=path
    def setArt(s,a):pass
    def setProperty(s,k,v):pass
    def setInfo(s,a,b):pass
g.ListItem=LI
p=types.ModuleType("xbmcplugin")
p.addDirectoryItem=lambda h,u,i,isFolder: added.append((i.label,isFolder,u))
p.endOfDirectory=lambda *a,**k:None
p.setPluginCategory=lambda *a:None
p.setResolvedUrl=lambda h,ok,i: added.append(("RESOLVED",i.path))
xb=types.ModuleType("xbmc");xb.log=lambda *a:None;xb.LOGINFO=1;xb.LOGWARNING=2
sys.modules["xbmc"]=xb
sys.modules.update(xbmcaddon=x,xbmcgui=g,xbmcplugin=p)
sys.argv=["plugin://plugin.video.linkgrabber/","1","?"]
sys.path.insert(0,sys.argv_dir if False else r"C:/Users/hopso/kodi-link-grabber/plugin.video.linkgrabber")
import default
html='''<html><title>My Page</title><a href="/videos/clip one.mp4">Clip One</a>
<a href="page2.html"><img alt="Next page"></a><a href="https://other.com/x">Other</a>
<a href="#top">top</a><video src="movie.webm"></video><script>var s="https://cdn.ex.com/live/stream.m3u8?t=1";</script>
<a href="song.mp3"></a><a href="pic.jpg">pic</a></html>'''
default.fetch=lambda u:(html,"https://example.com/index.html")
default.main_menu(); default.browse("https://example.com/"); default.play("https://example.com/a.mp4","https://example.com/")
for a in added: print(a)
