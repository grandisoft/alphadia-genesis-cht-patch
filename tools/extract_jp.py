import pathlib, re, json
p = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/alphak_Data/resources.assets")
data = p.read_bytes()

def is_lead(b): return 0x81 <= b <= 0x9F or 0xE0 <= b <= 0xFC
def is_trail(b): return 0x40 <= b <= 0xFC and b != 0x7F

HIRA = re.compile(r"[\u3041-\u309f]")
NATURAL = re.compile(r"^[\u3041-\u30ff\u4e00-\u9fff\u3000-\u303f\uff01-\uff60\uffe0-\uffee0-9A-Za-z \u3000\r\n\t%、.,!?~+\-*/=:'\"()\[\]{}<>]{3,}$")

results = []
i = 0
n = len(data)
start = None
while i < n:
    b = data[i]
    if is_lead(b) and i+1 < n and is_trail(data[i+1]):
        if start is None: start = i
        i += 2; continue
    if 0x20 <= b <= 0x7E or b in (0x0A, 0x0D, 0x09):
        if start is None: start = i
        i += 1; continue
    if start is not None:
        seg = data[start:i]
        try: s = seg.decode("cp932")
        except Exception: s = ""
        if len(HIRA.findall(s)) >= 2 and NATURAL.match(s):
            results.append((start, s))
        start = None
    i += 1

print("strict candidate strings:", len(results))
uniq = {}
for o, s in results:
    uniq.setdefault(s, []).append(o)
print("unique:", len(uniq))
lens = sorted(len(s) for s in uniq)
if lens:
    print("len min/p50/p90/max:", lens[0], lens[len(lens)//2], lens[int(len(lens)*0.9)], lens[-1])
print("\n--- sample 60 ---")
for s in list(uniq)[:60]:
    print("  ", repr(s[:100]))

with open(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/_cn_patch/jp_strings.json", "w", encoding="utf-8") as f:
    json.dump([{"offsets": v, "text": k} for k, v in uniq.items()], f, ensure_ascii=False, indent=1)
# offset ranges histogram (1MB buckets)
buckets = collections.Counter() if False else {}
for o, s in results:
    b = o >> 20
    buckets[b] = buckets.get(b, 0) + 1
print("\nMB buckets:", sorted(buckets.items()))
