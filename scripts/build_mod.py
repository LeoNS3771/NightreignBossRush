"""
Nightreign Boss Rush - gerador do regulation.bin modificado.

Uso:  python scripts/build_mod.py            (lê config.ini, gera output/regulation.bin)
      python scripts/build_mod.py --verify   (também re-desempacota e confere os valores)

Pipeline:
  work/clean/          desempacotamento limpo do regulation.bin original (.param + .param.xml)
  work/build/regulation-bin/   cópia dos .param; os params editados são regravados a partir do XML
  WitchyBND reempacota a pasta -> regulation.bin (AES + DCX_ZSTD, como o original)
"""
import configparser, shutil, subprocess, sys, os, hashlib, re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
WITCHY = ROOT / "tools" / "witchy" / "WitchyBND.exe"
CLEAN = ROOT / "work" / "clean"
BUILD = ROOT / "work" / "build" / "regulation-bin"
OUT = ROOT / "output"

HEROES = ["wylder", "guardian", "ironeye", "duchess", "raider",
          "revenant", "recluse", "executor", "scholar", "undertaker"]  # heroId 1..10

# Cadeia de efeitos de dano da chuva/tempestade (SpEffectParam)
STORM_SPEFFECTS = [99810, 99811, 99812, 99815, 99871, 99872, 99876, 99877]

STAT_FIELDS = ["statVigor", "statMind", "statEndurance", "statStrength", "statDexterity",
               "statIntelligence", "statFaith", "statArcane",
               "abilityReinforce", "revenantSpiritReinforce", "executorBeastReinforce"]


def log(*a):
    print("[build]", *a, flush=True)


def run_witchy(paths, cwd=None):
    args = [str(WITCHY), "--passive"] + [str(p) for p in paths]
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, errors="replace")
    return r.returncode


class ParamXml:
    """Wrapper simples para um XML de PARAM do WitchyBND."""
    def __init__(self, path):
        self.path = Path(path)
        self.tree = ET.parse(self.path)
        self.root = self.tree.getroot()
        self.defaults = {f.get("name"): f.get("defaultValue") for f in self.root.find("fields")}
        self.rows = {int(r.get("id")): r for r in self.root.find("rows")}
        self.changes = []
        self.removed = set()
        self.groups = {}      # id -> [valores]: grupos (várias linhas com o mesmo id), conferidos à parte

    def remove_rows(self, pred):
        rows_el = self.root.find("rows")
        gone = [rid for rid in self.rows if pred(rid)]
        for rid in gone:
            rows_el.remove(self.rows.pop(rid))
            self.removed.add(rid)
        return len(gone)

    def add_row(self, rid, values):
        if rid in self.rows:
            raise KeyError(f"{self.path.name}: linha {rid} já existe")
        el = ET.Element("row", {"id": str(rid)})
        rows_el = self.root.find("rows")
        pos = sum(1 for r in rows_el if int(r.get("id")) < rid)   # mantém as linhas em ordem de id
        rows_el.insert(pos, el)
        self.rows[rid] = el
        self.removed.discard(rid)
        for field, value in values.items():
            if field not in self.defaults:
                raise KeyError(f"{self.path.name}: campo desconhecido {field}")
            el.set(field, str(value))
            self.changes.append((rid, field, "(nova)", str(value)))

    def add_group(self, rid, rows):
        """Várias linhas com o mesmo id (grupo da ItemTableParam), na ordem dada."""
        if rid in self.rows:
            raise KeyError(f"{self.path.name}: linha {rid} já existe")
        rows_el = self.root.find("rows")
        pos = sum(1 for r in rows_el if int(r.get("id")) < rid)
        for n, values in enumerate(rows):
            el = ET.Element("row", {"id": str(rid)})
            for field, value in values.items():
                if field not in self.defaults:
                    raise KeyError(f"{self.path.name}: campo desconhecido {field}")
                el.set(field, str(value))
            rows_el.insert(pos + n, el)
            self.rows[rid] = el
        self.groups[rid] = [{k: str(v) for k, v in r.items()} for r in rows]

    def get(self, rid, field):
        r = self.rows[rid]
        return r.get(field, self.defaults[field])

    def set(self, rid, field, value):
        if field not in self.defaults:
            raise KeyError(f"{self.path.name}: campo desconhecido {field}")
        value = str(value)
        old = self.get(rid, field)
        if old != value:
            self.rows[rid].set(field, value)
            self.changes.append((rid, field, old, value))

    def save(self, path):
        self.tree.write(path, encoding="utf-8", xml_declaration=True)


def parse_hhmm(s):
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", s)
    if not m:
        raise ValueError(f"horário inválido: {s!r} (use HH:MM)")
    h, mi = int(m.group(1)), int(m.group(2))
    if not (0 <= h <= 23 and 0 <= mi <= 59):
        raise ValueError(f"horário fora do intervalo: {s!r}")
    return h, mi


def yes(v):
    return str(v).strip().lower() in ("sim", "s", "yes", "y", "1", "true", "on")


def apply_config(cfg):
    edited = {}

    def load(name):
        if name not in edited:
            edited[name] = ParamXml(CLEAN / f"{name}.param.xml")
        return edited[name]

    # ---- Dias / círculos ----
    if yes(cfg.get("dias", "ativar", fallback="sim")):
        p = load("PlayAreaCreateCommonParam")
        times = {}
        for key in ("circulo1_inicio", "circulo1_fim", "circulo2_inicio", "circulo2_fim"):
            times[key] = parse_hhmm(cfg.get("dias", key))
        seq = [times[k][0] * 60 + times[k][1] for k in ("circulo1_inicio", "circulo1_fim", "circulo2_inicio", "circulo2_fim")]
        # 00:00 conta como fim do dia (24:00)
        seq = [x if x > 0 else 24 * 60 for x in seq]
        if seq != sorted(seq):
            raise ValueError("os horários dos círculos precisam estar em ordem crescente")
        for prefix, key in (("firstCircleStart", "circulo1_inicio"), ("firstCircleEnd", "circulo1_fim"),
                            ("secondCircleStart", "circulo2_inicio"), ("secondCircleEnd", "circulo2_fim")):
            h, mi = times[key]
            p.set(0, prefix + "Hour", h)
            p.set(0, prefix + "Minute", mi)

    # ---- Tempestade ----
    if yes(cfg.get("tempestade", "sem_dano", fallback="sim")):
        p = load("SpEffectParam")
        for sid in STORM_SPEFFECTS:
            p.set(sid, "changeHpRate", 0)
            p.set(sid, "changeHpPoint", 0)

    # ---- Atributos de nível 15 ----
    if yes(cfg.get("personagem", "atributos_nivel15", fallback="sim")):
        p = load("HeroStatusParam")
        for hero in range(1, 11):
            base = hero * 10000
            top = base + 3  # linha do nível 15
            if p.get(top, "totalLevel") != "15":
                raise ValueError(f"HeroStatusParam {top}: esperado nível 15")
            for rid in (base, base + 1, base + 2):
                for f in STAT_FIELDS:
                    p.set(rid, f, p.get(top, f))

    # ---- Nível inicial / runas / armas / itens (CharaInitParam) ----
    p = load("CharaInitParam")
    hero_rows = [rid for rid in p.rows if 50000 <= rid <= 50999 and p.get(rid, "heroId") not in ("0", "-1")]
    lvl = cfg.getint("personagem", "nivel_inicial", fallback=1)
    if not 1 <= lvl <= 15:
        raise ValueError("nivel_inicial precisa estar entre 1 e 15")
    runes = cfg.getint("personagem", "runas_iniciais", fallback=0)
    if not 0 <= runes <= 99999999:
        raise ValueError("runas_iniciais fora do intervalo")

    weapons = {}
    if cfg.has_section("armas_extra"):
        for hero, spec in cfg.items("armas_extra"):
            if hero not in HEROES:
                raise ValueError(f"personagem desconhecido em [armas_extra]: {hero}")
            slots = {}
            for part in filter(None, (s.strip() for s in spec.split(","))):
                slot, _, wid = part.partition("=")
                slot = slot.strip().upper()
                field = {"R2": "equip_Wep_Right_2", "R3": "equip_Wep_Right_3",
                         "L2": "equip_Wep_Left_2", "L3": "equip_Wep_Left_3"}.get(slot)
                if not field:
                    raise ValueError(f"slot inválido {slot!r} (use R2, R3, L2, L3)")
                slots[field] = int(wid)
            weapons[HEROES.index(hero) + 1] = slots

    items = []
    if cfg.has_section("itens_iniciais"):
        for iid, qty in cfg.items("itens_iniciais"):
            items.append((int(iid), int(qty)))
    if len(items) > 10:
        raise ValueError("no máximo 10 itens iniciais")

    for rid in hero_rows:
        hero = int(p.get(rid, "heroId"))
        p.set(rid, "soulLv", lvl)
        p.set(rid, "soul", runes)
        for field, wid in weapons.get(hero, {}).items():
            p.set(rid, field, wid)
        for n, (iid, qty) in enumerate(items, start=1):
            p.set(rid, f"item_{n:02d}", iid)
            p.set(rid, f"itemNum_{n:02d}", qty)

    # ---- Loja grátis no vendedor da graça do dia 3 ----
    if yes(cfg.get("loja", "ativar", fallback="nao")):
        import shop
        shop.build_shop(load("ShopLineupParam"), CLEAN, log, load, ROOT / "work" / "msg")

    # ---- v2.0 Boss Rush: sorteio uniforme dos Senhores da Noite no Profundezas da Noite ----
    br = bossrush_opts(cfg)
    if br["modo"] and br["sorteio"]:
        import bossrush
        bossrush.uniform_lottery(load("NightBossMenuParam"), log)

    return edited


def bossrush_opts(cfg):
    """Opções da seção [bossrush] (v2.0)."""
    g = lambda k, d: yes(cfg.get("bossrush", k, fallback=d))
    return {"modo": g("modo_profundezas", "nao"), "heolstor": g("heolstor_depois", "sim"),
            "sorteio": g("sorteio_uniforme", "sim"), "derrota_graca": g("derrota_volta_graca", "nao"),
            "zerar": g("zerar_historico", "nao")}


def build(verify=False, config_path=None, out_dir=None):
    global OUT
    if out_dir:
        OUT = Path(out_dir)
    config_path = Path(config_path) if config_path else ROOT / "config.ini"
    if not config_path.exists():
        raise FileNotFoundError(config_path)
    cfg = configparser.ConfigParser(inline_comment_prefixes=(";",))
    cfg.optionxform = str.lower
    cfg.read(config_path, encoding="utf-8")
    log("config:", config_path)

    edited = apply_config(cfg)

    if BUILD.exists():
        shutil.rmtree(BUILD)
    BUILD.mkdir(parents=True)
    for f in CLEAN.iterdir():
        if f.suffix == ".param" or f.name == "_witchy-bnd4.xml":
            shutil.copy2(f, BUILD / f.name)

    xml_paths = []
    for name, px in edited.items():
        log(f"{name}: {len(px.changes)} alterações")
        dst = BUILD / f"{name}.param.xml"
        px.save(dst)
        (BUILD / f"{name}.param").unlink()
        xml_paths.append(dst)
    rc = run_witchy(xml_paths)
    for name in edited:
        if not (BUILD / f"{name}.param").exists():
            raise RuntimeError(f"WitchyBND não gerou {name}.param (rc={rc})")
    for x in xml_paths:
        x.unlink()
    for junk in BUILD.glob("*.bak"):
        junk.unlink()

    out_bin = BUILD.parent / "regulation.bin"
    if out_bin.exists():
        out_bin.unlink()
    rc = run_witchy([BUILD])
    if not out_bin.exists():
        raise RuntimeError(f"WitchyBND não reempacotou o regulation.bin (rc={rc})")
    OUT.mkdir(parents=True, exist_ok=True)
    final = OUT / "regulation.bin"
    final.write_bytes(fix_encryption(out_bin.read_bytes()))
    log("gerado:", final, f"({final.stat().st_size} bytes)",
        "sha256", hashlib.sha256(final.read_bytes()).hexdigest()[:16])

    # relatório das mudanças
    with open(OUT / "alteracoes.txt", "w", encoding="utf-8") as fh:
        for name, px in edited.items():
            fh.write(f"== {name} ({len(px.changes)} alterações)\n")
            for rid, field, old, new in px.changes:
                fh.write(f"  linha {rid}: {field}  {old} -> {new}\n")

    build_events(cfg, edited)

    if verify:
        verify_build(edited)


def _hm_to_sec(s):
    h, m = parse_hhmm(s)
    return h * 3600 + m * 60


def build_events(cfg, edited):
    """Etapa 2: scripts de evento (EMEVD) com o relógio remapeado + pacote/perfil do me3."""
    import emevd_patch
    mod_dir = OUT / "mod"
    if mod_dir.exists():
        shutil.rmtree(mod_dir)
    mod_dir.mkdir(parents=True)
    shutil.copy2(OUT / "regulation.bin", mod_dir / "regulation.bin")

    remap = yes(cfg.get("eventos", "remapear_relogio", fallback="sim")) and yes(cfg.get("dias", "ativar", fallback="sim"))
    if remap:
        src = ROOT / "work" / "gamefiles" / "event"
        if not src.exists():
            raise RuntimeError("scripts de evento não extraídos (rode atualizar_base.bat)")
        clean = ParamXml(CLEAN / "PlayAreaCreateCommonParam.param.xml")
        def van(prefix):
            h, m = int(clean.get(0, prefix + "Hour")), int(clean.get(0, prefix + "Minute"))
            return h * 3600 + m * 60
        vanilla = [van("firstCircleStart"), van("firstCircleEnd"), van("secondCircleStart"), van("secondCircleEnd")]
        if vanilla[3] == 0:
            vanilla[3] = 24 * 3600
        modded = [_hm_to_sec(cfg.get("dias", k)) for k in ("circulo1_inicio", "circulo1_fim", "circulo2_inicio", "circulo2_fim")]
        tmap = emevd_patch.TimeMap(vanilla, modded)
        lines = []
        written = emevd_patch.patch_all(src, mod_dir / "event", tmap, lines.append)
        for name, n, diff in written:
            log(f"evento {name}: {n} horários remapeados")
        with open(OUT / "alteracoes.txt", "a", encoding="utf-8") as fh:
            fh.write("== Scripts de evento (relógio da área)\n")
            fh.writelines(l + "\n" for l in lines)

    add_new_events(cfg, mod_dir)
    import shop
    shop.build_msgs(ROOT / "work" / "msg", mod_dir, log)
    import bossrush
    if bossrush.new_events(bossrush_opts(cfg)):
        build_bossrush_msgs(mod_dir)

    game = cfg.get("jogo", "pasta", fallback=r"D:\Users\polen\Documents\games\ELDEN RING NIGHTREIGN")
    nrsc = Path(game) / "SeamlessCoop" / "nrsc.dll"
    profile = (
        'profileVersion = "v1"\n\n'
        '[[supports]]\ngame = "nightreign"\n\n'
        "# Seamless Co-op\n"
        f"[[natives]]\npath = '{nrsc}'\nload_early = true\n\n"
        "# Nightreign Boss Rush (scripts de evento + regulation.bin)\n"
        "[[packages]]\nid = \"nightreign-bossrush\"\npath = 'mod/'\n"
    )
    (OUT / "nightreign-bossrush.me3").write_text(profile, encoding="utf-8")
    log("pacote me3:", mod_dir)


def _id_list(cfg, section, key):
    raw = cfg.get(section, key, fallback="").strip()
    if not raw:
        return []
    try:
        return [int(x) for x in re.split(r"[,\s]+", raw) if x]
    except ValueError:
        raise ValueError(f"[{section}] {key}: use números separados por vírgula")


def boss_warp_targets():
    """[(flag_dia1, flag_dia2, região_do_boss, colisão_da_arena)] de cada área final possível (PlayAreaCreateParam)."""
    pa = ParamXml(CLEAN / "PlayAreaCreateParam.param.xml")
    ap = ParamXml(CLEAN / "SmallBaseAndSpotAttachPoint.param.xml")
    out = []
    for rid in sorted(pa.rows):
        point = int(pa.get(rid, "bossAttachPoint"))
        if point <= 0 or point not in ap.rows:
            continue
        region = int(ap.get(point, "attachPointEntityId"))
        if region <= 0:
            continue
        col = int(pa.get(rid, "connectColEntityId"))      # colisão (chão) da arena: peça hXXXXXX do mapa
        out.append((int(pa.get(rid, "day1Flag")), int(pa.get(rid, "day2Flag")), region, col))
    # linhas duplicadas (ex.: 21000 = cópia de 1000) levam ao mesmo lugar; uma flag nunca pode
    # apontar para dois lugares, senão o jogador seria teleportado duas vezes
    for k in (0, 1):
        dest = {}
        for t in out:
            if dest.setdefault(t[k], t[2]) != t[2]:
                raise RuntimeError(f"flag {t[k]} aponta para duas regiões de boss")
    return list(dict.fromkeys(out))


def day3_portals():
    """[(asset_do_portal, flag_da_área_dia2)] lidos das chamadas ao evento 90005910 (portal do dia 3)
    nos scripts dos mapas m60."""
    import dcx, struct, emevd
    out = {}
    for f in sorted((ROOT / "work" / "gamefiles" / "event").glob("m60_*.emevd.dcx")):
        data = f.read_bytes()
        if data[0x28:0x2C] != b"KRAK":      # alguns mapas vêm em outro formato; os portais estão nos KRAK
            continue
        e = emevd.Emevd(dcx.decompress(data))
        for ins in (i for ev in e.events for i in ev.instrs):
            a = bytes(e.data[ins.abs_args:ins.abs_args + ins.args_len])
            if ins.bank == 2000 and ins.id in (0, 6) and len(a) >= 16:
                slot, eid, asset, flag = struct.unpack_from("<4i", a, 0)
                if eid == 90005910:
                    if out.setdefault(asset, flag) != flag:
                        raise RuntimeError(f"portal {asset} com duas flags")
    if not out:
        raise RuntimeError("nenhum portal do dia 3 achado (rode atualizar_base.bat)")
    return sorted(out.items())


def build_bossrush_msgs(mod_dir):
    """Grava msg/<idioma>/menu_dlc01.msgbnd.dcx com as mensagens do Boss Rush (EventTextForMap_dlc01)."""
    import dcx, msgedit, bossrush
    for lang in ("porbr", "engus"):
        src = ROOT / "work" / "msg" / lang
        raw = (src / "menu_dlc01.msgbnd").read_bytes()
        template = (src / "menu_dlc01.msgbnd.dcx").read_bytes()
        msgedit.selftest(raw)
        files = msgedit.bnd4_files(raw)
        name = "EventTextForMap_dlc01.fmg"
        table = msgedit.read_fmg_full(files[name])
        names = {}
        for fn in ("CL_MenuText.fmg", "CL_MenuText_dlc01.fmg"):
            t = msgedit.read_fmg_full(files[fn])
            names.update({b: t[i] for b, i in enumerate(bossrush.BOSS_NAME_IDS) if t.get(i)})
        if len(names) != 10:
            log(f"aviso: {lang}: só {len(names)} nomes de Senhores da Noite encontrados")
        new = bossrush.message_table(lang, names)
        clash = [k for k in new if k in table]
        if clash:
            raise ValueError(f"textos do boss rush: ids já usados em {lang}: {clash[:5]}")
        table.update(new)
        out = msgedit.repack_bnd4(raw, {name: msgedit.write_fmg(table, files[name])})
        back = msgedit.read_fmg_full(msgedit.bnd4_files(out)[name])
        if any(back.get(k) != v for k, v in new.items()):
            raise RuntimeError(f"textos do boss rush: releitura de {lang} não confere")
        dst = mod_dir / "msg" / lang / "menu_dlc01.msgbnd.dcx"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(dcx.compress(out, template))
        log(f"textos {lang}: {len(new)} mensagens do boss rush")


def add_new_events(cfg, mod_dir):
    """Etapa 3: frascos, teleporte para o boss e buffs, como eventos novos no common.emevd."""
    import dcx, emevd, emevd_write, emevd_features, catalog
    extra = cfg.getint("frascos", "extras", fallback=0)
    if not 0 <= extra <= 15:
        raise ValueError("[frascos] extras precisa estar entre 0 e 15")
    warp = None
    if yes(cfg.get("teleporte", "ativar", fallback="nao")):
        delay = cfg.getfloat("teleporte", "atraso_segundos", fallback=0.0)
        if not 0 <= delay <= 120:
            raise ValueError("[teleporte] atraso_segundos precisa estar entre 0 e 120")
        import msb, warp_plan
        if not msb.MSB_DIR.exists():
            raise RuntimeError("mapas não extraídos (rode atualizar_base.bat)")
        tiles = msb.lod0_tiles()
        areas = [(d1, d2, r, col, warp_plan.plan(tiles, r)) for d1, d2, r, col in boss_warp_targets()]
        diag = yes(cfg.get("teleporte", "diagnostico", fallback="nao"))
        warp = (areas, delay, warp_plan.ITERATIONS, diag)
        if diag:
            log("teleporte: MODO DIAGNÓSTICO (sem tela preta, mensagem por etapa)")
    final = None
    if yes(cfg.get("boss_final", "ativar", fallback="nao")):
        final = cfg.getfloat("boss_final", "atraso_segundos", fallback=20.0)
        if not 2 <= final <= 600:
            raise ValueError("[boss_final] atraso_segundos precisa estar entre 2 e 600")
        dest = cfg.get("boss_final", "destino", fallback="graca").strip().lower()
        if dest not in ("graca", "boss"):
            raise ValueError("[boss_final] destino precisa ser graca ou boss")
        final = (final, dest == "boss")
        if warp:
            raise ValueError("use [teleporte] ou [boss_final], não os dois")
    buffs = catalog.lookup_buffs(_id_list(cfg, "buffs", "passivas"), _id_list(cfg, "buffs", "permanentes"))
    buffs += [(s, "SpEffect direto") for s in _id_list(cfg, "buffs", "speffects")]
    seen = set()
    buffs = [b for b in buffs if not (b[0] in seen or seen.add(b[0]))]
    import shop, bossrush
    tokens = list(shop.TOKENS)
    br = bossrush_opts(cfg)
    br_events = bossrush.new_events(br)
    if not (extra or warp or buffs or final is not None or tokens or br_events):
        return

    target = mod_dir / "event" / "common.emevd.dcx"
    src = target if target.exists() else ROOT / "work" / "gamefiles" / "event" / "common.emevd.dcx"
    data = src.read_bytes()
    raw = dcx.decompress(data)
    model = emevd_write.Model(raw)
    before = {e.id: [list(i) for i in e.instrs] for e in model.events}
    lines = []
    n, n_inits = emevd_features.add_features(model, extra, warp, buffs, lines.append, final, tokens)
    # v2.0 Boss Rush: eventos novos + derrota do 1180/1181 desviada (modo normal)
    patched = {}
    for eid, instrs in br_events:
        if model.event(eid) is not None:
            raise RuntimeError(f"evento {eid} já existe no common.emevd")
        ev = emevd_write.Ev(eid)
        ev.instrs = instrs
        model.events.append(ev)
        model.event(0).instrs.append(emevd_features.init_event(eid))
        lines.append(f"boss rush: evento {eid} ({len(instrs)} instruções)")
    n += len(br_events)
    n_inits += len(br_events)
    if br["derrota_graca"]:
        for eid in bossrush.patch_defeat(model):
            patched[eid] = (bossrush.DEFEAT_SITES[eid] + 1, len(bossrush.defeat_patch()))
            lines.append(f"boss rush: evento original {eid} desvia a derrota no modo normal (volta à graça)")
    new_raw = model.build()

    # Conferência: eventos originais intactos; o evento 0 só ganhou INITs no fim.
    check = emevd_write.Model(new_raw)
    for e in check.events:
        if e.id in before:
            old = before[e.id]
            cur = [list(i) for i in e.instrs]
            if e.id == 0:
                if cur[:len(old)] != old or len(cur) != len(old) + n_inits:
                    raise RuntimeError("evento 0 alterado além dos INITs novos")
            elif e.id in patched:
                at, cnt = patched[e.id]
                if cur[:at] != old[:at] or cur[at + cnt:] != old[at:] or len(cur) != len(old) + cnt:
                    raise RuntimeError(f"evento original {e.id} mudou além do trecho inserido")
            elif cur != old:
                raise RuntimeError(f"evento original {e.id} mudou")
    if len(check.events) != len(before) + n:
        raise RuntimeError("número de eventos inesperado")
    emevd.Emevd(new_raw)

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(dcx.compress(new_raw, data))
    if br["modo"] and br["heolstor"]:
        lines.append(patch_map_m19(mod_dir))
    for l in lines:
        log(l)
    with open(OUT / "alteracoes.txt", "a", encoding="utf-8") as fh:
        fh.write(f"== Eventos novos no common.emevd ({n})\n")
        fh.writelines("  " + l + "\n" for l in lines)


def patch_map_m19(mod_dir):
    """Boss Rush + Heolstor: o 19002590 do m19 não liga 7000 (resultado) enquanto o encadeamento roda."""
    import dcx, emevd, emevd_write, bossrush
    target = mod_dir / "event" / "m19_00_00_00.emevd.dcx"
    src = target if target.exists() else ROOT / "work" / "gamefiles" / "event" / "m19_00_00_00.emevd.dcx"
    data = src.read_bytes()
    raw = dcx.decompress(data)
    model = emevd_write.Model(raw)
    before = {e.id: [list(i) for i in e.instrs] for e in model.events}
    bossrush.patch_m19_victory(model)
    new_raw = model.build()
    check = emevd_write.Model(new_raw)
    for e in check.events:
        cur = [list(i) for i in e.instrs]
        if e.id == 19002590:
            if cur[:-2] != before[e.id][:-1] or cur[-1] != before[e.id][-1] or len(cur) != len(before[e.id]) + 1:
                raise RuntimeError("19002590 mudou além da linha inserida")
        elif cur != before[e.id]:
            raise RuntimeError(f"m19: evento {e.id} mudou")
    emevd.Emevd(new_raw)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(dcx.compress(new_raw, data))
    return "boss rush: m19 19002590 não encerra a partida durante o encadeamento para o Heolstor"



def verify_build(edited):
    vdir = ROOT / "work" / "verify"
    if vdir.exists():
        shutil.rmtree(vdir)
    vdir.mkdir(parents=True)
    shutil.copy2(OUT / "regulation.bin", vdir / "regulation.bin")
    run_witchy([vdir / "regulation.bin"])
    unpacked = vdir / "regulation-bin"
    if not unpacked.exists():
        raise RuntimeError("verificação: não consegui desempacotar o arquivo gerado")
    # params não editados devem ser idênticos byte a byte
    diff = []
    for f in CLEAN.glob("*.param"):
        name = f.stem
        g = unpacked / f.name
        if not g.exists():
            diff.append(f"FALTANDO {f.name}")
        elif name not in edited and f.read_bytes() != g.read_bytes():
            diff.append(f"DIFERENTE {f.name}")
    if diff:
        raise RuntimeError("verificação falhou: " + ", ".join(diff[:10]))
    # params editados: conferir cada alteração
    run_witchy([unpacked / f"{n}.param" for n in edited])
    bad = 0
    for name, px in edited.items():
        vx = ParamXml(unpacked / f"{name}.param.xml")
        extra = (set(vx.rows) - set(px.rows)) | (set(px.rows) - set(vx.rows))
        if extra:
            bad += len(extra)
            log(f"  ERRO {name}: linhas sobrando/faltando {sorted(extra)[:10]}")
            continue
        for rid, field, old, new in px.changes:
            got = vx.get(rid, field)
            if got != new and not _float_eq(got, new):
                bad += 1
                log(f"  ERRO {name} {rid} {field}: esperado {new}, veio {got}")
        # e as linhas não alteradas continuam iguais
        changed_cells = {(r, f) for r, f, _, _ in px.changes}
        for rid, row in px.rows.items():
            for f in px.defaults:
                if (rid, f) in changed_cells:
                    continue
                a, b = px.get(rid, f), vx.get(rid, f)
                if a != b and not _float_eq(a, b):
                    bad += 1
                    if bad < 20:
                        log(f"  MUDANÇA INESPERADA {name} {rid} {f}: {a} -> {b}")
        # contagem total de linhas (pega linhas repetidas perdidas, que o dicionário por id esconde)
        n_px, n_vx = len(list(px.root.find("rows"))), len(list(vx.root.find("rows")))
        if n_px != n_vx:
            bad += 1
            log(f"  ERRO {name}: {n_px} linhas esperadas, vieram {n_vx}")
        # grupos: todas as linhas com o mesmo id, na ordem
        for rid, want in px.groups.items():
            got = [r for r in vx.root.find("rows") if int(r.get("id")) == rid]
            if len(got) != len(want):
                bad += 1
                log(f"  ERRO {name} grupo {rid}: {len(want)} linhas esperadas, vieram {len(got)}")
                continue
            for n, (w, g) in enumerate(zip(want, got)):
                for f, v in w.items():
                    gv = g.get(f, vx.defaults[f])
                    if gv != v and not _float_eq(gv, v):
                        bad += 1
                        log(f"  ERRO {name} grupo {rid} linha {n} {f}: esperado {v}, veio {gv}")
    if bad:
        raise RuntimeError(f"verificação falhou: {bad} valores incorretos")
    log("verificação OK: todos os params conferidos")


# WitchyBND 3.0.0.1 regrava o regulation.bin com a chave AES do ELDEN RING.
# O Nightreign usa outra chave; sem esta correção o jogo não carrega o arquivo.
ER_KEY = bytes.fromhex("99BFFC366A6BC8C6F5827D093602D676C42892A01C207FB024D3AF4E493FEF99")
NR_KEY = bytes.fromhex("9A8EE90C4C01A43168A17D9D75E4A7D02107EBCF43D5ACB0554F941601B57918")


def _decrypt(data, key):
    from Crypto.Cipher import AES
    return AES.new(key, AES.MODE_CBC, data[:16]).decrypt(data[16:])


def fix_encryption(data):
    """Recriptografa no formato do original: IV zerado, chave NR, DCX com zeros até múltiplo de 16."""
    from Crypto.Cipher import AES
    import struct
    for key in (NR_KEY, ER_KEY):
        pt = _decrypt(data, key)
        if pt[:4] == b"DCX\x00":
            break
    else:
        raise RuntimeError("não reconheci a criptografia do regulation.bin gerado")
    csize = struct.unpack(">I", pt[0x20:0x24])[0]
    body_start = pt.find(b"DCA\x00") + 8
    end = body_start + csize
    if end > len(pt):
        raise RuntimeError("DCX truncado")
    dcx = pt[:end]
    dcx += b"\x00" * ((-len(dcx)) % 16)
    iv = b"\x00" * 16
    out = iv + AES.new(NR_KEY, AES.MODE_CBC, iv).encrypt(dcx)
    # autoteste
    if _decrypt(out, NR_KEY)[:end] != pt[:end]:
        raise RuntimeError("falha no autoteste da criptografia")
    return out


def _float_eq(a, b):
    try:
        return abs(float(a) - float(b)) < 1e-4
    except ValueError:
        return False


if __name__ == "__main__":
    try:
        args = sys.argv[1:]
        def opt(name):
            return args[args.index(name) + 1] if name in args else None
        build(verify="--verify" in args, config_path=opt("--config"), out_dir=opt("--out"))
    except Exception as e:
        print("[build] ERRO:", e)
        sys.exit(1)
