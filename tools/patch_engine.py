"""
Alphadia Genesis 汉化补丁引擎
链路: 日文文本 -> 繁体中文译文 -> 字符编码为游戏字节 -> 回写 resources.assets
字形: 优先复用现有字体图集(含日文字形), 缺字用 NotoSansTC 渲染到图集空白区
"""
import pathlib, json, re, struct, shutil
from PIL import Image, ImageFont, ImageDraw
import UnityPy

# 注意：必须读【原版】备份。游戏目录里的 resources.assets 可能已装过旧补丁，
# 用它当输入会把「已汉化」当「原版」，导致文本偏移失配、图集二次污染。
BASE = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/_cn_patch/orig")
WORK = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/_cn_patch")
ASSET = BASE / "resources.assets"

# ---------- 加载映射与字形 ----------
def load_tables():
    font_idx = set(json.loads((WORK/"font_indices.json").read_text()))
    entries = {}
    for line in (WORK/"sjis_table.txt").read_text(encoding="ascii").splitlines():
        a,b = line.split("\t"); entries[int(a,16)] = int(b,16)
    rev = {}
    for k,v in entries.items(): rev.setdefault(v, []).append(k)
    # unicode -> byte key (renderable with existing glyph)
    enc = {}
    for u in font_idx:
        if u in rev:
            keys = sorted(rev[u], key=lambda k:(k>0xFF, k))
            enc[chr(u)] = keys[0]
    return font_idx, entries, rev, enc

# ---------- 控制指令保留 ----------
CTRL_TOKEN = re.compile(r"(%[A-Za-z0-9]+\([^)]*\)%|%[A-Za-z0-9]+%|\\[KKEhH])")
def split_controls(text):
    """return list of (is_ctrl, token)"""
    out=[]; last=0
    for m in CTRL_TOKEN.finditer(text):
        if m.start()>last: out.append((False, text[last:m.start()]))
        out.append((True, m.group()))
        last=m.end()
    if last<len(text): out.append((False, text[last:]))
    return out

def has_japanese(s):
    return bool(re.search(r"[\u3041-\u30ff]", s))

def encode_text(text, enc, extra_enc=None):
    """encode a translated string into game bytes; returns (bytes, missing_chars)"""
    e = dict(enc)
    if extra_enc: e.update(extra_enc)
    out = bytearray(); missing=set()
    for ch in text:
        if ord(ch) < 0x80:
            out += ch.encode("ascii")  # ASCII passthrough (control codes, punctuation)
        elif ch in e:
            k = e[ch]
            out += bytes([k]) if k<=0xFF else bytes([k>>8, k&0xFF])
        else:
            missing.add(ch)
            out += b"?"  # fallback
    return bytes(out), missing

if __name__ == "__main__":
    font_idx, entries, rev, enc = load_tables()
    print("enc size:", len(enc))
    # test roundtrip on original text
    dlg = json.loads((WORK/"dialogue.json").read_text(encoding="utf-8"))
    sample = dlg[100]["text"]
    parts = split_controls(sample)
    encoded, missing = encode_text("".join(t for _,t in parts), enc)
    print("sample:", repr(sample[:80]))
    print("parts:", parts[:6])
    print("encoded len:", len(encoded), "missing:", missing)
