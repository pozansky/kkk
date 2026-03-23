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
print(f"列名：{df.columns.tolist()}")
print()

# 初始化引擎
engine = ComplianceRAGEngine()

# 统计结果
results = []
compliant_count = 0
violation_count = 0

# 逐行检查
for idx in range(len(df)):
    row = df.iloc[idx]
    
    print(f"\n{'='*80}")
    print(f"行 {idx + 1}/{len(df)}")
    print(f"{'='*80}")
    
    # 获取违规原文
    if "违规原文" in df.columns:
        text = row["违规原文"]
    elif "原文" in df.columns:
        text = row["原文"]
    else:
        text = row[df.columns[0]]
    
    print(f"原文：{text[:150]}..." if len(str(text)) > 150 else f"原文：{text}")
    print()
    
    # 预测
    result = engine.predict(text)
    
    print(f"是否违规：{result['violation']}")
    print(f"触发事件：{result['triggered_event']}")
    print(f"风险分数：{result['risk_score']}")
    print(f"决策：{result['decision']}")
    reason_display = result['reason'][:200] + "..." if len(result['reason']) > 200 else result['reason']
    print(f"理由：{reason_display}")
    
    # 统计
    results.append({
        '行号': idx + 1,
        '是否违规': result['violation'],
        '触发事件': result['triggered_event'],
        '风险分数': result['risk_score'],
        '决策': result['decision']
    })
    
    if result['violation']:
        violation_count += 1
    else:
        compliant_count += 1
    
    print(f"\n当前统计：合规 {compliant_count} 行，违规 {violation_count} 行")

# 最终汇总
print(f"\n{'='*80}")
print("最终汇总")
print(f"{'='*80}")
print(f"总行数：{len(results)}")
print(f"合规：{compliant_count} 行 ({compliant_count/len(results)*100:.2f}%)")
print(f"违规：{violation_count} 行 ({violation_count/len(results)*100:.2f}%)")

# 保存结果
output_df = pd.DataFrame(results)
output_path = "检查结果.xlsx"
output_df.to_excel(output_path, index=False)
print(f"\n结果已保存到：{output_path}")
