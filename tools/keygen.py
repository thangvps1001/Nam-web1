"""Công cụ của NGƯỜI BÁN để tạo key bản quyền. KHÔNG đưa file khoá bí mật cho khách.

  python tools/keygen.py init                       # tạo cặp khoá (1 lần): seller_private.pem + voiceclone/license_pub.pem
  python tools/keygen.py issue <MÃ-MÁY> "Tên khách" --days 30   # key 30 ngày (--days 0 = vĩnh viễn)
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from voiceclone.licensing import PUB_KEY_FILE, sign  # noqa: E402

PRIV = Path(__file__).resolve().parents[1] / "seller_private.pem"


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    i = sub.add_parser("issue")
    i.add_argument("machine_id")
    i.add_argument("customer")
    i.add_argument("--days", type=int, default=30)
    a = p.parse_args()
    if a.cmd == "init":
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

        if PRIV.exists():
            sys.exit(f"{PRIV} đã tồn tại — không ghi đè (mất khoá cũ thì mọi key đã bán sẽ vô hiệu).")
        k = Ed25519PrivateKey.generate()
        PRIV.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption()))
        PUB_KEY_FILE.write_bytes(k.public_key().public_bytes(serialization.Encoding.PEM,
                                                             serialization.PublicFormat.SubjectPublicKeyInfo))
        print(f"Đã tạo {PRIV} (GIỮ BÍ MẬT, sao lưu cẩn thận) và {PUB_KEY_FILE} (đóng gói cùng app).")
    else:
        print(sign(PRIV.read_bytes(), a.machine_id.strip().upper(), a.customer, a.days))


if __name__ == "__main__":
    main()
