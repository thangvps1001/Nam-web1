"""Key bản quyền offline (dùng khi bán tool).

- Người bán giữ khoá bí mật (tools/keygen.py tạo), app chỉ chứa khoá công khai `license_pub.pem`.
- Key = chữ ký Ed25519 trên {mã máy, hạn dùng, tên khách}. Khoá theo máy, có hạn hoặc vĩnh viễn.
- Nếu bản build KHÔNG kèm `license_pub.pem` thì không kiểm tra key (bản dùng riêng).

Lưu ý: đây là bảo vệ cơ bản. Ứng dụng Python có thể bị dịch ngược; muốn chặt hơn cần thêm
obfuscation (ví dụ PyArmor) hoặc kiểm tra key qua máy chủ.
"""
from __future__ import annotations

import base64
import hashlib
import json
import platform
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .paths import data_dir

PUB_KEY_FILE = Path(__file__).with_name("license_pub.pem")


def _raw_machine_id() -> str:
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography",
                                0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
                return winreg.QueryValueEx(k, "MachineGuid")[0]
        except Exception:
            pass
    for p in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        try:
            return Path(p).read_text().strip()
        except Exception:
            continue
    if sys.platform == "darwin":
        try:
            out = subprocess.run(["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"], capture_output=True, text=True).stdout
            for line in out.splitlines():
                if "IOPlatformUUID" in line:
                    return line.split('"')[-2]
        except Exception:
            pass
    return f"{platform.node()}-{uuid.getnode()}"


def machine_id() -> str:
    """Mã máy ngắn (16 ký tự) để khách gửi cho người bán."""
    h = hashlib.sha256(("namvoice:" + _raw_machine_id()).encode()).hexdigest().upper()
    return "-".join(h[i:i + 4] for i in range(0, 16, 4))


@dataclass
class LicenseInfo:
    valid: bool
    customer: str = ""
    expires: float = 0.0      # 0 = vĩnh viễn
    reason: str = ""

    def describe(self) -> str:
        if not self.valid:
            return self.reason
        exp = "vĩnh viễn" if not self.expires else "đến " + time.strftime("%d/%m/%Y", time.localtime(self.expires))
        return f"Bản quyền: {self.customer} · {exp}"


def enforcement_enabled() -> bool:
    return PUB_KEY_FILE.exists()


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def verify(key: str, mid: Optional[str] = None, pub_pem: Optional[bytes] = None) -> LicenseInfo:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.serialization import load_pem_public_key

    try:
        payload_b64, sig_b64 = key.strip().split(".")
        payload = _b64d(payload_b64)
        pub = load_pem_public_key(pub_pem or PUB_KEY_FILE.read_bytes())
        pub.verify(_b64d(sig_b64), payload)
        data = json.loads(payload)
    except InvalidSignature:
        return LicenseInfo(False, reason="Key không hợp lệ.")
    except Exception:
        return LicenseInfo(False, reason="Key sai định dạng.")
    if data.get("m") != (mid or machine_id()):
        return LicenseInfo(False, reason="Key không dành cho máy này.")
    exp = float(data.get("e", 0))
    if exp and time.time() > exp:
        return LicenseInfo(False, customer=data.get("c", ""), expires=exp, reason="Key đã hết hạn.")
    return LicenseInfo(True, customer=data.get("c", ""), expires=exp)


def _key_file() -> Path:
    return data_dir() / "license.key"


def load_saved() -> LicenseInfo:
    try:
        return verify(_key_file().read_text("utf-8"))
    except FileNotFoundError:
        return LicenseInfo(False, reason="Chưa kích hoạt bản quyền.")


def activate(key: str) -> LicenseInfo:
    info = verify(key)
    if info.valid:
        _key_file().write_text(key.strip(), "utf-8")
    return info


def sign(private_pem: bytes, mid: str, customer: str, days: int = 0) -> str:
    """Tạo key (chỉ người bán dùng, cần khoá bí mật)."""
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    priv = load_pem_private_key(private_pem, password=None)
    payload = json.dumps({"m": mid, "c": customer, "e": (time.time() + days * 86400) if days else 0,
                          "i": int(time.time())}, separators=(",", ":")).encode()
    enc = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")  # noqa: E731
    return f"{enc(payload)}.{enc(priv.sign(payload))}"
