import pandas as pd

df = pd.read_excel("exceltest.xlsx")
print(f"总共有 {len(df)} 行")
print("="*80)

# 显示第 5 行（索引 4）
if len(df) > 4:
    row = df.iloc[4]
    print(f"第 5 行内容：")
    print(f"违规原文：{row.get('违规原文', '')[:500]}")
    print(f"违反的具体规定：{row.get('违反的具体规定', '')}")
    print(f"违规原因：{row.get('违规原因', '')[:200]}")
else:
    print("第 5 行不存在")
