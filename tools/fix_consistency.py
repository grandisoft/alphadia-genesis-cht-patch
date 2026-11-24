"""术语/人名一致性修复：按日文原文位置确定性对齐，产出 trans_all.json"""
import json, pathlib, re, collections
import opencc

WORK = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/_cn_patch")
tl = {e["id"]: e for e in json.loads((WORK/"translate_list.json").read_text(encoding="utf-8"))}

cc = opencc.OpenCC("s2twp")
merged = {}
for p in sorted(WORK.glob("trans_*.json")):
    for k, v in json.loads(p.read_text(encoding="utf-8")).items():
        merged[int(k)] = cc.convert(v)

JP_NAME = re.compile(r"コロネ|コルネ")
CN_NAME = re.compile(r"科爾妮|珂蘿妮|珂露妮|可蘿涅|可爾涅|哥爾涅|可露妮|科露妮")
MAP = {"コロネ": "珂蘿妮", "コルネ": "科爾妮"}

log = collections.Counter()
changes = []

# 1) コルネ / コロネ 位置对齐
for i, cn in list(merged.items()):
    jp = tl.get(i, {}).get("jp", "")
    jn = JP_NAME.findall(jp)
    if not jn:
        continue
    cm = list(CN_NAME.finditer(cn))
    if len(cm) == len(jn):
        out, last = [], 0
        for m, want in zip(cm, jn):
            out.append(cn[last:m.start()]); out.append(MAP[want]); last = m.end()
        out.append(cn[last:])
        new = "".join(out)
        if new != cn:
            changes.append(("name-pos", i, cn, new))
            merged[i] = new
            log["name-positional"] += 1
    else:
        # 数量不符：单名场景整体替换
        uniq = set(jn)
        if len(uniq) == 1:
            want = MAP[uniq.pop()]
            new = CN_NAME.sub(want, cn)
            if new != cn:
                changes.append(("name-uni", i, cn, new))
                merged[i] = new
                log["name-uniform"] += 1
        else:
            log["name-skip-ambiguous"] += 1

# 2) 全局专名/道具名统一
GLOBAL = [
    ("加爾薩拜因", "加爾扎拜因"), ("可露妮", "科爾妮"), ("科露妮", "科爾妮"),
    ("西格", "希加"), ("史佩蘭薩", "斯佩蘭薩"), ("奧爾塔", "梟塔"),
    ("奧爾塔瓦", "梟塔"), ("烏爾特", "沃爾特"),
    ("能量體", "能源體"), ("能源体", "能源體"), ("能量体", "能源體"),
]
for i, cn in list(merged.items()):
    new = cn
    for a, b in GLOBAL:
        new = new.replace(a, b)
    if new != cn:
        changes.append(("global", i, cn, new))
        merged[i] = new
        log["global-term"] += 1

# 3) マキナ 系列统一为 瑪基納
for i, cn in list(merged.items()):
    jp = tl.get(i, {}).get("jp", "")
    if "マキナ" in jp and ("機械" in cn or "機甲" in cn):
        new = cn.replace("機械", "瑪基納").replace("機甲", "瑪基納")
        changes.append(("makina", i, cn, new))
        merged[i] = new
        log["makina"] += 1

# 4) 残留片假名道具名
ITEM = [("オコッテルンＧ", "怒怒丸Ｇ"), ("オコッテルン", "怒怒丸")]
for i, cn in list(merged.items()):
    new = cn
    for a, b in ITEM:
        new = new.replace(a, b)
    if new != cn:
        changes.append(("item", i, cn, new)); merged[i] = new; log["item"] += 1

(WORK/"trans_all.json").write_text(
    json.dumps({str(k): v for k, v in sorted(merged.items())}, ensure_ascii=False, indent=0),
    encoding="utf-8")

print("总条数:", len(merged))
print("修复统计:", dict(log))
print("--- 前 25 条改动 ---")
for kind, i, a, b in changes[:25]:
    print(f"[{kind}] #{i}\n  旧: {a}\n  新: {b}")
