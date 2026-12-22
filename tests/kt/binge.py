import sys, json; sys.path.insert(0,"kt"); from fake import *
B="plugin://plugin.video.linkgrabber/"
def items(r): return [x for x in r if x[0]=="ITEM"]
def pick(r, text): return [x for x in items(r) if text in plain(x[1])][0][3]
r=run(B+"?mode=episodes&url=http%3A%2F%2F127.0.0.1%3A8765%2Fshow%2Fspace-patrol%2F&show=Space+Patrol&season=1")
r=run(pick(r,"1x03")); print("CLICK 1x03 ->", [x[1][:60] for x in r if x[0]=="PLAYS"])
for step in range(3):
    msg=json.loads(STATE["props"].pop("LinkGrabber.now"))
    print("   now playing:", msg["title"], "| up next:", msg["next_title"] or "(nothing)", "| has next link:", bool(msg["next"]))
    if not msg["next"]: break
    r=run(msg["next"]); print("EPISODE ENDS, helper starts next ->", [x[1][:60] for x in r if x[0] in ("PLAYS","NOTE")])
# the helper's countdown
src=open("C:/Users/hopso/kodi-link-grabber/plugin.video.linkgrabber/service.py").read().split('log("started")')[0]
class P:
    played=[]
    def isPlaying(s): return False

class Mon:
    def abortRequested(s): return False
    def waitForAbort(s,t=0): return False
sys.modules["xbmc"].executebuiltin=lambda c,*a: P.played.append(c[:90]); sys.modules["xbmc"].Player=P; sys.modules["xbmc"].Monitor=Mon
ns={}; exec(src, ns)
ns["play_next"]({"next":"plugin://plugin.video.linkgrabber/?mode=nextep&x=1","next_title":"Space Patrol S02E01"}, wait=3)
print("COUNTDOWN then plays:", P.played)
