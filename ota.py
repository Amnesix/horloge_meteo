# ota.py
import gc
import hashlib
import json
import os

import machine

import ota_http

BASE = "https://36cny6j6.fbxos.fr:57043/ota/"
STATE = "/ota_state.json"

import binascii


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


def check_and_apply(loggin):

    class fake_loggin:

        def log(self, _):
            pass

    if loggin is None:
        loggin = fake_loggin()
    # print("check_and_apply()++")
    loggin.log(f"get file {BASE}version.json")
    man = json.loads(ota_http.get_bytes(BASE + "version.json"))
    if _load_state().get("version") == man["version"]:
        loggin.log("No update needed")
        # print("check_and_apply()--")
        return False

    todo = []
    for path, meta in man["files"].items():
        dst = "/" + path
        try:
            if _sha256_hex(dst) == meta["sha256"]:
                loggin.log(f"{path} : up to date")
                continue
        except OSError:
            pass
        loggin.log(f"download {path}")
        tmp = dst + ".new"
        h = hashlib.sha256()
        ota_http.get_to_file(BASE + path, tmp, hasher=h)
        sha = _sha256_hex(tmp)
        if sha != meta["sha256"]:
            # print(f'{path} : {sha} / {meta["sha256"]}')
            os.remove(tmp)
            raise OSError("hash", path)
        # print(f'{path} : append to update list')
        todo.append((tmp, dst))

    for tmp, dst in todo:
        try:
            os.rename(tmp, dst)
        except OSError:
            os.remove(dst)
            os.rename(tmp, dst)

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
