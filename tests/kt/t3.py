import sys, time, json; sys.path.insert(0,"kt"); from fake import *
B="plugin://plugin.video.linkgrabber/"
# fake Kodi player: video is 2700s long, starts at 0, ticks 100s per check, stops at 1390s
class Player:
    t=0.0; playing=False; seeks=[]
    def isPlaying(s): return Player.playing
    def getTime(s):
        Player.t+=100
        if Player.t>=1390: Player.playing=False
        return Player.t
    def getTotalTime(s): return 2700.0
    def getPlayingFile(s): return "file.mp4"
    def seekTime(s,x): Player.seeks.append(x); Player.t=x
class Mon:
    def abortRequested(s): return False
    def waitForAbort(s,t=0): return False
sys.modules["xbmc"].Player=Player; sys.modules["xbmc"].Monitor=Mon
import lghistory
# 1) click film (autoplay) -> helper message set
# Needs the pretend website running:  cd tests/mocksite && python -m http.server 8765
FILM="http://127.0.0.1:8765/movie/plan-9/"
click=B+"?"+urllib.parse.urlencode({"mode":"auto","url":FILM,"ref":"http://127.0.0.1:8765/","title":"Plan 9 from Outer Space"})
run(click)
info=json.loads(STATE["props"].pop("LinkGrabber.now"))
# 2) helper follows playback
src=open("C:/Users/hopso/kodi-link-grabber/plugin.video.linkgrabber/service.py").read().split('log("started")')[0]
ns={}; exec(src, ns)
Player.playing=True; ns["follow"](info)
print("SAVED:", {k[:60]:v for k,v in lghistory.load().items()})
show("MAIN MENU", run(B), 3)
r=run(B+"?mode=continue"); show("CONTINUE WATCHING", r)
STATE["menu"]=0; r=run(r[0][3]); show("CLICK IT -> resume?", r)
info=json.loads(STATE["props"].pop("LinkGrabber.now")); print("   resume offset sent to helper:", info["offset"])
Player.t=0; Player.playing=True; Player.seeks=[]
ns["follow"](info); print("   helper jumped to:", Player.seeks)
# finish the film
Player.t=2400; Player.playing=True
class Long(Player):
    def getTime(s):
        Player.t+=100
        if Player.t>=2690: Player.playing=False
        return Player.t
ns["player"]=Long(); ns["follow"]({"key":info["key"],"title":"Plan 9 from Outer Space","page":"","offset":0})
show("MAIN MENU after finishing", run(B), 3)
r=run(B+"?mode=browse&url=http%3A%2F%2F127.0.0.1%3A8765%2F"); show("SITE LIST shows watched mark", [x for x in r if "Plan 9" in str(x)], 2)
