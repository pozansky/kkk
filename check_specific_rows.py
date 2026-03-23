import pandas as pd
from src.rag_engine import ComplianceRAGEngine

# 读取 Excel 文件
excel_file = "exceltest.xlsx"
df = pd.read_excel(excel_file)

# 检查特定的行
rows_to_check = [1, 2, 57, 58, 64, 65]  # 索引从 0 开始，所以减 1

for idx in rows_to_check:
    if idx >= len(df):
        continue
    
    row_num = idx + 1
    row = df.iloc[idx]
    text = str(row.get('违规原文', ''))
    
    if not text or text.strip() == '':
        continue
    
    engine = ComplianceRAGEngine()
    result = engine.predict(text)
    
    has_violation_guidance = "违规指导" in result.get('triggered_event', '')
    violation = result['decision'] == 'violation' and result['risk_score'] > 0 and has_violation_guidance
    
    print(f"\n{'='*80}")
    print(f"行 {row_num}/{len(df)}")
    print(f"违规指导：{'是' if violation else '否'}")
    print(f"触发事件：{result['triggered_event']}")
    print(f"决策：{result['decision']}, 风险分数：{result['risk_score']}")
    print(f"\n违规原文片段：")
    print(text[:400])
    print(f"\n判定理由：")
    print(result['reason'][:600])
