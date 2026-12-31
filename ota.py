# ota.py
import binascii
import gc
import hashlib
import json
import os

import machine

import ota_http

SERVEUR = "https://36cny6j6.fbxos.fr:57043/"

UPLOAD_BASE = f"{SERVEUR}/devices"
BASE = f"{SERVEUR}ota/"
STATE = "/ota_state.json"
DEVICE = ''
AUTH = None


class FakeLoggin:

    def log(self, _):
        pass


def sha256_hex_bytes(data):
    return binascii.hexlify(hashlib.sha256(data).digest())  # -> bytes ASCII


def sha256_hex(data):
    return binascii.hexlify(hashlib.sha256(data).digest()).decode()


def _sha256_hex(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
        """while True:
            b = f.read(1024)
            if not b: break
            h.update(b)"""
    return binascii.hexlify(h.digest()).decode()


def _load_state():
    try:
        with open(STATE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"version": None}


def rename(todo):
    for tmp, dst in todo:
        try:
            os.rename(tmp, dst)
        except OSError:
            os.remove(dst)
            os.rename(tmp, dst)


def check_and_apply(loggin, alerte=None):

    if loggin is None:
        loggin = FakeLoggin()

    loggin.log(f"get file {BASE}version.json")
    man = json.loads(ota_http.get_bytes(BASE + "version.json"))
    if _load_state().get("version") == man["version"]:
        loggin.log("No update needed")
        return False
    if alerte is not None:
        alerte.alerte(
            "Mise à jour en cours. Ne pas éteindre ! Redémarrage automatique en fin de processus",
            timeout=5)
    todo = []
    for path, meta in man["files"].items():
        dst = "/" + path
        try:
            if _sha256_hex(dst) == meta["sha256"]:
                loggin.log(f"{path} : up to date")
                continue
        except OSError:
            pass
        loggin.log(f">>> download {path}")
        tmp = dst + ".new"
        h = hashlib.sha256()
        ota_http.get_to_file(BASE + path, tmp, hasher=h)
        sha = _sha256_hex(tmp)
        if sha != meta["sha256"]:
            os.remove(tmp)
            loggin.log(f"!!! Upload error : {path}")
            raise OSError("hash", path)
        todo.append((tmp, dst))

    rename(todo)

    for path in man.get("delete", []):
        try:
            os.remove("/" + path)
        except OSError:
            pass

    # Changement de version détecté = reset device
    with open(STATE, "w") as f:
        json.dump({"version": man["version"]}, f)
    # Si juste changement de version sans changement de fichier
    if len(todo) == 0:
        return False
    gc.collect()
    machine.reset()


def upload_file(local_path, remote_name):
    """Envoie /spool/<remote_name> vers le serveur. Nom fixe, pas de chemin arbitraire."""
    if "/" in remote_name or ".." in remote_name:
        raise ValueError("nom refusé")
    url = UPLOAD_BASE + DEVICE + "/" + remote_name
    return ota_http.put_file(url,
                             local_path,
                             auth=AUTH,
                             content_type="application/octet-stream")
