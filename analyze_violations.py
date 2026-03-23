import pandas as pd
import os

# 切换到脚本所在目录
script_dir = os.path.dirname(os.path.abspath(__file__))
os.chdir(script_dir)

# 读取检查结果
result_path = "检查结果.xlsx"
if os.path.exists(result_path):
    df_result = pd.read_excel(result_path)
    
    # 读取原始数据
    file_path = "exceltest.xlsx"
    df_original = pd.read_excel(file_path)
    
    # 筛选出违规指导的案例
    df_violations = df_result[df_result['是否违规'] == True]
    
    # 只保留触发事件包含"违规指导"的
    df_e13 = df_violations[df_violations['触发事件'].str.contains('违规指导', na=False)]
    
    print(f"总行数：{len(df_result)}")
    print(f"违规行数：{len(df_violations)}")
    print(f"违规指导行数：{len(df_e13)}")
    print()
    
    if len(df_e13) == 0:
        print("没有找到触发'违规指导'的案例")
        print("\n所有违规案例的触发事件:")
        for idx, row in df_violations.iterrows():
            print(f"  行 {int(row['行号'])}: {row['触发事件']}")
    else:
        print("="*80)
        print("违规指导案例详细分析")
        print("="*80)
        
        for idx, row in df_e13.iterrows():
            row_num = int(row['行号'])
            original_row = df_original.iloc[row_num - 1]
            
            print(f"\n{'='*80}")
            print(f"行 {row_num}")
            print(f"{'='*80}")
            print(f"风险分数：{row['风险分数']}")
            print(f"决策：{row['决策']}")
            print(f"触发事件：{row['触发事件']}")
            
            # 显示原文
            if "违规原文" in df_original.columns:
                text = original_row["违规原文"]
            else:
                text = original_row[df_original.columns[0]]
            print(f"\n原文:\n{text}")
            print()
else:
    print("检查结果文件不存在")
    print("请等待 check_violations_only.py 运行完成")
