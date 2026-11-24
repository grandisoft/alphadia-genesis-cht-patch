"""导出待翻译清单：每条 = 索引 + 日文正文（去掉控制指令，仅保留可译部分）"""
import pathlib, json, re
WORK = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/_cn_patch")

dlg = json.loads((WORK/"dialogue.json").read_text(encoding="utf-8"))
CTRL_TOKEN = re.compile(r"(%[A-Za-z0-9]+\([^)]*\)%|%[A-Za-z0-9]+%|\\[KKEhH])")

def translatable_part(text):
    """返回纯文本部分（保留控制指令位置用占位）"""
    return "".join(t for is_ctrl,t in [(bool(m.group().startswith('%') or m.group().startswith('\\')), m.group()) for m in CTRL_TOKEN.finditer(text)] if False)

def clean_for_translate(text):
    # remove control tokens entirely, keep the Japanese body
    s = CTRL_TOKEN.sub("", text)
    s = s.replace("\u3000"," ").strip()
    return s

uniq = {}
order = []
for r in dlg:
    body = clean_for_translate(r["text"])
    if not re.search(r"[\u3041-\u30ff\u4e00-\u9fff]", body): continue
    key = body
    if key not in uniq:
        uniq[key] = {"body": body, "offsets": [], "orig": r["text"]}
        order.append(key)
    uniq[key]["offsets"].append(r["offset"])

print("unique translatable bodies:", len(uniq))
out = [{"id": i, "jp": k, "offsets": uniq[k]["offsets"]} for i,k in enumerate(order)]
(WORK/"translate_list.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

# also write a plain text numbered list in chunks of 200 for translation
CHUNK = 200
for ci in range(0, len(out), CHUNK):
    chunk = out[ci:ci+CHUNK]
    lines = [f"{e['id']}\t{e['jp']}" for e in chunk]
    (WORK/f"jp_batch_{ci//CHUNK:03d}.txt").write_text("\n".join(lines), encoding="utf-8")
print("batches:", (len(out)+CHUNK-1)//CHUNK)
