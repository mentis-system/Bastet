import re
import sys

html = open(r"C:\Bastet_comercia\app\ui\index.html", encoding="utf-8").read()
js = open(r"C:\Bastet_comercia\app\ui\app.js", encoding="utf-8").read()

ids = re.findall(r'id="([A-Za-z0-9_-]+)"', html)
id_set = set(ids)
dups = sorted(i for i in id_set if ids.count(i) > 1)

refs = set(re.findall(r'\$\("#([A-Za-z0-9_-]+)"\)', js))
refs |= set(re.findall(r'byokEl\("([A-Za-z0-9_-]+)"\)', js))
missing = sorted(refs - id_set)

# every real (non-stub) nav item must have a matching view section
nav = re.search(r'<nav class="nav" id="nav">(.*?)</nav>', html, re.S).group(1)
real_views = sorted(set(re.findall(r'data-view="(?!stub)([a-z-]+)"', nav)))
missing_views = [v for v in real_views if f"view-{v}" not in id_set]

inactive = len(re.findall(r'nav-item is-inactive', nav))
group_titles = re.findall(r'nav-group-title">([^<]+)<', nav)

print("ids total:", len(id_set))
print("dup ids:", dups)
print("missing refs:", missing)
print("real nav views:", real_views)
print("missing view sections:", missing_views)
print("inactive items:", inactive)
print("groups:", group_titles)

ok = not dups and not missing and not missing_views
print("RESULT:", "OK" if ok else "FAIL")
sys.exit(0 if ok else 1)
