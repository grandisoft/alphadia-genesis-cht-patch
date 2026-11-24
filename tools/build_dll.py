"""合并 dll_map_*.json 并改写 Assembly-CSharp.dll"""
import json, pathlib, sys
sys.path.insert(0, ".")
from dll_patch import patch, streams_of, read_us

WORK = pathlib.Path(__file__).parent
# 必须读【原版】备份：游戏目录里的 Assembly-CSharp.dll 可能已装过汉化补丁，
# 拿它当输入会让日文 key 全部落空（changed=0），修正也就永远不会生效。
SRC = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/alphak_Data/Managed/Assembly-CSharp.dll.orig")
DST = WORK / "patch_out" / "Assembly-CSharp.dll"

def main():
    if not SRC.exists():
        raise SystemExit(f"缺少原版 DLL 备份：{SRC}")
    m = {}
    for f in sorted(WORK.glob("dll_map_*.json")):
        if f.name == "dll_map_test.json":      # 早期验证用的小样本，不参与正式构建
            continue
        part = json.loads(f.read_text(encoding="utf-8"))
        # `_` 开头的键是文件内注释（如 _comment），不是待翻译文本
        part = {k: v for k, v in part.items() if not k.startswith("_")}
        m.update(part)
        print(f"  {f.name}: {len(part)}")
    print("合并映射:", len(m))

    # 长度约束：译文不得长于原文（#US 堆几乎用满）
    bad = [(k, v) for k, v in m.items() if len(v) > len(k)]
    if bad:
        print("!! 超长条目，将被跳过:", bad[:10])
        for k, _ in bad:
            m.pop(k)

    st = patch(SRC, DST, m)
    print("结果:", st)
    if st["us_new"] > st["us_old"]:
        raise SystemExit("新 #US 堆超限")

    # 复核
    d = DST.read_bytes()
    secs, s2 = streams_of(d)
    ss = read_us(d, *s2["#US"])
    have = {t for o, n, t in ss}
    ok = sum(1 for v in m.values() if v in have)
    print(f"改写后字符串 {len(ss)} 条，译文命中 {ok}/{len(m)}")
    print("文件大小:", SRC.stat().st_size, "->", DST.stat().st_size)

if __name__ == "__main__":
    main()
