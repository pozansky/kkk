import pandas as pd
from src.rag_engine import ComplianceRAGEngine

df = pd.read_excel("exceltest.xlsx")
row = df.iloc[57]  # 索引 57 = 第 58 行
text = str(row.get('违规原文', ''))

engine = ComplianceRAGEngine()
result = engine.predict(text)

print(f"行 58/{len(df)}")
print(f"违规指导：{'是' if '违规指导' in result['triggered_event'] else '否'}")
print(f"触发事件：{result['triggered_event']}")
print(f"决策：{result['decision']}, 风险分数：{result['risk_score']}")
print(f"\n违规原文：")
print(text)
print(f"\n判定理由：")
print(result['reason'])
