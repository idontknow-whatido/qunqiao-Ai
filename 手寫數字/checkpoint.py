"""讀取 MindSpore .ckpt（protobuf）權重，不需要安裝 MindSpore。

這個專案執行環境沒有 MindSpore，但 checkpoint 本身是標準 protobuf：
外層 repeated TensorEntry，entry 內含名稱與 TensorProto。這裡只實作
本模型需要的 wire type，並在載入時檢查長度、dtype 與維度，避免因為
檔案損壞而產生看似正常、實際錯誤的推論結果。
"""
from __future__ import annotations

import hashlib
import os
from typing import Dict, Iterator, List, Tuple

import numpy as np


class CheckpointError(ValueError):
    """checkpoint 無法解析或內容不完整。"""


def _varint(data: bytes, offset: int) -> Tuple[int, int]:
    value = 0
    shift = 0
    while True:
        if offset >= len(data):
            raise CheckpointError("checkpoint 的 varint 超過檔案結尾")
        byte = data[offset]
        offset += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, offset
        shift += 7
        if shift > 70:
            raise CheckpointError("checkpoint 的 varint 過長")


def _fields(data: bytes) -> Iterator[Tuple[int, int, object]]:
    offset = 0
    size = len(data)
    while offset < size:
        tag, offset = _varint(data, offset)
        field_no = tag >> 3
        wire_type = tag & 0x07
        if field_no <= 0:
            raise CheckpointError("checkpoint 含無效欄位編號")
        if wire_type == 0:
            value, offset = _varint(data, offset)
            yield field_no, wire_type, value
        elif wire_type == 1:
            if offset + 8 > size:
                raise CheckpointError("checkpoint 的 fixed64 超過檔案結尾")
            yield field_no, wire_type, data[offset:offset + 8]
            offset += 8
        elif wire_type == 2:
            length, offset = _varint(data, offset)
            if length < 0 or offset + length > size:
                raise CheckpointError("checkpoint 的 length-delimited 欄位超過檔案結尾")
            yield field_no, wire_type, data[offset:offset + length]
            offset += length
        elif wire_type == 5:
            if offset + 4 > size:
                raise CheckpointError("checkpoint 的 fixed32 超過檔案結尾")
            yield field_no, wire_type, data[offset:offset + 4]
            offset += 4
        else:
            raise CheckpointError("checkpoint 含不支援的 wire type：%d" % wire_type)


def _tensor_from_entry(entry: bytes) -> Tuple[str, np.ndarray]:
    name = ""
    tensor_bytes = None
    for field_no, wire_type, value in _fields(entry):
        if field_no == 1 and wire_type == 2:
            try:
                name = value.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise CheckpointError("tensor 名稱不是 UTF-8") from exc
        elif field_no == 2 and wire_type == 2:
            tensor_bytes = value
    if not name:
        raise CheckpointError("checkpoint 含沒有名稱的 tensor")
    if tensor_bytes is None:
        raise CheckpointError("tensor %s 缺少 TensorProto" % name)

    dims: List[int] = []
    dtype = ""
    raw = b""
    for field_no, wire_type, value in _fields(tensor_bytes):
        if field_no == 1 and wire_type == 0:
            dims.append(int(value))
        elif field_no == 1 and wire_type == 2:
            # protobuf 的 packed repeated int64 也支援。
            packed = value
            packed_offset = 0
            while packed_offset < len(packed):
                dim, packed_offset = _varint(packed, packed_offset)
                dims.append(int(dim))
        elif field_no == 2 and wire_type == 2:
            try:
                dtype = value.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise CheckpointError("tensor %s 的 dtype 不是 UTF-8" % name) from exc
        elif field_no == 3 and wire_type == 2:
            raw = value

    if dtype != "Float32":
        raise CheckpointError("tensor %s 的 dtype 是 %r，目前只支援 Float32" % (name, dtype or "空"))
    if not dims or any(d < 0 for d in dims):
        raise CheckpointError("tensor %s 的維度不正確：%r" % (name, dims))
    expected = int(np.prod(dims, dtype=np.int64)) * 4
    if len(raw) != expected:
        raise CheckpointError(
            "tensor %s 的資料長度不符：預期 %d bytes，實際 %d bytes"
            % (name, expected, len(raw))
        )
    array = np.frombuffer(raw, dtype="<f4").reshape(tuple(dims)).astype(np.float32, copy=True)
    return name, array


def load_checkpoint(path: str) -> Dict[str, np.ndarray]:
    """回傳 tensor 名稱 → float32 ndarray；同時檢查重複名稱。"""
    if not os.path.isfile(path):
        raise CheckpointError("找不到 checkpoint：%s" % path)
    try:
        with open(path, "rb") as fp:
            data = fp.read()
    except OSError as exc:
        raise CheckpointError("checkpoint 讀取失敗：%s" % exc) from exc
    if not data:
        raise CheckpointError("checkpoint 是空檔案")

    tensors: Dict[str, np.ndarray] = {}
    for field_no, wire_type, value in _fields(data):
        if field_no != 1:
            # MindSpore 可能在外層放版本／metadata；不影響權重讀取。
            continue
        if wire_type != 2:
            raise CheckpointError("checkpoint 的 tensor entry wire type 不正確")
        name, array = _tensor_from_entry(value)
        if name in tensors:
            raise CheckpointError("checkpoint 含重複的 tensor：%s" % name)
        tensors[name] = array
    if not tensors:
        raise CheckpointError("checkpoint 沒有可讀取的 tensor")
    return tensors


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fp:
        for chunk in iter(lambda: fp.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
