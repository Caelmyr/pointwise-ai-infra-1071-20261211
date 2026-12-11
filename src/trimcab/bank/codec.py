import base64
import binascii
from struct import pack, unpack
from zlib import crc32

from trimcab.bank.contracts import CRC, HEADER, MAX_IMAGE_BYTES, TAG, correction_vector, image_key
from trimcab.values import Fault


def pack_bank(config, values):
    numbers = correction_vector(config, values)
    prefix = HEADER.pack(TAG, bytes.fromhex(config["profile_id"]), len(numbers))
    data = prefix + pack(f">{len(numbers)}b", *numbers)
    return data + CRC.pack(crc32(data))


def unpack_bank(config, data):
    if not HEADER.size + CRC.size <= len(data) <= MAX_IMAGE_BYTES:
        raise Fault("invalid bank length")
    tag, profile, count = HEADER.unpack_from(data)
    if tag != TAG or count != len(config["channels"]):
        raise Fault("unsupported header or channel count")
    if profile.hex() != config["profile_id"]:
        raise Fault("bank wiring differs from this cabinet")
    if len(data) != HEADER.size + count + CRC.size:
        raise Fault("incorrect bank length")
    body, tail = data[:-CRC.size], data[-CRC.size:]
    if CRC.unpack(tail)[0] != crc32(body):
        raise Fault("bank checksum mismatch")
    trims = unpack(f">{count}b", body[HEADER.size:])
    values = dict(zip(config["channels"], trims))
    correction_vector(config, values)
    return values


def serialize(config, data):
    return {"image_id": image_key(data), "image": base64.b64encode(data).decode("ascii"),
            "values": unpack_bank(config, data), "bytes": len(data), "cabinet": config["name"]}


def deserialize(image):
    if not isinstance(image, str) or len(image) > 4 * ((MAX_IMAGE_BYTES + 2) // 3):
        raise Fault("invalid base64 image length")
    try:
        return base64.b64decode(image, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise Fault("invalid base64 image") from exc


def audit_slots(config, data):
    values = unpack_bank(config, data)
    result = []
    for index, channel in enumerate(config["channels"]):
        start = HEADER.size + index
        value = values[channel]
        result.append({"channel": channel, "value": value, "range": [start, start + 1],
                       "binary": data[start:start + 1].hex(),
                       "remaining_trim": config["trim_limit"] - abs(value)})
    return {"image_id": image_key(data), "slots": result, "checksum_range": [len(data) - CRC.size, len(data)]}
