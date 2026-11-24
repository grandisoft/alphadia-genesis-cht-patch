"""
生成汉化补丁（v2 正确流程）

关键修正：
  * 文本不再按「原文件绝对偏移」做字节级替换，而是定位到所属 TextAsset，
    在其 m_Script 内做等长替换，由 UnityPy 统一序列化，避免布局重排导致覆盖错位。
  * 每个 NUL 分隔段的【前缀】(首个日文字符之前，含 %N% %l% %C% 等控制指令)
    与【后缀】(末个日文字符之后，含 \\K 换行指令) 原样保留，只替换中间正文。
  * 段内成对颜色指令 %C7%…%C5% 按译文「」引号位置重新包裹。
"""
import pathlib, json, re, shutil, copy, bisect
from collections import defaultdict
import UnityPy
from patch_engine import load_tables, encode_text
from font_patcher import rebuild_all, write_atlas

# 注意：必须读【原版】备份。游戏目录里的 resources.assets 可能已装过旧补丁，
# 用它当输入会把「已汉化」当「原版」，导致文本偏移失配、图集二次污染。
BASE = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/_cn_patch/orig")
WORK = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/_cn_patch")
OUT = WORK/"patch_out"
SRC = BASE/"resources.assets"

# 与 prepare_translation.py 完全一致的指令正则（用于生成 body 键，不可更改）
CTRL_KEY = re.compile(r"(%[A-Za-z0-9]+\([^)]*\)%|%[A-Za-z0-9]+%|\\[KKEhH])")
# 全量指令：%...% 之间任意内容（含 %m030(D,W30)+(L0.5,R,S2)+(U)% 这类带参演出指令），
# 以及 \X 形式。v3 只识别字母数字型，导致带括号参数的指令被当正文，译文中残留指令。
CTRL = re.compile(r"%[^%\x00]{0,64}%|\\[A-Za-z0-9]+")
# 只用于清理译文中残留的 %指令%；绝不能连 \P \K \M \S \U 一起删，
# 它们是原文正文结构的一部分（\P 是选项分隔符，删掉整段选项就失效）。
CTRL_PCT = re.compile(r"%[^%\x00]{0,64}%")
JPRE = re.compile(r"[\u3041-\u30ff\u4e00-\u9fff]")
QUOTE = re.compile(r"「[^」]*」")
COLOR = re.compile(r"^%C\d+%$")
SUF_PUNCT = re.compile(r"^[。、，．！？!?…‥～~〜：:；;）)\]」』】》〉\s]+")
LEAD_PUNCT = set("…⋯･·・。、，．.~～〜-")
TAIL_PUNCT = set("…⋯･·・。、，．.！？!?~～〜：:；;、,）)」』】》〉")


def clean(t):
    return CTRL_KEY.sub("", t).replace("\u3000", " ").strip()


def sanitize(s):
    """剥掉译文里夹带的全部脚本指令

    译文的 body 键本身就带着 \\P \\M2 \\S1 \\U 等结构指令，而原文的这些指令
    由 prefix / suffix / inner 三条通道负责还原，若译文再带一遍就会重复：
    实测 `%G0%\\P 還不去 \\P\\S1\\M2\\U` 变成 `%G0%\\P 不參加 \\P\\… \\P\\S1\\M2\\U`，
    超长后被压缩截断，连 \\P 都被切成 `\\…`。所以译文必须清空指令。
    """
    return CTRL.sub("", s).strip()


def is_garbage(s):
    return bool(re.search(r"[\ue000-\uf8ff\x00-\x08\x0b\x0c\x0e-\x1f]", s))


def script_bytes(d):
    s = d.m_Script
    return s.encode("utf-8", "surrogateescape") if isinstance(s, str) else bytes(s)


def set_script(d, b):
    d.m_Script = b.decode("utf-8", "surrogateescape")


def reinsert(items, trans, span_len):
    """把段内控制指令按【原文中的相对位置】插回译文

    items: [(pos_in_span, token), ...]，pos 是 token 在原文 span 内的字符下标。
    v3 的做法是把指令按「引号数量」配对或直接堆到段首，遇到
    `X%C2%火%C0%、%C3%水%C0%` 这种「多段颜色」时会把所有指令挤到开头
    （实测产出 `%C3%%C0%%C6%%C0%%C2%能源戒指有火、水、光的%C0%`），
    颜色与文字完全错位。改为按位置比例映射：译文里指令的落点
    = round(pos / span_len * len(trans))，保持先后顺序，不交叉。
    """
    if not items:
        return trans
    if not items:
        return trans
    # 注意：颜色指令 %C..% 绝不能丢。
    # 早期版本为了规避「逐词标色在译文里套错词」的问题，把所有 %C 指令直接删掉，
    # 结果丢了 501 条（%C5% -124 / %C0% -219 / %C2% -125 …）。原文每句结尾都会
    # 用 %C0% 之类把颜色【复位】，删掉复位指令后文字会一直卡在前缀设的高亮色上，
    # 下一段对话乃至商店菜单的文字都可能变成看不见的暗色（表现为黑屏）。
    # 颜色套错词只是观感问题，颜色状态错乱是功能性错误，取后者。
    n = len(trans)
    out = list(trans)
    for pos, tok in reversed(items):           # 倒序插入，前面插入不影响后面的下标
        idx = int(round(pos / max(1, span_len) * n))
        idx = max(0, min(n, idx))
        out.insert(idx, tok)
    return "".join(out)


def shrink(core, budget, enc):
    """轻度压缩：去掉行尾标点 / 省略号归一 / 尾部截断，保证不超原字节预算"""
    steps = [
        lambda s: s.rstrip("。！？～…･·,，、"),
        lambda s: s.replace("……", "…").replace("⋯⋯", "…"),
    ]
    cur = core
    for f in steps:
        cand = f(cur)
        b, miss = encode_text(cand, enc)
        if not miss and len(b) <= budget:
            return b, True
        cur = cand
    # 仍超长则从尾部逐字截断并补省略号，宁可短一点也不能超出原段字节数
    for cut in range(len(cur) - 1, 0, -1):
        cand = cur[:cut].rstrip("，、。！？ 　") + "…"
        b, miss = encode_text(cand, enc)
        if not miss and len(b) <= budget:
            return b, True
    return b"", False


def main():
    if OUT.exists(): shutil.rmtree(OUT)
    OUT.mkdir()

    fi, entries, rev, enc = load_tables()
    raw_trans = {int(k): v for k, v in json.loads((WORK/"trans_all.json").read_text(encoding="utf-8")).items()}
    trans = {}
    n_san = n_empty = 0
    for k, v in raw_trans.items():
        s = sanitize(v)
        if s != v: n_san += 1
        if not s:
            n_empty += 1; continue
        trans[k] = s
    print("translations:", len(trans), f"(剥离指令 {n_san}, 空译文丢弃 {n_empty})", flush=True)

    dlg = json.loads((WORK/"dialogue.json").read_text(encoding="utf-8"))
    # body -> 译文（body 顺序与 translate_list.json 的 id 一致）
    bodies, seen = [], {}
    for r in dlg:
        b = clean(r["text"])
        if not JPRE.search(b): continue
        if b not in seen:
            seen[b] = len(bodies); bodies.append(b)
    if max(trans) >= len(bodies):
        raise RuntimeError(f"译文索引越界: max={max(trans)} bodies={len(bodies)}")
    body2t = {bodies[i]: t for i, t in trans.items()}
    print("unique bodies:", len(bodies), "mapped:", len(body2t), flush=True)

    # ---- 字体：每个字体用自己的图集/rect 全量重建 ----
    text_chars = set()
    for t in trans.values():
        text_chars.update(t)
    # DLL 界面文本（商店/战斗/道具名）的译文用字也要有字形，否则运行时显示空白
    n_dll = 0
    for f in sorted(WORK.glob("dll_map_*.json")):
        if f.name == "dll_map_test.json":      # 早期验证样本，不参与正式构建
            continue
        dm = json.loads(f.read_text(encoding="utf-8"))
        for k, v in dm.items():
            if k.startswith("_"):              # 注释键，不是待翻译文本
                continue
            text_chars.update(v)
            n_dll += 1
    print(f"DLL 映射 {n_dll} 条，字形需求并入", flush=True)
    new_enc, builds = rebuild_all(text_chars)
    full_enc = dict(enc); full_enc.update(new_enc)

    # ---- UnityPy 打开原始资源 ----
    env = UnityPy.load(str(SRC))
    sf = env.file
    objs = {o.path_id: o for o in env.objects}
    info = sorted((o.byte_start, o.byte_start + o.byte_size, pid) for pid, o in sf.objects.items())
    starts = [x[0] for x in info]

    def owner(off):
        i = bisect.bisect_right(starts, off) - 1
        return info[i][2] if i >= 0 and info[i][1] > off else None

    # ---- 1. sjis 映射表 ----
    sjis_obj = None
    for o in env.objects:
        if getattr(o.type, "name", str(o.type)) == "TextAsset" and o.path_id == 599:
            sjis_obj = o; break
    if sjis_obj is None: raise RuntimeError("sjis TextAsset 599 not found")
    sd = sjis_obj.read()
    raw = sd.m_Script
    orig_table = raw.encode("utf-8", "surrogateescape") if isinstance(raw, str) else bytes(raw)
    addon = b"".join(f"0x{k:04X}\t0x{ord(ch):04X}\r\n".encode("ascii") for ch, k in new_enc.items())
    set_script(sd, orig_table + addon)
    sd.save()
    print(f"sjis table: {len(orig_table)} + {len(addon)}", flush=True)

    # ---- 2. 字体 rect（每个字体各自一套） ----
    rect_plan = {name: rects for name, _img, _reg, rects in builds}
    if rect_plan:
        for o in env.objects:
            if getattr(o.type, "name", str(o.type)) != "Font":
                continue
            d = o.read()
            plan = rect_plan.get(d.m_Name)
            if not plan or not d.m_CharacterRects:
                continue
            template = d.m_CharacterRects[0]
            by_index = {r.index: r for r in d.m_CharacterRects}
            n_add = n_fix = n_unflip = 0
            for u, uvx, uvy, uvw, uvh, vx, vy, vw, vh, adv, flip in plan:
                ci = by_index.get(u)
                if ci is None:
                    ci = copy.deepcopy(template)
                    ci.index = u
                    d.m_CharacterRects.append(ci)
                    by_index[u] = ci
                    n_add += 1
                else:
                    n_fix += 1
                ci.uv.x = uvx; ci.uv.y = uvy; ci.uv.width = uvw; ci.uv.height = uvh
                ci.vert.x = vx; ci.vert.y = vy; ci.vert.width = vw; ci.vert.height = vh
                ci.advance = adv
                # flipped=True 表示字形在图集中是旋转/镜像存储的；重绘字形必须置 False
                if bool(getattr(ci, "flipped", False)) != bool(flip):
                    n_unflip += 1
                ci.flipped = bool(flip)
            d.save()
            print(f"font {d.m_Name}: rects {len(d.m_CharacterRects)}"
                  f" (新增 {n_add} / 重指 {n_fix} / 校正 flipped {n_unflip})", flush=True)

    # ---- 3. 文本：按对象分组，在 m_Script 内等长替换 ----
    groups = defaultdict(list)
    for r in dlg:
        pid = owner(r["offset"])
        if pid is None: continue
        groups[pid].append(r)
    print(f"owner debug: info={len(info)} first={info[0]} last={info[-1]}", flush=True)
    print(f"owner debug: dlg[0].offset={dlg[0]['offset']} -> {owner(dlg[0]['offset'])}"
          f" | groups={len(groups)} keys={list(groups)[:8]}", flush=True)

    st = dict(replaced=0, skip_missing=0, skip_garbage=0,
              skip_unchanged=0, trimmed=0, overflow=0, overflow_bytes=0,
              dedup_lead=0, dedup_tail=0, dedup_tail2=0, dedup_ctrl=0,
              dedup_suffix=0, dedup_prefix=0, failed=0, obj=0)

    for pid, recs in groups.items():
        o = sf.objects[pid]
        d = o.read()
        if not hasattr(d, "m_Script"):
            print(f"  !! owner 判错: pid={pid} type={o.type.name}", flush=True)
            st["failed"] += len(recs); continue
        b = script_bytes(d)
        rawp = o.get_raw_data()
        ss = rawp.find(b)
        if ss < 0:
            print("  !! script start not found for", d.m_Name); st["failed"] += len(recs); continue
        edits = []
        for r in recs:
            rb = bytes.fromhex(r["raw"])
            loc = r["offset"] - o.byte_start - ss
            if loc < 0 or b[loc:loc + len(rb)] != rb:
                st["failed"] += 1; continue
            orig = r["text"]
            if is_garbage(orig):
                st["skip_garbage"] += 1; continue
            t = body2t.get(clean(orig))
            if t is None:
                st["skip_unchanged"] += 1; continue
            jp = list(JPRE.finditer(orig))
            if not jp:
                st["skip_unchanged"] += 1; continue
            a, e = jp[0].start(), jp[-1].end()
            prefix, span, suffix = orig[:a], orig[a:e], orig[e:]
            pre_b = prefix.encode("cp932") if prefix else b""
            suf_b = suffix.encode("cp932") if suffix else b""
            inner = [(m.start(), m.group()) for m in CTRL.finditer(span)]
            core_t = t
            # ⓿ 译文开头若重复了前缀里的指令（%m030(...)% / %G0% / 单个 %），去掉重复部分。
            #    原文 id=10406 前缀就是一个 "%"，译文也是 "%此外…"，拼起来会变成 "%%此外"，
            #    游戏解析到一个孤立的 % 就会把后面的字吃掉或显示异常。
            if prefix and core_t[:1] in ("%", "\\"):
                for j in range(min(len(prefix), len(core_t)), 0, -1):
                    if prefix.endswith(core_t[:j]):
                        core_t = core_t[j:]; st["dedup_ctrl"] += 1
                        break
            if core_t[:1] == "%" and not core_t[1:2].isalnum():
                core_t = core_t[1:]; st["dedup_ctrl"] += 1
            # ① 前缀尾部的省略号/标点若与译文开头重复，去掉译文的重复部分
            for j in range(min(6, len(prefix), len(core_t)), 0, -1):
                if prefix[-j:] == core_t[:j] and all(c in LEAD_PUNCT for c in prefix[-j:]):
                    core_t = core_t[j:]; st["dedup_lead"] += 1
                    break
            # ② 原文后缀已保留句读，去掉译文尾部同类/异类标点，避免「，、」「！！。」叠标
            if SUF_PUNCT.match(suffix):
                done = False
                for j in range(min(6, len(suffix), len(core_t)), 0, -1):
                    if suffix[:j] == core_t[-j:] and all(c in TAIL_PUNCT for c in suffix[:j]):
                        core_t = core_t[:-j]; st["dedup_tail"] += 1; done = True
                        break
                if not done:
                    t2 = core_t.rstrip("".join(TAIL_PUNCT))
                    if t2 and t2 != core_t:
                        core_t = t2; st["dedup_tail2"] += 1
            # ③ 后缀里可能有「非日文字符」（如 Σ。 ♪ ・），它们被原样保留，
            #    若译文自己已经带上同样的结尾就会重复（例：型別Σ。Σ。）
            if suffix and len(suffix) <= 6 and core_t.endswith(suffix) \
                    and any(c not in TAIL_PUNCT for c in suffix):
                cand = core_t[:-len(suffix)]
                if len(cand) >= 2:
                    core_t = cand; st["dedup_suffix"] += 1
            # ④ 前缀里同理（前缀中非日文字符被保留，与译文开头重复）
            if prefix and len(prefix) <= 6 and core_t.startswith(prefix) \
                    and any(c not in LEAD_PUNCT for c in prefix):
                cand = core_t[len(prefix):]
                if len(cand) >= 2:
                    core_t = cand; st["dedup_prefix"] += 1
            # ④' 前缀去掉「%指令%」后的纯文本尾部若与译文开头重复，同样去掉。
            #     全角字母（ＡＧＰ）、符号等不在日文匹配范围内，会被并进前缀，
            #     例：'%N99%%h300%%G0%%C6%ＡＧＰはレアアイテムの…' 前缀末尾是 ＡＧＰ，
            #     译文也以 ＡＧＰ 开头，直接拼接就成了「ＡＧＰＡＧＰ」。
            if prefix:
                ptext = CTRL.sub("", prefix).strip()
                if 2 <= len(ptext) <= 8 and core_t.startswith(ptext) \
                        and len(core_t) > len(ptext):
                    cand = core_t[len(ptext):]
                    if len(cand) >= 2:
                        core_t = cand; st["dedup_prefix"] += 1
            core = reinsert(inner, core_t, len(span))
            budget = len(rb) - len(pre_b) - len(suf_b)
            core_b, miss = encode_text(core, full_enc)
            if miss:
                st["skip_missing"] += 1; continue
            if len(core_b) > budget:
                nb, ok = shrink(core, budget, full_enc)
                if ok:
                    core_b = nb; st["trimmed"] += 1
                else:
                    # 压不进原长度就保留原文：变长会让游戏按固定缓冲区解析时越界
                    st["overflow"] += 1; st["overflow_bytes"] += len(core_b) - budget
                    continue
            new = pre_b + core_b + suf_b
            edits.append((loc, loc + len(rb), new))
            st["replaced"] += 1
        if edits:
            edits.sort(key=lambda x: x[0], reverse=True)
            nb = bytearray(b)
            for s0, s1, new in edits:
                nb[s0:s1] = new
            set_script(d, bytes(nb))
            d.save()
            st["obj"] += 1

    print("text:", st, flush=True)

    # ---- 保存 ----
    final = OUT/"resources.assets"
    final.write_bytes(env.file.save())
    print("FINAL:", final, final.stat().st_size, flush=True)
    if builds:
        dst = OUT/"resources.assets.resS"
        for name, im, reg, _r in builds:
            write_atlas(im, reg, dst)
        print("RES_S:", dst.stat().st_size, flush=True)


if __name__ == "__main__":
    main()
