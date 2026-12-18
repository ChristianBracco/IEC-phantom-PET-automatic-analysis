"""
Decifra (o cifra) la password di servizio riportata nelle istruzioni.

Uso:
    python decripta_password.py            -> chiede la chiave e mostra la password
    python decripta_password.py --cifra    -> cifra una nuova password

La chiave non e' salvata da nessuna parte: va comunicata a voce o tramite canale sicuro.
Solo libreria standard: PBKDF2-HMAC-SHA256 (200 000 iterazioni) per derivare le chiavi,
cifratura a flusso HMAC-SHA256 in modalita' contatore, autenticazione HMAC-SHA256.
Una chiave sbagliata viene riconosciuta (non restituisce una password falsa).
"""
import base64
import getpass
import hashlib
import hmac
import os
import sys

# Password di servizio Philips (utente olevel_service), cifrata
CIFRATO = "v1:kbzUOgVpyArMcVrUTvUGwFuEQSuhVTwlsgqCCRDXzvwdrcsnfRQ="

ITER = 200_000


def _keys(chiave, salt):
    k = hashlib.pbkdf2_hmac("sha256", chiave.encode("utf-8"), salt, ITER, dklen=64)
    return k[:32], k[32:]


def _stream(k_enc, n):
    out, i = b"", 0
    while len(out) < n:
        out += hmac.new(k_enc, i.to_bytes(8, "big"), hashlib.sha256).digest()
        i += 1
    return out[:n]


def cifra(testo, chiave):
    salt = os.urandom(16)
    k_enc, k_mac = _keys(chiave, salt)
    pt = testo.encode("utf-8")
    ct = bytes(a ^ b for a, b in zip(pt, _stream(k_enc, len(pt))))
    tag = hmac.new(k_mac, salt + ct, hashlib.sha256).digest()[:16]
    return "v1:" + base64.b64encode(salt + ct + tag).decode()


def decifra(dato, chiave):
    if not dato.startswith("v1:"):
        raise ValueError("formato non riconosciuto")
    raw = base64.b64decode(dato[3:])
    salt, ct, tag = raw[:16], raw[16:-16], raw[-16:]
    k_enc, k_mac = _keys(chiave, salt)
    if not hmac.compare_digest(tag, hmac.new(k_mac, salt + ct, hashlib.sha256).digest()[:16]):
        raise ValueError("chiave errata")
    return bytes(a ^ b for a, b in zip(ct, _stream(k_enc, len(ct)))).decode("utf-8")


if __name__ == "__main__":
    if "--cifra" in sys.argv:
        pw = getpass.getpass("Password da cifrare: ")
        key = getpass.getpass("Chiave: ")
        if key != getpass.getpass("Ripeti chiave: "):
            sys.exit("Le chiavi non coincidono.")
        print("Testo cifrato da copiare nelle istruzioni e in CIFRATO:\n" + cifra(pw, key))
    else:
        try:
            print("Password:", decifra(CIFRATO, getpass.getpass("Chiave: ")))
        except ValueError as e:
            sys.exit(f"Errore: {e}")
