import pandas as pd
from src.rag_engine import ComplianceRAGEngine

# 读取 Excel 文件
excel_file = "exceltest.xlsx"
df = pd.read_excel(excel_file)

print(f"总共有 {len(df)} 行数据")
print("="*80)

# 统计
compliant_count = 0
violation_count = 0
rows_to_drop = []

# 逐行测试
for idx, row in df.iterrows():
    row_num = idx + 1  # 行号从 1 开始
    text = str(row.get('违规原文', ''))
    
    if not text or text.strip() == '':
        continue
    
    # 每次都创建新引擎，避免状态污染
    engine = ComplianceRAGEngine()
    result = engine.predict(text)
    
    # 只检查违规指导
    has_violation_guidance = "违规指导" in result.get('triggered_event', '')
    violation = result['decision'] == 'violation' and result['risk_score'] > 0 and has_violation_guidance
    
    if violation:
        print(f"行 {row_num}/{len(df)} - ❌ 违规指导")
        violation_count += 1
    else:
        compliant_count += 1
        rows_to_drop.append(idx)

# 删除合规的行
if rows_to_drop:
    print(f"\n删除 {len(rows_to_drop)} 行合规数据...")
    df = df.drop(rows_to_drop).reset_index(drop=True)
    df.to_excel(excel_file, index=False)
    print(f"已保存到 {excel_file}")

print(f"\n统计：合规 {compliant_count} 行（已删除），违规 {violation_count} 行")
print(f"剩余 {len(df)} 行")
