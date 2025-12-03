import matplotlib.pyplot as plt
import matplotlib.patches as mpatches

def draw_sleep_sort_custom():
    
    input_data = [1, 3, 4, 5, 2]
    
    exec_duration = 0.2 
    
    color_sleep = '#87CEFA'  # 浅蓝：睡眠中
    color_run = '#32CD32'    # 鲜绿：运行中
    color_poll = '#D3D3D3'   # 灰色：调度器空转

    tasks = []
    total_tasks = len(input_data)
    for i, val in enumerate(input_data):
        tasks.append({
            'id': i + 1,           # 协程 ID
            'value': val,          # 睡眠时长
            'y': total_tasks - i,  # Y轴位置 (倒序排列，Co_1 在顶部)
            'label': f'Co_{i+1} (Val={val})'
        })

    # 创建画布
    fig, ax = plt.subplots(figsize=(12, 8))
    
    max_val = max(input_data)
    max_time = max_val + exec_duration + 1.0
    scheduler_y = 0 

    for task in tasks:
        val = task['value']
        y = task['y']
        
        # A. 睡眠阶段 (Sleep): 0 -> val
        ax.broken_barh([(0, val)], (y - 0.3, 0.6), facecolors=color_sleep, edgecolor='black', linewidth=0.5)
    
        ax.text(val/2, y, f'Sleep {val}s', ha='center', va='center', color='black', fontsize=8)
        
        # B. 运行阶段 (Run): val -> val + exec_duration
        ax.broken_barh([(val, exec_duration)], (y - 0.3, 0.6), facecolors=color_run, edgecolor='black')
    
        ax.text(val + exec_duration/2, y, str(val), ha='center', va='center', color='white', fontsize=9, fontweight='bold')
        
     
        ax.axvline(x=val, color='gray', linestyle=':', alpha=0.3)

  
    sorted_wake_times = sorted(input_data) # [1, 2, 3, 4, 5]
    
    poll_periods = []
    current_time = 0
    
    for wake_time in sorted_wake_times:
        if wake_time > current_time:
            poll_periods.append((current_time, wake_time - current_time))
        
        current_time = wake_time + exec_duration
        
        ax.annotate('', xy=(current_time, 0.4), xytext=(current_time, 1),
                    arrowprops=dict(facecolor='red', arrowstyle='->', alpha=0.5))

    poll_periods.append((current_time, 1.0))

    for period in poll_periods:
        ax.broken_barh([period], (scheduler_y - 0.3, 0.6), facecolors=color_poll, hatch='///', edgecolor='gray')

    ax.set_ylim(-1, total_tasks + 1)
    ax.set_xlim(0, max_time)
    
    ax.set_xlabel('Time (s)', fontsize=12)
    ax.set_title(f'Sleep Sort Timeline (Input: {input_data})', fontsize=14)
    
    y_ticks = [0] + [t['y'] for t in tasks]
    y_labels = ['Scheduler'] + [t['label'] for t in tasks]
    ax.set_yticks(y_ticks)
    ax.set_yticklabels(y_labels)
    
    ax.grid(True, axis='x', linestyle='--', alpha=0.3)

    legend_patches = [
        mpatches.Patch(color=color_sleep, label='Sleeping (Ready=False)'),
        mpatches.Patch(color=color_run, label='Running (Print & Finish)'),
        mpatches.Patch(facecolor=color_poll, hatch='///', edgecolor='gray', label='Scheduler Polling')
    ]
    ax.legend(handles=legend_patches, loc='upper right')

    plt.tight_layout()
    
    plt.savefig('sleep_sort_custom.png', dpi=300)
    print("图表已生成并保存为: sleep_sort_custom.png")
    # plt.show()

if __name__ == "__main__":
    draw_sleep_sort_custom()