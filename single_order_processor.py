#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
多订单分析上传工具 - 订单串行，内部消息并行版
1. 支持多个订单号输入，订单号之间按顺序处理。
2. 内部 AI 合规分析采用高并发（通过 analyzer 的 max_workers）。
3. 严格保留 5合1 消息合并逻辑。
4. 增强 JSON 清洗逻辑，解决 Extra data 报错。
5. 增加 CRM 上传重试逻辑，解决 Read timed out 超时问题。
"""

import os
import sys
import logging
import time
import argparse
import json
import hashlib
import configparser
import base64
from datetime import datetime
from pathlib import Path
from Crypto.PublicKey import RSA
from Crypto.Cipher import PKCS1_v1_5 as Cipher_pkcs1_v1_5
from Crypto.Cipher import AES
import requests
import urllib3

# 禁用不必要的日志
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
for logger_name in ["http.client", "urllib3", "openai", "langchain", "httpx", "httpcore"]:
    logging.getLogger(logger_name).setLevel(logging.WARNING)

# 添加项目根目录到Python路径
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from src.data_extractor import DataExtractor
from src.compliance_analyzer import ComplianceAnalyzer
from src.json_builder import JSONBuilder
from src.upload_handler import UploadHandler

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(os.path.join(ROOT_DIR, 'single_order_processor.log'), encoding='utf-8')
    ]
)
logger = logging.getLogger(__name__)

class SingleOrderProcessor:
    def __init__(self, config_file="config.ini"):
        self.config_file = os.path.join(ROOT_DIR, config_file)
        # 初始化各个模块
        self.extractor = DataExtractor()
        
        # 【实现需求：内部消息并行】
        self.analyzer = ComplianceAnalyzer(max_workers=15) 
        
        self.builder = JSONBuilder()
        self.uploader = UploadHandler(output_dir="single_order_results")
        
        # 加载配置
        self.config = configparser.ConfigParser()
        if not os.path.exists(self.config_file):
            raise FileNotFoundError(f"配置文件未找到: {self.config_file}")
        self.config.read(self.config_file, encoding='utf-8')

    def _rsa_encrypt(self, data, public_key_path):
        with open(public_key_path, 'r') as f:
            key = RSA.import_key(f.read())
        cipher = Cipher_pkcs1_v1_5.new(key)
        default_length = 245
        data_bytes = data.encode('utf-8')
        encrypted = b''.join([cipher.encrypt(data_bytes[i:i+default_length]) for i in range(0, len(data_bytes), default_length)])
        return base64.b64encode(encrypted).decode('utf-8')

    def _aes_decrypt(self, data, key):
        cipher = AES.new(key.ljust(32, '\0').encode('utf-8'), AES.MODE_ECB)
        decrypted = cipher.decrypt(base64.b64decode(data))
        try:
            return decrypted.decode('utf-8').strip()
        except Exception:
            padding_len = decrypted[-1]
            if padding_len < 32:
                return decrypted[:-padding_len].decode('utf-8', errors='ignore').strip()
            return decrypted.decode('utf-8', errors='ignore').strip()

    def _clean_json_string(self, raw_str):
        """清洗解密后的字符串，移除末尾脏数据防止 Extra data 报错"""
        try:
            start = raw_str.find('{')
            end = raw_str.rfind('}')
            if start != -1 and end != -1:
                return raw_str[start:end+1]
        except Exception:
            pass
        return raw_str

    def fetch_order_data(self, order_id):
        """从API获取单个订单聊天记录"""
        logger.info(f"正在从API请求订单 {order_id} 的原始聊天记录...")
        try:
            url = self.config.get('API', 'url_get_chat_log')
            appsecret = self.config.get('API', 'appsecret')
            agent = self.config.get('API', 'agent')
            appid = self.config.get('API', 'appid')
            
            pub_key = os.path.join(ROOT_DIR, 'public_key.pem')
            pri_key = os.path.join(ROOT_DIR, 'private_key.pem')
            
            timestamp = str(int(time.time()))
            nonce = hashlib.md5(str(time.time()).encode()).hexdigest()[4:16]
            params = {'order_id': order_id}
            
            sign_str = '&'.join([f"{k}={v}" for k, v in sorted(params.items())]) + f"&appsecret={appsecret}"
            sign = hashlib.md5(sign_str.encode()).hexdigest().upper()
            
            headers = {
                'Agent': agent, 'Appid': appid, 'Timestamp': timestamp,
                'Nonce': nonce, 'Sign': sign, 'Content-Type': 'application/json'
            }
            
            encrypted_payload = self._rsa_encrypt(json.dumps(params), pub_key)
            # 大数据量订单，将抓取超时增加到 60s
            response = requests.post(url, headers=headers, data=encrypted_payload, verify=False, timeout=60)
            res_json = response.json()
            
            if res_json.get('errcode') == 0:
                data_part = res_json.get('data', {})
                with open(pri_key, 'r') as f:
                    rsa_pri_key = RSA.import_key(f.read())
                cipher_rsa = Cipher_pkcs1_v1_5.new(rsa_pri_key)
                aes_key = cipher_rsa.decrypt(base64.b64decode(data_part['encryptKey']), None).decode('utf-8')
                
                decrypted_str = self._aes_decrypt(data_part['encryptData'], aes_key)
                # 清洗解密结果，解决 Extra data 问题
                cleaned_str = self._clean_json_string(decrypted_str)
                
                try:
                    return json.loads(cleaned_str)
                except json.JSONDecodeError as je:
                    logger.error(f"订单 {order_id} JSON清洗后解析依然失败: {je}")
                    raise Exception(f"JSON解析失败: {je}")
            else:
                err_msg = res_json.get('errmsg') or res_json.get('err_msg') or "未知API错误"
                raise Exception(f"API返回错误: {err_msg}")
        except Exception as e:
            logger.error(f"获取订单数据失败: {str(e)}")
            raise

    def consolidate_messages(self, msgs, group_size=5):
        """严格保留：合并消息逻辑，只保留客服(entity_type='user')"""
        servicer_msgs = [m for m in msgs if m.get('entity_type') == 'user']
        if not servicer_msgs:
            return []
            
        consolidated = []
        for i in range(0, len(servicer_msgs), group_size):
            chunk = servicer_msgs[i : i + group_size]
            base_msg = chunk[0].copy()
            contents = [m.get('content', '') for m in chunk]
            base_msg['content'] = " | ".join(contents)
            consolidated.append(base_msg)
        return consolidated
    

    def consolidate_messages(self, msgs, group_size=5):
        """修改：只保留客服的消息，并进行合并，添加msg_ids和msgtimes字段"""
        if not msgs:
            return []
            
        # 【核心修改】只筛选客服(servicer)的消息
        servicer_msgs = [m for m in msgs if m.get('entity_type') == 'user']
        
        if not servicer_msgs:
            return []
            
        consolidated = []
        for i in range(0, len(servicer_msgs), group_size):
            chunk = servicer_msgs[i : i + group_size]
            base_msg = chunk[0].copy()
            
            contents = []
            msg_ids_list = []  # 存储所有消息ID
            msg_times_list = []  # 新增：存储所有消息时间
            
            for m in chunk:
                # 提取内容
                text = m.get('content', '')
                contents.append(text)
                
                # 提取消息ID
                msg_id = m.get('msg_id', '')
                if msg_id:
                    msg_ids_list.append(str(msg_id))
                
                # 新增：提取消息时间
                msg_time = m.get('msgtime', '')
                if msg_time:
                    msg_times_list.append(str(msg_time))
                # 如果没有msgtime字段，尝试其他可能的时间字段
                elif 'msg_time' in m:
                    msg_times_list.append(str(m['msg_time']))
                elif 'time' in m:
                    msg_times_list.append(str(m['time']))
            
            base_msg['content'] = " | ".join(contents)
            
            # 新增：添加msg_ids字段，用逗号分隔
            if msg_ids_list:
                base_msg['msg_ids'] = ",".join(msg_ids_list)
            else:
                base_msg['msg_ids'] = ""
            
            # 新增：添加msgtimes字段，用逗号分隔
            if msg_times_list:
                base_msg['msgtimes'] = ",".join(msg_times_list)
            else:
                base_msg['msgtimes'] = ""
                
            consolidated.append(base_msg)
            
        return consolidated

    def process_single_order(self, order_id, save_local=True, voice_processor=None):
        """处理单个订单的主流程"""
        try:
            # 1. 获取数据
            order_data = self.fetch_order_data(order_id)
            if not order_data or 'msgs' not in order_data:
                return False, "订单数据为空或格式不正确"

            # 2. 语音转写
            if voice_processor:
                voice_urls = []
                for msg in order_data['msgs']:
                    if msg.get('entity_type') == 'user' and msg.get('msg_type') in ['voice', 'meeting_voice_call']:
                        voice_urls.append(msg['content'])
                
                if voice_urls:
                    logger.info(f"发现 {len(voice_urls)} 条客服语音，开始并行转写...")
                    results_map = voice_processor.batch_transcribe(voice_urls)
                    
                    for msg in order_data['msgs']:
                        if msg.get('entity_type') == 'user' and msg.get('msg_type') in ['voice', 'meeting_voice_call']:
                            orig_type = msg['msg_type']
                            audio_url = msg['content']
                            text = results_map.get(audio_url)
                            
                            if text:
                                msg['content'] = f"[语音转文本(客服)]: {text}"
                                msg['msg_type'] = 'text'
                                msg['original_msg_type'] = orig_type
                            else:
                                msg['content'] = f"[语音消息({orig_type})，转换失败]"
                                msg['msg_type'] = 'text'
                                msg['original_msg_type'] = orig_type

            # 3. 消息合并 (5合1)
            logger.info("进行消息合并 (5合1)...")
            order_data['msgs'] = self.consolidate_messages(order_data.get('msgs', []), group_size=5)

            # 4. 合规分析
            logger.info(f"开始 AI 合规分析 (包含 {len(order_data['msgs'])} 组消息并行处理)...")
            analysis_results = self.analyzer.analyze_order_messages(order_data)
            
            # 5. 构建与保存
            upload_data = self.builder.build_upload_json(order_data, analysis_results)
            
            if save_local:
                output_dir = os.path.join(ROOT_DIR, "single_order_results")
                os.makedirs(output_dir, exist_ok=True)
                filename = f"upload_{order_id}_{datetime.now().strftime('%H%M%S')}.json"
                filepath = os.path.join(output_dir, filename)
                with open(filepath, 'w', encoding='utf-8') as f:
                    json.dump(upload_data, f, ensure_ascii=False, indent=2)
                logger.info(f"本地文件已保存: {filename}")

            # 6. 上传 (【新增重试逻辑】：应对 30s Read timeout)
            max_retries = 3
            for attempt in range(max_retries):
                result = self.uploader.save_upload_data(upload_data)
                if result.get('success'):
                    return True, "处理并上传成功"
                
                error_msg = str(result.get('error', ''))
                # 如果错误包含 timeout 字样，且还有重试机会
                if "timeout" in error_msg.lower() and attempt < max_retries - 1:
                    logger.warning(f"订单 {order_id} CRM上传超时(第{attempt+1}次)，正在重试...")
                    time.sleep(2) # 等待2秒后再试
                    continue
                else:
                    return False, f"上传CRM失败: {error_msg}"

        except Exception as e:
            logger.error(f"处理订单 {order_id} 时发生异常: {e}")
            return False, str(e)

def main():
    parser = argparse.ArgumentParser(description='多订单分析工具 (订单间串行，内部消息并行)')
    parser.add_argument('order_ids', type=str, nargs='+', help='订单ID列表 (空格分隔)')
    args = parser.parse_args()

    print(f"\n🚀 开始处理任务，共 {len(args.order_ids)} 个订单")
    print("=" * 60)
    
    start_time = time.time()
    try:
        processor = SingleOrderProcessor()
        
        voice_processor = None
        try:
            from src.voice_processor import VoiceProcessor
            voice_processor = VoiceProcessor(max_workers=10)
            logger.info("✅ 语音模块加载成功")
        except Exception as e:
            logger.error(f"⚠️ 语音模块加载失败: {e}")

        results = []
        for i, order_id in enumerate(args.order_ids, 1):
            print(f"\n[{i}/{len(args.order_ids)}] >>> 正在处理订单: {order_id}")
            
            success, message = processor.process_single_order(
                order_id, 
                save_local=True,
                voice_processor=voice_processor
            )
            results.append((order_id, success, message))
        
        # 汇总报告
        print("\n" + "=" * 60)
        print(f"📊 批量处理汇总 (总耗时: {time.time() - start_time:.2f} 秒):")
        for oid, ok, msg in results:
            status = "✅ 成功" if ok else "❌ 失败"
            print(f"订单 {oid}: {status} | {msg}")
        
    except Exception as e:
        print(f"💥 程序崩溃: {e}")

if __name__ == "__main__":
    main()