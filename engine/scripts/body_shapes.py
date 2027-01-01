# Counts message shapes of one row group of generated logs, under several template rules.
import sys, json, re, collections
tok = re.compile(rb'[A-Za-z0-9_\x80-\xff]+')
def first_pass(b):  # a token with a digit becomes a variable
    return tok.sub(lambda m: b'\xff' if re.search(rb'[0-9]', m.group()) else m.group(), b)
def skeleton(b):    # every token becomes a variable: the best the merge pass can reach
    return tok.sub(b'\xff', b)
def runs(b):        # tokens joined by one space or by ", " collapse into one span
    return re.sub(rb'\xff(?:,? \xff)+', b'\xfe', skeleton(b))
def lines(b):       # as runs, and everything after the first newline is one span
    s = b.split(b'\n', 1)
    return runs(s[0]) + (b'\n\xfd' if len(s) > 1 else b'')
def report(name, keys, sizes):
    c = collections.Counter(keys)
    n = len(keys)
    in16 = sum(v for v in c.values() if v >= 16)
    in4 = sum(v for v in c.values() if v >= 4)
    t16 = sum(1 for v in c.values() if v >= 16)
    b16 = sum(sz for k, sz in zip(keys, sizes) if c[k] >= 16)
    print(f"  {name:22} shapes {len(c):6}  one-row shapes {sum(1 for v in c.values() if v == 1):6}  rows in shapes of 16+: {100*in16/n:5.1f}% ({t16} shapes)  of 4+: {100*in4/n:5.1f}%  body bytes in 16+: {100*b16/sum(sizes):5.1f}%")
rows = [json.loads(l)['body'].encode() for l in sys.stdin]
for g in range(0, min(len(rows), 16384 * 3), 16384):
    part = rows[g:g + 16384]
    sizes = [len(b) for b in part]
    print(f"row group {g // 16384}: {len(part)} rows, mean body {sum(sizes)/len(part):.0f} bytes, multi-line {sum(b.count(b'\\n') > 0 for b in part)}")
    for name, f in [("digit tokens only", first_pass), ("all tokens", skeleton), ("word runs as one", runs), ("and tail lines as one", lines)]:
        report(name, [f(b) for b in part], sizes)
