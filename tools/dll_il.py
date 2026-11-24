import dnfile, pathlib, struct, sys, json, re, collections

DLL = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/alphak_Data/Managed/Assembly-CSharp.dll.orig")

pe = dnfile.dnPE(str(DLL))
md = pe.net.mdtables

# ---------- #US 堆（复用 dll_patch 的实现）----------
sys.path.insert(0, ".")
from dll_patch import streams_of, read_us as _read_us

data_bytes = DLL.read_bytes()
_secs, _streams = streams_of(data_bytes)
us_off, us_size = _streams["#US"]


def read_us(off, size):
    """返回 {offset_in_heap: str}"""
    return {o: t for o, n, t in _read_us(data_bytes, off, size)}


US = read_us(us_off, us_size)
print(f"#US: {len(US)} 条, 堆 {us_size} 字节", file=sys.stderr)

# ---------- 方法体 ----------
def get_body(rva):
    """返回 (code_offset_rva, code_len)"""
    if rva == 0:
        return None
    try:
        hdr = pe.get_data(rva, 1)[0]
    except Exception:
        return None
    if (hdr & 3) == 2:            # tiny
        return rva + 1, hdr >> 2
    if (hdr & 3) == 3:            # fat
        try:
            d = pe.get_data(rva, 12)
        except Exception:
            return None
        flags_size = struct.unpack("<H", d[0:2])[0]
        hsize = (flags_size >> 12) * 4
        code_size = struct.unpack("<I", d[4:8])[0]
        return rva + hsize, code_size
    return None

# ---------- 类型名映射 ----------
types = {}
for i, t in enumerate(md.TypeDef.rows):
    types[i+1] = (str(t.TypeNamespace or ""), str(t.TypeName or ""))

methods = []
for i, m in enumerate(md.MethodDef.rows):
    rid = i + 1
    name = str(m.Name or "")
    rva = m.Rva
    owner = ""
    try:
        # 找所属类型：TypeDef.MethodList 起始 RID
        pass
    except Exception:
        pass
    methods.append((rid, name, rva))

# 建立 method -> typedef 归属
owner_of = {}
for i, t in enumerate(md.TypeDef.rows):
    start = t.MethodList.row_index if hasattr(t.MethodList, "row_index") else None
    # dnfile: MethodList 是索引行
for i, t in enumerate(md.TypeDef.rows):
    try:
        first = t.MethodList.row_index
    except Exception:
        continue
    # 下一个类型的起点
    nxt = None
    if i + 1 < len(md.TypeDef.rows):
        try:
            nxt = md.TypeDef.rows[i+1].MethodList.row_index
        except Exception:
            nxt = None
    end = nxt if nxt else len(methods)+1
    for rid in range(first, end):
        owner_of[rid] = types.get(i+1, ("", ""))

LDSTR = 0x72
results = []          # (type, method, [strings])
for rid, name, rva in methods:
    body = get_body(rva)
    if not body:
        continue
    coff, clen = body
    try:
        code = pe.get_data(coff, clen)
    except Exception:
        continue
    strs = []
    for j in range(len(code) - 4):
        if code[j] != LDSTR:
            continue
        tok = struct.unpack("<I", code[j+1:j+5])[0]
        if (tok & 0xFF000000) != 0x70000000:
            continue
        off = tok & 0x00FFFFFF
        if off in US:
            strs.append(US[off])
    if strs:
        ns, tn = owner_of.get(rid, ("", ""))
        results.append((f"{ns}.{tn}" if ns else tn, name, strs))

print(f"含字符串的方法: {len(results)}", file=sys.stderr)

# 输出
out = pathlib.Path("dll_il_strings.json")
out.write_text(json.dumps([{"type": t, "method": m, "strings": s} for t, m, s in results],
                          ensure_ascii=False, indent=1), encoding="utf-8")
print("写出", out, file=sys.stderr)

# 只看和商店/菜单/道具有关的
KEY = re.compile(r"購|賣|买|買|売|やめ|戻|武器|防具|道具|ショップ|ＨＰ|MP|攻撃|防御")
for t, m, s in results:
    hits = [x for x in s if KEY.search(x)]
    if hits:
        print(f"{t}::{m}")
        for h in hits[:12]:
            print(f"    {h!r}")
