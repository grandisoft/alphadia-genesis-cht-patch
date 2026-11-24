"""
字体层（v3：按字体各自全量重建图集）

【为什么重建】
原字体里约 1/4 的 CharacterRect 指向被裁切/错位的区域（原版既有缺陷，
例如「不」「東」「一」都取不到完整字形）。只补缺失字无法解决这些问题，
因此把图集整体重排：

  * D 集：译文用到的、本来就有 rect 的字符（ord>=0x80）→ 用 Noto 重绘
  * N 集：译文用到、原字体没有的字符              → 用 Noto 绘制并分配 SJIS 字节键
  * K 集：其余原有字形（ASCII、未用到的假名/汉字/符号）→ 按原像素原样搬迁

搬迁只改 uv，不改 vert/advance/size，所以外观与原来逐像素一致。

【两套字体必须分别处理】
DejaVuSansMono 与 ume-pgc5 的纹理内容和 CharacterRect **都不一样**
（实测图集差异 258 万字节，同一字符的 uv 位置不同），
因此每个字体都要用自己的图集 + 自己的 rect 独立重建。

【图集方向（已用 '2'/'A' 验证）】
resS 中的 Alpha8 数据**按字节序即正向（top-down）**，不需要任何翻转。
读取：r0 = uv.y*H - h        （uv.height 为负，h = |uv.height|*H）
写入：uv.y = (r0 + h) / H，uv.height = -h/H

【CharacterInfo.flipped —— 侧翻/镜像的根因】
约 30% 的原有 rect 带 flipped=True，含义是「该字形在图集中是旋转/镜像存储的」
（实测 '<' 在图集里存成 '∨'，'い'/'か' 横躺）。渲染时引擎按此标志再变换回去。
我们用 Noto 重绘的是**正向**像素，若沿用原 flipped=True，引擎会二次旋转 → 侧翻/镜像。
因此：D/N 集一律置 flipped=False；K 集是原像素原样搬迁，保留原 flipped 才与原版一致。
"""
import json
import pathlib

import numpy as np
import UnityPy
from PIL import Image, ImageDraw, ImageFont

# 注意：必须读【原版】备份。游戏目录里的 resources.assets 可能已装过旧补丁，
# 用它当输入会把「已汉化」当「原版」，导致文本偏移失配、图集二次污染。
BASE = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/_cn_patch/orig")
WORK = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/_cn_patch")

FONT_PATH = r"C:\Windows\Fonts\NotoSansTC-VF.ttf"
INK_TARGET_H = 47      # ume-pgc5 全角汉字墨迹高度
BASELINE_TOP = 42      # ume-pgc5 全角汉字墨迹顶部到基线的距离
GAP = 2                # 字形之间的间隙，避免相邻墨迹互相渗透


# ---------------------------------------------------------------- 基础设施
def load_env():
    env = UnityPy.load(str(BASE / "resources.assets"))
    objs = {o.path_id: o for o in env.objects}
    res = (BASE / "resources.assets.resS").read_bytes()
    return env, objs, res


def font_atlas(fd, objs, res):
    tex = objs[fd.m_Texture.path_id].read()
    W, Hh = int(tex.m_Width), int(tex.m_Height)
    sd = tex.m_StreamData
    if not getattr(sd, "path", None) or not int(getattr(sd, "size", 0) or 0):
        raise RuntimeError("图集不是外部流，暂不支持")
    off, size = int(sd.offset), int(sd.size)
    A = np.frombuffer(res[off:off + size], dtype=np.uint8).reshape(Hh, W).copy()
    return A, (off, size, W, Hh)


def cjk_advance(fd):
    vals = [r.advance for r in fd.m_CharacterRects if 0x3040 <= r.index <= 0x9fff]
    return float(np.median(vals)) if vals else 48.0


def free_keys(count):
    """从 SJIS 未占用码位里取 count 个双字节键"""
    if count <= 0:
        return []
    table = {}
    for line in (WORK / "sjis_table.txt").read_text(encoding="ascii").splitlines():
        if not line.strip():
            continue
        a, b = line.split("\t")
        table[int(a, 16)] = int(b, 16)
    used = set(table.keys())
    out = []
    for lead in list(range(0x81, 0xA0)) + list(range(0xE0, 0xFD)):
        for trail in list(range(0x40, 0x7F)) + list(range(0x80, 0xFD)):
            k = (lead << 8) | trail
            if k not in used:
                out.append(k)
                if len(out) >= count:
                    return out
    raise RuntimeError("可用 SJIS 码位不足")


def calibrate():
    """以「國」的墨迹高度自校准字号与基线"""
    best = None
    for S in range(40, 70):
        f = ImageFont.truetype(FONT_PATH, S)
        t = Image.new("L", (128, 128), 0)
        ImageDraw.Draw(t).text((4, 4), "國", 255, font=f)
        bb = t.getbbox()
        if not bb:
            continue
        d = abs((bb[3] - bb[1]) - INK_TARGET_H)
        if best is None or d < best[0]:
            best = (d, S, bb[1] - 4, f.getmetrics()[0])
    _, size_px, by0_ref, asc_ref = best
    font = ImageFont.truetype(FONT_PATH, size_px)
    ascent = font.getmetrics()[0]
    corr = (asc_ref - by0_ref) - BASELINE_TOP
    return font, size_px, ascent, corr


def render(ch, font, canvas=160):
    """返回 (crop, gw, gh, bx0, by0, noto_adv)

    bx0/by0 为墨迹左上角相对绘制原点（已减去 4px 留白）的距离，
    noto_adv 是该字符在 Noto 里的前进宽度，用于把字框内位置换算到游戏 advance。
    """
    t = Image.new("L", (canvas, canvas), 0)
    ImageDraw.Draw(t).text((4, 4), ch, font=font, fill=255)
    bb = t.getbbox()
    if bb is None:
        return None
    bx0, by0, bx1, by1 = bb
    crop = t.crop((bx0, by0, bx1, by1))
    return crop, bx1 - bx0, by1 - by0, bx0 - 4, by0 - 4, float(font.getlength(ch))


# ---------------------------------------------------------------- 单个字体重建
def draw_item(cp, g, adv, ascent, corr):
    """把一个 Noto 渲染结果换算成图集条目

    * 缩放：墨迹不得超过 (adv-2)，保证不压到相邻字
    * 水平：按 Noto 字框内的相对位置 bx0/noto_adv 换算，标点才能居中而不是靠左
    * 垂直：保持墨迹垂直中心，避免缩放后整体下沉
    """
    crop, gw, gh, bx0, by0, noto_adv = g
    lim = max(1.0, adv - 2.0)
    s = 1.0
    if max(gw, gh) > lim:
        s = lim / max(gw, gh)
        crop = crop.resize((max(1, int(round(gw * s))),
                            max(1, int(round(gh * s)))), Image.LANCZOS)
    gw2, gh2 = crop.size
    vx = bx0 * s * (adv / noto_adv) if noto_adv > 0 else 0.0
    if vx + gw2 > adv + 1.5:
        vx = max(0.0, adv + 1.5 - gw2)
    vy = (ascent - by0 - corr) - (gh - gh2) / 2.0
    return dict(kind="draw", u=cp, w=gw2, h=gh2, img=crop, vy=vy, adv=adv, vx=vx)


def rebuild_one(fd, A, region, wanted, new_enc, font, size_px, ascent, corr, verbose=True):
    """重建某个字体的图集与全部 rect，返回 (PIL img, rects)"""
    Hh, W = A.shape
    rects_src = list(fd.m_CharacterRects)
    by_index = {r.index: r for r in rects_src}
    adv_med = cjk_advance(fd)

    draw_set = sorted(cp for cp in wanted if cp >= 0x80 and cp in by_index)
    new_set = sorted(cp for cp in wanted if cp >= 0x80 and cp not in by_index)
    keep_set = [r.index for r in rects_src
                if not (r.index >= 0x80 and r.index in wanted)]

    items = []
    for cp in draw_set:
        rr = by_index[cp]
        g = render(chr(cp), font)
        if g is None:
            items.append(dict(kind="blank", u=cp, w=1, h=1, adv=float(rr.advance), flip=False))
            continue
        adv = float(rr.advance)
        it = draw_item(cp, g, adv, ascent, corr)
        it["flip"] = False                  # 重绘像素是正向的，不能再让引擎旋转
        items.append(it)
    for cp in new_set:
        g = render(chr(cp), font)
        if g is None:
            items.append(dict(kind="blank", u=cp, w=1, h=1, adv=adv_med, flip=False))
            continue
        it = draw_item(cp, g, adv_med, ascent, corr)
        it["flip"] = False
        items.append(it)
    for cp in keep_set:
        rr = by_index[cp]
        w = max(1, int(round(rr.uv.width * W)))
        h = max(1, int(round(abs(rr.uv.height) * Hh)))
        px = int(round(rr.uv.x * W))
        r0 = int(round(rr.uv.y * Hh - h))
        c = A[max(0, r0):max(0, r0) + h, max(0, px):max(0, px) + w]
        if c.shape != (h, w):                   # 越界时补齐，保证形状固定
            pad = np.zeros((h, w), np.uint8)
            pad[:c.shape[0], :c.shape[1]] = c
            c = pad
        items.append(dict(kind="keep", u=cp, w=w, h=h, img=c.copy(),
                          vy=float(rr.vert.y), adv=float(rr.advance),
                          vx=float(rr.vert.x), flip=bool(getattr(rr, "flipped", False))))

    items.sort(key=lambda it: (-it["h"], it["w"]))
    x, y, shelf = GAP, GAP, 0
    for it in items:
        if x + it["w"] + GAP > W:
            x, y, shelf = GAP, y + shelf + GAP, 0
        if y + it["h"] + GAP > Hh:
            raise RuntimeError(f"图集空间不足，放置 {chr(it['u'])} 失败 (y={y})")
        it["x"], it["y"] = x, y
        x += it["w"] + GAP
        shelf = max(shelf, it["h"])
    used = y + shelf + GAP
    if verbose:
        print(f"  {fd.m_Name}: D={len(draw_set)} N={len(new_set)} K={len(keep_set)}"
              f" 占用 {used}/{Hh} 行 ({used / Hh:.0%})")

    F2 = np.zeros_like(A)
    out_rects = []
    for it in items:
        x0, y0, w, h = it["x"], it["y"], it["w"], it["h"]
        if it["kind"] == "blank":
            out_rects.append((it["u"], 0.0, 1.0 / Hh, 1.0 / W, -1.0 / Hh,
                              0.0, 0.0, 1.0, -1.0, it["adv"], False))
            continue
        arr = np.asarray(it["img"], dtype=np.uint8)
        F2[y0:y0 + arr.shape[0], x0:x0 + arr.shape[1]] = arr
        vx = it["vx"] if it["kind"] == "keep" else 0.0
        out_rects.append((it["u"], x0 / W, (y0 + h) / Hh, w / W, -h / Hh,
                          vx, it["vy"], float(w), -float(h), it["adv"], it["flip"]))
    return Image.fromarray(F2, "L"), out_rects


# ---------------------------------------------------------------- 全部字体重建
def rebuild_all(text_chars):
    """返回 (new_enc, builds)

    new_enc : {字符: SJIS 键}（全局共用一份映射）
    builds  : [(font_name, PIL_img, region, rects), ...] 每个字体一条
    """
    env, objs, res = load_env()
    fonts = []
    for o in env.objects:
        if getattr(o.type, "name", str(o.type)) != "Font":
            continue
        d = o.read()
        A, region = font_atlas(d, objs, res)
        fonts.append((d, A, region))
    if not fonts:
        raise RuntimeError("未找到 Font 对象")

    font, size_px, ascent, corr = calibrate()
    print(f"字体校准: size={size_px} ascent={ascent} corr={corr:.1f}")

    wanted = {ord(c) for c in text_chars}
    covered = set()
    for d, _, _ in fonts:
        covered |= {r.index for r in d.m_CharacterRects}
    need_new = sorted(cp for cp in wanted if cp >= 0x80 and cp not in covered)
    new_enc = {chr(cp): k for cp, k in zip(need_new, free_keys(len(need_new)))}
    print(f"译文用字 {len(wanted)} 种，需新增 {len(need_new)} 个字符键")

    builds = []
    for d, A, region in fonts:
        img, rects = rebuild_one(d, A, region, wanted, new_enc,
                                 font, size_px, ascent, corr)
        builds.append((d.m_Name, img, region, rects))
    return new_enc, builds


def write_atlas(img, region, dst):
    """把一个字体的图集写回 resS 对应流区域"""
    off, size, W, Hh = region
    data = np.asarray(img.convert("L"), dtype=np.uint8).tobytes()
    if len(data) != size:
        raise RuntimeError(f"图集大小不符: {len(data)} != {size}")
    dst = pathlib.Path(dst)
    res = bytearray(dst.read_bytes() if dst.exists()
                    else (BASE / "resources.assets.resS").read_bytes())
    res[off:off + size] = data
    dst.write_bytes(bytes(res))
    return dst


# ---------------------------------------------------------------- 自检入口
if __name__ == "__main__":
    d = json.loads((WORK / "trans_all.json").read_text(encoding="utf-8"))
    chars = set()
    for v in d.values():
        chars.update(v)
    ne, builds = rebuild_all(chars)
    print("new_enc:", len(ne))
    for name, img, region, rects in builds:
        print(f"{name}: img {img.size} region {region} rects {len(rects)}")
        img.save(WORK / f"atlas_{name}.png")
    (WORK / "new_glyphs.json").write_text(
        json.dumps({n: r for n, _, _, r in builds}), encoding="utf-8")
    (WORK / "new_char_enc.json").write_text(json.dumps(ne, ensure_ascii=False), encoding="utf-8")
    print("saved atlas_*.png / new_glyphs.json / new_char_enc.json")
