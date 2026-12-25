
import hashlib
import logging

from coincurve import PrivateKey


ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def base58_encode(data):
    number = int.from_bytes(data, "big")
    result = ""

    while number:
        number, remainder = divmod(number, 58)
        result = ALPHABET[remainder] + result

    for byte in data:
        if byte == 0:
            result = "1" + result
        else:
            break

    return result


def base58check_encode(data):
    checksum = hashlib.sha256(
        hashlib.sha256(data).digest()
    ).digest()[:4]

    return base58_encode(data + checksum)


def decode_wif(wif):
    number = 0

    for char in wif:
        if char not in ALPHABET:
            raise ValueError("Carattere WIF non valido")
        number = number * 58 + ALPHABET.index(char)

    raw = number.to_bytes((number.bit_length() + 7) // 8, "big")

    leading = len(wif) - len(wif.lstrip("1"))
    raw = b"\x00" * leading + raw

    if len(raw) not in (37, 38):
        raise ValueError("Lunghezza WIF non valida")

    payload, checksum = raw[:-4], raw[-4:]

    expected = hashlib.sha256(
        hashlib.sha256(payload).digest()
    ).digest()[:4]

    if checksum != expected:
        raise ValueError("Checksum WIF non valido")

    if payload[0] != 0x80:
        raise ValueError("WIF non appartenente alla rete Bitcoin mainnet")

    compressed = len(payload) == 34

    if compressed and payload[-1] != 0x01:
        raise ValueError("Flag WIF non valido")

    return payload[1:33], compressed


def make_address(public_key):
    sha = hashlib.sha256(public_key).digest()
    ripe = hashlib.new("ripemd160", sha).digest()

    return base58check_encode(b"\x00" + ripe)


class Wallet:

    def __init__(self, passphrase, is_private_key=False):

        self.passphrase = passphrase
        self.address = None
        self.public_key = None
        self.private_key = None

        try:

            if is_private_key:

                value = passphrase.strip()

                if value.startswith(("5", "K", "L")):
                    secret, compressed = decode_wif(value)

                else:
                    secret = bytes.fromhex(value)
                    compressed = False

            else:

                # Brainwallet tradizionale:
                # SHA256 della passphrase esatta.
                secret = hashlib.sha256(
                    passphrase.encode("utf-8")
                ).digest()

                compressed = False

            number = int.from_bytes(secret, "big")

            if not 1 <= number < 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141:
                raise ValueError("Chiave privata fuori intervallo")

            key = PrivateKey(secret)

            public_key = key.public_key.format(
                compressed=compressed
            )

            self.private_key = secret.hex()
            self.public_key = public_key.hex()
            self.address = make_address(public_key)

        except Exception as e:

            logging.warning(
                "Failed to generate keypair for passphrase '%s'. Error: %s",
                passphrase,
                str(e)
            )

            raise
