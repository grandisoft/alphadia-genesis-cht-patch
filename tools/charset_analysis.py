import pathlib, json, re

WORK = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/_cn_patch")

# glyph indices present in font atlas
font_idx = set(json.loads((WORK/"font_indices.json").read_text()))
# sjis table key->unicode
entries = {}
for line in (WORK/"sjis_table.txt").read_text(encoding="ascii").splitlines():
    a,b = line.split("\t"); entries[int(a,16)] = int(b,16)
table_vals = set(entries.values())

print("font glyph indices:", len(font_idx), " sjis table values:", len(table_vals))
displayable = font_idx & table_vals
print("glyphs BOTH in atlas and reachable via sjis table:", len(displayable))
only_glyph = font_idx - table_vals
print("glyphs in atlas but NOT in sjis table (need new table entry):", len(only_glyph))
# dual font: ume-pgc5 (pid 2366) is the japanese one; both share same indices here

# original text characters
jp = json.loads((WORK/"jp_strings.json").read_text(encoding="utf-8"))
orig_chars = set()
for e in jp: orig_chars |= set(e["text"])
cjk_orig = {ord(c) for c in orig_chars if 0x4E00 <= ord(c) <= 0x9FFF}
print("\nCJK chars used in original JP text:", len(cjk_orig))
print("  of those in atlas:", len(cjk_orig & font_idx), " missing from atlas:", len(cjk_orig - font_idx))
print("  missing sample:", "".join(chr(x) for x in sorted(cjk_orig - font_idx)[:60]))
atlas_cjk = {i for i in font_idx if 0x4E00 <= i <= 0x9FFF}
print("  atlas CJK not in original text:", len(atlas_cjk - cjk_orig))

# common simplified chinese coverage
common = "的一是在不了有和人这中大为上个国我以要他时来用们生到作地于出就分对成会可主发年动同工也能下过子说产种面而方后多定行学法所民得经十三之进着等部度家电力里如水化高自二理起小物现实加量都两体制机当使点从业本去把性好应开它合还因由其些然前外天政四日那社义事平形相全表间样与关各重新线内数正心反你明看原又么利比或但质气第向道命此变条只没结解问意建月公无系军很情者最立代想已通并提直题党程展五果料象员革位入常文总次品式活设及管特件长求老头基资边流路级少图山统接知较将组见计别她手角期根论运农指几九区强放决西被干做必战先回则任取据处队南给色光门即保治北造百规热领七海口东导器压志世金增争济阶油思术极交受联什认六共权收证改清己美再采转更单风切打白教速花带安场身车例真务具万每目至达走积示议声报斗完类八离华名确才科张信马节话米整空元况今集温传土许步群广石记需段研界拉林律叫且究观越织装影算低持音众书布复容儿须际商非验连断深难近矿千周委素技备半办青省列习响约支般史感劳便团往酸历市克何除消构府称太准精值号率族维划选标写存候毛亲快效斯院查江型眼王按格养易置派层片始却专状育厂京识适属圆包火住调满县局照参红细引听该铁价严龙飞"
simp = set(common)
direct = simp & {chr(i) for i in displayable}
print(f"\n500 common simplified chars directly displayable: {len(direct)}/500 ({100*len(direct)/500:.1f}%)")
print("missing:", "".join(sorted(simp-direct)))

try:
    import opencc
    cc = opencc.OpenCC('s2t')
    trad = {cc.convert(c) for c in simp}
    trad_displayable = {c for c in trad if c and ord(c) in font_idx}
    print(f"after s2t conversion, displayable: {len(trad_displayable)}/{len(trad)} ({100*len(trad_displayable)/len(trad):.1f}%)")
    trad_missing = sorted(c for c in trad if c and ord(c) not in font_idx)
    print("still missing after s2t:", "".join(trad_missing))
except ImportError:
    print("\nopencc not installed")
