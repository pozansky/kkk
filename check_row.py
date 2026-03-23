import pandas as pd
import os
import sys
from src.rag_engine import ComplianceRAGEngine

# 切换到脚本所在目录
script_dir = os.path.dirname(os.path.abspath(__file__))
os.chdir(script_dir)

# 使用 exceltest.xlsx 文件
file_path = "exceltest.xlsx"
df = pd.read_excel(file_path)

print(f"总行数：{len(df)}")
print(f"列名：{df.columns.tolist()}")
print()

# 初始化引擎
engine = ComplianceRAGEngine()

# 从命令行参数获取行号，如果没有则处理第一行
if len(sys.argv) > 1:
    row_num = int(sys.argv[1]) - 1  # 转换为 0-based 索引
else:
    row_num = 0

if row_num < 0 or row_num >= len(df):
    print(f"行号超出范围 (1-{len(df)})")
    sys.exit(1)

row = df.iloc[row_num]

print(f"\n{'='*80}")
print(f"行 {row_num + 1}/{len(df)}")
print(f"{'='*80}")

# 获取违规原文
if "违规原文" in df.columns:
    text = row["违规原文"]
elif "原文" in df.columns:
    text = row["原文"]
else:
    # 使用第一列
    text = row[df.columns[0]]

print(f"原文：{text}")
print()

# 预测
result = engine.predict(text)

print(f"是否违规：{result['violation']}")
print(f"触发事件：{result['triggered_event']}")
print(f"风险分数：{result['risk_score']}")
print(f"决策：{result['decision']}")
reason_display = result['reason'][:300] + "..." if len(result['reason']) > 300 else result['reason']
print(f"理由：{reason_display}")
