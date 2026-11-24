"""交付前最终验证（真实链路：字节→sjis表→Unicode→字形；图集按 resS 原始字节）"""
import pathlib, re, json
import numpy as np
import UnityPy

WORK = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/_cn_patch")
ORIG = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/alphak_Data/resources.assets")
ORIG_S = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/alphak_Data/resources.assets.resS")
FIN = WORK/"patch_out"/"resources.assets"
FIN_S = WORK/"patch_out"/"resources.assets.resS"

HIRA = re.compile(r"[\u3041-\u309f]")
KANA = re.compile(r"[\u3041-\u309f\u30a1-\u30fa]")
CJK = re.compile(r"[\u4e00-\u9fff]")


def sbytes(d):
    s = d.m_Script
    return s.encode("utf-8", "surrogateescape") if isinstance(s, str) else bytes(s)


def load_assets(p):
    e = UnityPy.load(str(p))
    tbl, texts, font = None, {}, None
    for o in e.objects:
        typ = getattr(o.type, "name", str(o.type))
        if typ == "TextAsset":
            try: d = o.read()
            except Exception: continue
            if o.path_id == 599:
                raw = d.m_Script
                raw = raw if isinstance(raw, str) else raw.decode("utf-8", "surrogateescape")
                tbl = {}
                for l in raw.splitlines():
                    if l.strip():
                        a, b = l.split("\t"); tbl[int(a, 16)] = int(b, 16)
            else:
                texts[o.path_id] = (d.m_Name, sbytes(d))
        elif typ == "Font":
            d = o.read()
            if d.m_Name == "ume-pgc5":
                font = d
    objs = {o.path_id: o for o in e.objects}
    tex = objs[font.m_Texture.path_id].read()
    return dict(tbl=tbl, texts=texts, font=font, tex=tex)


print("=" * 46)
print(" 补丁最终验证")
print("=" * 46)
print(f"resources.assets     : {ORIG.stat().st_size:>12,} -> {FIN.stat().st_size:>12,}")
print(f"resources.assets.resS: {ORIG_S.stat().st_size:>12,} -> {FIN_S.stat().st_size:>12,}")

A = load_assets(ORIG); B = load_assets(FIN)

# 1) 图集
W, H = B["tex"].m_Width, B["tex"].m_Height
off, sz = int(B["tex"].m_StreamData.offset), int(B["tex"].m_StreamData.size)
TA = np.flipud(np.frombuffer(ORIG_S.read_bytes()[off:off + sz], dtype=np.uint8).reshape(H, W))
TB = np.flipud(np.frombuffer(FIN_S.read_bytes()[off:off + sz], dtype=np.uint8).reshape(H, W))
print("\n[图集]")
print(f"  尺寸 {W}x{H}  字形 {len(B['font'].m_CharacterRects)} (原 {len(A['font'].m_CharacterRects)})")
print(f"  原空白区非零像素: {int((TA[:1541]>0).sum())} -> {int((TB[:1541]>0).sum())}")
print(f"  原有字形区(1541+)逐像素一致: {bool((TA[1541:]==TB[1541:]).all())}")
resA = ORIG_S.read_bytes(); resB = FIN_S.read_bytes()
d = np.nonzero(np.frombuffer(resA, dtype=np.uint8) != np.frombuffer(resB, dtype=np.uint8))[0]
print(f"  resS 差异字节 {len(d):,}，图集区外 {sum(1 for x in d if not (off<=x<off+sz))}")

rects = {r.index: r for r in B["font"].m_CharacterRects}


def glyph_ok(ch):
    cp = ord(ch)
    if cp < 0x80 or ch.strip() == "":
        return True
    r = rects.get(cp)
    if not r:
        return False
    px = int(round(r.uv.x * W)); py = int(round((1 - r.uv.y) * H))
    w = max(1, int(round(r.uv.width * W))); h = max(1, int(round(abs(r.uv.height) * H)))
    return TB[py:py + h, px:px + w].max() > 24


# 2) 映射表
tbl = B["tbl"]
enc_map = json.loads((WORK/"new_char_enc.json").read_text(encoding="utf-8"))
okmap = sum(1 for ch, k in enc_map.items() if tbl.get(k) == ord(ch))
print("\n[映射表]")
print(f"  条目 {len(tbl)}（原 {len(A['tbl'])}，新增 {len(tbl)-len(A['tbl'])}）")
print(f"  新增字符键→码点 校验 {okmap}/{len(enc_map)}")


def decode(b):
    out, i, unk = [], 0, 0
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
            if u is None: out.append("\ufffd"); unk += 1
            else: out.append(chr(u))
            i += 2
    return "".join(out), unk


# 3) 文本
print("\n[文本]")
so = sn = ko = kn = 0
trans = unk_tot = 0
missing = set()
kana_left = 0
for pid, (name, bo) in A["texts"].items():
    if pid not in B["texts"]: continue
    bn = B["texts"][pid][1]
    po, pn = bo.split(b"\x00"), bn.split(b"\x00")
    so += len(po); sn += len(pn)
    ko += bo.count(b"\x5c\x4b\x00"); kn += bn.count(b"\x5c\x4b\x00")
    for x, y in zip(po, pn):
        try: sx = x.decode("cp932")
        except Exception: continue
        if not HIRA.search(sx): continue
        if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", sx): continue
        dy, unk = decode(y)
        if not CJK.search(dy) or KANA.search(dy):
            kana_left += 1
            continue
        trans += 1; unk_tot += unk
        for ch in dy:
            if not glyph_ok(ch): missing.add(ch)
print(f"  NUL 分段 {so} -> {sn}  {'一致' if so==sn else '不一致!'}")
print(f"  \\K 指令  {ko} -> {kn}  {'一致' if ko==kn else '不一致!'}")
print(f"  已译台词块 {trans}")
print(f"  解不出的字节键 {unk_tot}")
print(f"  缺字形字符 {len(missing)} {''.join(sorted(missing))[:40]}")
print(f"  残留假名块 {kana_left}")

# 4) 加载
print("\n[完整性]")
fail_o = fail_n = 0
for o in UnityPy.load(str(ORIG)).objects:
    try: o.read()
    except Exception: fail_o += 1
for o in UnityPy.load(str(FIN)).objects:
    try: o.read()
    except Exception: fail_n += 1
print(f"  对象读取失败: 原 {fail_o} / 补丁 {fail_n}（应为相同，属原文件既有问题）")
