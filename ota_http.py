# ota_http.py
import gc
import socket
import ssl

_CA = None


def _ca():
    global _CA
    if _CA is None:
        with open("cert.pem", "rb") as f:  # CA qui a émis le cert du serveur
            _CA = f.read()
    return _CA


def _split(url):
    rest = url.split("://", 1)[1]
    i = rest.find("/")
    hostport, path = (rest, "/") if i < 0 else (rest[:i], rest[i:])
    host, _, port = hostport.partition(":")
    return host, int(port) if port else 443, path


def _open(url, auth=None):
    host, port, path = _split(url)
    ai = socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)[0]
    s = socket.socket(ai[0], socket.SOCK_STREAM, ai[2])
    s.settimeout(20)
    s.connect(ai[-1])

    try:
        proto = ssl.PROTOCOL_TLS_CLIENT
    except AttributeError:  # builds plus anciennes
        proto = ssl.PROTOCOL_TLS
    ctx = ssl.SSLContext(proto)
    ctx.verify_mode = ssl.CERT_NONE
    # ctx.load_verify_locations(cadata=_ca())
    ss = ctx.wrap_socket(s, server_hostname=host)  # SNI + vérif du nom

    req = "GET %s HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n" % (path, host)
    if auth:
        req += "Authorization: Basic %s\r\n" % auth
    ss.write(req.encode() + b"\r\n")
    return ss


def _head(ss):
    buf = b""
    while b"\r\n\r\n" not in buf:
        chunk = ss.read(256)
        if not chunk:
            raise OSError("fin de flux avant les en-têtes")
        buf += chunk
    head, rest = buf.split(b"\r\n\r\n", 1)
    lines = head.split(b"\r\n")
    status = int(lines[0].split(b" ")[1])
    length = None
    for l in lines[1:]:
        k, _, v = l.partition(b":")
        k = k.strip().lower()
        if k == b"content-length":
            length = int(v)
        elif k == b"transfer-encoding" and b"chunked" in v.lower():
            raise OSError("chunked non géré")
    return status, length, rest


def get_bytes(url, auth=None, limit=65536):
    ss = _open(url, auth)
    try:
        status, length, rest = _head(ss)
        if status != 200:
            raise OSError("HTTP", status)
        if length is not None and length > limit:
            raise OSError("réponse trop grosse")
        out = bytearray(rest)
        while length is None or len(out) < length:
            chunk = ss.read(1024)
            if not chunk:
                break
            out += chunk
        return bytes(out)
    finally:
        ss.close()
        gc.collect()


def get_to_file(url, path, auth=None, hasher=None, progress=None):
    """Télécharge dans `path`. Retourne le nombre d'octets écrits."""
    ss = _open(url, auth)
    n = 0
    try:
        status, length, rest = _head(ss)
        if status != 200:
            raise OSError("HTTP", status)
        with open(path, "wb") as f:
            if rest:
                f.write(rest)
                if hasher:
                    hasher.update(rest)
                n += len(rest)
            while length is None or n < length:
                chunk = ss.read(1024)
                if not chunk:
                    break
                f.write(chunk)
                if hasher:
                    hasher.update(chunk)
                n += len(chunk)
                if progress:
                    progress(n, length)
    finally:
        ss.close()
        gc.collect()
    if length is not None and n != length:
        raise OSError("téléchargement incomplet", n, length)
    return n
