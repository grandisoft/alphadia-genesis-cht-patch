"""端到端验证渲染链路：译文字符 -> 游戏字节 -> sjis表反解 -> 原文字符"""
import pathlib, json, struct, re
import UnityPy
from patch_engine import load_tables, encode_text

W=pathlib.Path('.')
fi,e,rev,enc=load_tables()

# read patched sjis table from UnityPy
env=UnityPy.load('patch_out/resources.assets')
table_text=None
for o in env.objects:
    if getattr(o.type,'name',str(o.type))=='TextAsset' and o.path_id==599:
        d=o.read(); raw=d.m_Script
        table_text=raw if isinstance(raw,str) else raw.decode('utf-8')
        break

# parse table: key -> unicode
tbl={}
for line in table_text.splitlines():
    m=re.match(r'0x([0-9A-Fa-f]{4})\t0x([0-9A-Fa-f]{4})',line.strip())
    if m: tbl[int(m.group(1),16)]=int(m.group(2),16)
print('patched table entries:',len(tbl))

# build full encoder from original + new
ne=json.loads((W/'new_char_enc.json').read_text())
full=dict(enc); full.update(ne)

# test: encode some translations, decode back via table
import opencc,glob
cc=opencc.OpenCC('s2twp')
tests=['這裡是能源體的研究所','哥哥，你沒事吧？','騎士團的成員到達了','這是測試漢化補丁']
ok=0; total=0
for s in tests:
    b,miss=encode_text(s,full)
    # decode game bytes -> unicode chars via table
    out=[];i=0
    while i<len(b):
        v=b[i]
        if v<0x80: out.append(chr(v));i+=1;continue
        k=(v<<8)|b[i+1];i+=2
        out.append(chr(tbl.get(k,0x3F)))
    decoded=''.join(out)
    match=decoded==s
    total+=1;ok+=match
    print(f'  {s!r} -> {decoded!r} {"OK" if match else "MISMATCH"}')
print(f'roundtrip: {ok}/{total}')
