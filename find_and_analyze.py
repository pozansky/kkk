import pandas as pd
import os
from src.rag_engine import ComplianceRAGEngine

# 切换到脚本所在目录
script_dir = os.path.dirname(os.path.abspath(__file__))
os.chdir(script_dir)

# 使用 exceltest.xlsx 文件
file_path = "exceltest.xlsx"
df = pd.read_excel(file_path)

print(f"总行数：{len(df)}")
print()

# 初始化引擎
engine = ComplianceRAGEngine()

# 存储违规指导案例
e13_cases = []

# 逐行检查
for idx in range(len(df)):
    row = df.iloc[idx]
    
    # 获取违规原文
    if "违规原文" in df.columns:
        text = row["违规原文"]
    elif "原文" in df.columns:
        text = row["原文"]
    else:
        text = row[df.columns[0]]
    
    # 预测
    result = engine.predict(text)
    
    # 只保存违规指导的案例
    if result['violation'] and '违规指导' in str(result['triggered_event']):
        e13_cases.append({
            '行号': idx + 1,
            '原文': text,
            '是否违规': result['violation'],
            '触发事件': result['triggered_event'],
            '风险分数': result['risk_score'],
            '决策': result['decision'],
            '理由': result['reason']
        })

# 输出所有违规指导案例
print(f"\n{'='*80}")
print(f"违规指导案例汇总 (共 {len(e13_cases)} 个)")
print(f"{'='*80}")

for case in e13_cases:
    print(f"\n{'='*80}")
    print(f"行 {case['行号']}")
    print(f"{'='*80}")
    print(f"触发事件：{case['触发事件']}")
    print(f"风险分数：{case['风险分数']}")
    print(f"决策：{case['决策']}")
    print(f"\n原文:\n{case['原文'][:300]}..." if len(str(case['原文'])) > 300 else f"\n原文:\n{case['原文']}")
    print(f"\n理由:\n{case['理由'][:400]}..." if len(case['理由']) > 400 else f"\n理由:\n{case['理由']}")
    print()

# 保存结果
output_df = pd.DataFrame(e13_cases)
output_path = "违规指导案例.xlsx"
output_df.to_excel(output_path, index=False)
print(f"\n{'='*80}")
print(f"结果已保存到：{output_path}")
print(f"共找到 {len(e13_cases)} 个违规指导案例")
