"""LAN-режим: пульт с телефона в домашней сети (релиз 1).

Модель поставки: ПК — главное устройство (ядро, БД, модели голоса),
телефон — пульт к нему. Наружу ничего не публикуем, только домашняя
сеть. Правила безопасности:

* доступ с телефона идёт по HTTPS со своим CA: вне secure context
  Android не даёт service worker, микрофон и «добавить на главный экран»;
* CA владелец один раз ставит на телефон вручную (Chrome на Android
  доверяет пользовательским CA; обычные приложения — нет);
* доступ защищён токеном, токен хранится в локальной БД устройства;
* 127.0.0.1 остаётся без токена — это сам ПК.
"""

from __future__ import annotations

import datetime as dt
import io
import ipaddress
import secrets
import socket
from pathlib import Path

TOKEN_BYTES = 24
CERT_DAYS = 825


def new_token() -> str:
    """Случайный токен доступа для пульта с телефона."""
    return secrets.token_urlsafe(TOKEN_BYTES)


def client_ip(connection) -> str:
    """IP клиента из соединения (пустая строка, если неизвестен)."""
    addr = getattr(connection, "remote_address", None)
    if isinstance(addr, (tuple, list)) and addr:
        return str(addr[0])
    return ""


def is_loopback(addr: str) -> bool:
    """Адрес на самом устройстве (токен для таких клиентов не нужен)."""
    if not addr:
        return False
    try:
        return ipaddress.ip_address(addr).is_loopback
    except ValueError:
        return addr == "localhost"


def lan_ip() -> str:
    """IP-адрес компьютера в домашней сети (без отправки пакетов)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        return str(sock.getsockname()[0])
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"
    finally:
        sock.close()


def _ca_material(certs_dir: Path):
    """Читает или создаёт ключ и сертификат локального CA."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    ca_cert = certs_dir / "bastet-ca.crt"
    ca_key = certs_dir / "bastet-ca.key"
    if ca_cert.is_file() and ca_key.is_file():
        key = serialization.load_pem_private_key(ca_key.read_bytes(), password=None)
        cert = x509.load_pem_x509_certificate(ca_cert.read_bytes())
        return key, cert

    now = dt.datetime.now(dt.timezone.utc)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Bastet Local CA")])
    cert = (x509.CertificateBuilder()
            .subject_name(name).issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(days=1))
            .not_valid_after(now + dt.timedelta(days=CERT_DAYS))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, key_encipherment=False,
                                        key_cert_sign=True, crl_sign=True,
                                        content_commitment=False, data_encipherment=False,
                                        key_agreement=False, encipher_only=False,
                                        decipher_only=False), critical=True)
            .sign(key, hashes.SHA256()))
    ca_key.write_bytes(key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption()))
    ca_cert.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return key, cert


def ensure_certs(certs_dir: Path, ip: str = "") -> tuple[Path, Path, Path]:
    """Свой CA и сертификат сервера для LAN-HTTPS.

    Возвращает (ca_cert, server_cert, server_key). CA создаётся один раз,
    сертификат сервера пересоздаётся, если компьютер сменил IP-адрес —
    иначе телефон перестал бы доверять имени.
    """
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    certs_dir = Path(certs_dir)
    certs_dir.mkdir(parents=True, exist_ok=True)
    ca_key_path = certs_dir / "bastet-ca.key"
    ca_cert_path = certs_dir / "bastet-ca.crt"
    srv_cert_path = certs_dir / "bastet-server.crt"
    srv_key_path = certs_dir / "bastet-server.key"
    ip_file = certs_dir / "server-ip.txt"

    ca_key, ca_cert = _ca_material(certs_dir)
    current_ip = ip or lan_ip()
    previous = ip_file.read_text(encoding="utf-8").strip() if ip_file.is_file() else ""
    if (srv_cert_path.is_file() and srv_key_path.is_file() and previous == current_ip):
        return ca_cert_path, srv_cert_path, srv_key_path

    now = dt.datetime.now(dt.timezone.utc)
    names = [x509.DNSName("localhost"), x509.DNSName(socket.gethostname())]
    for raw in {current_ip, "127.0.0.1", "::1"}:
        if not raw:
            continue
        try:
            names.append(x509.IPAddress(ipaddress.ip_address(raw)))
        except ValueError:
            pass

    srv_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    srv = (x509.CertificateBuilder()
           .subject_name(x509.Name([x509.NameAttribute(
               x509.oid.NameOID.COMMON_NAME, "Bastet")]))
           .issuer_name(ca_cert.subject)
           .public_key(srv_key.public_key())
           .serial_number(x509.random_serial_number())
           .not_valid_before(now - dt.timedelta(days=1))
           .not_valid_after(now + dt.timedelta(days=CERT_DAYS))
           .add_extension(x509.SubjectAlternativeName(names), critical=False)
           .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
           .add_extension(x509.ExtendedKeyUsage(
               [x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
           .sign(ca_key, hashes.SHA256()))

    srv_key_path.write_bytes(srv_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption()))
    srv_cert_path.write_bytes(srv.public_bytes(serialization.Encoding.PEM))
    ip_file.write_text(current_ip, encoding="utf-8")
    return ca_cert_path, srv_cert_path, srv_key_path


def tls_context(cert_path: Path, key_path: Path):
    """SSL-контекст сервера для LAN-HTTPS (свой CA)."""
    import ssl

    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
    return ctx


def token_matches(expected: str, provided: str) -> bool:
    """Сравнение токена без утечки длины/значения по времени."""
    import hmac

    if not expected or not provided:
        return False
    return hmac.compare_digest(expected, provided)


def qr_svg(text: str) -> bytes:
    """QR-код в SVG (без внешних картинок и без Pillow)."""
    import qrcode
    from qrcode.image.svg import SvgPathImage

    img = qrcode.make(text, image_factory=SvgPathImage)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue()
