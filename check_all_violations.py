import pandas as pd
from src.rag_engine import ComplianceRAGEngine

# 读取 Excel 文件
excel_file = "exceltest.xlsx"
df = pd.read_excel(excel_file)

print(f"总共有 {len(df)} 行数据")
print("="*80)

violation_rows = []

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
        violation_rows.append({
            'row_num': row_num,
            'text': text[:300],
            'reason': result['reason'][:500],
            'risk_score': result['risk_score']
        })
        print(f"\n{'='*80}")
        print(f"行 {row_num}/{len(df)} - ❌ 违规指导")
        print(f"风险分数：{result['risk_score']}")
        print(f"违规原文片段：{text[:300]}...")
        print(f"判定理由：{result['reason'][:500]}")

print(f"\n{'='*80}")
print(f"总共发现 {len(violation_rows)} 行违规指导")
