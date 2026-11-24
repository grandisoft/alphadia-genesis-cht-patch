import pathlib, collections
import UnityPy

BASE = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/alphak_Data")
WANT = {"TextAsset", "Font", "MonoBehaviour", "MonoScript"}
for fn in ["resources.assets", "sharedassets0.assets", "globalgamemanagers.assets", "level0"]:
    p = BASE / fn
    print(f"\n========== {fn} ==========", flush=True)
    env = UnityPy.load(str(p))
    types = collections.Counter()
    for obj in env.objects:
        t = obj.type
        tname = getattr(t, "name", str(t))
        types[tname] += 1
        if tname in WANT:
            try:
                d = obj.read()
                name = getattr(d, "name", "") or ""
                extra = ""
                if tname == "TextAsset":
                    b = d.m_Script if hasattr(d, "m_Script") else b""
                    if isinstance(b, str):
                        b = b.encode("utf-8", "replace")
                    extra = f"bytes={len(b)} head={b[:60]!r}"
                elif tname == "Font":
                    extra = f"fontSize={getattr(d,'m_FontSize','?')} names={getattr(d,'m_FontNames','?')}"
                print(f"  [{tname}] pathid={obj.path_id} name={name!r} {extra}", flush=True)
            except Exception as e:
                print(f"  [{tname}] pathid={obj.path_id} READERR {e!r}", flush=True)
    print("  types:", dict(types), flush=True)
