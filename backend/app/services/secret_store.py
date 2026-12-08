"""Encryption helpers for the user-supplied model API key.

Primary implementation uses Windows DPAPI (``CryptProtectData``) so the
ciphertext can only be decrypted by the same Windows user account.  On other
platforms a Fernet key file (0600, git-ignored) is used when ``cryptography``
is available; otherwise encryption fails loudly instead of storing plaintext.

Ciphertext is always prefixed with the scheme so a future migration can
re-encrypt rows transparently:

    dpapi:<base64>
    fernet:<token>
"""

from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes as wintypes
import os
import sys
from pathlib import Path

from app.config import BASE_DIR

SECRETS_DIR = BASE_DIR / ".secrets"
FERNET_KEY_FILE = SECRETS_DIR / "ai_key.bin"
KEY_PREFIX_DPAPI = "dpapi:"
KEY_PREFIX_FERNET = "fernet:"
CRYPTPROTECT_UI_FORBIDDEN = 0x1


class SecretStoreError(RuntimeError):
    """Raised when the platform cannot provide protected key storage."""


class _DataBlob(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def _make_blob(data: bytes) -> tuple[_DataBlob, ctypes.Array]:
    buffer = ctypes.create_string_buffer(data, len(data))
    blob = _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    return blob, buffer


def _dpapi_available() -> bool:
    return sys.platform == "win32"


def _dpapi_protect(plaintext: bytes) -> bytes:
    crypt32 = ctypes.windll.crypt32  # type: ignore[attr-defined]
    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    in_blob, _in_buffer = _make_blob(plaintext)
    out_blob = _DataBlob()
    ok = crypt32.CryptProtectData(
        ctypes.byref(in_blob),
        None,
        None,
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(out_blob),
    )
    if not ok:
        raise SecretStoreError("DPAPI 加密失败")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _dpapi_unprotect(ciphertext: bytes) -> bytes:
    crypt32 = ctypes.windll.crypt32  # type: ignore[attr-defined]
    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    in_blob, _in_buffer = _make_blob(ciphertext)
    out_blob = _DataBlob()
    ok = crypt32.CryptUnprotectData(
        ctypes.byref(in_blob),
        None,
        None,
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(out_blob),
    )
    if not ok:
        raise SecretStoreError("DPAPI 解密失败（密钥可能由其他 Windows 用户创建）")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)


def _fernet():
    try:
        from cryptography.fernet import Fernet  # type: ignore[import-not-found]
    except ImportError as exc:  # pragma: no cover - only on non-Windows
        raise SecretStoreError(
            "当前平台缺少 DPAPI，且未安装 cryptography，无法安全保存 API Key"
        ) from exc
    SECRETS_DIR.mkdir(parents=True, exist_ok=True)
    if FERNET_KEY_FILE.exists():
        key = FERNET_KEY_FILE.read_bytes()
    else:
        key = Fernet.generate_key()
        FERNET_KEY_FILE.write_bytes(key)
        try:
            os.chmod(FERNET_KEY_FILE, 0o600)
        except OSError:  # pragma: no cover - best effort on Windows
            pass
    return Fernet(key)


def encrypt_secret(plaintext: str) -> str:
    if not plaintext:
        return ""
    raw = plaintext.encode("utf-8")
    if _dpapi_available():
        return KEY_PREFIX_DPAPI + base64.b64encode(_dpapi_protect(raw)).decode("ascii")
    token = _fernet().encrypt(raw).decode("ascii")
    return KEY_PREFIX_FERNET + token


def decrypt_secret(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    if ciphertext.startswith(KEY_PREFIX_DPAPI):
        payload = base64.b64decode(ciphertext[len(KEY_PREFIX_DPAPI) :])
        return _dpapi_unprotect(payload).decode("utf-8")
    if ciphertext.startswith(KEY_PREFIX_FERNET):
        token = ciphertext[len(KEY_PREFIX_FERNET) :].encode("ascii")
        return _fernet().decrypt(token).decode("utf-8")
    raise SecretStoreError("无法识别的密钥存储格式")


def key_scheme(ciphertext: str) -> str:
    if ciphertext.startswith(KEY_PREFIX_DPAPI):
        return "dpapi"
    if ciphertext.startswith(KEY_PREFIX_FERNET):
        return "fernet"
    return "unknown"


def mask_key(plaintext: str) -> str:
    """Return a display-safe mask; never the full key."""
    key = (plaintext or "").strip()
    if not key:
        return ""
    if len(key) <= 8:
        return "*" * len(key)
    return f"{key[:4]}***{key[-4:]}"


__all__ = [
    "SecretStoreError",
    "encrypt_secret",
    "decrypt_secret",
    "key_scheme",
    "mask_key",
]
