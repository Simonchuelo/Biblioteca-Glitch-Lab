import re
import collections

files = {
    "d00906": "site/files/f_98f7e7abff9ea5f1e4.svg",
    "d00907": "site/files/f_7ebf0a79faa4f2f63a.svg",
    "d00908": "site/files/f_e684e002cb2071448f.svg",
    "d00909": "site/files/f_65a0155c9c6e0f8a7e.svg",
    "d00910": "site/files/f_de22a80b28242c4380.svg",
    "d00911": "site/files/f_8ad5695ab89f31f04b.svg",
}

for did, p in files.items():
    s = open(p, encoding="utf-8", errors="replace").read()
    print("=" * 70)
    print(did, p)
    print(s[:700].replace("\n", " ")[:700])
    print("--- colores:")
    cnt = collections.Counter(
        re.findall(r'(?:fill|stroke)\s*[:=]\s*["\']?[^;"\'>\s]+', s)
    )
    for k, n in cnt.most_common(20):
        print(f"  {n:5d}  {k}")
