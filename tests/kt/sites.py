import sys; sys.path.insert(0,"kt"); from fake import *
B="plugin://plugin.video.linkgrabber/"
SITES=sys.argv[1:]
for site in SITES:
    r=run(B+"?"+urllib.parse.urlencode({"mode":"browse","url":site}))
    items=[x for x in r if x[0]=="ITEM"]
    errs=[x for x in r if x[0] in ("OK","NOTE")]
    pics=sum(1 for x in items if x[4] and not x[4].startswith("Default"))
    nxt=[x for x in items if "Next page" in x[1]]
    print("\n== %s  -> %d items, %d with pictures, next page: %s" % (site, len(items), pics, "yes" if nxt else "no"))
    for e in errs: print("   MESSAGE:", str(e[1]).replace("\n"," ")[:160])
    for x in items[:7]: print("    ", plain(x[1])[:70], "|", x[2], "| pic" if x[4] and not x[4].startswith("Default") else "")
