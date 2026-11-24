import pathlib, re
data = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/alphak_Data/resources.assets").read_bytes()
start = data.find(b"\x84\xb6\x01\x000x0020\t0x0020")
print("table start:", hex(start))
body_start = start + len(b"\x84\xb6\x01\x00")
# table is CRLF lines "0xXXXX\t0xYYYY"; ends when pattern stops
pat = re.compile(rb"0x[0-9A-Fa-f]{4}\t0x[0-9A-Fa-f]{4}\r\n")
pos = body_start
entries = []
while True:
    m = pat.match(data, pos)
    if not m: break
    line = m.group().decode("ascii").strip()
    a, b = line.split("\t")
    entries.append((int(a,16), int(b,16)))
    pos = m.end()
print("entries:", len(entries), "end:", hex(pos))
print("first 10:", [(hex(a),hex(b)) for a,b in entries[:10]])
print("last 10:", [(hex(a),hex(b)) for a,b in entries[-10:]])
# what byte keys are covered
keys = {a for a,b in entries}
two_byte = [k for k in keys if k > 0xFF]
print("2-byte keys:", len(two_byte), "range:", hex(min(two_byte)), hex(max(two_byte)))
# values distribution
vals = [b for a,b in entries]
print("value range:", hex(min(vals)), hex(max(vals)))
# Save
out = pathlib.Path(r"G:/SteamLibrary/steamapps/common/Alphadia Genesis/_cn_patch/sjis_table.txt")
out.write_text("\n".join(f"0x{a:04X}\t0x{b:04X}" for a,b in entries), encoding="ascii")
print("saved", out)
