"""Testa chaves AES de regulation.bin. usage: regcrypt.py file [file...]"""
import sys
from Crypto.Cipher import AES
ER_KEY = bytes.fromhex("99BFFC366A6BC8C6F5827D093602D676C42892A01C207FB024D3AF4E493FEF99")
def try_key(data, key):
    iv, body = data[:16], data[16:]
    n = len(body) - len(body) % 16
    pt = AES.new(key, AES.MODE_CBC, iv).decrypt(body[:64])
    return pt[:4]
for f in sys.argv[1:]:
    d = open(f, 'rb').read()
    print(f, len(d), 'raw head', d[:4], 'ER-key head', try_key(d, ER_KEY))
