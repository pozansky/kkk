import pandas as pd

df = pd.read_excel("exceltest.xlsx")
print(f"总共有 {len(df)} 行")
print("="*80)

# 显示第 1 行（索引 0）
if len(df) > 0:
    row = df.iloc[0]
    print(f"第 1 行内容：")
    for col, val in row.to_dict().items():
        print(f"{col}: {val}")
else:
    print("第 1 行不存在")
