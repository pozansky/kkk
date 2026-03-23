import pandas as pd
import os
from src.rag_engine import ComplianceRAGEngine

# 切换到脚本所在目录
script_dir = os.path.dirname(os.path.abspath(__file__))
os.chdir(script_dir)
print(f"当前目录：{os.getcwd()}")

# 使用 exceltest.xlsx 文件
file_path = "exceltest.xlsx"
print(f"尝试读取：{file_path}")
print(f"文件是否存在：{os.path.exists(file_path)}")

df = pd.read_excel(file_path)

print(f"总行数：{len(df)}")
print(f"列名：{df.columns.tolist()}")
print()

# 初始化引擎
engine = ComplianceRAGEngine()

# 处理第一行
idx = 0
row = df.iloc[idx]

print(f"\n{'='*80}")
print(f"行 {idx + 1}/{len(df)}")
print(f"{'='*80}")

# 获取违规原文（假设列名为"违规原文"或第一列）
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
print(f"理由：{result['reason'][:200]}..." if len(result['reason']) > 200 else f"理由：{result['reason']}")
