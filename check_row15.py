import pandas as pd

df = pd.read_excel("exceltest.xlsx")
print(f"总共有 {len(df)} 行")
print("="*80)

# 显示第 15 行（索引 14）
if len(df) > 14:
    row = df.iloc[14]
    print(f"第 15 行内容：")
    for col, val in row.to_dict().items():
        print(f"{col}: {val}")
else:
    print("第 15 行不存在")
