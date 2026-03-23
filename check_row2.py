import pandas as pd

df = pd.read_excel("exceltest.xlsx")
print(f"总共有 {len(df)} 行")
print("="*80)

# 显示第 2 行（索引 1）
if len(df) > 1:
    row = df.iloc[1]
    print(f"第 2 行内容：")
    for col, val in row.to_dict().items():
        print(f"{col}: {val}")
else:
    print("第 2 行不存在")
