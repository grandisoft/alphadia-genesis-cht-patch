# -*- coding: utf-8 -*-
"""修正 %J('xxxxxx') 的绝对偏移跳转。

发现：mstr 文本里的 %J('hhhhhh') 是【绝对字节偏移】跳转，
     值为 文件内偏移 + B（B 为每个文件自己的基准，多为 0xC4B）。
译文中句子普遍变短 => 后面所有位置前移 => 跳转目标全部错位，
商店菜单正是用 %J 跳过去的，跳歪之后菜单脚本不执行 => 黑屏。

做法：
  1. 以原版文本为基准，按"段"（\\x00 分隔）建立 旧位置 -> 新位置 的分段线性映射；
  2. 每条 %J 目标 p = v - B，映射成 p' ，新值 v' = p' + B（仍是 6 位十六进制，长度不变）；
  3. 逐条替换，位置不变形。

用法：python fix_jumps.py <输入 assets> <输出目录>
默认输入 patch_out/resources.assets（全汉化，商店也是中文）
"""
import pathlib
import re
import shutil
import sys

import UnityPy

WORK = pathlib.Path(__file__).resolve().parent
ORIG = WORK / "orig" / "resources.assets"
SRC = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else WORK / "patch_out" / "resources.assets"
OUTDIR = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else WORK / "patch_out_jump"

PAT = re.compile(rb"%J\('([0-9a-fA-F]{6})\)")


def scripts(path):
    env = UnityPy.load(str(path))
    out = {}
    for o in env.objects:
        if getattr(o.type, "name", "") != "TextAsset":
            continue
        try:
            d = o.read()
        except Exception:
            continue
        s = d.m_Script
        out[d.m_Name] = s.encode("utf-8", "surrogateescape") if isinstance(s, str) else bytes(s)
    return out


def starts_of(b):
    """每个段（以 \\x00 分隔）的起始偏移，以及各段长度"""
    st, pos = [], 0
    for s in b.split(b"\x00"):
        st.append(pos)
        pos += len(s) + 1
    return st


def derive_base(b, targets):
    """求基准 B：让所有 target-B 都落在段首。

    实测该引擎的文本脚本在内存里带一个 3147 (0xC4B) 字节的头部，
    因此 %J 的值 = 文件内偏移 + 3147。小文件（如 mstr_000，长度正好
    3147）基准为 0。多解时优先 3147 / 0，其余取最小非负可行值。
    """
    st = starts_of(b)
    sset = set(st)
    cand = {}
    for t in targets:
        for s in st:
            cand[t - s] = cand.get(t - s, 0) + 1

    def feasible(B):
        return all(0 <= t - B < len(b) and (t - B) in sset for t in targets)

    for pref in (3147, 0):
        if pref in cand and cand[pref] == len(targets) and feasible(pref):
            return pref
    ok = sorted(B for B, c in cand.items() if c == len(targets) and B >= 0 and feasible(B))
    if ok:
        return ok[0]
    for B, c in sorted(cand.items(), key=lambda kv: -kv[1]):
        if c >= max(1, int(len(targets) * 0.8)) and all(0 <= t - B < len(b) for t in targets):
            return B
    return None


def main():
    ao = scripts(ORIG)
    an = scripts(SRC)

    if OUTDIR.exists():
        shutil.rmtree(OUTDIR)
    OUTDIR.mkdir(parents=True)

    plan = {}   # name -> (list of new values)
    for nm in sorted(ao):
        if not nm.startswith("mstr_"):
            continue
        ob, nb = ao[nm], an.get(nm)
        if nb is None:
            continue
        to = [int(m.group(1), 16) for m in PAT.finditer(ob)]
        tn = [int(m.group(1), 16) for m in PAT.finditer(nb)]
        if not to:
            continue
        if len(to) != len(tn):
            print(f"  !! {nm}: J 数量不一致 原 {len(to)} 新 {len(tn)}，跳过")
            continue
        B = derive_base(ob, to)
        if B is None:
            print(f"  !! {nm}: 推不出基准，跳过")
            continue
        ost, nst = starts_of(ob), starts_of(nb)
        if len(ost) != len(nst):
            print(f"  !! {nm}: 段数不一致，跳过")
            continue

        vals = []
        okall = True
        for v in tn:
            p = v - B
            if not (0 <= p < len(ob)):
                okall = False
                vals.append(v)
                continue
            # 定位 p 落在原版哪一段
            i = 0
            for k in range(len(ost)):
                if ost[k] <= p:
                    i = k
                else:
                    break
            d = p - ost[i]
            if d >= (ost[i + 1] - ost[i] - 1 if i + 1 < len(ost) else len(ob) - ost[i]):
                okall = False
                vals.append(v)
                continue
            np_ = nst[i] + d
            vals.append(np_ + B)
        plan[nm] = (B, to, tn, vals)
        chg = sum(1 for a, b in zip(tn, vals) if a != b)
        print(f"  {nm}: 基准 0x{B:X}  J={len(tn)}  需改 {chg} 个   文件 {len(ob)}->{len(nb)}")
        if not okall:
            print(f"     (有目标无法定位，已保持原值)")

    if not plan:
        raise SystemExit("没有需要修正的跳转")

    env = UnityPy.load(str(SRC))
    done = 0
    for o in env.objects:
        if getattr(o.type, "name", "") != "TextAsset":
            continue
        d = o.read()
        nm = getattr(d, "m_Name", "")
        if nm not in plan:
            continue
        B, to, tn, vals = plan[nm]
        s = d.m_Script
        cur = s.encode("utf-8", "surrogateescape") if isinstance(s, str) else bytes(s)

        it = iter(vals)

        def rep(m):
            v = next(it)
            return b"%J('" + ("%06x" % v).encode() + b")"

        new = PAT.sub(rep, cur)
        if len(new) != len(cur):
            print(f"  !! {nm}: 长度变化，放弃")
            continue
        d.m_Script = new.decode("utf-8", "surrogateescape")
        d.save()
        done += 1

    data = env.file.save()
    (OUTDIR / "resources.assets").write_bytes(data)
    shutil.copy(SRC.parent / "resources.assets.resS", OUTDIR / "resources.assets.resS")
    print(f"\n写出 {OUTDIR} ({len(data)} 字节)，修正 {done} 个文件")


if __name__ == "__main__":
    main()
