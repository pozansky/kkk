import pandas as pd
from src.rag_engine import ComplianceRAGEngine

df = pd.read_excel("exceltest.xlsx")
row = df.iloc[1]  # 索引 1 = 第 2 行
text = str(row.get('违规原文', ''))

engine = ComplianceRAGEngine()
result = engine.predict(text)

print(f"行 2/{len(df)}")
print(f"违规指导：{'是' if '违规指导' in result['triggered_event'] else '否'}")
print(f"触发事件：{result['triggered_event']}")
print(f"决策：{result['decision']}, 风险分数：{result['risk_score']}")
print(f"\n完整违规原文：")
print(text)
print(f"\n判定理由：")
print(result['reason'])
