"""反汇编指定方法，把 call token 解析成方法名，判断 ldstr 是否被用于字符串比较。"""
import dnfile, pathlib, struct, sys, json

DLL = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/alphak_Data/Managed/Assembly-CSharp.dll.orig")
pe = dnfile.dnPE(str(DLL))
md = pe.net.mdtables

sys.path.insert(0, ".")
from dll_patch import streams_of, read_us as _read_us
data_bytes = DLL.read_bytes()
_secs, _streams = streams_of(data_bytes)
US = {o: t for o, n, t in _read_us(data_bytes, *_streams["#US"])}

# ---------- 成员名解析 ----------
def _owner(row):
    """取 MemberRef / Field 的所属类型名。"""
    for attr in ("Class", "Type", "Parent"):
        try:
            c = getattr(row, attr, None)
            if c is None:
                continue
            r2 = getattr(c, "row", None)
            if r2 is not None:
                for nm in ("TypeName", "Name"):
                    v = getattr(r2, nm, None)
                    if v:
                        return str(v)
                # TypeRef 的 Name 在嵌套里
                tn = getattr(r2, "TypeNamespace", None)
                if tn:
                    return str(tn)
            s = str(getattr(c, "type", "") or "")
            if s:
                return s
        except Exception:
            continue
    return ""


def resolve(tok):
    kind = tok >> 24
    rid = tok & 0x00FFFFFF
    try:
        if kind == 0x0A:      # MemberRef
            r = md.MemberRef.rows[rid-1]
            return f"[mr] {_owner(r)}::{r.Name}"
        if kind == 0x06:      # MethodDef
            r = md.MethodDef.rows[rid-1]
            return f"[md] {r.Name}"
        if kind == 0x04:      # Field
            r = md.Field.rows[rid-1]
            return f"[fld] {_owner(r)}::{r.Name}"
        if kind == 0x2B:      # MethodSpec
            return f"[ms] rid={rid}"
        if kind == 0x01:      # TypeRef
            r = md.TypeRef.rows[rid-1]
            return f"[tr] {r.TypeNamespace}.{r.TypeName}"
        if kind == 0x02:      # TypeDef
            r = md.TypeDef.rows[rid-1]
            return f"[td] {r.TypeName}"
    except Exception as e:
        return f"?{tok:08X}({e})"
    return f"?{tok:08X}"

# ---------- 方法体 ----------
def get_body(rva):
    if rva == 0:
        return None
    hdr = pe.get_data(rva, 1)[0]
    if (hdr & 3) == 2:
        return rva + 1, hdr >> 2
    if (hdr & 3) == 3:
        d = pe.get_data(rva, 12)
        hsize = (struct.unpack("<H", d[0:2])[0] >> 12) * 4
        csize = struct.unpack("<I", d[4:8])[0]
        return rva + hsize, csize
    return None

# 操作码长度表（需要跳过操作数，才能正确对齐）
# 只实现常见的单字节 opcode 长度 + 双字节 0xFE 前缀
ONE = {
    0x00: 0, 0x01: 0, 0x02: 0, 0x03: 0, 0x04: 0, 0x05: 0, 0x06: 0,
    0x07: 0, 0x08: 0, 0x09: 0, 0x0A: 0, 0x0B: 0, 0x0C: 0, 0x0D: 0,
    0x0E: 1, 0x0F: 1, 0x10: 1, 0x11: 1, 0x12: 1, 0x13: 1,
    0x14: 0, 0x15: 0, 0x16: 0, 0x17: 0, 0x18: 0, 0x19: 0, 0x1A: 0, 0x1B: 0,
    0x1C: 0, 0x1D: 0, 0x1E: 0, 0x1F: 1,
    0x20: 4, 0x21: 8, 0x22: 4, 0x23: 8,
    0x25: 0, 0x26: 0, 0x27: 4, 0x28: 4, 0x29: 4, 0x2A: 0, 0x2B: 1,
    0x2C: 1, 0x2D: 1, 0x2E: 1, 0x2F: 1,
    0x30: 1, 0x31: 1, 0x32: 1, 0x33: 1, 0x34: 1, 0x35: 1, 0x36: 1, 0x37: 1,
    0x38: 4, 0x39: 4, 0x3A: 4, 0x3B: 4, 0x3C: 4, 0x3D: 4, 0x3E: 4, 0x3F: 4,
    0x40: 4, 0x41: 4, 0x42: 4, 0x43: 4, 0x44: 4,
    0x45: 4,
    0x46: 0, 0x47: 0, 0x48: 0, 0x49: 0, 0x4A: 0, 0x4B: 0,
    0x4C: 0, 0x4D: 0, 0x4E: 0, 0x4F: 0, 0x50: 0, 0x51: 0, 0x52: 0, 0x53: 0,
    0x54: 0, 0x55: 0, 0x56: 0, 0x57: 0, 0x58: 0, 0x59: 0, 0x5A: 0, 0x5B: 0,
    0x5C: 0, 0x5D: 0, 0x5E: 0, 0x5F: 0, 0x60: 0, 0x61: 0, 0x62: 0, 0x63: 0,
    0x64: 0, 0x65: 0, 0x66: 0, 0x67: 0, 0x68: 0, 0x69: 0, 0x6A: 0, 0x6B: 0,
    0x6C: 0, 0x6D: 0, 0x6E: 0, 0x6F: 4,
    0x70: 4, 0x71: 4, 0x72: 4, 0x73: 4, 0x74: 4, 0x75: 4,
    0x76: 0, 0x77: 0, 0x78: 0, 0x79: 4, 0x7A: 0,
    0x7B: 4, 0x7C: 4, 0x7D: 4, 0x7E: 4, 0x7F: 4,
    0x80: 4, 0x81: 4, 0x82: 0, 0x83: 0, 0x84: 0, 0x85: 0, 0x86: 0, 0x87: 0,
    0x88: 0, 0x89: 0, 0x8A: 0, 0x8B: 0, 0x8C: 4, 0x8D: 4, 0x8E: 0, 0x8F: 4,
    0x90: 0, 0x91: 0, 0x92: 0, 0x93: 0, 0x94: 0, 0x95: 0, 0x96: 0, 0x97: 0,
    0x98: 0, 0x99: 0, 0x9A: 0, 0x9B: 0, 0x9C: 0, 0x9D: 0, 0x9E: 0, 0x9F: 0,
    0xA0: 0, 0xA1: 0, 0xA2: 0, 0xA3: 4, 0xA4: 4, 0xA5: 4, 0xA6: 0, 0xA7: 0,
    0xA8: 0, 0xA9: 0, 0xAA: 0, 0xAB: 0, 0xAC: 0, 0xAD: 0, 0xAE: 0, 0xAF: 0,
    0xB0: 0, 0xB1: 0, 0xB2: 0, 0xB3: 0, 0xB4: 0, 0xB5: 0, 0xB6: 0, 0xB7: 0,
    0xB8: 0, 0xB9: 0, 0xBA: 0, 0xBB: 0, 0xBC: 0, 0xBD: 0, 0xBE: 0, 0xBF: 0,
    0xC0: 0, 0xC1: 0, 0xC2: 4, 0xC3: 0, 0xC4: 0, 0xC5: 0, 0xC6: 4, 0xC7: 4,
    0xC8: 4, 0xC9: 4, 0xCA: 4, 0xCB: 4, 0xCC: 4, 0xCD: 4, 0xCE: 4, 0xCF: 4,
    0xD0: 4, 0xD1: 4, 0xD2: 4, 0xD3: 4, 0xD4: 4, 0xD5: 4, 0xD6: 4, 0xD7: 4,
    0xD8: 4, 0xD9: 4, 0xDA: 4, 0xDB: 4, 0xDC: 4, 0xDD: 4, 0xDE: 1, 0xDF: 4,
    0xE0: 0,
    0xFE: -1,
}
NAMES = {
    0x00:"nop",0x01:"break",0x02:"ldarg.0",0x03:"ldarg.1",0x04:"ldarg.2",0x05:"ldarg.3",
    0x06:"ldloc.0",0x07:"ldloc.1",0x08:"ldloc.2",0x09:"ldloc.3",
    0x0A:"stloc.0",0x0B:"stloc.1",0x0C:"stloc.2",0x0D:"stloc.3",
    0x0E:"ldarg.s",0x0F:"ldarga.s",0x10:"starg.s",0x11:"ldloc.s",0x12:"ldloca.s",0x13:"stloc.s",
    0x14:"ldnull",0x15:"ldc.i4.m1",0x16:"ldc.i4.0",0x17:"ldc.i4.1",0x18:"ldc.i4.2",
    0x19:"ldc.i4.3",0x1A:"ldc.i4.4",0x1B:"ldc.i4.5",0x1C:"ldc.i4.6",0x1D:"ldc.i4.7",0x1E:"ldc.i4.8",
    0x1F:"ldc.i4.s",0x20:"ldc.i4",0x21:"ldc.i8",0x22:"ldc.r4",0x23:"ldc.r8",
    0x25:"dup",0x26:"pop",0x27:"jmp",0x28:"call",0x29:"calli",0x2A:"ret",
    0x2B:"br.s",0x2C:"brfalse.s",0x2D:"brtrue.s",0x2E:"beq.s",0x2F:"bge.s",0x30:"bgt.s",
    0x31:"ble.s",0x32:"blt.s",0x33:"bne.un.s",0x34:"bge.un.s",0x35:"bgt.un.s",
    0x36:"ble.un.s",0x37:"blt.un.s",0x38:"br",0x39:"brfalse",0x3A:"brtrue",
    0x3B:"beq",0x3C:"bge",0x3D:"bgt",0x3E:"ble",0x3F:"blt",0x40:"bne.un",
    0x41:"bge.un",0x42:"bgt.un",0x43:"ble.un",0x44:"blt.un",0x45:"switch",
    0x46:"ldind.i1",0x47:"ldind.u1",0x48:"ldind.i2",0x49:"ldind.u2",0x4A:"ldind.i4",
    0x4B:"ldind.u4",0x4C:"ldind.i8",0x4D:"ldind.i",0x4E:"ldind.r4",0x4F:"ldind.r8",0x50:"ldind.ref",
    0x51:"stind.ref",0x52:"stind.i1",0x53:"stind.i2",0x54:"stind.i4",0x55:"stind.i8",
    0x56:"stind.r4",0x57:"stind.r8",0x58:"add",0x59:"sub",0x5A:"mul",0x5B:"div",
    0x5C:"div.un",0x5D:"rem",0x5E:"rem.un",0x5F:"and",0x60:"or",0x61:"xor",
    0x62:"shl",0x63:"shr",0x64:"shr.un",0x65:"neg",0x66:"not",
    0x67:"conv.i1",0x68:"conv.i2",0x69:"conv.i4",0x6A:"conv.i8",0x6B:"conv.r4",
    0x6C:"conv.r8",0x6D:"conv.u4",0x6E:"conv.u8",0x6F:"callvirt",
    0x70:"cpobj",0x71:"ldobj",0x72:"ldstr",0x73:"newobj",0x74:"castclass",0x75:"isinst",
    0x76:"conv.r.un",0x79:"unbox",0x7A:"throw",0x7B:"ldfld",0x7C:"ldflda",0x7D:"stfld",
    0x7E:"ldsfld",0x7F:"ldsflda",0x80:"stsfld",0x81:"stobj",
    0x8C:"box",0x8D:"newarr",0x8E:"ldlen",0x8F:"ldelema",
    0x90:"ldelem.i1",0x91:"ldelem.u1",0x92:"ldelem.i2",0x93:"ldelem.u2",
    0x94:"ldelem.i4",0x95:"ldelem.u4",0x96:"ldelem.i8",0x97:"ldelem.i",
    0x98:"ldelem.r4",0x99:"ldelem.r8",0x9A:"ldelem.ref",
    0x9B:"stelem.i",0x9C:"stelem.i1",0x9D:"stelem.i2",0x9E:"stelem.i4",
    0x9F:"stelem.i8",0xA0:"stelem.r4",0xA1:"stelem.r8",0xA2:"stelem.ref",
    0xA3:"ldelem",0xA4:"stelem",0xA5:"unbox.any",
    0xD0:"ldtoken",0xD1:"conv.u2",0xD2:"conv.u1",0xD3:"conv.i",
    0xDC:"endfinally",0xDD:"leave",0xDE:"leave.s",0xDF:"stind.i",0xE0:"conv.u",
}
# 带 token 操作数的指令
TOKEN_OPS = (0x28, 0x6F, 0x72, 0x73, 0x74, 0x75, 0x7B, 0x7C, 0x7D, 0x7E, 0x7F, 0x80,
             0x8C, 0x8F, 0xA3, 0xA5, 0xD0, 0xDD)

def disasm(code, limit=400):
    out = []
    i = 0
    while i < len(code):
        op = code[i]
        if op == 0xFE:
            if i + 1 >= len(code): break
            op2 = code[i+1]
            i += 2
            # 双字节 opcode 长度
            ln = 4 if op2 in (0x06, 0x07, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E,
                              0x12, 0x15, 0x16, 0x1C) else 0
            out.append((i, f"fe{op2:02X}", None))
            i += ln
            continue
        ln = ONE.get(op)
        if ln is None:
            out.append((i, f"?{op:02X}", None))
            i += 1
            continue
        if op == 0x45:      # switch
            if i + 4 >= len(code): break
            n = struct.unpack("<I", code[i+1:i+5])[0]
            i += 5 + 4*n
            out.append((i, "switch", None))
            continue
        text = NAMES.get(op, f"op{op:02X}")
        arg = None
        if op == 0x1F and i + 2 <= len(code):            # ldc.i4.s <int8>
            text = f"ldc.i4.s {struct.unpack('<b', code[i+1:i+2])[0]}"
        elif op in (0x0E, 0x0F, 0x10, 0x11, 0x12, 0x13) and i + 2 <= len(code):
            text = f"{text} {code[i+1]}"                  # *arg.s / *loc.s <uint8>
        elif op in (0x2B, 0x2C, 0x2D, 0x2E, 0x2F, 0x30, 0x31, 0x32, 0x33,
                    0x34, 0x35, 0x36, 0x37) and i + 2 <= len(code):
            rel = struct.unpack("<b", code[i+1:i+2])[0]
            text = f"{text} IL_{i+2+rel:04X}"             # 短跳转
        elif ln == 4 and i + 5 <= len(code):
            raw4 = struct.unpack("<I", code[i+1:i+5])[0]
            sarg = struct.unpack("<i", code[i+1:i+5])[0]
            arg = raw4
            if op in TOKEN_OPS:
                text = f"{text} {resolve(raw4)}"
                if op == 0x72:
                    text = f"ldstr {US.get(raw4 & 0xFFFFFF, '?')!r}"
            elif op == 0x20:
                text = f"ldc.i4 {sarg}"
            elif op == 0x1F:
                text = f"ldc.i4.s {struct.unpack('<b', code[i+1:i+2])[0]}"
            elif op in (0x38, 0x39, 0x3A, 0x3B, 0x3C, 0x3D, 0x3E, 0x3F, 0x40,
                        0x41, 0x42, 0x43, 0x44):
                text = f"{text} IL_{i+5+sarg:04X}"
            elif ln == 4:
                text = f"{text} {raw4:#x}"
        out.append((i, text, arg))
        i += 1 + ln
        if len(out) > limit: break
    return out

def find_method(name_sub):
    for i, m in enumerate(md.MethodDef.rows):
        if name_sub in str(m.Name or ""):
            return i+1, str(m.Name), m.Rva
    return None

if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "cock_wrt"
    r = find_method(target)
    if not r:
        print("未找到"); sys.exit(1)
    rid, name, rva = r
    print(f"=== {name} (rid={rid}, rva=0x{rva:X}) ===")
    body = get_body(rva)
    if not body:
        print("无方法体"); sys.exit(1)
    coff, clen = body
    code = pe.get_data(coff, clen)
    print(f"代码 {clen} 字节")
    for off, txt, arg in disasm(code):
        print(f"  {off:04X}: {txt}")
