"""解析 .NET 程序集 #US（User Strings）堆

#US 结构：流首字节 0，之后每个字符串为
  compressed_uint n  +  n 字节（前 n-1 字节是 UTF-16LE，最后 1 字节是 flag）
若 n 为奇数（含 flag），字符数 = (n-1)//2。

在这里我们只读：提取全部字符串、长度、偏移，用于评估汉化可行性。
"""
import struct, sys, pathlib

def u16(b, o): return struct.unpack_from("<H", b, o)[0]
def u32(b, o): return struct.unpack_from("<I", b, o)[0]

def pe_sections(data):
    e_lfanew = u32(data, 0x3C)
    assert data[e_lfanew:e_lfanew+4] == b"PE\0\0", "not PE"
    coff = e_lfanew + 4
    nsec = u16(data, coff + 2)
    optsz = u16(data, coff + 16)
    opt = coff + 20
    magic = u16(data, opt)
    pe32plus = magic == 0x20B
    ddoff = opt + (112 if pe32plus else 96)   # DataDirectory 起始
    cli_rva, cli_sz = u32(data, ddoff + 14*8), u32(data, ddoff + 14*8 + 4)
    sec = opt + optsz
    secs = []
    for i in range(nsec):
        o = sec + i*40
        name = data[o:o+8].rstrip(b"\0").decode("latin1")
        vsize, vaddr, rawsize, rawptr = (u32(data, o+8), u32(data, o+12),
                                         u32(data, o+16), u32(data, o+20))
        secs.append((name, vaddr, vsize, rawptr, rawsize))
    return secs, cli_rva, cli_sz

def rva2off(secs, rva):
    for name, va, vs, rp, rs in secs:
        if va <= rva < va + max(vs, rs):
            return rp + (rva - va)
    raise ValueError(f"rva {rva:#x} 不在任何节内")

def parse(data):
    secs, cli_rva, _ = pe_sections(data)
    cli = rva2off(secs, cli_rva)
    md_rva, md_sz = u32(data, cli + 8), u32(data, cli + 12)
    md = rva2off(secs, md_rva)
    assert data[md:md+4] == b"BSJB", "bad metadata signature"
    ver_len = u32(data, md + 12)
    p = md + 16 + ver_len
    p += 2 + 2           # Flags + Streams
    nstream = u16(data, md + 16 + ver_len + 2)
    streams = {}
    for _ in range(nstream):
        off, size = u32(data, p), u32(data, p+4)
        p += 8
        e = data.index(b"\0", p)
        name = data[p:e].decode("latin1")
        p = e + 1
        p = (p + 3) & ~3
        streams[name] = (md + off, size)
    return secs, streams

def comp_uint(b, o):
    """ECMA-335 compressed unsigned integer"""
    x = b[o]
    if x & 0x80 == 0:
        return x, 1
    if x & 0xC0 == 0x80:
        return ((x & 0x3F) << 8) | b[o+1], 2
    return ((x & 0x1F) << 24) | (b[o+1] << 16) | (b[o+2] << 8) | b[o+3], 4

def us_strings(data, start, size):
    """遍历 #US，返回 [(offset_in_stream, 原字节数, 文本)]"""
    out = []
    p = start + 1                     # 跳过首字节 0
    end = start + size
    while p < end:
        n, w = comp_uint(data, p)
        if n == 0:
            p += w
            continue
        blob = data[p + w: p + w + n]
        if len(blob) < n:
            break
        body = blob[:-1]          # 去掉 flag 字节
        try:
            txt = body.decode("utf-16-le")
        except UnicodeDecodeError:
            txt = body.decode("utf-16-le", "replace")
        out.append((p - start, n, txt))
        p += w + n
    return out

if __name__ == "__main__":
    path = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else
                        r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/alphak_Data/Managed/Assembly-CSharp.dll")
    data = path.read_bytes()
    secs, streams = parse(data)
    print("节:", [(s[0], hex(s[1])) for s in secs])
    print("流:", {k: (hex(v[0]), v[1]) for k, v in streams.items()})
    off, sz = streams["#US"]
    ss = us_strings(data, off, sz)
    print(f"#US 流 {sz} 字节，字符串 {len(ss)} 条")
    jp = [s for s in ss if any("\u3040" <= c <= "\u30ff" or "\u4e00" <= c <= "\u9fff" for c in s[2])]
    print(f"含日文字符 {len(jp)} 条")
    lens = sorted({len(s[2]) for s in jp})
    print("字数分布:", lens[:20], "..." if len(lens) > 20 else "")
    for s in jp[:40]:
        print(f"   off={s[0]:6d} n={s[1]:3d} len={len(s[2]):2d}  {s[2]!r}")
