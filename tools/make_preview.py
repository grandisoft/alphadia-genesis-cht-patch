"""汉化效果预览：用补丁后的真实图集数据（Alpha8 正视图）按 numpy 合成渲染"""
import pathlib, re
import numpy as np
import UnityPy
from PIL import Image, ImageDraw

WORK = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/_cn_patch")
FINAL = WORK/"patch_out"/"resources.assets"
RESS = WORK/"patch_out"/"resources.assets.resS"
OUT = WORK/"汉化预览.png"

TOK = re.compile(r"(%[A-Za-z0-9]+\([^)]*\)%|%[A-Za-z0-9]+%|\\[A-Za-z0-9]+)")
CJK = re.compile(r"[\u4e00-\u9fff]")

ef = UnityPy.load(str(FINAL))
objs = {o.path_id: o for o in ef.objects}

tbl = {}
for o in ef.objects:
    if getattr(o.type, "name", str(o.type)) == "TextAsset" and o.path_id == 599:
        raw = o.read().m_Script
        raw = raw if isinstance(raw, str) else raw.decode("utf-8", "surrogateescape")
        for l in raw.splitlines():
            if l.strip():
                a, b = l.split("\t"); tbl[int(a, 16)] = int(b, 16)
        break

fd = None
for o in ef.objects:
    if getattr(o.type, "name", str(o.type)) == "Font":
        d = o.read()
        if d.m_Name == "ume-pgc5":
            fd = d; break
tex = objs[fd.m_Texture.path_id].read()
W, H = tex.m_Width, tex.m_Height
off, sz = int(tex.m_StreamData.offset), int(tex.m_StreamData.size)
# 图集按字节序即正向（top-down），不能翻转
AL = np.frombuffer(RESS.read_bytes()[off:off + sz], dtype=np.uint8).reshape(H, W)
RECT = {r.index: r for r in fd.m_CharacterRects}


def decode(b):
    out = []; i = 0
    while i < len(b):
        c = b[i]
        if c == 0: break
        if c < 0x80:
            out.append(chr(c)); i += 1
        elif 0xA1 <= c <= 0xDF and c in tbl:
            out.append(chr(tbl[c])); i += 1
        else:
            k = (c << 8) | b[i + 1] if i + 1 < len(b) else 0
            u = tbl.get(k)
            out.append(chr(u) if u else "?")
            i += 2
    return "".join(out)


def blend(canvas, crop, dx, dy):
    h, w = crop.shape
    if dy < 0 or dx < 0 or dy + h > canvas.shape[0] or dx + w > canvas.shape[1]:
        return
    reg = canvas[dy:dy + h, dx:dx + w]
    np.maximum(reg, crop, out=reg)


def render(lines, box_w=800, pad=22, line_h=60, top_off=52):
    h = pad * 2 + line_h * len(lines)
    canvas = np.zeros((h, box_w), np.uint8)
    for li, t in enumerate(lines):
        pen = float(pad + 4)
        base = pad + li * line_h + top_off
        for ch in t:
            cp = ord(ch)
            if cp == 0x3000:
                pen += 26; continue
            if cp < 0x80:
                pen += 24 if ch != " " else 12; continue
            r = RECT.get(cp)
            if r is None:
                pen += 44; continue
            px = int(round(r.uv.x * W))
            w = int(round(r.uv.width * W)); ghh = int(round(abs(r.uv.height) * H))
            # 正确取样：py=(1-uv.y)*H，行区间 H-py-h .. H-py（原始字节序正向）
            py = int(round(H - (1 - r.uv.y) * H - ghh))
            crop = AL[max(0, py):max(0, py) + ghh, px:px + w]
            if crop.size == 0:
                pen += 44; continue
            blend(canvas, crop, int(round(pen + r.vert.x)), int(round(base - r.vert.y)))
            pen += r.advance
    return canvas


groups = []
for o in ef.objects:
    if getattr(o.type, "name", str(o.type)) != "TextAsset":
        continue
    d = o.read()
    if not d.m_Name.startswith("mstr"):
        continue
    s = d.m_Script
    b = s.encode("utf-8", "surrogateescape") if isinstance(s, str) else bytes(s)
    cur = []
    for y in b.split(b"\x00"):
        core = TOK.sub("", decode(y)).strip()
        if not core:
            continue
        ok = CJK.search(core) and not re.search(r"[\x00-\x1f\ufffd]", core) and 5 <= len(core) <= 22
        if ok:
            cur.append(core)
        else:
            if cur: groups.append(cur); cur = []
        if len(cur) >= 3:
            groups.append(cur); cur = []
    if cur: groups.append(cur)

pick = [g for g in groups if len(g) == 3][5:11]
print("组数:", len(pick))

imgs = [render(g) for g in pick]
BW = max(i.shape[1] for i in imgs) + 40
gap = 14
tot = sum(i.shape[0] for i in imgs) + gap * (len(imgs) + 1)
canvas = np.full((tot, BW), 0, np.uint8)
out = Image.new("RGB", (BW, tot), (24, 26, 32))
y = gap
arr = np.zeros((tot, BW), np.uint8)
for i in imgs:
    arr[y:y + i.shape[0], 20:20 + i.shape[1]] = np.maximum(arr[y:y + i.shape[0], 20:20 + i.shape[1]], i)
    ImageDraw.Draw(out).rounded_rectangle([20, y, 20 + i.shape[1] - 1, y + i.shape[0] - 1],
                                          radius=8, outline=(104, 128, 180), width=2)
    y += i.shape[0] + gap
mask = Image.frombytes("L", (BW, tot), arr.tobytes())
out.paste(Image.new("RGB", (BW, tot), (238, 242, 250)), (0, 0), mask)
out = out.resize((out.width*2, out.height*2), Image.NEAREST)
out.save(OUT)
print("已写出", OUT, out.size)
for g in pick: print("  ", " / ".join(g))
