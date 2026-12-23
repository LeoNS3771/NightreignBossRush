"""
Extrator SOMENTE-LEITURA de arquivos dos .bhd/.bdt do Nightreign (formato BHD5 do Elden Ring).
Uso: python bhd_extract.py <pasta_do_jogo> <saida> <padrão> [padrão...]
  padrão = prefixo de caminho do dicionário, ex.: /event/
Chaves públicas RSA e dicionário de nomes: UXM Selective Unpack (tools/ref).
Não modifica nenhum arquivo do jogo.
"""
import json, struct, sys, os
from pathlib import Path
from Crypto.PublicKey import RSA
from Crypto.Cipher import AES

ROOT = Path(__file__).resolve().parent.parent
REF = ROOT / "tools" / "ref"


def path_hash(path):
    path = path.replace("\\", "/").lower()
    if not path.startswith("/"):
        path = "/" + path
    h = 0
    for c in path:
        h = (h * 0x85 + ord(c)) & 0xFFFFFFFFFFFFFFFF
    return h


def rsa_decrypt_file(data, pem):
    key = RSA.import_key(pem)
    n, e = key.n, key.e
    ksize = (n.bit_length() + 7) // 8
    outsize = ksize - 1
    out = bytearray()
    for off in range(0, len(data), ksize):
        block = data[off:off + ksize]
        m = pow(int.from_bytes(block, "big"), e, n)
        out += m.to_bytes(outsize, "big")
    return bytes(out)


def read_bhd5(raw):
    if raw[:4] != b"BHD5":
        raise ValueError("BHD5 inválido")
    bucket_count, buckets_off = struct.unpack_from("<ii", raw, 16)
    entries = {}
    for b in range(bucket_count):
        count, off = struct.unpack_from("<ii", raw, buckets_off + b * 8)
        for i in range(count):
            p = off + i * 40
            h, padded, unpadded, foff, sha_off, aes_off = struct.unpack_from("<QiiqqQ", raw, p)
            aes = None
            if aes_off:
                k = raw[aes_off:aes_off + 16]
                n = struct.unpack_from("<i", raw, aes_off + 16)[0]
                ranges = [struct.unpack_from("<qq", raw, aes_off + 20 + r * 16) for r in range(n)]
                aes = (k, ranges)
            entries[h] = (padded, unpadded, foff, aes)
    return entries


def extract(game_dir, out_dir, patterns):
    game_dir, out_dir = Path(game_dir), Path(out_dir)
    keys = json.load(open(REF / "nr_bhd_keys.json"))
    names = [l.strip() for l in open(REF / "EldenRingNightreignDictionary.txt", encoding="utf-8")
             if l.strip().startswith("/")]
    wanted = {path_hash(n): n for n in names if any(n.lower().startswith(p.lower()) for p in patterns)}
    print(f"{len(wanted)} arquivos procurados")
    found = 0
    for arch, pem in keys.items():
        bhd = game_dir / (arch.replace("\\\\", "/").replace("\\", "/").lower() + ".bhd")
        if not bhd.exists():
            bhd = game_dir / (arch.lower() + ".bhd")
        if not bhd.exists():
            print("sem", bhd)
            continue
        raw = rsa_decrypt_file(bhd.read_bytes(), pem.replace("\\n", "\n"))
        entries = read_bhd5(raw)
        bdt = bhd.with_suffix(".bdt")
        with open(bdt, "rb") as fh:
            for h, name in wanted.items():
                if h not in entries:
                    continue
                padded, unpadded, foff, aes = entries[h]
                fh.seek(foff)
                data = bytearray(fh.read(padded))
                if aes:
                    k, ranges = aes
                    c = AES.new(k, AES.MODE_ECB)
                    for s, e in ranges:
                        if s == -1 or e <= s:
                            continue
                        data[s:e] = c.decrypt(bytes(data[s:e]))
                if unpadded and unpadded < len(data):
                    data = data[:unpadded]
                dst = out_dir / name.lstrip("/")
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(bytes(data))
                found += 1
        print(f"{arch}: {len(entries)} entradas")
    print(f"extraídos {found}/{len(wanted)}")


if __name__ == "__main__":
    extract(sys.argv[1], sys.argv[2], sys.argv[3:])
