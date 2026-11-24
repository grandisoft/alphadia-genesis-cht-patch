import pathlib, re, json
BASE = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/alphak_Data")
data = (BASE/"resources.assets").read_bytes()

# Find dialogue regions: areas starting with \K\0 followed by % directives and SJIS text,
# consisting of NUL-terminated segments. Mark all NUL-terminated printable ranges within these regions.
# Strategy: find all runs of SJIS-printable bytes; if a run is NUL-terminated and contains
# >=2 hiragana AND is near (within 200 bytes) a \K\0 marker, it's dialogue.
K = b"\x5c\x4b\x00"
markers = []
i = 0
while True:
    i = data.find(K, i)
    if i < 0: break
    markers.append(i); i += 1
print("markers:", len(markers))

HIRA = re.compile(r"[\u3041-\u309f]")
def decode_seg(raw):
    try: return raw.decode("cp932")
    except Exception: return None

# Build set of dialogue regions: from first marker to continuity break
regions = []
# cluster markers by proximity (< 4000 bytes apart)
clusters = []
cur = [markers[0]]
for m in markers[1:]:
    if m - cur[-1] < 3000:
        cur.append(m)
    else:
        clusters.append(cur); cur = [m]
clusters.append(cur)
print("clusters:", len(clusters), "sizes:", [len(c) for c in clusters[:20]])

results = []
for cl in clusters:
    lo = max(0, cl[0]-200); hi = min(len(data), cl[-1]+2000)
    # scan NUL-terminated segments in region
    seg_start = lo
    for p in range(lo, hi):
        if data[p] == 0:
            raw = data[seg_start:p]
            if raw:
                s = decode_seg(raw)
                if s and len(HIRA.findall(s)) >= 1 and re.search(r"[\u3041-\u30ff\u4e00-\u9fff]", s):
                    # clean control prefix for storage but keep raw
                    results.append({"offset": seg_start, "end": p, "raw": raw.hex(), "text": s})
            seg_start = p+1

print("dialogue segments:", len(results))
uniq = {}
for r in results:
    uniq.setdefault(r["text"], []).append(r["offset"])
print("unique texts:", len(uniq))
lens = sorted(len(k) for k in uniq)
print("len p50/p90/max:", lens[len(lens)//2], lens[int(len(lens)*.9)], lens[-1])
for k in list(uniq)[:30]:
    print("  ", repr(k[:90]))

with open(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/_cn_patch/dialogue.json","w",encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False)
