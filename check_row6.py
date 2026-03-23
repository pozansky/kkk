import pandas as pd

df = pd.read_excel("exceltest.xlsx")
print(f"总共有 {len(df)} 行")
print("="*80)

# 显示第 6 行（索引 5）
if len(df) > 5:
    row = df.iloc[5]
    print(f"第 6 行内容：")
    print(row.to_dict())
else:
    print("第 6 行不存在")
