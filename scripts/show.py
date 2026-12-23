"""Print rows of a Witchy param XML. usage: show.py file.xml [row_id ...] [--all-fields]"""
import sys, xml.etree.ElementTree as ET
path=sys.argv[1]; ids=[a for a in sys.argv[2:] if not a.startswith('--')]; allf='--all-fields' in sys.argv
root=ET.parse(path).getroot()
fields=[(f.get('name'),f.get('defaultValue')) for f in root.find('fields')]
for r in root.find('rows'):
    if ids and r.get('id') not in ids: continue
    out=[f"id={r.get('id')}"]+([f"name={r.get('paramdexName')}"] if r.get('paramdexName') else [])
    for n,dv in fields:
        v=r.get(n, dv)
        if allf or (n in r.attrib and r.get(n)!=dv) or (n not in r.attrib and False):
            out.append(f"{n}={v}")
    print(' | '.join(out))
