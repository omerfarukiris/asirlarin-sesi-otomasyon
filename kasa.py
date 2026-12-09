"""Media files kept in the repo's releases are encrypted (10 Dec 2026: the repo became public so the cloud
has unlimited minutes; music is licensed/copyrighted and unpublished videos must not be downloadable).

Key: env MEDYA_KEY (GitHub secret) or ~/.config/huzur-notlar/medya.key. Never printed.
Files are Fernet tokens; a file that is not one (uploaded before 10 Dec) is read as it is.
"""
import os
from pathlib import Path

KEY_FILE = Path.home() / ".config" / "huzur-notlar" / "medya.key"
MAGIC = b"gAAAAA"   # every Fernet token starts with this (version byte + timestamp, base64)


def _fernet():
    from cryptography.fernet import Fernet
    key = os.environ.get("MEDYA_KEY") or (KEY_FILE.read_text().strip() if KEY_FILE.exists() else "")
    if not key:
        raise RuntimeError("MEDYA_KEY yok: medya dosyaları şifrelenmeden yüklenmez (depo herkese açık)")
    return Fernet(key.encode())


def sifreli_kopya(path, out):
    """Write an encrypted copy of `path` to `out`."""
    Path(out).write_bytes(_fernet().encrypt(Path(path).read_bytes()))
    return Path(out)


def coz(path):
    """Decrypt a downloaded file in place (plain files from before the switch are left alone)."""
    p = Path(path)
    data = p.read_bytes()
    if data[:6] == MAGIC:
        p.write_bytes(_fernet().decrypt(data))
    return p
