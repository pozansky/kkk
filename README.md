# 合规分析系统架构文档

## 📋 项目概述

这是一个自动化的合规分析系统，用于处理订单聊天记录并进行合规性检测。  
系统支持文本消息与语音消息，输出结构化违规结果并进行上传落盘。

## 📁 项目结构

```text
compliance_analysis/
├── main.py                      # 主入口文件 - 队列管理和调度器
├── src/
│   ├── __init__.py
│   ├── order_fetcher.py         # 订单数据获取模块
│   ├── data_extractor.py        # 数据提取器
│   ├── order_processor.py       # 消息整合与语音回填
│   ├── voice_processor.py       # 语音转写处理
│   ├── compliance_analyzer.py   # 合规分析器（并行分析）
│   ├── rag_engine.py            # RAG引擎（规则与案例判定）
│   ├── json_builder.py          # JSON构建器
│   ├── upload_handler.py        # 上传处理器
│   ├── rules.md                 # 合规总规则
│   └── cases/                   # 分事件规则与案例库
├── config.ini                   # 配置文件
├── logs/                        # 日志目录
│   ├── YYYYMMDD/                # 按日期分类的小时数据
│   │   ├── YYYYMMDD_HH_data.json
│   │   └── YYYYMMDD_HH_voice.json
│   ├── processing.log           # 主流程日志
│   └── compliance_analysis.log  # 合规分析详细日志
├── queue_data/                  # 队列状态数据
│   └── queue_state.pkl          # 队列持久化文件
└── upload_results/              # 上传结果文件
```

## 🔧 核心模块说明

### 1. 主调度器 (`main.py`)

**功能**：系统调度中枢，负责：
- 队列管理（添加、处理、重试、完成订单）
- 调度各模块执行顺序
- 日志系统配置和管理
- 异常处理与恢复

**关键特性**：
- 自动获取前一小时数据（默认流程）
- 队列状态持久化（支持重启恢复）
- 支持订单重试机制（最大重试次数可配置）
- 多线程并行处理

### 2. 订单获取器 (`src/order_fetcher.py`)

**功能**：从外部 API 获取订单与聊天记录。

**关键能力**：
- 支持 RSA/AES 加密通信
- 获取指定时间范围订单列表
- 提取订单聊天记录
- 并发处理多订单

**主要方法**：
- `execute_full_analysis()`：执行完整数据获取流程
- `fetch_and_decrypt_order_list()`：获取并解密订单列表
- `process_single_order()`：处理单个订单聊天记录

### 3. 数据提取器 (`src/data_extractor.py`)

**功能**：从小时日志中提取结构化订单数据。

**关键能力**：
- 解析订单日志文件
- 提取用户消息内容
- 过滤无效数据

### 4. 消息处理器 (`src/order_processor.py`)

**功能**：合并消息与语音文本回填。

**关键能力**：
- 消息分组合并
- 将语音转写结果回填到订单消息
- 为后续合规分析提供统一输入

### 5. 语音处理器 (`src/voice_processor.py`)

**功能**：语音 URL 转文本并管理小时转写文件。

**当前生效逻辑（重点）**：
- 若 `logs/{date}/{hour}_voice.json` 已存在，则直接复用，不重复转写。
- 若不存在，才会在允许转写时生成新文件。

### 6. 合规分析器 (`src/compliance_analyzer.py`)

**功能**：并行分析订单消息合规性。

**关键能力**：
- 多线程并行分析消息
- 集成 RAG 引擎执行规则判断
- 汇总违规统计

**主要方法**：
- `analyze_order_messages()`：分析单订单全部消息
- `_analyze_messages_parallel()`：并行分析多条消息

### 7. RAG 引擎 (`src/rag_engine.py`)

**功能**：基于规则与案例库进行合规判断。

**关键能力**：
- 结合规则、good/bad case、易错说明进行判定
- 输出结构化违规结果（事件、得分、理由）
- 规则集合以 `src/rules.md` 与 `src/cases/*.md` 为准

### 8. JSON 构建器 (`src/json_builder.py`)

**功能**：构建标准化上传 JSON。

**关键能力**：
- 整合订单数据与分析结果
- 输出标准字段结构
- 支持批量构建

### 9. 上传处理器 (`src/upload_handler.py`)

**功能**：处理上传及上传结果落盘。

**关键能力**：
- 保存分析结果文件
- 生成上传结果记录
- 管理上传结果目录

## ⚙️ 配置说明

### 配置文件 (`config.ini`)

```ini
[API]
url_get_order_list = https://example.com/api/get_order_list
url_get_chat_log = https://example.com/api/get_chat_log
url_submit_encrypted = https://example.com/api/submit
appsecret = your_app_secret
agent = your_agent
appid = your_app_id
preprocess = 1
aes_DEFAULT_KEY = your_aes_key

[Keys]
public_key_path = C:/CODE/compliance_1202/public_key.pem
private_key_path = C:/CODE/compliance_1202/private_key.pem
```

说明：
- 实际生产配置请使用真实 API 与密钥。
- 若涉及模型并发参数，以 `config.ini` 中 `PERF` 段配置为准。

## 🚀 运行方式

```bash
python main.py
```

常用参数：

```bash
python main.py --stats
python main.py --clear
python main.py --list-dates
python main.py --hour 20260310_09
python main.py --hour 20260310_09 --transcribe
python main.py --date 20260310
python main.py --date 20260310 --after 14
python main.py --date 20260310 --after 14 --transcribe
```

参数说明：
- `--stats`：查看队列状态
- `--clear`：清空队列状态
- `--list-dates`：列出可重跑日期
- `--hour`：按小时重跑
- `--date`：按天重跑
- `--after`：按小时阈值过滤
- `--transcribe`：允许补做语音转写（默认离线重跑不补转写）

## 🧭 维护建议

- 规则维护入口：`src/rules.md`、`src/cases/*.md`
- `good case` / `bad case` 建议优先保留原句
- `易错说明` 建议总结边界，不堆砌过多重复样例
- 每次规则更新后，至少执行一次 `--hour` 回放验证
