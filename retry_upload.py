#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
独立上传工具 - 仅处理已生成的 JSON 文件
用于解决 CRM 上传超时导致的失败，无需重新运行 AI 分析
"""

import os
import sys
import json
import time
import glob
import logging
import argparse

# 添加项目根目录到Python路径
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from src.upload_handler import UploadHandler

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(os.path.join(ROOT_DIR, 'retry_upload.log'), encoding='utf-8')
    ]
)
logger = logging.getLogger(__name__)

def upload_json_file(file_path, uploader, max_retries=3):
    """读取单个JSON并上传，带重试逻辑"""
    filename = os.path.basename(file_path)
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            upload_data = json.load(f)
        
        order_id = upload_data.get('data', {}).get('order_id', 'unknown')
        logger.info(f"正在上传文件: {filename} (订单号: {order_id})")

        for attempt in range(max_retries):
            result = uploader.save_upload_data(upload_data)
            if result.get('success'):
                logger.info(f"✅ 上传成功: {filename}")
                return True
            
            error_msg = str(result.get('error', ''))
            if "timeout" in error_msg.lower() and attempt < max_retries - 1:
                logger.warning(f"⚠️  第{attempt+1}次上传超时，正在重试...")
                time.sleep(3)  # 超时后等待3秒再试
                continue
            else:
                logger.error(f"❌ 上传失败: {filename} | 原因: {error_msg}")
                return False
    except Exception as e:
        logger.error(f"读取文件错误 {filename}: {e}")
        return False

def main():
    parser = argparse.ArgumentParser(description='独立上传存量JSON工具')
    parser.add_argument('--id', type=str, help='指定订单ID（模糊匹配文件名）')
    parser.add_argument('--all', action='store_true', help='上传目录内所有JSON文件')
    parser.add_argument('--dir', type=str, default='single_order_results', help='JSON文件目录')
    args = parser.parse_args()

    # 初始化上传模块
    uploader = UploadHandler(output_dir=args.dir)
    json_dir = os.path.join(ROOT_DIR, args.dir)
    
    if not os.path.exists(json_dir):
        logger.error(f"目录不存在: {json_dir}")
        return

    # 匹配文件
    if args.id:
        pattern = os.path.join(json_dir, f"upload_{args.id}*.json")
    else:
        pattern = os.path.join(json_dir, "upload_*.json")
    
    files = glob.glob(pattern)
    
    if not files:
        logger.warning("没有找到可上传的 JSON 文件。")
        return

    print(f"\n🚀 准备上传 {len(files)} 个文件")
    print("=" * 60)

    success_count = 0
    for f in files:
        if upload_json_file(f, uploader):
            success_count += 1
    
    print("\n" + "=" * 60)
    print(f"📊 汇总: 总计 {len(files)}, 成功 {success_count}, 失败 {len(files)-success_count}")

if __name__ == "__main__":
    main()