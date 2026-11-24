"""菜单/道具界面效果预览：直接用补丁后 ume-pgc5 图集 + 真实 rect 渲染"""
import pathlib
import numpy as np
import UnityPy
from PIL import Image, ImageDraw

WORK = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/_cn_patch")
FINAL = WORK / "patch_out" / "resources.assets"
RESS = WORK / "patch_out" / "resources.assets.resS"
OUT = WORK / "菜单预览.png"

ef = UnityPy.load(str(FINAL))
objs = {o.path_id: o for o in ef.objects}
fd = None
for o in ef.objects:
    if getattr(o.type, "name", str(o.type)) == "Font":
        d = o.read()
        if d.m_Name == "ume-pgc5":
            fd = d
            break
tex = objs[fd.m_Texture.path_id].read()
W, H = tex.m_Width, tex.m_Height
off, sz = int(tex.m_StreamData.offset), int(tex.m_StreamData.size)
AL = np.frombuffer(RESS.read_bytes()[off:off + sz], dtype=np.uint8).reshape(H, W)
RECT = {r.index: r for r in fd.m_CharacterRects}


def blend(canvas, crop, dx, dy):
    h, w = crop.shape
    if dy < 0 or dx < 0 or dy + h > canvas.shape[0] or dx + w > canvas.shape[1]:
        return
    reg = canvas[dy:dy + h, dx:dx + w]
    np.maximum(reg, crop, out=reg)


def render(lines, box_w=760, pad=20, line_h=58, top=46):
    h = pad * 2 + line_h * len(lines)
    canvas = np.zeros((h, box_w), np.uint8)
    miss = set()
    for li, t in enumerate(lines):
        pen = float(pad + 6)
        base = pad + li * line_h + top
        for ch in t:
            cp = ord(ch)
            if cp == 0x3000:
                pen += 26; continue
            r = RECT.get(cp)
            if r is None:
                miss.add(ch); pen += 24; continue
            px = int(round(r.uv.x * W))
            w = max(1, int(round(r.uv.width * W)))
            gh = max(1, int(round(abs(r.uv.height) * H)))
            py = int(round(r.uv.y * H - gh))
            crop = AL[max(0, py):max(0, py) + gh, px:px + w]
            if crop.size == 0:
                pen += 24; continue
            blend(canvas, crop, int(round(pen + r.vert.x)), int(round(base - r.vert.y)))
            pen += r.advance
    return canvas, miss


LINES = [
    "購買　賣出　強化　生成　交換",
    "道具的　武具的　戒指的　屬性戒指",
    "狀態　陣形戰術　戰鬥說明１",
    "藥水　靈藥　聖水　治療草　能源草",
    "先制攻擊！　反擊！　全滅了…",
    "決定/攻擊　返回　取消　下一",
    "金幣數量　累計步數　討伐數",
    "弗雷　奧拉　珂蘿妮　尼爾斯　希加",
]
imgs = []
misses = set()
for l in LINES:
    c, m = render([l])
    imgs.append(c); misses |= m
print("缺字:", "".join(sorted(misses)) if misses else "无")

BW = max(i.shape[1] for i in imgs) + 24
gap = 10
tot = sum(i.shape[0] for i in imgs) + gap * (len(imgs) + 1)
out = Image.new("RGB", (BW, tot), (20, 22, 28))
arr = np.zeros((tot, BW), np.uint8)
y = gap
d = ImageDraw.Draw(out)
for i in imgs:
    arr[y:y + i.shape[0], 12:12 + i.shape[1]] = np.maximum(arr[y:y + i.shape[0], 12:12 + i.shape[1]], i)
    d.rounded_rectangle([12, y, 12 + i.shape[1] - 1, y + i.shape[0] - 1],
                        radius=6, outline=(96, 120, 168), width=2)
    y += i.shape[0] + gap
mask = Image.frombytes("L", (BW, tot), arr.tobytes())
out.paste(Image.new("RGB", (BW, tot), (236, 240, 248)), (0, 0), mask)
out = out.resize((out.width * 2, out.height * 2), Image.NEAREST)
out.save(OUT)
print("已写出", OUT, out.size)
