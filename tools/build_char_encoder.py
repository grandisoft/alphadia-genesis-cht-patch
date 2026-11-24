"""Build a mapping: unicode char -> byte sequence the game can render.
Game rendering: bytes -> sjis_table (2-byte key or 1-byte) -> unicode codepoint -> font glyph.
So to render char U, we need a byte key K with sjis_table[K] == U, and U in font atlas.
"""
import pathlib, json

WORK = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/_cn_patch")
font_idx = set(json.loads((WORK/"font_indices.json").read_text()))
entries = {}
for line in (WORK/"sjis_table.txt").read_text(encoding="ascii").splitlines():
    a,b = line.split("\t"); entries[int(a,16)] = int(b,16)

# reverse: unicode -> list of byte keys
rev = {}
for k,v in entries.items():
    rev.setdefault(v, []).append(k)

# renderable = unicode present in font atlas AND has a byte key
renderable = {}
for u in font_idx:
    if u in rev:
        # prefer 1-byte key for ascii, 2-byte for others
        keys = sorted(rev[u], key=lambda k:(k>0xFF, k))
        renderable[chr(u)] = keys[0]

print("renderable chars:", len(renderable))
# save encoder
enc = {ch: key for ch,key in renderable.items()}
(WORK/"char_encoder.json").write_text(json.dumps(enc, ensure_ascii=False), encoding="utf-8")

# test: encode a traditional chinese sentence
test = "這是測試漢化補丁遊戲勇者魔法國王騎士團"
ok = [c for c in test if c in enc]
bad = [c for c in test if c not in enc]
print("test renderable:", ''.join(ok))
print("test missing:", ''.join(bad))
# show byte keys for a few
for ch in test[:8]:
    if ch in enc: print(f"  {ch} -> 0x{enc[ch]:04X}")
