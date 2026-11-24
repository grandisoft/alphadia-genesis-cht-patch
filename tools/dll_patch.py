"""改写 Assembly-CSharp.dll 的 #US 字符串堆

思路（最小改动，风险可控）：
  * 中文译文通常比日文短，重建后的 #US 堆 <= 原大小，因此可以原地覆盖，
    尾部填 0；#GUID / #Blob 的位置和流头 size 都不用动，PE 结构完全不变。
  * 只有字符串位置变了，所以必须把每条 `ldstr` 的 4 字节 token 更新为新偏移。
  * ldstr 定位：在 .text 节里找 `0x72 + 4 字节 token`，要求
      token 高字节 == 0x70 且 (token & 0xFFFFFF) 恰好是某个 #US 字符串的起始偏移。
    这个双重约束能把误判压到极低。
"""
import struct, json, pathlib, sys

def u16(b,o): return struct.unpack_from("<H",b,o)[0]
def u32(b,o): return struct.unpack_from("<I",b,o)[0]

def pe_info(data):
    e=u32(data,0x3C)
    assert data[e:e+4]==b"PE\0\0"
    coff=e+4; nsec=u16(data,coff+2); optsz=u16(data,coff+16); opt=coff+20
    ddoff=opt+(112 if u16(data,opt)==0x20B else 96)
    cli_rva=u32(data,ddoff+14*8)
    sec=opt+optsz; secs=[]
    for i in range(nsec):
        o=sec+i*40
        name=data[o:o+8].rstrip(b"\0").decode("latin1")
        vs,va,rs,rp=(u32(data,o+8),u32(data,o+12),u32(data,o+16),u32(data,o+20))
        secs.append(dict(name=name,vsize=vs,vaddr=va,rawsize=rs,rawptr=rp))
    return secs,cli_rva,ddoff

def rva2off(secs,rva):
    for s in secs:
        if s["vaddr"]<=rva<s["vaddr"]+max(s["vsize"],s["rawsize"]):
            return s["rawptr"]+(rva-s["vaddr"])
    raise ValueError(hex(rva))

def streams_of(data):
    secs,cli_rva,ddoff=pe_info(data)
    cli=rva2off(secs,cli_rva)
    md_rva,md_sz=u32(data,cli+8),u32(data,cli+12)
    md=rva2off(secs,md_rva)
    assert data[md:md+4]==b"BSJB"
    vlen=u32(data,md+12); p=md+16+vlen
    n=u16(data,md+16+vlen+2); p+=4
    st={}
    for _ in range(n):
        off,size=u32(data,p),u32(data,p+4); p+=8
        e=data.index(b"\0",p); name=data[p:e].decode("latin1"); p=e+1; p=(p+3)&~3
        st[name]=(md+off,size)
    return secs,st

def comp_uint(b,o):
    x=b[o]
    if x&0x80==0: return x,1
    if x&0xC0==0x80: return ((x&0x3F)<<8)|b[o+1],2
    return ((x&0x1F)<<24)|(b[o+1]<<16)|(b[o+2]<<8)|b[o+3],4

def enc_comp(n):
    if n<0x80: return bytes([n])
    if n<0x4000: return bytes([0x80|(n>>8), n&0xFF])
    return bytes([0xC0|((n>>24)&0x1F),(n>>16)&0xFF,(n>>8)&0xFF,n&0xFF])

def read_us(data,start,size):
    out=[]; p=start+1; end=start+size
    while p<end:
        n,w=comp_uint(data,p)
        if n==0: p+=w; continue
        blob=data[p+w:p+w+n]
        if len(blob)<n: break
        try: txt=blob[:-1].decode("utf-16-le")
        except UnicodeDecodeError: txt=blob[:-1].decode("utf-16-le","replace")
        out.append((p-start,n,txt)); p+=w+n
    return out

def find_ldstr(data, secs, starts):
    text=next(s for s in secs if s["name"]==".text")
    lo,hi=text["rawptr"],text["rawptr"]+text["rawsize"]
    hits=[]
    i=lo
    while i < hi-4:
        if data[i]==0x72:
            tok=u32(data,i+1)
            if (tok>>24)==0x70 and (tok&0xFFFFFF) in starts:
                hits.append((i,tok&0xFFFFFF))
                i+=5; continue
        i+=1
    return hits

def patch(path_in, path_out, mapping):
    data=bytearray(pathlib.Path(path_in).read_bytes())
    secs,st=streams_of(bytes(data))
    us_off,us_sz=st["#US"]
    ss=read_us(bytes(data),us_off,us_sz)
    starts={o for o,_,_ in ss}

    new=bytearray(b"\x00"); off_map={}
    changed=0
    for old_off,n,txt in ss:
        off_map[old_off]=len(new)
        t=mapping.get(txt,txt)
        if t!=txt: changed+=1
        body=t.encode("utf-16-le")
        new+=enc_comp(len(body)+1); new+=body; new+=b"\x00"
    if len(new)>us_sz:
        raise RuntimeError(f"新 #US 堆 {len(new)} 超过原大小 {us_sz}，需缩减译文")

    hits=find_ldstr(bytes(data),secs,starts)
    bad=[h for h in hits if h[1] not in off_map]
    data[us_off:us_off+us_sz]=bytes(new)+b"\x00"*(us_sz-len(new))
    for pos,old in hits:
        struct.pack_into("<I",data,pos+1,0x70000000|off_map[old])
    pathlib.Path(path_out).write_bytes(bytes(data))
    return dict(strings=len(ss), changed=changed, ldstr=len(hits),
                unmatched=len(bad), us_old=us_sz, us_new=len(new))

if __name__=="__main__":
    src=pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/alphak_Data/Managed/Assembly-CSharp.dll")
    dst=pathlib.Path("dll_test.dll")
    m=json.loads(pathlib.Path("dll_map_test.json").read_text(encoding="utf-8")) if pathlib.Path("dll_map_test.json").exists() else {}
    print(patch(src,dst,m))
