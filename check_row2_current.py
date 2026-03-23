import pandas as pd

df = pd.read_excel("exceltest.xlsx")
print(f"总共有 {len(df)} 行")
print("="*80)

# 显示第 2 行（索引 1）
if len(df) > 1:
    row = df.iloc[1]
    print(f"第 2 行内容：")
    print(f"违规原文：{row.get('违规原文', '')[:500]}")
    print(f"违反的具体规定：{row.get('违反的具体规定', '')}")
    print(f"违规原因：{row.get('违规原因', '')[:200]}")
else:
    print("第 2 行不存在")
