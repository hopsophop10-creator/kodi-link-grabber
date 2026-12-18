import sys, json; sys.path.insert(0,"kt"); from fake import *
B="plugin://plugin.video.linkgrabber/"
def follow(r):
    u=[x for x in r if x[0]=="BUILTIN"][-1][1].split("Container.Update(")[1][:-1]
    return run(u)
def items(r): return [x for x in r if x[0]=="ITEM"]
def pick(r, text): return [x for x in items(r) if text in plain(x[1])][0][3]
r=run(B+"?mode=browse&url=http%3A%2F%2F127.0.0.1%3A8765%2F"); show("1. OPEN SITE", r)
STATE["input"]="space patrol"; r=run(pick(r,"Search this website")); print("   search ->", r[-1][1][:120])
r=follow(r); show("2. SEARCH RESULTS", r)
r=run(pick(r,"Space Patrol")); show("3. CLICK 'Space Patrol'", r)
r=follow(r); show("4. -> EPISODE LIST (seasons)", r)
r=run(pick(r,"Season 1")); show("5. SEASON 1", r)
eps=r
r=run(pick(eps,"1x01")); show("6. CLICK 1x01 (video inside a player)", r, 3)
print("   saved title:", json.loads(STATE["props"]["LinkGrabber.now"])["title"])
r=run(pick(eps,"1x02")); show("7. CLICK 1x02 (sidebar lists all episodes)", r, 3)
r=run(B+"?mode=browse&url=http%3A%2F%2F127.0.0.1%3A8765%2F"); r=run(pick(r,"Plan 9")); show("8. CLICK the film", r, 3)
