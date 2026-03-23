import pandas as pd
import os
from src.rag_engine import ComplianceRAGEngine

# 切换到脚本所在目录
script_dir = os.path.dirname(os.path.abspath(__file__))
os.chdir(script_dir)

# 使用 exceltest.xlsx 文件
file_path = "exceltest.xlsx"
df = pd.read_excel(file_path)

print(f"总行数：{len(df)}")
print()

# 初始化引擎
engine = ComplianceRAGEngine()

# 要检查的行号
rows_to_check = [14, 21, 22, 27, 28, 34, 36, 37, 43]

print("="*80)
print("检查特定行的违规情况")
print("="*80)

for row_num in rows_to_check:
    idx = row_num - 1  # 转换为 0-based 索引
    row = df.iloc[idx]
    
    # 获取违规原文
    if "违规原文" in df.columns:
        text = row["违规原文"]
    elif "原文" in df.columns:
        text = row["原文"]
    else:
        text = row[df.columns[0]]
    
    print(f"\n{'='*80}")
    print(f"行 {row_num}")
    print(f"{'='*80}")
    print(f"原文:\n{text[:300]}..." if len(str(text)) > 300 else f"原文:\n{text}")
    print()
    
    # 预测
    result = engine.predict(text)
    
    print(f"是否违规：{result['violation']}")
    print(f"触发事件：{result['triggered_event']}")
    print(f"风险分数：{result['risk_score']}")
    print(f"决策：{result['decision']}")
    
    # 如果是违规指导，详细分析
    if '违规指导' in str(result['triggered_event']):
        print(f"\n>>> 触发违规指导，分析原因:")
        reason_display = result['reason'][:400] + "..." if len(result['reason']) > 400 else result['reason']
        print(f"理由：{reason_display}")
        
        # 判断是否误判
        if "加入后" in text or "合作后" in text or "服务介绍" in text:
            print(">>> 可能是误判：原文明确是服务介绍话术")
        elif "历史" in text or "回顾" in text or "之前" in text or "已经" in text:
            print(">>> 可能是误判：原文是历史回顾或已发生事件")
        elif "模拟" in text:
            print(">>> 可能是误判：原文是模拟操作")
        elif "您" in text and ("买了" in text or "持有" in text or "持仓" in text) and "干嘛" in text:
            print(">>> 可能是误判：原文是对已持有股票的分析")
        else:
            print(">>> 需要进一步分析")
    print()
