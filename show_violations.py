import pandas as pd
import os

# 切换到脚本所在目录
script_dir = os.path.dirname(os.path.abspath(__file__))
os.chdir(script_dir)

# 读取原始数据
file_path = "exceltest.xlsx"
df_original = pd.read_excel(file_path)

# 读取检查结果（如果存在）
result_path = "检查结果.xlsx"
if os.path.exists(result_path):
    df_result = pd.read_excel(result_path)
    
    # 筛选出违规的行
    df_violations = df_result[df_result['是否违规'] == True]
    
    print(f"总行数：{len(df_result)}")
    print(f"违规行数：{len(df_violations)}")
    print(f"合规行数：{len(df_result) - len(df_violations)}")
    print()
    
    # 显示所有违规案例
    print("="*80)
    print("违规案例列表")
    print("="*80)
    
    for idx, row in df_violations.iterrows():
        row_num = int(row['行号'])
        original_row = df_original.iloc[row_num - 1]
        
        print(f"\n行 {row_num}:")
        print(f"  是否违规：{row['是否违规']}")
        print(f"  触发事件：{row['触发事件']}")
        print(f"  风险分数：{row['风险分数']}")
        print(f"  决策：{row['决策']}")
        
        # 显示原文
        if "违规原文" in df_original.columns:
            text = original_row["违规原文"]
        else:
            text = original_row[df_original.columns[0]]
        print(f"  原文：{text[:200]}..." if len(str(text)) > 200 else f"  原文：{text}")
        print()
else:
    print("检查结果文件不存在，程序可能还在运行中...")
