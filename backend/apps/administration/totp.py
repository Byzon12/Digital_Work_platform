import base64
import hashlib
import hmac
import struct
import time

from django.conf import settings


def secret_for(username):
    master = settings.ADMIN_MFA_MASTER_KEY.encode("utf-8")
    if not master:
        return b""
    return hmac.new(master, b"dwp-admin-totp:" + username.strip().lower().encode("utf-8"), hashlib.sha256).digest()


def code_for(secret, timestamp=None):
    counter = int((timestamp if timestamp is not None else time.time()) // 30)
    digest = hmac.new(secret, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(number % 1_000_000).zfill(6)


def verify_code(username, submitted, timestamp=None):
    secret = secret_for(username)
    if not secret or not submitted or len(submitted) != 6 or not submitted.isdigit():
        return False
    now = timestamp if timestamp is not None else time.time()
    return any(hmac.compare_digest(code_for(secret, now + offset * 30), submitted) for offset in (-1, 0, 1))


def provisioning_secret(username):
    return base64.b32encode(secret_for(username)).decode("ascii").rstrip("=")
