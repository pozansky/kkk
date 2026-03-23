#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
只抓取指定订单的聊天记录：按 order_id 调用 get_chat_log 接口，解密后保存为 JSON。
用法: python fetch_single.py <order_id> [order_id2 ...]
       python fetch_single.py --list "20260305080524347882,20260305053026206529"
输出: 控制台打印解析结果，并写入 logs/fetch_single_<order_id>.json
"""

import os
import sys
import json
import time
import hashlib
import configparser
import urllib3
from pathlib import Path

import requests
from Crypto.PublicKey import RSA
from Crypto.Cipher import PKCS1_v1_5 as Cipher_pkcs1_v1_5
from Crypto.Cipher import AES
import base64

# 项目根目录
BASE_PATH = Path(__file__).resolve().parent
CONFIG_FILE = BASE_PATH / "config.ini"
PUBLIC_KEY_PATH = BASE_PATH / "public_key.pem"
PRIVATE_KEY_PATH = BASE_PATH / "private_key.pem"

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def load_config():
    if not CONFIG_FILE.exists():
        print(f"错误: 未找到 {CONFIG_FILE}", file=sys.stderr)
        sys.exit(1)
    config = configparser.ConfigParser()
    config.read(CONFIG_FILE, encoding="utf-8")
    return config


def rsa_encrypt(data: str, public_key_path: Path) -> str:
    with open(public_key_path, "r") as f:
        key = RSA.import_key(f.read())
    cipher = Cipher_pkcs1_v1_5.new(key)
    data_bytes = data.encode("utf-8")
    chunk_size = 245
    chunks = [data_bytes[i : i + chunk_size] for i in range(0, len(data_bytes), chunk_size)]
    encrypted = b"".join(cipher.encrypt(chunk) for chunk in chunks)
    return base64.b64encode(encrypted).decode("utf-8")


def aes_decrypt(encrypted_b64: str, aes_key: str) -> str:
    raw = aes_key.encode("utf-8")[:32]
    key_bytes = raw + b"\0" * (32 - len(raw))
    cipher = AES.new(key_bytes, AES.MODE_ECB)
    decrypted = cipher.decrypt(base64.b64decode(encrypted_b64))
    try:
        return decrypted.decode("utf-8").strip()
    except Exception:
        return decrypted.strip()


def decrypt_rsa_key(encrypted_key_b64: str, private_key_path: Path) -> str:
    with open(private_key_path, "r") as f:
        key = RSA.import_key(f.read())
    cipher = Cipher_pkcs1_v1_5.new(key)
    aes_key = cipher.decrypt(base64.b64decode(encrypted_key_b64), None).decode("utf-8")
    return aes_key


def validate_and_parse_json(text: str):
    """解析可能带 Extra data 的 JSON，返回首块解析结果列表。"""
    try:
        return [json.loads(text)]
    except json.JSONDecodeError as e:
        if "Extra data" not in str(e):
            return []
        pos = e.pos
        valid = text[:pos]
        extra = text[pos:].lstrip(", ")
        result = [json.loads(valid)]
        if extra:
            result.extend(validate_and_parse_json(extra))
        return result
    return []


def fetch_chat_log(order_id: str, config: configparser.ConfigParser) -> dict:
    url = config.get("API", "url_get_chat_log")
    appsecret = config.get("API", "appsecret")
    agent = config.get("API", "agent")
    appid = config.get("API", "appid")

    timestamp = str(int(time.time()))
    nonce = hashlib.md5(str(time.time()).encode()).hexdigest()[4:16]
    data = {"order_id": order_id}
    sign_str = "&".join(f"{k}={v}" for k, v in sorted(data.items())) + f"&appsecret={appsecret}"
    sign = hashlib.md5(sign_str.encode()).hexdigest().upper()
    headers = {
        "Agent": agent,
        "Content-Type": "application/json;charset=utf-8",
        "Appid": appid,
        "Timestamp": timestamp,
        "Nonce": nonce,
        "Sign": sign,
    }
    body = rsa_encrypt(json.dumps(data), PUBLIC_KEY_PATH)

    resp = requests.post(url, headers=headers, data=body, verify=False, timeout=30)
    result = resp.json()

    if result.get("errcode") != 0:
        return {"error": result.get("errmsg", "接口返回错误"), "errcode": result.get("errcode")}

    db = result["data"]
    aes_key = decrypt_rsa_key(db["encryptKey"], PRIVATE_KEY_PATH)
    decrypted = aes_decrypt(db["encryptData"], aes_key)

    blocks = validate_and_parse_json(decrypted)
    if not blocks:
        return {"error": "解密后 JSON 解析失败", "raw_preview": decrypted[:200]}

    full_data = blocks[0]
    record = full_data[0] if isinstance(full_data, list) else full_data
    if isinstance(record, dict):
        record["order_id"] = order_id
    return record if isinstance(record, dict) else {"order_id": order_id, "data": full_data}


def main():
    if len(sys.argv) < 2:
        print("用法: python fetch_single.py <order_id> [order_id2 ...]", file=sys.stderr)
        print("示例: python fetch_single.py 20260305080524347882", file=sys.stderr)
        sys.exit(1)

    config = load_config()
    logs_dir = BASE_PATH / "logs"
    logs_dir.mkdir(exist_ok=True)

    # 支持多个 order_id：第一个参数可以是逗号分隔
    order_ids = []
    for arg in sys.argv[1:]:
        if arg.startswith("--"):
            continue
        order_ids.extend(s.strip() for s in arg.split(",") if s.strip())
    if not order_ids:
        print("请至少提供一个 order_id", file=sys.stderr)
        sys.exit(1)

    for order_id in order_ids:
        print(f"\n拉取订单: {order_id}")
        try:
            data = fetch_chat_log(order_id, config)
            if "error" in data:
                print(f"  失败: {data}", file=sys.stderr)
                continue
            out_path = logs_dir / f"fetch_single_{order_id}.json"
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            print(f"  已保存: {out_path}")
            print(json.dumps(data, ensure_ascii=False, indent=2)[:1500] + ("..." if len(json.dumps(data)) > 1500 else ""))
        except Exception as e:
            print(f"  异常: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
