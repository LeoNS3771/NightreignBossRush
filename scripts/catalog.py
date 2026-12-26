"""
Gera a pasta catalogo/ com os IDs e nomes (em português) para usar no config.ini:
  itens.txt              -> [itens_iniciais]
  armas.txt              -> [armas_extra]
  passivas.txt           -> [buffs] passivas
  buffs_permanentes.txt  -> [buffs] permanentes
Os nomes vêm dos textos do próprio jogo (extraídos somente-leitura por extract_msgs).
"""
import json, sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fmg

ROOT = Path(__file__).resolve().parent.parent
CLEAN = ROOT / "work" / "clean"
MSG = ROOT / "work" / "msg"
CAT = ROOT / "catalogo"
LANGS = ("porbr", "engus")


def extract_msgs(game_dir):
    """Extrai item_dlc01/menu_dlc01 (pt-BR e inglês) do data0 do jogo, sem modificar nada."""
    from bhd_extract import REF, read_bhd5, rsa_decrypt_file, path_hash, AES
    import dcx
    keys = json.load(open(REF / "nr_bhd_keys.json"))
    bhd = Path(game_dir) / "data0.bhd"
    entries = read_bhd5(rsa_decrypt_file(bhd.read_bytes(), keys["Data0"].replace("\\n", "\n")))
    n_ok = 0
    with open(bhd.with_suffix(".bdt"), "rb") as fh:
        for lang, base in [(l, b) for l in LANGS for b in ("item_dlc01", "menu_dlc01")]:
            name = f"/msg/{lang}/{base}.msgbnd.dcx"
            h = path_hash(name)
            if h not in entries:
                print("não encontrado:", name)
                continue
            padded, unpadded, foff, aes = entries[h]
            fh.seek(foff)
            data = bytearray(fh.read(padded))
            if aes:
                k, ranges = aes
                c = AES.new(k, AES.MODE_ECB)
                for s, e in ranges:
                    if s != -1 and e > s:
                        data[s:e] = c.decrypt(bytes(data[s:e]))
            if unpadded and unpadded < len(data):
                data = data[:unpadded]
            out = MSG / lang
            out.mkdir(parents=True, exist_ok=True)
            (out / f"{base}.msgbnd.dcx").write_bytes(bytes(data))   # original (modelo do DCX)
            (out / f"{base}.msgbnd").write_bytes(dcx.decompress(bytes(data)))
            n_ok += 1
    return n_ok


def _texts(lang):
    p = MSG / lang / "item_dlc01.msgbnd"
    if not p.exists():
        return None
    files = fmg.read_bnd4(p.read_bytes())

    def table(name):
        t = {}
        for fn in (name + ".fmg", name + "_dlc01.fmg"):
            if fn in files:
                t.update(fmg.read_fmg(files[fn]))
        return {k: v.replace("\n", " ").strip() for k, v in t.items() if v and v.strip()}
    return {n: table(n) for n in ("GoodsName", "WeaponName", "AttachEffectName", "PermanentBuffName")}


def _rows(param):
    root = ET.parse(CLEAN / f"{param}.param.xml").getroot()
    defaults = {f.get("name"): f.get("defaultValue") for f in root.find("fields")}
    out = {}
    for r in root.find("rows"):
        d = dict(defaults)
        d.update(r.attrib)
        out[int(r.get("id"))] = d
    return out


def generate():
    pt, en = _texts("porbr"), _texts("engus")
    if not pt:
        return False
    en = en or {k: {} for k in pt}
    CAT.mkdir(exist_ok=True)

    def name(table, i):
        a, b = pt[table].get(i), en[table].get(i)
        if a and b and a != b:
            return f"{a}  ({b})"
        return a or b

    def write(fname, header, lines):
        with open(CAT / fname, "w", encoding="utf-8") as fh:
            fh.write(header.rstrip() + "\n\n")
            fh.writelines(l + "\n" for l in lines)
        return len(lines)

    goods = _rows("EquipParamGoods")
    lines = [f"{i:>10}  {name('GoodsName', i)}" for i in sorted(goods) if name("GoodsName", i)]
    n1 = write("itens.txt", "; Itens (EquipParamGoods) — use em [itens_iniciais] como:  ID = quantidade\n"
               "; Procure com Ctrl+F. Nem todo item funciona no Nightreign (alguns são restos do Elden Ring).", lines)

    weps = _rows("EquipParamWeapon")
    lines = [f"{i:>10}  {name('WeaponName', i)}" for i in sorted(weps) if name("WeaponName", i)]
    n2 = write("armas.txt", "; Armas (EquipParamWeapon) — use em [armas_extra] como:  personagem = R2=ID, L2=ID", lines)

    att = _rows("AttachEffectParam")
    lines = []
    for i in sorted(att):
        r = att[i]
        txt = int(r.get("attachTextId", -1))
        nm = name("AttachEffectName", txt)
        sps = [r.get(f"passiveSpEffectId_{k}") for k in (1, 2, 3)]
        sps = [s for s in sps if s not in (None, "-1", "0")]
        if nm and sps:
            lines.append(f"{i:>10}  {nm}   [SpEffect {', '.join(sps)}]")
    n3 = write("passivas.txt", "; Efeitos passivos (AttachEffectParam: passivas de armas e relíquias)\n"
               "; Use em [buffs] como:  passivas = ID, ID, ...\n"
               "; Efeitos com [Nome] só funcionam naquele personagem. Alguns dependem de uma condição\n"
               "; (ex.: 'ao usar habilidade') e só ativam quando ela acontece.", lines)

    pb = _rows("PermanentBuffParam")
    lines = [f"{i:>10}  {name('PermanentBuffName', i)}   [SpEffect {pb[i].get('spEffectId')}]"
             for i in sorted(pb) if name("PermanentBuffName", i) and pb[i].get("spEffectId") not in ("-1", "0")]
    n4 = write("buffs_permanentes.txt", "; Buffs permanentes da expedição (PermanentBuffParam)\n"
               "; Use em [buffs] como:  permanentes = ID, ID, ...", lines)
    print(f"catálogo: {n1} itens, {n2} armas, {n3} passivas, {n4} buffs permanentes -> {CAT}")
    return True


def lookup_buffs(passivas, permanentes):
    """Converte IDs do catálogo em [(speffect, rótulo)]."""
    out = []
    pt = _texts("porbr") or {"AttachEffectName": {}, "PermanentBuffName": {}}
    if passivas:
        att = _rows("AttachEffectParam")
        for i in passivas:
            if i not in att:
                raise ValueError(f"passiva {i} não existe (veja catalogo/passivas.txt)")
            r = att[i]
            nm = pt["AttachEffectName"].get(int(r.get("attachTextId", -1)), f"passiva {i}")
            for k in (1, 2, 3):
                s = int(r.get(f"passiveSpEffectId_{k}", -1))
                if s > 0:
                    out.append((s, nm))
    if permanentes:
        pb = _rows("PermanentBuffParam")
        for i in permanentes:
            if i not in pb:
                raise ValueError(f"buff permanente {i} não existe (veja catalogo/buffs_permanentes.txt)")
            s = int(pb[i].get("spEffectId", -1))
            if s > 0:
                out.append((s, pt["PermanentBuffName"].get(i, f"buff {i}")))
    return out


if __name__ == "__main__":
    if len(sys.argv) > 1:
        extract_msgs(sys.argv[1])
    generate()
