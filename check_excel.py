import pandas as pd
from src.rag_engine import ComplianceRAGEngine

# 读取 Excel 文件
file_path = "合规-AI 质检列表 20260317160347.xlsx"
df = pd.read_excel(file_path)

print(f"总行数：{len(df)}")
print(f"列名：{df.columns.tolist()}")
print()

# 初始化引擎
engine = ComplianceRAGEngine()

# 逐行检查
results = []
for idx, row in df.iterrows():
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
    
    if pd.isna(text) or not text or str(text).strip() == '':
        print("跳过空行")
        continue
    
    print(f"原文：{text[:100]}..." if len(str(text)) > 100 else f"原文：{text}")
    
    # 预测
    result = engine.predict(text)
    
    print(f"是否违规：{result['violation']}")
    print(f"触发事件：{result['triggered_event']}")
    print(f"风险分数：{result['risk_score']}")
    print(f"决策：{result['decision']}")
    
    results.append({
        '行号': idx + 1,
        '原文': text,
        '是否违规': result['violation'],
        '触发事件': result['triggered_event'],
        '风险分数': result['risk_score'],
        '决策': result['decision']
    })

# 汇总统计
print(f"\n{'='*80}")
print("汇总统计")
print(f"{'='*80}")
total = len(results)
violations = sum(1 for r in results if r['是否违规'])
compliant = total - violations
print(f"总数：{total}")
print(f"违规：{violations}")
print(f"合规：{compliant}")
print(f"违规率：{violations/total*100:.2f}%")

# 保存结果
output_df = pd.DataFrame(results)
output_path = "检查结果.xlsx"
output_df.to_excel(output_path, index=False)
print(f"\n结果已保存到：{output_path}")
