import pathlib, re, json, bisect
import UnityPy

BASE = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/alphak_Data")
env = UnityPy.load(str(BASE / "resources.assets"))
data = (BASE / "resources.assets").read_bytes()

# For each TextAsset, find its raw data location in the file by searching unique leading bytes.
assets = []
for obj in env.objects:
    if getattr(obj.type, "name", str(obj.type)) != "TextAsset":
        continue
    d = obj.read()
    raw = d.m_Script if hasattr(d, "m_Script") else b""
    if isinstance(raw, str): raw = raw.encode("utf-8", "replace")
    if len(raw) < 100: continue
    # find in file
    needle = raw[:80]
    off = data.find(needle)
    assets.append({"pathid": obj.path_id, "size": len(raw), "offset": off, "head": raw[:16].hex()})

assets = [a for a in assets if a["offset"] >= 0]
assets.sort(key=lambda a: a["offset"])
print("mapped TextAssets:", len(assets), "total bytes:", sum(a["size"] for a in assets))
for a in assets[:8]: print("  ", a)

# Check where japanese offsets fall
jp = json.loads((pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/_cn_patch/jp_strings.json")).read_text(encoding="utf-8"))
offsets = sorted(o for e in jp for o in e["offsets"])
starts = [a["offset"] for a in assets]
print("jp offsets range:", offsets[0], offsets[-1])
inside = 0
outside = []
buckets = {}
for o in offsets:
    idx = bisect.bisect_right(starts, o) - 1
    if idx >= 0 and o < starts[idx] + assets[idx]["size"]:
        inside += 1
        pid = assets[idx]["pathid"]
        buckets[pid] = buckets.get(pid, 0) + 1
    else:
        outside.append(o)
print("inside TextAsset:", inside, "outside:", len(outside))
print("outside sample:", [hex(x) for x in outside[:20]])
print("top assets by jp:", sorted(buckets.items(), key=lambda kv:-kv[1])[:15])

with open(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/_cn_patch/asset_map.json","w") as f:
    json.dump(assets, f, indent=1)
