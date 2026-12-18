import sys, types
added=[]
xb=types.ModuleType("xbmc"); xb.log=lambda *a:None; xb.LOGINFO=1; xb.LOGWARNING=2
x=types.ModuleType("xbmcaddon")
class A:
    def getSetting(s,k): return ""
    def getSettingBool(s,k): return True
x.Addon=A
g=types.ModuleType("xbmcgui")
class LI:
    def __init__(s,label="",path=""): s.label=label; s.path=path
    def __getattr__(s,n): return lambda *a,**k:None
g.ListItem=LI
g.Dialog=lambda: types.SimpleNamespace(notification=lambda *a:print("NOTIFY",a[1]), ok=lambda *a:print("OK",a))
g.NOTIFICATION_INFO=g.NOTIFICATION_WARNING=0
p=types.ModuleType("xbmcplugin")
p.addDirectoryItem=lambda h,u,i,isFolder: added.append((i.label,isFolder))
p.endOfDirectory=lambda *a,**k:None
p.setPluginCategory=lambda *a:None
p.setResolvedUrl=lambda h,ok,i: added.append(("RESOLVED",ok,i.path))
r=types.ModuleType("resolveurl")
class H:
    def __init__(s,url): s.u=url
    def valid_url(s): return "streamhost.com" in s.u
r.HostedMediaFile=H
r.resolve=lambda u: "https://cdn.streamhost.com/real.m3u8|Referer=https://streamhost.com/"
sys.modules.update(xbmc=xb,xbmcaddon=x,xbmcgui=g,xbmcplugin=p,resolveurl=r)
sys.argv=["plugin://plugin.video.linkgrabber/","1","?"]
sys.path.insert(0,"C:/Users/hopso/kodi-link-grabber/plugin.video.linkgrabber")
import default
html=r'''<html><title>Film Night</title>
<a href="/watch/episode-2">Episode 2</a>
<iframe src="//streamhost.com/e/abc123"></iframe>
<iframe src="https://someplayer.net/embed/99" title="Main player"></iframe>
<div data-video="/media/trailer.mp4"></div>
<meta property="og:video" content="https://ex.com/og.mp4">
<script>jwplayer().setup({file: "https:\/\/cdn.ex.com\/hls\/master.m3u8?token=x", image:"a.jpg"});
var o={"src":"/v/clip.webm"};</script>
<a href="https://othersite.com/">elsewhere</a><a href="/logo.png">logo</a></html>'''
default.fetch=lambda u,ref="":(html,"https://ex.com/film")
default.browse("https://ex.com/film")
default.play_hosted("https://streamhost.com/e/abc123","https://ex.com/film")
for a in added: print(a)
