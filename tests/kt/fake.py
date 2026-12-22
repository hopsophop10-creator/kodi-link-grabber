import sys, types, urllib.parse, json
out=[]; STATE={"input":"", "menu":0, "props":{}}
def mod(n): m=types.ModuleType(n); sys.modules[n]=m; return m
xb=mod("xbmc"); xb.log=lambda *a:None; xb.LOGINFO=1; xb.LOGWARNING=2; xb.sleep=lambda ms:None
xb.executebuiltin = lambda c, *_: out.append(("BUILTIN", c))
xa=mod("xbmcaddon")
class A:
    def getSetting(s,k): return ""
    def getAddonInfo(s,k): return "C:/Users/hopso/kodi-link-grabber/plugin.video.linkgrabber"
    def getSettingBool(s,k):
        if k=="autoplay": raise RuntimeError("unknown setting")   # pretend Kodi hasn't loaded new settings yet
        return True
def _addon(addon_id=None):
    # Like real Kodi: outside a normal add-on call, the add-on must be named.
    if addon_id is None and not sys.argv[0].startswith("plugin://"):
        raise RuntimeError("No valid addon id could be obtained.")
    return A()
xa.Addon=_addon
xv=mod("xbmcvfs"); xv.translatePath=lambda p: "C:/Users/hopso/kodi-link-grabber/tests/kt/profile/"
g=mod("xbmcgui")
class LI:
    def __init__(s,label="",path=""): s.label=label; s.path=path; s.art={}
    def setArt(s,a): s.art=a
    def __getattr__(s,n): return lambda *a,**k:None
class DP:
    def create(s,*a): pass
    def update(s,*a): out.append(("PROGRESS",a[-1][:70]))
    def iscanceled(s): return False
    def close(s): pass
class Win:
    def __init__(s,i): pass
    def setProperty(s,k,v): STATE["props"][k]=v
    def getProperty(s,k): return STATE["props"].get(k,"")
    def clearProperty(s,k): STATE["props"].pop(k,None)
g.ListItem=LI; g.DialogProgress=DP; g.Window=Win; g.NOTIFICATION_INFO=g.NOTIFICATION_WARNING=0
g.Dialog=lambda: types.SimpleNamespace(input=lambda *a: STATE["input"],
    contextmenu=lambda opts: (out.append(("ASK",opts)), STATE["menu"])[1],
    notification=lambda *a: out.append(("NOTE",a[1])), ok=lambda *a: out.append(("OK",a[1])))
p=mod("xbmcplugin")
p.addDirectoryItem=lambda h,u,i,isFolder: out.append(("ITEM", i.label, "folder" if isFolder else "play", u, i.art.get("thumb","")))
p.setContent=lambda *a:None
p.endOfDirectory=lambda *a,**k:None; p.setPluginCategory=lambda *a:None
p.setResolvedUrl=lambda h,ok,i: out.append(("PLAYS" if ok else "NOPLAY", i.path[:110]))
sys.path.insert(0,"C:/Users/hopso/kodi-link-grabber/plugin.video.linkgrabber")
def run(url):
    """Runs the add-on for one click, like Kodi does."""
    import importlib
    sys.argv=["plugin://plugin.video.linkgrabber/","1","?"+url.split("?",1)[1] if "?" in url else ""]
    out.clear()
    if "default" in sys.modules: del sys.modules["default"]
    import default
    default.resolver=lambda: False
    default.router(sys.argv[2][1:])
    return list(out)
def show(t, rows, n=8):
    print("==",t)
    for r in rows[:n]: print("   ", " | ".join(str(x)[:100] for x in r[:3]))

import re as _re
def plain(l): return _re.sub(r"\[/?(COLOR|B|I)[^\]]*\]", "", l)

# ---- player, monitor, playlist and pop-up windows (added for the Next-episode tests) ----
class Player:
    """Nothing is playing, unless a test swaps in its own player."""
    def __init__(s, *a, **k): pass
    def isPlaying(s): return False
    def isPlayingVideo(s): return False
    def isPlayingAudio(s): return False
    def getTime(s): return 0.0
    def getTotalTime(s): return 0.0
    def getPlayingFile(s): return ""
    def play(s, item="", listitem=None, *a, **k): out.append(("PLAYER", str(item)[:110]))
    def stop(s): pass
    def seekTime(s, t): pass
    def showSubtitles(s, on): pass
    def setSubtitles(s, path): pass
class Monitor:
    def __init__(s, *a, **k): pass
    def abortRequested(s): return False
    def waitForAbort(s, t=0): return False
class PlayList:
    def __init__(s, kind=1): s.items=[]
    def add(s, url, listitem=None, index=-1): s.items.append(url)
    def clear(s): s.items=[]
    def size(s): return len(s.items)
    def getposition(s): return -1
for _n, _v in (("Player", Player), ("Monitor", Monitor), ("PlayList", PlayList), ("PLAYLIST_MUSIC", 0),
               ("PLAYLIST_VIDEO", 1), ("getCondVisibility", lambda c: False), ("getInfoLabel", lambda l: "")):
    if not hasattr(xb, _n): setattr(xb, _n, _v)
class WindowXMLDialog:
    """Kodi pop-up window made from an XML file: remembers what it was told to show."""
    def __init__(s, xml="", path="", skin="", res="", *a, **k):
        s.xml=xml; s.path=path; s.props={}; s.visible=False; s.focus=None; s.percent={}
    def show(s): s.visible=True; out.append(("WINDOW", "show", s.xml))
    def doModal(s): s.visible=True; out.append(("WINDOW", "modal", s.xml))
    def close(s): s.visible=False; out.append(("WINDOW", "close", s.xml))
    def setProperty(s,k,v): s.props[k]=v
    def getProperty(s,k): return s.props.get(k,"")
    def setFocusId(s,i): s.focus=i
    def getFocusId(s): return s.focus or 0
    def getControl(s,i): return _Control(s,i)
class _Control:
    def __init__(s,w,i): s.w=w; s.i=i
    def setPercent(s,p): s.w.percent[s.i]=p
    def __getattr__(s,n): return lambda *a,**k:None
class Action:
    def __init__(s,i=0): s.i=i
    def getId(s): return s.i
for _n, _v in (("WindowXMLDialog", WindowXMLDialog), ("Action", Action)):
    if not hasattr(g, _n): setattr(g, _n, _v)

# ---- things added for the redesigned home screen and player buttons ----
for _n, _v in (("getSkinDir", lambda: "skin.other"),):
    if not hasattr(xb, _n): setattr(xb, _n, _v)
for _n, _v in (("getScreenWidth", lambda: 1600), ("getScreenHeight", lambda: 720)):
    if not hasattr(g, _n): setattr(g, _n, _v)
