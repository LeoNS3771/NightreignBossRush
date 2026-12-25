"""
Loja do Boss Rush: troca as listas do vendedor de campo (script de conversa t800006000, que abre a
ShopLineupParam 3000..3499 ou 3500..3999 - testado: o vendedor da graça do dia 3 mostrou a
Caçador de Serpentes, que só existe na linha 3245/3745) e a do vendedor do m12 (t800001200, 2000..2999)
por uma loja grátis com:
  - os consumíveis do Nightreign (os que a ItemTableParam sorteia e os que as lojas da expedição vendem),
  - Pedras de Forja e Bolsa Pequena,
  - uma FICHA por arma do Nightreign (item novo, com o nome e o ícone da arma). No m12 (graça do dia 3),
    um evento local troca a ficha pela arma: liga a flag daquela arma e faz um personagem do m12 SOLTAR
    o tesouro no chão (2004[37] Force Character Treasure). A arma cai como a recompensa de um boss e o
    jogador pega do chão: vai para um espaço vazio ou o jogo pede qual arma trocar.
    Cadeia (toda copiada do jogo):
      NpcParam 10000000 (c1000 do m12, entidade 12000201).rewardItemLot_2 = lote do inimigo DROP_LOT
        (igual ao "carregador" c1000 do m60_44_36: NpcParam 10000400 -> 6300000, evento 90035088)
      DROP_LOT: categoria 7 -> grupo DROP_TABLE da ItemTableParam
      DROP_TABLE: uma linha por arma (categoria 6 = EquipParamCustomWeapon), cada uma com eventFlagId
        próprio: a linha só vale com a flag ligada (igual ao grupo 45000, que o evento 1312 escolhe ligando
        uma só das flags 9090-9099). Sem flag ligada o lote não dá nada.
    Por que não dar a arma direto (v1.8-v1.10): o Award Item Lot mostrou "x1" mas a arma nunca entrou no
    inventário, e nenhum evento do jogo dá arma assim; as armas sempre vêm do chão (baú, inimigo, boss).
Tudo com preço 0, estoque infinito e fora do sorteio da loja.

Por que fichas (testes v1.4-v1.7): o Nightreign acrescentou à ShopLineupParam um grupo de sorteio
(unknown_3c) e uma vaga (unknown_2c). Com -1 a linha fica fora do sorteio e a loja mostra tudo (testado:
grade separada por categoria). Mas linhas de ARMA (tipo 0 ou 6, com ou sem grupo de sorteio) só aparecem
se a arma estiver na lista que o jogo sorteia e guarda para o vendedor: a loja só mostrou uma arma.
Itens (tipo 3) não têm essa restrição, então a arma vem por uma ficha.
"""
import xml.etree.ElementTree as ET
from pathlib import Path

SHOP_RANGES = ((2000, 2999),                 # vendedor do m12 (t800001200)
               (3000, 3499), (3500, 3999))   # vendedor de campo (t800006000), as duas listas
GROUP_BASE = {2000: 2000, 3000: 3000, 3500: 3000}   # grupo de sorteio = base + posição (igual ao original)
NO_LOTTERY = -1                              # unknown_2c/3a/3c/4a = -1: fora do sorteio, aparece sempre
EXPEDITION_SHOPS = (1, 2, 3, 4, 5, 10, 11, 12, 13, 14)   # grupos (id // 1000) das lojas do Nightreign
FIELD_SHOPS = (1, 3, 4, 5)                     # lojas de campo (armas tipo 6 vendidas no jogo original)
GOODS_CONSUMABLE = "0"                       # goodsType: consumível
GOODS_EXTRA = {"14"}                         # goodsType: Pedras de Forja
GOODS_IDS_EXTRA = {10050}                    # Bolsa Pequena
EQUIP_GOODS, EQUIP_CUSTOM_WEAPON, EQUIP_ACCESSORY = "3", "6", "2"
TABLE_ACCESSORY = "4"                        # itemCategory da ItemTableParam: EquipParamAccessory
TOKEN_BASE = 2100000          # EquipParamGoods: fichas de arma (faixa livre; os textos usam os mesmos ids)
DROP_TABLE = 2100000          # ItemTableParam: grupo (várias linhas com o mesmo id) com as armas
DROP_LOT = 2100000            # ItemLotParam_enemy: lote do tesouro (sozinho: 2099999/2100001 não existem,
                              # senão o lote encadeia - testado na v1.8)
DROP_NPC = 10000000           # NpcParam do personagem que solta (c1000 do m12; rewardItemLot_2 original -1)
DROP_ENTITY = 12000201        # c1000_9003 do m12 (perto da graça 12002800; o jogo só desliga na porta do boss)
FLAG_BASE = 9430              # flag da arma k = 9430+k: bloco 9 (o mesmo das flags 9089-9099 do grupo 45000),
                              # trecho 9422-9800 sem uso em nenhum evento ou param do jogo
LOT_ITEM_TABLE = 7            # lotItemCategory: ItemTableParam
TABLE_CUSTOM_WEAPON = 6       # itemCategory da ItemTableParam: EquipParamCustomWeapon
TOKEN_TEMPLATE = 10050        # Bolsa Pequena: item simples, com categoria própria na grade da loja
TOKEN_SORT_BASE = 100000      # depois da Bolsa Pequena (sortId 1040)
TOKENS = []                   # [(ficha, flag, arma custom, arma base)] preenchido por build_shop
WEAPON_MODE = "loja"          # "loja": arma direto na loja (v1.15); "ficha": ficha -> tesouro no m12 (v1.8-v1.14)


def _load(clean, name):
    root = ET.parse(Path(clean) / f"{name}.param.xml").getroot()
    defaults = {f.get("name"): f.get("defaultValue") for f in root.find("fields")}
    rows = list(root.find("rows"))
    get = lambda r, k: r.get(k, defaults[k])
    return rows, get


def shop_pool(clean):
    """(goods_ids, custom_weapon_ids) na ordem em que entram na loja."""
    goods, gget = _load(clean, "EquipParamGoods")
    goods = {int(r.get("id")): r for r in goods}
    table, tget = _load(clean, "ItemTableParam")
    shops, sget = _load(clean, "ShopLineupParam")
    customs, cget = _load(clean, "EquipParamCustomWeapon")
    customs = {int(r.get("id")): r for r in customs}
    weapons, wget = _load(clean, "EquipParamWeapon")
    weapons = {int(r.get("id")): r for r in weapons}

    goods_src, custom_src, sold = set(), set(), set()
    for r in table:
        if tget(r, "disableParam_NT") == "1":
            continue
        cat, iid = tget(r, "itemCategory"), int(tget(r, "itemId"))
        if cat == "1":
            goods_src.add(iid)
        elif cat == "6":
            custom_src.add(iid)
    for r in shops:
        shop = int(r.get("id")) // 1000
        if shop not in EXPEDITION_SHOPS:
            continue
        et, iid = sget(r, "equipType"), int(sget(r, "equipId"))
        if et == EQUIP_GOODS:
            goods_src.add(iid)
        elif et == EQUIP_CUSTOM_WEAPON:
            custom_src.add(iid)
            if shop in FIELD_SHOPS:
                sold.add(iid)

    goods_ids = sorted(
        (i for i in goods_src if i in goods and
         (gget(goods[i], "goodsType") == GOODS_CONSUMABLE or gget(goods[i], "goodsType") in GOODS_EXTRA
          or i in GOODS_IDS_EXTRA)),
        key=lambda i: (int(gget(goods[i], "sortId")), i))

    # Uma versão por arma: a com mais tabelas de passivas (passivas aleatórias como um drop); no empate,
    # uma que as lojas de campo já vendem.
    best = {}
    for cid in custom_src:
        c = customs.get(cid)
        if c is None:
            continue
        target = int(cget(c, "targetWeaponId"))
        if target not in weapons:
            continue
        tables = sum(cget(c, f"attachEffectTableId_{k}") not in ("-1", "0") for k in range(1, 7))
        key = (tables, cid in sold, -cid)
        if target not in best or key > best[target][0]:
            best[target] = (key, cid)
    weapon_ids = [best[t][1] for t in sorted(best, key=lambda t: (int(wget(weapons[t], "sortId")), t))]
    return goods_ids, weapon_ids


def talisman_pool(clean, msg_dir):
    """Talismãs (EquipParamAccessory) que o jogo usa: os da ItemTableParam (categoria 4, ligados ou não) e
    os das lojas (equipType 2), que tenham nome em português. O jogo vende talismã direto na loja
    (linhas 1095-1097/5095-5098 com equipType 2), sem ficha."""
    import dcx, msgedit
    acc, aget = _load(clean, "EquipParamAccessory")
    acc = {int(r.get("id")): r for r in acc}
    table, tget = _load(clean, "ItemTableParam")
    shops, sget = _load(clean, "ShopLineupParam")
    src = {int(tget(r, "itemId")) for r in table if tget(r, "itemCategory") == TABLE_ACCESSORY}
    src |= {int(sget(r, "equipId")) for r in shops if sget(r, "equipType") == EQUIP_ACCESSORY}
    files = msgedit.bnd4_files(dcx.decompress((Path(msg_dir) / "porbr" / "item_dlc01.msgbnd.dcx").read_bytes()))
    names = {}
    for n, raw in files.items():
        if n.startswith("AccessoryName"):
            names.update({k: v for k, v in msgedit.read_fmg_full(raw).items() if v})
    ids = [i for i in src if i in acc and names.get(i)]
    return sorted(ids, key=lambda i: (int(aget(acc[i], "sortGroupId")), int(aget(acc[i], "sortId")), i))


def _in_shop(rid):
    return any(lo <= rid <= hi for lo, hi in SHOP_RANGES)


def build_shop(px, clean, log, load, msg_dir):
    """Troca as faixas SHOP_RANGES da ShopLineupParam (px: ParamXml) pela loja grátis e cria as fichas
    (EquipParamGoods), o grupo de armas (ItemTableParam), o lote (ItemLotParam_enemy) e o tesouro do
    NpcParam. load(nome) devolve o ParamXml editável."""
    goods_ids, weapon_ids = shop_pool(clean)
    goods = load("EquipParamGoods")
    lots = load("ItemLotParam_enemy")
    table = load("ItemTableParam")
    npc = load("NpcParam")
    customs, cget = _load(clean, "EquipParamCustomWeapon")
    customs = {int(r.get("id")): r for r in customs}
    weapons, wget = _load(clean, "EquipParamWeapon")
    weapons = {int(r.get("id")): r for r in weapons}
    TOKENS.clear()
    if WEAPON_MODE == "ficha":
        _build_tokens(weapon_ids, goods, lots, table, npc, customs, cget, weapons, wget)
    else:
        # Arma direto na loja (equipType 6 = EquipParamCustomWeapon, igual às linhas 3245/3745 do jogo).
        # Nos testes v1.4-v1.7 só a Caçador de Serpentes apareceu: é a ÚNICA arma com sellValue -1.
        # Mesma regra dos itens: sem valor de venda, todas aparecem. A compra é local (cada jogador
        # compra na própria tela), então funciona igual para host e cliente no coop.
        weps = load("EquipParamWeapon")
        bases = sorted({int(cget(customs[cid], "targetWeaponId")) for cid in weapon_ids})
        unsell_w = [b for b in bases if weps.get(b, "sellValue") != "-1"]
        for b in unsell_w:
            weps.set(b, "sellValue", -1)
        log(f"loja: {len(unsell_w)} armas ficaram sem valor de venda (vendidas direto, sem ficha)")

    # A loja esconde item cujo valor de venda (sellValue) é maior que o preço de compra (anti-exploração:
    # comprar por 0 e vender por runas). Conferido nos vídeos: todos os itens que apareceram têm
    # sellValue -1 e todos os que sumiram (fragmentos, bolus, comidas, dardos, sebos, Pedras de Forja)
    # têm sellValue > 0. Com preço 0, o item precisa de sellValue -1 (= não vende), igual aos que aparecem.
    unsell = [i for i in goods_ids if goods.get(i, "sellValue") != "-1"]
    for i in unsell:
        goods.set(i, "sellValue", -1)
    log(f"loja: {len(unsell)} itens ficaram sem valor de venda para aparecerem na loja de preço 0")

    talismans = talisman_pool(clean, msg_dir)
    accs = load("EquipParamAccessory")
    unsell_acc = [i for i in talismans if accs.get(i, "sellValue") not in ("-1", "0")]
    for i in unsell_acc:
        accs.set(i, "sellValue", -1)       # mesma regra da loja: valor de venda acima do preço esconde

    entries = ([(EQUIP_GOODS, i) for i in goods_ids] + [(EQUIP_ACCESSORY, i) for i in talismans]
               + ([(EQUIP_GOODS, t[0]) for t in TOKENS] if WEAPON_MODE == "ficha"
                  else [(EQUIP_CUSTOM_WEAPON, cid) for cid in weapon_ids]))
    for lo, hi in SHOP_RANGES:
        if len(entries) > hi - lo + 1:
            raise ValueError(f"loja: {len(entries)} itens não cabem na faixa {lo}..{hi}")
    removed = px.remove_rows(_in_shop)
    for lo, _hi in SHOP_RANGES:
        for n, (etype, eid) in enumerate(entries):
            px.add_row(lo + n, {
                "disableParam_NT": 0, "equipId": eid, "value": 0, "equipType": etype,
                "eventFlag_forStock": 0, "eventFlag_forRelease": 0, "sellQuantity": -1,
                "unknown_2c": NO_LOTTERY, "unknown_3a": NO_LOTTERY,
                "unknown_3c": NO_LOTTERY, "unknown_4a": NO_LOTTERY,
            })
    faixas = ", ".join(f"{lo}..{hi}" for lo, hi in SHOP_RANGES)
    log(f"loja grátis ({faixas}): {len(goods_ids)} itens + {len(talismans)} talismãs + {len(weapon_ids)} armas "
        f"({'fichas' if WEAPON_MODE == 'ficha' else 'direto'}) "
        f"(substituiu {removed} linhas originais)")
    return len(goods_ids), len(TOKENS)


def _build_tokens(weapon_ids, goods, lots, table, npc, customs, cget, weapons, wget):
    """Modo antigo (v1.8-v1.14): uma ficha por arma que vira tesouro no m12. Só funcionava no host."""
    template = {k: v for k, v in goods.rows[TOKEN_TEMPLATE].attrib.items() if k != "id"}
    if len(weapon_ids) > 9800 - FLAG_BASE + 1:
        raise ValueError("loja: armas demais para o trecho de flags 9430-9800")
    for rid in (DROP_LOT - 1, DROP_LOT, DROP_LOT + 1):
        if rid in lots.rows:
            raise ValueError(f"loja: lote {rid} já existe na ItemLotParam_enemy")
    if DROP_TABLE in table.rows:
        raise ValueError(f"loja: grupo {DROP_TABLE} já existe na ItemTableParam")
    if npc.get(DROP_NPC, "rewardItemLot_2") != "-1":
        raise ValueError(f"loja: NpcParam {DROP_NPC} já tem rewardItemLot_2")

    rows = []
    for k, cid in enumerate(weapon_ids):
        token, flag = TOKEN_BASE + k, FLAG_BASE + k
        base = int(cget(customs[cid], "targetWeaponId"))
        goods.add_row(token, {**template, "iconId": wget(weapons[base], "iconId"),
                              "sortId": TOKEN_SORT_BASE + k, "maxNum": 1})   # 1 por vez: 99 fichas = 99 recompensas
        rows.append({"disableParam_NT": 0, "itemCategory": TABLE_CUSTOM_WEAPON, "itemId": cid,
                     "chanceWeight": 100, "quantity": 1, "eventFlagId": flag})
        TOKENS.append((token, flag, cid, base))
    table.add_group(DROP_TABLE, rows)
    lots.add_row(DROP_LOT, {"lotItemId01": DROP_TABLE, "lotItemCategory01": LOT_ITEM_TABLE,
                            "lotItemBasePoint01": 1000, "lotItemNum01": 1})
    npc.set(DROP_NPC, "rewardItemLot_2", DROP_LOT)


# ---------- textos das fichas ----------

MSG_LANGS = ("porbr", "engus")
TOKEN_INFO = {
    "porbr": "Ficha de arma. Ao comprar, vira a arma (com passivas aleatórias).",
    "engus": "Weapon token. Turns into the weapon (with random passives) when bought.",
}


def build_msgs(msg_dir, out_dir, log):
    """Grava msg/<idioma>/item_dlc01.msgbnd.dcx com o nome (o da arma) e a descrição de cada ficha."""
    import dcx, msgedit
    if not TOKENS:
        return
    for lang in MSG_LANGS:
        raw = (Path(msg_dir) / lang / "item_dlc01.msgbnd").read_bytes()
        template = (Path(msg_dir) / lang / "item_dlc01.msgbnd.dcx").read_bytes()
        msgedit.selftest(raw)
        files = msgedit.bnd4_files(raw)
        wnames = {}
        for n in ("WeaponName.fmg", "WeaponName_dlc01.fmg"):
            if n in files:
                wnames.update({k: v for k, v in msgedit.read_fmg_full(files[n]).items() if v})
        names = msgedit.read_fmg_full(files["GoodsName.fmg"])
        info = msgedit.read_fmg_full(files["GoodsInfo.fmg"])
        clash = [t for t, *_ in TOKENS if t in names or t in info]
        if clash:
            raise ValueError(f"textos: ids de ficha já usados em {lang}: {clash[:5]}")
        missing = 0
        for token, _lot, _cid, base in TOKENS:
            name = wnames.get(base)
            if name is None:
                missing += 1
                name = f"#{base}"
            names[token] = name
            info[token] = TOKEN_INFO[lang]
        new = msgedit.repack_bnd4(raw, {
            "GoodsName.fmg": msgedit.write_fmg(names, files["GoodsName.fmg"]),
            "GoodsInfo.fmg": msgedit.write_fmg(info, files["GoodsInfo.fmg"]),
        })
        # conferência: relê o pacote novo
        check = msgedit.bnd4_files(new)
        back = msgedit.read_fmg_full(check["GoodsName.fmg"])
        if any(back.get(t) != names[t] for t, *_ in TOKENS):
            raise RuntimeError(f"textos: releitura de {lang} não confere")
        dst = Path(out_dir) / "msg" / lang / "item_dlc01.msgbnd.dcx"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(dcx.compress(new, template))
        log(f"textos {lang}: {len(TOKENS)} fichas com nome" + (f" ({missing} sem nome no jogo)" if missing else ""))
