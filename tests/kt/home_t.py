# Prints what the home screen holds (Continue watching, Your websites) and what clicking does,
# with a pretend Kodi. Run from the tests folder:  python kt/home_t.py   (the real checks are in kt/phone_t.py)
import sys, types; sys.path.insert(0,"kt"); from fake import *
g=sys.modules["xbmcgui"]
class Ctl:
    def __init__(s,i): s.i=i; s.items=[]; s.sel=0
    def reset(s): s.items=[]
    def addItems(s,l): s.items+=l
    def size(s): return len(s.items)
    def getSelectedItem(s): return s.items[s.sel] if s.items else None
class LI2:
    def __init__(s,label=""): s.label=label; s.p={}; s.art={}
    def getLabel(s): return s.label
    def setArt(s,a): s.art.update(a)
    def getArt(s,k): return s.art.get(k,"")
    def setProperty(s,k,v): s.p[k]=v
    def getProperty(s,k): return s.p.get(k,"")
g.ListItem=LI2
class WX:
    def __init__(s,*a,**k): s.ctl={}; s.props={}; s.focus=302
    def getControl(s,i): return s.ctl.setdefault(i,Ctl(i))
    def setProperty(s,k,v): s.props[k]=v
    def getProperty(s,k): return s.props.get(k,"")
    def getFocusId(s): return s.focus
    def setFocusId(s,i): s.focus=i
    def close(s): out.append(("CLOSED",))
g.WindowXML=WX; g.getCurrentWindowId=lambda: 13000
sys.argv=["C:/Users/hopso/kodi-link-grabber/plugin.video.linkgrabber/home.py"]
if "default" in sys.modules: del sys.modules["default"]
import importlib.util
spec=importlib.util.spec_from_file_location("home","C:/Users/hopso/kodi-link-grabber/plugin.video.linkgrabber/home.py")
home=importlib.util.module_from_spec(spec); spec.loader.exec_module(home)
w=home.Home(); out.clear()
w.onInit()
for cid, name in ((301,"Continue watching"),(302,"Your websites")):
    it=w.getControl(cid).items
    print(cid, name, len(it), "|", " / ".join(i.label[:22] for i in it[:5]) or "(empty: 'Nothing to continue yet' card shows)")
print("HERO:", {k:v[:70] for k,v in w.props.items() if k.startswith("hero")})
sites=w.getControl(302)
for i, item in enumerate(sites.items):
    sites.sel=i; out.clear(); STATE["input"]=""
    w.onClick(302); print("CLICK '%s' ->" % item.label, [str(o)[:150] for o in out] or "(asks for an address; nothing typed)")
