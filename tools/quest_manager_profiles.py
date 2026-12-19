"""Optional current-user Windows DPAPI connection profile.

No plaintext file, no fallback key, no network, no automatic connection.
Reference: Microsoft CryptProtectData / CryptUnprotectData documentation.
A compromised process under the same Windows account can still decrypt.
"""
import ctypes
from ctypes import wintypes
from dataclasses import asdict
import json
import os
from pathlib import Path
import tempfile

from quest_manager_db import ConnectionInput
from quest_manager_review import ReviewError

MAX_BLOB = 128 * 1024
FIELDS = {"host", "port", "database", "user", "ca", "password"}
MAGIC = b"NQPROFILE1\n"


class DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


def supported():
    return os.name == "nt"


def profile_path():
    base = os.environ.get("LOCALAPPDATA")
    if not supported() or not base or not Path(base).is_absolute():
        raise ReviewError("Secure saved connections require Windows local application data.")
    return Path(base) / "NAXX Quest Manager" / "connection.dpapi"


def _dpapi(data, decrypt=False):
    if not supported():
        raise ReviewError("Windows credential protection unavailable; nothing saved.")
    if not data or len(data) > MAX_BLOB:
        raise ReviewError("Invalid protected connection data.")
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    ptr = ctypes.POINTER(DataBlob)
    protect = crypt.CryptProtectData
    protect.argtypes = [ptr, wintypes.LPCWSTR, ptr, ctypes.c_void_p,
                        ctypes.c_void_p, wintypes.DWORD, ptr]
    protect.restype = wintypes.BOOL
    unprotect = crypt.CryptUnprotectData
    unprotect.argtypes = [ptr, ctypes.c_void_p, ptr, ctypes.c_void_p,
                          ctypes.c_void_p, wintypes.DWORD, ptr]
    unprotect.restype = wintypes.BOOL
    free = kernel.LocalFree
    free.argtypes = [ctypes.c_void_p]
    free.restype = ctypes.c_void_p
    buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source = DataBlob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte)))
    output = DataBlob()
    try:
        # UI forbidden, current-user scope (never LOCAL_MACHINE).
        operation = unprotect if decrypt else protect
        ok = operation(ctypes.byref(source), None, None, None, None, 1,
                       ctypes.byref(output))
        if not ok or not output.pbData or not 0 < output.cbData <= MAX_BLOB:
            raise ReviewError("Windows could not protect or unlock the saved connection.")
        return ctypes.string_at(output.pbData, output.cbData)
    finally:
        ctypes.memset(buf, 0, len(data))
        if output.pbData:
            if decrypt:
                ctypes.memset(output.pbData, 0, output.cbData)
            free(ctypes.cast(output.pbData, ctypes.c_void_p))


def endpoint(profile):
    return (profile.host, profile.port, profile.database, profile.user, profile.ca)


def requires_reentry(candidate, loaded):
    return (loaded is not None and endpoint(candidate) != endpoint(loaded)
            and candidate.password == loaded.password)


def verified_review(records):
    # read_world returns excluded-only results without connecting. Every
    # other result can be returned only after verified TLS and grants.
    return any(row.get("status") in ("Review required", "Not found")
               for row in records)


def save(profile, path=None):
    profile.validate()
    target = profile_path() if path is None else Path(path)
    # Encrypt the entire connection, including host and username.
    payload = json.dumps({"version": 1, "connection": asdict(profile)},
                         ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    protected = MAGIC + _dpapi(payload)
    if len(protected) > MAX_BLOB:
        raise ReviewError("Saved connection is too large.")
    tmp = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".connection-",
                                         suffix=".tmp", delete=False) as stream:
            tmp = Path(stream.name)
            stream.write(protected)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, target)
    except OSError:
        raise ReviewError("Unable to save protected connection locally.") from None
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


def load(path=None):
    target = profile_path() if path is None else Path(path)
    try:
        with target.open("rb") as stream:
            protected = stream.read(MAX_BLOB + 1)
        if len(protected) > MAX_BLOB or not protected.startswith(MAGIC):
            raise ReviewError("Saved connection format is invalid.")
        data = json.loads(_dpapi(protected[len(MAGIC):], decrypt=True))
        if (not isinstance(data, dict) or set(data) != {"version", "connection"}
                or type(data["version"]) is not int or data["version"] != 1
                or not isinstance(data["connection"], dict)
                or set(data["connection"]) != FIELDS
                or any(not isinstance(data["connection"][k], str)
                       for k in FIELDS - {"port"})
                or type(data["connection"]["port"]) is not int):
            raise ReviewError("Saved connection format is invalid.")
        profile = ConnectionInput(**data["connection"])
        profile.validate()
        return profile
    except (OSError, ValueError, TypeError, UnicodeError):
        # No raw decrypted data, path or credentials in error messages.
        raise ReviewError("Unable to load protected connection; re-enter details.") from None


def forget(path=None):
    target = profile_path() if path is None else Path(path)
    try:
        target.unlink(missing_ok=True)
    except OSError:
        raise ReviewError("Unable to remove saved connection.") from None
