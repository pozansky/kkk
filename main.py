#!/usr/bin/env python
# -*- coding: utf-8 -*-

import os
import sys
import gc
import logging
import time
import glob
import json
import pickle
from datetime import datetime, timedelta
from collections import deque
import urllib3
from tqdm import tqdm
import re

# 禁用不必要的日志
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
logging.getLogger("http.client").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)
logging.getLogger("openai").setLevel(logging.WARNING)
logging.getLogger("langchain").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
# 新增
# logging.getLogger("dashscope").setLevel(logging.WARNING)
logging.getLogger("dashscope").setLevel(logging.INFO)

# 添加项目根目录到Python路径
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from src.data_extractor import DataExtractor
from src.compliance_analyzer import ComplianceAnalyzer
from src.json_builder import JSONBuilder
from src.upload_handler import UploadHandler

# 创建必要的目录
def ensure_directories():
    """确保所有需要的目录都存在"""
    # 基础目录
    directories = [
        os.path.join(ROOT_DIR, 'logs'),
        os.path.join(ROOT_DIR, 'queue_data'),
        os.path.join(ROOT_DIR, 'upload_results'),
    ]
    
    # 今天日期的目录
    today_str = datetime.now().strftime('%Y%m%d')
    today_log_dir = os.path.join(ROOT_DIR, 'logs', today_str)
    directories.append(today_log_dir)
    
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
    
    return directories

# processing.log 只保留最近 N 行，避免越跑越大（按时间戳会保留“5 小时内全部”导致单次跑出几十万行仍不删）
PROCESSING_LOG_MAX_LINES = 50000


def _trim_processing_log_to_last_n_lines(log_path, max_lines=PROCESSING_LOG_MAX_LINES):
    """将 processing.log 裁剪为只保留最后 max_lines 行。超过则只保留尾部。"""
    if not os.path.isfile(log_path):
        return
    tmp_path = log_path + ".tmp"
    try:
        with open(log_path, 'r', encoding='utf-8', errors='replace') as f:
            from collections import deque
            last_n = deque(f, maxlen=max_lines)
        if len(last_n) < max_lines:
            return
        with open(tmp_path, 'w', encoding='utf-8') as f_out:
            for line in last_n:
                f_out.write(line)
        os.replace(tmp_path, log_path)
    except Exception as e:
        if os.path.isfile(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass
        logging.getLogger(__name__).warning(f"裁剪 processing.log 失败: {e}")


# 配置主日志 - 简化版本
def setup_loggers():
    """设置多个日志记录器"""
    # 确保目录存在
    ensure_directories()
    
    main_log_path = os.path.join(ROOT_DIR, 'logs', 'processing.log')
    # 启动时只保留最近 N 行，避免文件无限增大
    _trim_processing_log_to_last_n_lines(main_log_path, PROCESSING_LOG_MAX_LINES)
    
    # 主日志记录器 - 用于整体流程
    main_logger = logging.getLogger()
    main_logger.setLevel(logging.INFO)
    
    # 清空现有的处理器
    for handler in main_logger.handlers[:]:
        handler.close()
        main_logger.removeHandler(handler)
    
    # 主日志文件处理器 - 放在logs目录下（使用更简洁的格式）
    main_file_handler = logging.FileHandler(main_log_path, encoding='utf-8')
    main_file_handler.setLevel(logging.INFO)
    # 简化日志格式，移除name字段
    main_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    main_file_handler.setFormatter(main_formatter)
    main_logger.addHandler(main_file_handler)
    
    # 创建独立的 ComplianceAnalyzer 日志记录器
    compliance_logger = logging.getLogger('compliance_analyzer')
    compliance_logger.setLevel(logging.INFO)
    compliance_logger.propagate = False  # 不传播到根日志记录器
    
    # 清空可能存在的处理器
    for handler in compliance_logger.handlers[:]:
        handler.close()
        compliance_logger.removeHandler(handler)
    
    # ComplianceAnalyzer 日志文件处理器 - 简化版本
    compliance_log_path = os.path.join(ROOT_DIR, 'logs', 'compliance_analysis.log')
    compliance_file_handler = logging.FileHandler(compliance_log_path, encoding='utf-8', mode='a')
    compliance_file_handler.setLevel(logging.INFO)
    compliance_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    compliance_file_handler.setFormatter(compliance_formatter)
    compliance_logger.addHandler(compliance_file_handler)
    
    # 设置 src.compliance_analyzer 日志记录器
    src_compliance_logger = logging.getLogger('src.compliance_analyzer')
    src_compliance_logger.setLevel(logging.INFO)
    src_compliance_logger.propagate = False
    
    # 清空可能存在的处理器
    for handler in src_compliance_logger.handlers[:]:
        handler.close()
        src_compliance_logger.removeHandler(handler)
    
    # 将 src.compliance_analyzer 的日志也重定向到 compliance_analysis.log
    src_compliance_file_handler = logging.FileHandler(compliance_log_path, encoding='utf-8', mode='a')
    src_compliance_file_handler.setLevel(logging.INFO)
    src_compliance_file_handler.setFormatter(compliance_formatter)
    src_compliance_logger.addHandler(src_compliance_file_handler)
    
    # 为其他相关模块也设置日志重定向
    modules_to_redirect = ['src.compliance_analyzer', 'src.json_builder', 'src.upload_handler']
    for module_name in modules_to_redirect:
        module_logger = logging.getLogger(module_name)
        module_logger.setLevel(logging.INFO)
        module_logger.propagate = False
        
        # 清空现有处理器
        for handler in module_logger.handlers[:]:
            handler.close()
            module_logger.removeHandler(handler)
        
        # 根据模块名称设置不同的日志文件
        if module_name == 'src.compliance_analyzer':
            # 合规分析器的日志到 compliance_analysis.log
            handler = logging.FileHandler(compliance_log_path, encoding='utf-8', mode='a')
        else:
            # 其他模块的日志到各自的文件，放在logs目录下
            module_log_file = os.path.join(ROOT_DIR, 'logs', f'{module_name.split(".")[-1]}.log')
            handler = logging.FileHandler(module_log_file, encoding='utf-8', mode='a')
        
        handler.setLevel(logging.INFO)
        handler.setFormatter(compliance_formatter)
        module_logger.addHandler(handler)
    
    return main_logger, compliance_logger

# 初始化日志记录器
main_logger, compliance_logger = setup_loggers()
logger = logging.getLogger(__name__)


def load_perf_config():
    """
    从 config.ini 的 [PERF] 读取性能相关配置。
    可配置项（均为可选）：
      - analyzer_workers: 合规分析并发数（默认 24）
      - voice_workers: 语音转写并发数（默认 6）
    """
    defaults = {
        'analyzer_workers': 48,
        'voice_workers': 6,
    }
    config_path = os.path.join(ROOT_DIR, 'config.ini')
    if not os.path.exists(config_path):
        return defaults
    try:
        import configparser
        cfg = configparser.ConfigParser()
        cfg.read(config_path)
        if cfg.has_section('PERF'):
            defaults['analyzer_workers'] = cfg.getint('PERF', 'analyzer_workers', fallback=defaults['analyzer_workers'])
            defaults['voice_workers'] = cfg.getint('PERF', 'voice_workers', fallback=defaults['voice_workers'])
    except Exception as e:
        logger.warning(f"加载 PERF 配置失败，使用默认并发参数: {e}")
    return defaults

# =========================
# 语音转写缓存（按小时单独保存）
# =========================
# 语音转写结果单独保存在 logs/{日期}/{hour_key}_voice.json
# 例如：logs/20260105/20260105_14_voice.json，内容为 { "url": "转写文本", ... }

def get_voice_cache_path_for_hour(hour_key: str) -> str:
    date_part = hour_key[:8] if hour_key and len(hour_key) >= 8 else datetime.now().strftime('%Y%m%d')
    return os.path.join(ROOT_DIR, 'logs', date_part, f"{hour_key}_voice.json")


def load_voice_transcription_for_hour(hour_key: str) -> dict:
    path = get_voice_cache_path_for_hour(hour_key)
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, 'r', encoding='utf-8') as f:
            raw = json.load(f)
        return {str(k).strip(): v for k, v in (raw or {}).items() if k and v}
    except Exception as e:
        logger.warning(f"加载语音转写文件失败 {path}: {e}")
        return {}


def save_voice_transcription_for_hour(hour_key: str, url_to_text: dict) -> None:
    path = get_voice_cache_path_for_hour(hour_key)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(url_to_text, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f"保存语音转写文件失败 {path}: {e}")


class OrderQueue:
    """简单的订单队列管理器"""
    
    def __init__(self, state_file="queue_state.pkl", max_retries=3):
        """
        初始化队列
        
        Args:
            state_file: 状态保存文件
            max_retries: 最大重试次数
        """
        # 队列状态文件放在queue_data目录下
        self.state_file = os.path.join(ROOT_DIR, 'queue_data', state_file)
        self.max_retries = max_retries

        # 确保queue_data目录存在
        os.makedirs(os.path.dirname(self.state_file), exist_ok=True)

        # 检查是否需要清空队列（如果是第二天早上6点以后）
        self._check_and_reset_at_six_am()
        
        # 队列结构
        self.pending_orders = deque()  # 待处理订单
        self.processing_orders = set()  # 正在处理的订单
        self.completed_orders = set()   # 已完成的订单
        self.failed_orders = {}         # 失败的订单和重试次数
        
        # 加载状态
        self.load_state()
    
    def _check_and_reset_at_six_am(self):
        """第二天早上6点以后再清空队列状态"""
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, 'rb') as f:
                    state = pickle.load(f)
                
                # 检查保存时间
                save_time_str = state.get('save_time', '')
                if save_time_str:
                    save_time = datetime.fromisoformat(save_time_str)
                    now = datetime.now()
                    
                    # 如果保存时间是昨天或更早，并且现在是6点以后，清空队列
                    if save_time.date() < now.date() and now.hour >= 8:
                        logger.info(f"清空昨天队列，重新开始")
                        os.remove(self.state_file)
                        return
            except Exception as e:
                logger.warning(f"检查队列状态失败: {e}")
    
    def load_state(self):
        """从文件加载队列状态"""
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, 'rb') as f:
                    state = pickle.load(f)
                    self.pending_orders = state.get('pending_orders', deque())
                    self.processing_orders = state.get('processing_orders', set())
                    self.completed_orders = state.get('completed_orders', set())
                    self.failed_orders = state.get('failed_orders', {})
                logger.info(f"加载队列状态: {len(self.pending_orders)}待处理, {len(self.completed_orders)}已完成")
            except Exception as e:
                logger.warning(f"加载队列状态失败: {e}, 初始化新队列")
                self._init_empty_state()
        else:
            self._init_empty_state()
    
    def _init_empty_state(self):
        """初始化空状态"""
        self.pending_orders = deque()
        self.processing_orders = set()
        self.completed_orders = set()
        self.failed_orders = {}
    
    def save_state(self):
        """保存队列状态到文件"""
        try:
            state = {
                'pending_orders': self.pending_orders,
                'processing_orders': self.processing_orders,
                'completed_orders': self.completed_orders,
                'failed_orders': self.failed_orders,
                'save_time': datetime.now().isoformat()
            }
            with open(self.state_file, 'wb') as f:
                pickle.dump(state, f)
        except Exception as e:
            logger.error(f"保存队列状态失败: {e}")
    
    def add_orders(self, orders):
        """添加新订单到队列"""
        added_count = 0
        for order in orders:
            order_id = order.get('order_id')
            if not order_id:
                continue
                
            # 检查订单是否已经在任何队列中
            if (order_id not in self.completed_orders and 
                order_id not in self.processing_orders and
                order_id not in [o.get('order_id') for o in self.pending_orders]):
                
                self.pending_orders.append(order)
                added_count += 1
        
        if added_count > 0:
            self.save_state()
            logger.info(f"添加 {added_count} 个新订单到队列")
        
        return added_count
    
    def get_all_pending_orders(self):
        """获取所有待处理的订单列表（用于tqdm进度条）"""
        return list(self.pending_orders)
    
    def clear_pending_orders(self):
        """清空待处理队列（用于重新处理）"""
        self.pending_orders.clear()
        self.save_state()
    
    def mark_completed(self, order_id):
        """标记订单为已完成"""
        if order_id in self.processing_orders:
            self.processing_orders.remove(order_id)
        self.completed_orders.add(order_id)
        
        # 如果之前失败过，清除失败记录
        if order_id in self.failed_orders:
            del self.failed_orders[order_id]
        
        self.save_state()
    
    def mark_failed(self, order_id, error_msg=""):
        """标记订单处理失败"""
        if order_id in self.processing_orders:
            self.processing_orders.remove(order_id)
        
        # 记录重试次数
        retry_count = self.failed_orders.get(order_id, 0)
        
        if retry_count < self.max_retries:
            # 可以重试，重新加入队列
            self.failed_orders[order_id] = retry_count + 1
            logger.warning(f"订单 {order_id} 加入重试队列 (第{retry_count + 1}次)")
        else:
            # 超过最大重试次数
            logger.error(f"订单 {order_id} 超过最大重试次数({self.max_retries})")
        
        self.save_state()
    
    def has_pending_orders(self):
        """检查是否有待处理的订单"""
        return len(self.pending_orders) > 0
    
    def get_stats(self):
        """获取队列统计信息"""
        return {
            'pending': len(self.pending_orders),
            'processing': len(self.processing_orders),
            'completed': len(self.completed_orders),
            'failed': len(self.failed_orders),
            'total_retries': sum(self.failed_orders.values())
        }


# def get_already_processed_orders(output_dir="upload_results"):
#     """获取已经处理过的订单ID列表"""
#     processed_orders = set()
    
#     # 查找所有已生成的JSON文件
#     output_dir_path = os.path.join(ROOT_DIR, output_dir)
#     pattern = os.path.join(output_dir_path, "upload_*.json")
#     json_files = glob.glob(pattern)
    
#     for file_path in json_files:
#         try:
#             filename = os.path.basename(file_path)
#             parts = filename.split('_')
#             if len(parts) >= 2:
#                 order_id = parts[1]
#                 processed_orders.add(order_id)
#         except Exception as e:
#             logger.warning(f"解析文件名失败 {file_path}: {e}")
    
#     logger.info(f"发现 {len(processed_orders)} 个已处理的订单")
#     return processed_orders

def get_already_processed_orders(output_dir="upload_results"):
    """获取已经处理过的订单ID列表 - 从JSON内容读取"""
    processed_orders = set()
    
    output_dir_path = os.path.join(ROOT_DIR, output_dir)
    pattern = os.path.join(output_dir_path, "upload_*.json")
    json_files = glob.glob(pattern)
    
    for file_path in json_files:
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                order_id = data.get('data', {}).get('order_id')
                if order_id:
                    processed_orders.add(order_id)
        except Exception as e:
            logger.warning(f"读取JSON文件失败 {file_path}: {e}")
    
    logger.info(f"从JSON内容发现 {len(processed_orders)} 个已处理的订单")
    return processed_orders



def get_previous_hour_data():
    """改进版：回溯过去24小时，自动跨文件夹获取下一个未处理的小时数据"""
    from src.order_fetcher import OrderFetcher
    
    # 获取当前时间
    now = datetime.now()
    
    # 1. 设置回溯范围：从24小时前开始，逐个检查到当前小时的前一个小时
    target_time = None
    log_file_path = None
    
    logger.info("扫描过去24小时的日志完整性...")
    
    # 从最远的时间点往现在扫 (i从24递减到1)，支持跑很久以前的数据
    for i in range(35, 0, -1):
        check_time = now - timedelta(hours=i)
        check_time = check_time.replace(minute=0, second=0, microsecond=0)
        
        # 核心逻辑：动态生成日期文件夹和文件名
        date_str = check_time.strftime('%Y%m%d')
        hour_val = check_time.hour
        hour_str = f"{hour_val:02d}"
        
        # 对应你文件夹结构的路径
        hour_log_dir = os.path.join(ROOT_DIR, 'logs', date_str)
        log_filename = f"{date_str}_{hour_str}.log"
        check_file_path = os.path.join(hour_log_dir, log_filename)
        
        # 检查这个小时的数据是否存在
        if not os.path.exists(check_file_path):
            # 找到了最早的一个"洞"
            target_time = check_time
            log_file_path = check_file_path
            logger.info(f"发现数据缺失时段: {date_str} {hour_str}:00")
            break

    # 2. 如果循环走完没找到缺失，说明所有历史数据都齐了
    if not target_time:
        # 默认处理上一个小时
        last_hour = now - timedelta(hours=1)
        last_hour = last_hour.replace(minute=0, second=0, microsecond=0)
        date_str = last_hour.strftime('%Y%m%d')
        log_file_path = os.path.join(ROOT_DIR, 'logs', date_str, f"{date_str}_{last_hour.hour:02d}.log")
        
        if os.path.exists(log_file_path):
            logger.info(f"过去24小时数据已追平")
            return log_file_path
        else:
            target_time = last_hour

    # 3. 准备获取数据
    os.makedirs(os.path.dirname(log_file_path), exist_ok=True)
    
    logger.info(f"目标时段: {target_time.strftime('%Y-%m-%d %H:00:00')}")
    
    # 初始化OrderFetcher 
    analyzer3 = OrderFetcher()

    for handler in analyzer3.logger.handlers[:]:
        handler.close()
        analyzer3.logger.removeHandler(handler)
    
    # 设置日志文件为指定的文件名
    analyzer3.LOG_FILE = log_file_path
    analyzer3.logger.handlers.clear()
    
    # 重新配置文件处理器
    file_handler = logging.FileHandler(log_file_path, encoding='utf-8')
    file_handler.setLevel(logging.INFO)
    formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    file_handler.setFormatter(formatter)
    analyzer3.logger.addHandler(file_handler)
    
    # 执行分析，获取目标小时的数据
    try:
        logger.info(f"开始执行数据抓取: {target_time.strftime('%H:00')}...")
        success_orders, failed_orders, total_orders, dd = analyzer3.execute_full_analysis(
            start_datetime=target_time,
            analysis_hours=1
        )
        
        logger.info(f"数据获取完成: 成功 {len(success_orders)}, 失败 {len(failed_orders)}, 总计 {total_orders}")
        
        if os.path.exists(log_file_path):
            logger.info(f"成功生成订单日志文件")
            return log_file_path
        else:
            logger.warning("抓取结束但未检测到日志文件生成")
            return None
            
    except Exception as e:
        logger.error(f"获取数据过程中出错: {e}")
        import traceback
        # 简化错误输出
        logger.error(f"错误类型: {type(e).__name__}")
        return None


def patch_compliance_analyzer_logger(analyzer_instance):
    """修补 ComplianceAnalyzer 的日志记录器"""
    if hasattr(analyzer_instance, 'logger'):
        if not hasattr(analyzer_instance, '_original_logger'):
            analyzer_instance._original_logger = analyzer_instance.logger
        
        analyzer_instance.logger = logging.getLogger('src.compliance_analyzer')


def get_order_log_paths_for_date(date_str=None):
    """获取指定日期的所有订单日志文件路径"""
    if date_str is None:
        date_str = datetime.now().strftime('%Y%m%d')
    
    date_log_dir = os.path.join(ROOT_DIR, 'logs', date_str)
    
    if not os.path.exists(date_log_dir):
        logger.warning(f"日期目录不存在: {date_log_dir}")
        return []
    
    log_files = []
    for filename in os.listdir(date_log_dir):
        if filename.endswith('.log') and '_' in filename:
            file_path = os.path.join(date_log_dir, filename)
            log_files.append(file_path)
    
    logger.info(f"找到 {len(log_files)} 个订单日志文件")
    return log_files


# main.py 中的 OrderProcessor 类修改
class OrderProcessor:
    def __init__(self, voice_processor=None):
        self.voice_processor = voice_processor
        
    def process_order_with_preprocessed_voice(self, order, results_map):
        if not results_map:
            return order
        for msg in order.get('msgs', []):
            # 只有客服(servicer)的语音才处理
            # 记录原始类型
            orig_type = msg.get('msg_type')
            
            if msg.get('entity_type') == 'user' and orig_type in ['voice', 'meeting_voice_call']:
                audio_url = msg['content']
                transcribed_text = results_map.get(audio_url) or results_map.get(audio_url.strip() if audio_url else '')
                if transcribed_text:
                    msg['content'] = f"[语音转文本(客服)]: {transcribed_text}"
                    msg['msg_type'] = 'text'
                    msg['original_msg_type'] = orig_type
                else:
                    msg['content'] = f"[{'会议语音' if orig_type == 'meeting_voice_call' else '普通语音'}消息，转换失败]"
                    msg['msg_type'] = 'text'
                    msg['original_msg_type'] = orig_type  # <--- 转换失败也保留原始类型
        return order
    
    # def process_order_with_preprocessed_voice(self, order, results_map):
    #     if not results_map:
    #         return order
            
    #     for msg in order.get('msgs', []):
    #         # 只有客服(servicer)的语音才处理
    #         orig_type = msg.get('msg_type')
            
    #         if msg.get('entity_type') == 'user' and orig_type in ['voice', 'meeting_voice_call']:
    #             audio_url = msg['content']
    #             transcribed_text = results_map.get(audio_url)
                
    #             # 根据不同的语音类型显示不同的前缀
    #             if transcribed_text:
    #                 if orig_type == 'meeting_voice_call':
    #                     prefix = "[会议语音转文本(客服)]: "
    #                 elif orig_type == 'voice':
    #                     prefix = "[语音转文本(客服)]: "
    #                 else:
    #                     prefix = f"[{orig_type}转文本(客服)]: "
                    
    #                 msg['content'] = f"{prefix}{transcribed_text}"     
    #                 msg['msg_type'] = 'text'
    #                 msg['original_msg_type'] = orig_type
    #             else:
    #                 # 转换失败的情况
    #                 if orig_type == 'meeting_voice_call':
    #                     msg['content'] = f"[会议语音消息，转换失败]"
    #                 elif orig_type == 'voice':
    #                     msg['content'] = f"[普通语音消息，转换失败]"
    #                 else:
    #                     msg['content'] = f"[{orig_type}消息，转换失败]"
                    
    #                 msg['msg_type'] = 'text'
    #                 msg['original_msg_type'] = orig_type
    #     return order

    def consolidate_messages(self, msgs, group_size=5):
        """修改：只保留客服的消息，并进行合并"""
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
            for m in chunk:
                # 已经是客服了，直接拼内容
                text = m.get('content', '')
                contents.append(text)
            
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


def main(enable_voice=True, force_hour=None, offline=False, rerun=False, transcribe_only=False):
    """主函数 - 自动跳过已处理的订单，使用全量预处理加速
    
    Args:
        enable_voice: 是否启用语音处理
        force_hour: 指定小时（如 20260105_14）
        offline: 离线模式（不拉取数据、不调用语音转写 API）
        rerun: 强制重跑（不跳过已处理订单）
        transcribe_only: 仅补全语音转写，不做合规分析与上传
    """
    start_time = time.time()
    
    logger.info(f"开始合规分析上传流程{' (语音处理)' if enable_voice else ''}")
    
    # 性能配置（从 config.ini 的 [PERF] 读取）
    perf_cfg = load_perf_config()
    
    # 初始化队列（指定日期/小时重跑时，用独立 state_file 避免被“已完成”跳过）
    if rerun and force_hour:
        order_queue = OrderQueue(state_file=f"queue_state_rerun_{force_hour}.pkl", max_retries=2)
    else:
        order_queue = OrderQueue(state_file="queue_state.pkl", max_retries=2)
    
    # 1. 获取已处理的订单（从输出文件）
    processed_orders = set() if rerun else get_already_processed_orders()
    
    # 初始化各个模块
    extractor = DataExtractor()
    analyzer = ComplianceAnalyzer(max_workers=60)
    builder = JSONBuilder()
    uploader = UploadHandler(output_dir="upload_results")
    
    # 初始化语音处理器（如果启用）
    voice_processor = None
    if enable_voice:
        try:
            from src.voice_processor import VoiceProcessor
            # 语音转写并发数从 PERF 配置读取
            voice_processor = VoiceProcessor(max_workers=perf_cfg['voice_workers'])
            logger.info("语音处理器已启用 (全并行模式)")
        except Exception as e:
            logger.error(f"语音处理器初始化失败: {type(e).__name__}")
            enable_voice = False
    
    # 初始化订单处理器
    order_processor = OrderProcessor(voice_processor=voice_processor if enable_voice else None)
    
    # 修补 ComplianceAnalyzer 的日志记录器
    patch_compliance_analyzer_logger(analyzer)
    
    try:
        # 1. 📥 提取数据
        use_data_json = False
        if force_hour:
            # 指定小时重跑：优先用 _data.json（与语音缓存同源，URL 完全一致），否则用 .log
            date_part = force_hour[:8] if len(force_hour) >= 8 else datetime.now().strftime('%Y%m%d')
            data_json_path = os.path.join(ROOT_DIR, 'logs', date_part, f"{force_hour}_data.json")
            log_path = os.path.join(ROOT_DIR, 'logs', date_part, f"{force_hour}.log")
            if os.path.isfile(data_json_path):
                log_file_path = data_json_path
                use_data_json = True
                logger.info(f"步骤1: 指定重跑 {force_hour}，从 _data.json 提取（语音缓存可复用）")
            elif os.path.isfile(log_path):
                log_file_path = log_path
                logger.info(f"步骤1: 指定重跑 {force_hour}，从已有 log 提取（语音缓存可复用）")
            else:
                logger.error(f"指定小时 {force_hour} 的 log 或 _data.json 不存在")
                return
        else:
            logger.info("步骤1: 自动获取前一个小时订单数据")
            log_file_path = get_previous_hour_data()
        
        if not log_file_path:
            logger.error("未获取到订单数据，程序结束")
            return
        
        orders = extractor.extract_orders_from_data_json(log_file_path) if use_data_json else extractor.extract_orders_from_log(log_file_path)
       
        if not orders:
            logger.error("未提取到任何订单数据，程序结束")
            return
        
        # 过滤掉已处理的订单（rerun=True 时不跳过）
        if rerun:
            filtered_orders = list(orders)
        else:
            filtered_orders = []
            for order in orders:
                order_id = order.get('order_id')
                if (order_id not in processed_orders and 
                    order_id not in order_queue.completed_orders):
                    filtered_orders.append(order)
        
        # 添加到队列
        added_count = order_queue.add_orders(filtered_orders)
        
        # 获取队列中所有待处理订单
        pending_orders = order_queue.get_all_pending_orders()
        
        extract_stats = extractor.get_statistics()
        logger.info(f"数据提取完成: {extract_stats['processed_orders']} 订单, "
                   f"{extract_stats['total_messages']} 消息")
        logger.info(f"新增 {added_count} 个订单到队列")
        logger.info(f"队列中共有 {len(pending_orders)} 个待处理订单")
        
        if len(pending_orders) == 0:
            logger.info("所有订单都已处理完成！")
            return

        # ==========================================================
        # 🔊 语音预处理：转写结果单独存 logs/{日期}/{hour}_voice.json
        # - offline=True：只读缓存，不调用转写 API
        # - offline=False：缓存缺失则转写补齐并落盘
        # ==========================================================
        voice_results_map = {}
        if enable_voice and voice_processor and pending_orders:
            if force_hour:
                hour_key = force_hour.replace('_data', '')
            else:
                hour_key = os.path.splitext(os.path.basename(log_file_path))[0]

            voice_cache_path = get_voice_cache_path_for_hour(hour_key)
            voice_cache_exists = os.path.isfile(voice_cache_path)
            voice_results_map = load_voice_transcription_for_hour(hour_key)
            # online 模式下为了把该小时语音缓存补全，用“全量 orders”收集 URL；
            # offline 模式下仅影响本次过模型的订单，收集 pending_orders 即可
            scan_orders = orders if (not offline and orders) else pending_orders
            all_voice_urls = []
            for order in scan_orders:
                for msg in order.get('msgs', []):
                    if msg.get('entity_type') == 'user' and msg.get('msg_type') in ['voice', 'meeting_voice_call']:
                        u = (msg.get('content') or '').strip()
                        if u and u.startswith('http'):
                            all_voice_urls.append(u)
            if all_voice_urls:
                unique_urls = list(set(u.strip() for u in all_voice_urls))
                if offline:
                    urls_to_fetch = []
                elif voice_cache_exists:
                    # Reuse existing cache file for this hour and skip retranscription.
                    urls_to_fetch = []
                else:
                    urls_to_fetch = [u for u in unique_urls if u not in voice_results_map]
                    if urls_to_fetch:
                        new_results = voice_processor.batch_transcribe(urls_to_fetch)
                        for k, v in new_results.items():
                            if k and v:
                                voice_results_map[str(k).strip()] = v
                        save_voice_transcription_for_hour(hour_key, voice_results_map)

                if (not offline) and voice_cache_exists:
                    logger.info(f"voice cache exists for hour={hour_key}, skip transcription and reuse local file.")

                cached_count = len(unique_urls) - len(urls_to_fetch)
                logger.info(
                    f"--- 语音预处理: 当前小时 key={hour_key}，共 {len(unique_urls)} 条 URL，缓存命中 {cached_count}，"
                    f"{'离线不转写' if offline else f'本次转写 {len(urls_to_fetch)}'} ---"
                )
        # ==========================================================

        # 仅补全语音转写时，做到这里就退出，不做后续合规分析和上传
        if transcribe_only:
            logger.info("仅补全语音转写，不进行合规分析与上传。")
            return

        # 2. 🔍 处理订单（此时语音转写已完成，循环中只需“查表回填”）
        logger.info("步骤2: 合规分析")
        
        # 记录合规分析开始
        compliance_logger.info(f"开始批量合规分析 {'(启用语音预处理)' if enable_voice else ''}")
        compliance_logger.info(f"总订单数: {len(pending_orders)}")
        
        failed_orders_list = []
        success_count = 0
        
        # 使用tqdm显示订单处理进度（不保留 all_upload_data 列表，避免数千单时内存持续增长导致 MemoryError）
        for i, order in enumerate(tqdm(pending_orders, desc=f"分析进度{' (语音)' if enable_voice else ''}"), 1):
            order_id = order['order_id']
            
            try:
                # 处理语音消息：这里改为传入预处理好的 map
                if enable_voice:
                    order = order_processor.process_order_with_preprocessed_voice(order, voice_results_map)

                # 2. 将 5 条消息合并为 1 条
                order['msgs'] = order_processor.consolidate_messages(order.get('msgs', []), group_size=5)
                # 分析订单消息
                analysis_results = analyzer.analyze_order_messages(order)
                
                # 构建上传JSON（用完即丢，不加入大列表）
                upload_data = builder.build_upload_json(order, analysis_results)
                
                # 立即保存并后台上传（上传线程从文件读数据，不长期持有 upload_data）
                try:
                    uploader.save_upload_data(upload_data, upload_async=True)
                    success_count += 1
                    order_queue.mark_completed(order_id)
                except Exception as save_error:
                    logger.error(f"保存订单 {order_id} 失败: {type(save_error).__name__}")
                    failed_orders_list.append(order_id)
                    order_queue.mark_failed(order_id, str(save_error))
                
                # 每 N 单主动回收一次，减轻长时间运行的内存累积
                if i % 300 == 0:
                    gc.collect()
                
                if i % 5 == 0:
                    current_time = time.time()
                    elapsed = current_time - start_time
                    avg_time = elapsed / i if i > 0 else 0
                    logger.info(f"进度: {i}/{len(pending_orders)} | 成功: {success_count} | 失败: {len(failed_orders_list)}")
                    
            except Exception as e:
                logger.error(f"处理订单 {order_id} 时出错: {type(e).__name__}")
                failed_orders_list.append(order_id)
                order_queue.mark_failed(order_id, str(e))
                continue
        
        # 任务结束后的队列处理和统计逻辑完全保留
        order_queue.clear_pending_orders()
        # 释放大批量语音结果引用，便于 GC（长时间跑多轮时减轻累积）
        if enable_voice:
            voice_results_map.clear()
        compliance_logger.info(f"批量合规分析完成 - 成功: {success_count}, 失败: {len(failed_orders_list)}")
        
        # 3. 📊 输出统计 (保留原有输出格式)
        logger.info("流程完成!")
        extract_stats = extractor.get_statistics()
        analysis_stats = analyzer.get_statistics()
        build_stats = builder.get_statistics()
        upload_stats = uploader.get_statistics()
        queue_stats = order_queue.get_stats()
        
        print(f"\n" + "="*60)
        print(f"📊 数据提取: {extract_stats['processed_orders']} 订单, {extract_stats['total_messages']} 消息")
        print(f"🔍 合规分析: {analysis_stats['analyzed_count']} 消息分析, {analysis_stats['violation_count']} 违规")
        print(f"🏗️ JSON构建: {build_stats['built_count']} 订单, {build_stats['violation_orders']} 违规订单")
        print(f"📤 数据保存: {success_count} 成功, {len(failed_orders_list)} 失败")
        if enable_voice:
            print(f"🔊 语音处理: 已启用")
        
        # 后面所有的耗时计算和跳过统计全部保留...
        end_time = time.time()
        total_time = end_time - start_time
        logger.info(f"总耗时: {total_time:.2f} 秒")
        print(f"⏱️  总耗时: {total_time:.2f} 秒")
        if len(pending_orders) > 0:
            print(f"⚡  平均每个订单: {total_time/len(pending_orders):.2f} 秒")
        print(f"⏭️  跳过已处理: {len(processed_orders)} 个订单")
        
    except Exception as e:
        logger.error(f"流程执行失败: {type(e).__name__}")
        compliance_logger.error(f"流程执行失败: {type(e).__name__}")
        if 'pending_orders' in locals():
            logger.info(f"当前处理进度: {success_count + len(failed_orders_list)}/{len(pending_orders)}")


if __name__ == "__main__":
    
    # 解析命令行参数
    import argparse as ap
    
    parser = ap.ArgumentParser(description='批量订单处理工具')
    parser.add_argument('--clear', action='store_true', help='清空队列状态')
    parser.add_argument('--stats', action='store_true', help='显示队列状态')
    parser.add_argument('--list-dates', action='store_true', help='列出所有有订单数据的日期')
    parser.add_argument('--voice', '-v', action='store_true', help='启用语音转文本处理')
    parser.add_argument('--hour', type=str, default='', help='指定小时离线复跑，如 20260105_14：不拉取数据、不做语音转写，直接用 logs/{日期}/{hour}_data.json + {hour}_voice.json 过模型')
    parser.add_argument('--date', type=str, default='', help='指定日期重跑全天，如 20260105，按小时顺序依次处理该日所有已有数据')
    parser.add_argument('--after', type=int, default=None, metavar='HOUR', help='配合 --date 使用，仅处理该日指定小时及之后，如 --date 20260105 --after 14 表示只跑 14 点及以后')
    parser.add_argument('--transcribe', action='store_true', help='配合 --date/--hour 使用：允许补全语音转写并保存到 logs/{日期}/{hour}_voice.json（默认离线不转写）')
    
    # 解析sys.argv，跳过脚本名
    args = parser.parse_args(sys.argv[1:]) if len(sys.argv) > 1 else parser.parse_args([])
    
    if args.clear:
        # 清空队列状态
        queue_state_path = os.path.join(ROOT_DIR, 'queue_data', 'queue_state.pkl')
        if os.path.exists(queue_state_path):
            os.remove(queue_state_path)
            logger.info("已清空队列状态")
        else:
            logger.info("队列状态文件不存在")
        sys.exit(0)
    elif args.stats:
        # 显示队列状态
        queue_state_path = os.path.join(ROOT_DIR, 'queue_data', 'queue_state.pkl')
        if os.path.exists(queue_state_path):
            try:
                with open(queue_state_path, 'rb') as f:
                    state = pickle.load(f)
                    stats = {
                        'pending': len(state.get('pending_orders', [])),
                        'processing': len(state.get('processing_orders', set())),
                        'completed': len(state.get('completed_orders', set())),
                        'failed': len(state.get('failed_orders', {})),
                        'total': len(state.get('pending_orders', [])) + 
                                len(state.get('processing_orders', set())) + 
                                len(state.get('completed_orders', set()))
                    }
                    print(json.dumps(stats, indent=2, ensure_ascii=False))
            except Exception as e:
                print(f"读取队列状态失败: {e}")
        else:
            print("队列状态文件不存在")
        sys.exit(0)
    elif args.list_dates:
        # 列出所有有订单数据的日期
        logs_dir = os.path.join(ROOT_DIR, 'logs')
        if os.path.exists(logs_dir):
            # 获取所有日期文件夹（8位数字）
            dates = sorted([d for d in os.listdir(logs_dir) 
                          if os.path.isdir(os.path.join(logs_dir, d)) and d.isdigit() and len(d) == 8])
            print("已处理的日期:")
            for date in dates:
                date_dir = os.path.join(logs_dir, date)
                hour_files = [f for f in os.listdir(date_dir) if f.endswith('.log') and '_' in f]
                print(f"  {date}: {len(hour_files)} 小时数据")
        else:
            print("日志目录不存在")
        sys.exit(0)
    elif args.hour:
        # 指定小时模式：
        # - 不带 --transcribe：离线复跑，仅用本地 data/voice 过模型，不转写
        # - 带 --transcribe：仅补全语音转写，不做合规分析与上传
        logger.info(f"指定小时重跑: {args.hour}（模式：{'仅补全语音' if args.transcribe else '纯离线过模型'}）")
        main(
            enable_voice=True,
            force_hour=args.hour.strip(),
            offline=(not args.transcribe),
            rerun=True,
            transcribe_only=bool(args.transcribe),
        )
        sys.exit(0)
    elif args.date:
        # 指定日期重跑全天：依次处理该日所有小时（00, 01, ..., 23）
        date_str = args.date.strip()
        if len(date_str) != 8 or not date_str.isdigit():
            print(f"日期格式错误，应为 8 位数字，如 20260105")
            sys.exit(1)
        date_dir = os.path.join(ROOT_DIR, 'logs', date_str)
        if not os.path.isdir(date_dir):
            print(f"日期目录不存在: {date_dir}")
            sys.exit(1)
        # 从 .log 或 _data.json 收集小时 key，去重并排序
        hour_keys = set()
        for f in os.listdir(date_dir):
            if f.endswith('.log') and '_' in f:
                hour_keys.add(f.replace('.log', ''))
            elif f.endswith('_data.json'):
                hour_keys.add(f.replace('_data.json', ''))
        # --after N：仅保留 N 点及之后的小时（如 14 表示 14:00~23:59）
        if args.after is not None:
            filtered = []
            for hk in hour_keys:
                parts = hk.split('_')
                if len(parts) == 2 and parts[1].isdigit() and int(parts[1]) >= args.after:
                    filtered.append(hk)
            hour_keys = filtered
        hour_keys = sorted(hour_keys)
        if not hour_keys:
            print(f"日期 {date_str} 下无任何小时数据" + (f"（--after {args.after} 筛选后为空）" if args.after is not None else ""))
            sys.exit(1)
        logger.info(
            f"指定日期重跑: {date_str}"
            + (f"，{args.after}点及之后" if args.after is not None else "")
            + f"，共 {len(hour_keys)} 小时；模式={'仅补全语音' if args.transcribe else '纯离线过模型'}"
        )
        for i, hk in enumerate(hour_keys):
            logger.info(f"[{i+1}/{len(hour_keys)}] 处理小时: {hk}")
            main(
                enable_voice=True,
                force_hour=hk,
                offline=(not args.transcribe),
                rerun=True,
                transcribe_only=bool(args.transcribe),
            )
        logger.info(f"日期 {date_str} 全天处理完成")
        sys.exit(0)

    # 原有的无限循环
    while True:
        try:
            logger.info("开始新一轮任务处理")
            # main(enable_voice=args.voice)
            main(enable_voice=True)
            
            # 如果没有任务可处理，等待一段时间再检查
            logger.info("等待2分钟后检查新任务...")
            time.sleep(20)  # 等待2分钟
            
        except KeyboardInterrupt:
            logger.info("用户中断，程序退出")
            break
        except Exception as e:
            import traceback
            logger.error(f"主循环异常: {type(e).__name__}: {e}\n{traceback.format_exc()}")
            
            # 异常后等待一段时间再重试
            logger.info("异常后等待5分钟重试...")
            time.sleep(300)
