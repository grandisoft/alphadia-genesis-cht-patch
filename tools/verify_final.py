"""最终补丁全面验证"""
import pathlib, json, re, sys
import UnityPy
from PIL import Image

WORK = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/_cn_patch")
FINAL = WORK/"patch_out"/"resources.assets"
ORIG = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/alphak_Data/resources.assets")

print("=== 1. 文件与包结构 ===")
print("orig size :", ORIG.stat().st_size)
print("final size:", FINAL.stat().st_size)

env = UnityPy.load(str(FINAL))
objs = {o.path_id: o for o in env.objects}
print("objects:", len(env.objects))

# --- 2. sjis 表 ---
print("\n=== 2. sjis 映射表 ===")
sjis = None
for o in env.objects:
    if getattr(o.type, "name", str(o.type)) == "TextAsset" and o.path_id == 599:
        sjis = o; break
raw = sjis.read().m_Script
raw = raw if isinstance(raw, str) else raw.decode("utf-8", "replace")
lines = [l for l in raw.splitlines() if l.strip()]
print("条目数:", len(lines))
tbl = {}
bad = 0
for l in lines:
    try:
        a, b = l.split("\t")
        tbl[int(b, 16)] = int(a, 16)
    except Exception:
        bad += 1
print("解析失败行:", bad)
enc_map = json.loads((WORK/"new_char_enc.json").read_text(encoding="utf-8"))
ok_enc = sum(1 for ch, k in enc_map.items() if tbl.get(ord(ch)) == k)
print(f"新增字符映射校验: {ok_enc}/{len(enc_map)}")

# --- 3. 字体图集与字形 UV ---
print("\n=== 3. 字体图集字形 ===")
fd = None
for o in env.objects:
    if getattr(o.type, "name", str(o.type)) == "Font":
        d = o.read()
        if d.m_Name == "ume-pgc5":
            fd = d; break
tex = objs[fd.m_Texture.path_id].read()
img = tex.image.convert("RGBA")
W, H = img.size
print("atlas:", W, "x", H, "rects:", len(fd.m_CharacterRects))

rects = {r.index: r for r in fd.m_CharacterRects}
new_glyphs = json.loads((WORK/"new_glyphs.json").read_text())
alpha = img.split()[3]
n_ok = n_bad = 0
bad_chars = []
for u, uvx, uvy, uvw, uvh, *_ in new_glyphs:
    r = rects.get(u)
    if r is None:
        n_bad += 1; continue
    x = int(round(r.uv.x * W))
    y = int(round((1.0 - r.uv.y) * H))
    box = alpha.crop((x, y, x + int(round(r.uv.width * W)), y + int(round(abs(r.uv.height) * H))))
    if box.getextrema()[1] > 40:
        n_ok += 1
    else:
        n_bad += 1
        bad_chars.append(chr(u))
print(f"新字形 alpha 有效: {n_ok}/{len(new_glyphs)}  空白/错位: {n_bad}")
if bad_chars: print("  异常字符:", "".join(bad_chars[:60]))

# --- 4. 文本层校验（抽样解码） ---
print("\n=== 4. 文本替换校验 ===")
data = FINAL.read_bytes()
dlg = json.loads((WORK/"dialogue.json").read_text(encoding="utf-8"))
trans = {int(k): v for k, v in json.loads((WORK/"trans_all.json").read_text(encoding="utf-8")).items()}
CTRL = re.compile(r"(%[A-Za-z0-9]+\([^)]*\)%|%[A-Za-z0-9]+%|\\[KKEhH])")

def clean(t):
    return CTRL.sub("", t).replace("\u3000", " ").strip()

bodies, id_map = [], {}
for r in dlg:
    b = clean(r["text"])
    if not re.search(r"[\u3041-\u30ff\u4e00-\u9fff]", b): continue
    if b not in id_map:
        id_map[b] = []; bodies.append(b)
    id_map[b].append(r)

hit = miss = 0
fail_samples = []
for i, body in enumerate(bodies):
    t = trans.get(i)
    if t is None: continue
    for r in id_map[body]:
        seg = data[r["offset"]:r["end"]].split(b"\x00")[0]
        try:
            dec = seg.decode("cp932")
        except Exception:
            dec = None
        if dec and t[:6] in dec:
            hit += 1
        else:
            miss += 1
            if len(fail_samples) < 6:
                fail_samples.append((i, body[:24], t[:24], dec[:24] if dec else "<decode-error>"))
print(f"抽样复读命中: {hit}  未命中: {miss}  命中率: {hit/(hit+miss)*100:.2f}%")
for s in fail_samples: print("   ", s)

# --- 5. 原始偏移完整性 ---
print("\n=== 5. 对象完整性 ===")
fails = 0
for o in env.objects:
    try:
        o.read()
    except Exception as e:
        fails += 1
print("读取失败对象数:", fails)

img.save(WORK/"atlas_final_check.png")
print("\n完成。")
