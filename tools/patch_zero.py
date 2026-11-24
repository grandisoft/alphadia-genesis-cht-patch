"""
零布局重写器 (zero-layout rewriter)

目的：以【原版 resources.assets 的字节】为基底，只替换发生变化的对象数据，
      让 9166 个对象中 9163 个的 byte_start 与原版逐字节相同，
      彻底排除"UnityPy 重排布局"这个变量。

做法：
  1. 变短的对象（33 个 mstr）：原地写新字节 + 补 0 到原 byte_size，
     byte_size 不变 → 后续对象偏移完全不动。
  2. 变长的对象（sjis + 2 个 Font）：数据追加到文件末尾，
     只改 objects 表里这 3 条记录的 byte_start / byte_size，
     原位置留下的旧数据成为无人引用的空洞（不影响加载）。

objects 表定位（已实测验证）：
  - 起点 0x4F8，步长 20 字节，小端
  - 每条：path_id(i64) + byte_start(u32) + byte_size(u32) + type_id(i32)
  - 0x4F8 - 4 = 0x4F4 处是 objectCount(u32)，实测 = 9166
"""

import sys
import pathlib
import shutil
import struct

sys.path.insert(0, ".")
import UnityPy

WORK = pathlib.Path(__file__).resolve().parent
ORIG = WORK / "orig" / "resources.assets"
NEW = WORK / "patch_out" / "resources.assets"
OUT = WORK / "patch_zero"

# 可选：python patch_zero.py <新的 assets 路径> <输出目录>
if len(sys.argv) > 1:
    NEW = pathlib.Path(sys.argv[1])
if len(sys.argv) > 2:
    OUT = pathlib.Path(sys.argv[2])

TBL = 0x4F8          # objects 表起点
CNT = 0x4F4          # objectCount 位置
REC = 20             # 每条记录长度


def main():
    for p in (ORIG, NEW):
        if not p.exists():
            raise SystemExit(f"缺少输入：{p}")

    raw = bytearray(ORIG.read_bytes())
    orig_len = len(raw)

    eo = UnityPy.load(str(ORIG))
    en = UnityPy.load(str(NEW))

    n = len(eo.file.objects)
    cnt = struct.unpack("<I", raw[CNT:CNT + 4])[0]
    if cnt != n:
        raise SystemExit(f"objects 表位置校验失败：表头 {cnt} != 实际 {n}")

    # 表内 byte_start 是相对 data_offset 的偏移，且表内顺序 != 偏移排序，
    # 所以直接按表内 path_id 反查对象，逐条校验两者一致。
    data_off = struct.unpack(">I", raw[12:16])[0]
    order = []
    for k in range(n):
        off = TBL + k * REC
        pid = struct.unpack("<q", raw[off:off + 8])[0]
        rel, sz = struct.unpack("<II", raw[off + 8:off + 16])
        o = eo.file.objects.get(pid)
        if o is None:
            raise SystemExit(f"objects 表第 {k} 条 path_id={pid} 在 UnityPy 侧不存在")
        if rel + data_off != int(o.byte_start) or sz != int(o.byte_size):
            raise SystemExit(
                f"objects 表第 {k} 条不匹配：表({rel}+{data_off}={rel + data_off}, {sz}) "
                f"vs 对象({int(o.byte_start)}, {int(o.byte_size)})")
        order.append((int(o.byte_start), pid, sz, int(o.type_id)))

    newd = {pid: bytes(o.get_raw_data()) for pid, o in en.file.objects.items()}
    # patch_out 里每个对象的目标 byte_size（已按 Unity 规则对齐）
    newz = {pid: int(o.byte_size) for pid, o in en.file.objects.items()}

    moved, inplace = [], 0
    for k, (bs, pid, sz, tid) in enumerate(order):
        nd = newd.get(pid)
        if nd is None:
            continue
        if len(nd) <= sz:
            # 原地写：byte_start 不动，byte_size 改成新长度。
            # 原位置多出来的尾部清 0（成为对象外的空隙，谁都不会读）。
            raw[bs:bs + len(nd)] = nd
            if len(nd) < sz:
                raw[bs + len(nd):bs + sz] = bytes(sz - len(nd))
            # 同步 objects 表里的 byte_size，避免引擎读完对象后仍有剩余字节
            off = TBL + k * REC
            tgt = newz.get(pid, len(nd))
            raw[off + 12:off + 16] = tgt.to_bytes(4, "little")
            inplace += 1
        else:
            moved.append((k, bs, pid, sz, nd))

    print(f"原地写 {inplace} 个   搬家 {len(moved)} 个")
    for k, bs, pid, sz, nd in moved:
        print(f"   pid={pid:<6d} {sz:>8} -> {len(nd):>8}  原位置 @{bs}")

    data = bytearray(raw)
    for k, bs, pid, sz, nd in moved:
        while len(data) % 8:
            data.append(0)
        start = len(data)
        data.extend(nd)
        off = TBL + k * REC
        data[off + 8:off + 12] = (start - data_off).to_bytes(4, "little")
        data[off + 12:off + 16] = len(nd).to_bytes(4, "little")

    # file_size 按增量同步（header 是大端）
    old_fs = int.from_bytes(data[4:8], "big")
    data[4:8] = (old_fs + (len(data) - orig_len)).to_bytes(4, "big")

    OUT.mkdir(exist_ok=True)
    (OUT / "resources.assets").write_bytes(bytes(data))
    shutil.copy(NEW.parent / "resources.assets.resS", OUT / "resources.assets.resS")
    dll = WORK / "patch_out" / "Assembly-CSharp.dll"
    if dll.exists():
        shutil.copy(dll, OUT / "Assembly-CSharp.dll")

    print(f"\n写出 {len(data)} 字节（原 {orig_len}，+{len(data) - orig_len}）")


if __name__ == "__main__":
    main()
