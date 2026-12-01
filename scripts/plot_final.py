"""Figures from all 24 frozen observations, no hand-entered measurements."""
from pathlib import Path
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties,fontManager
from analyze_final import ROOT,BATCH,analyze
def main():
    _,stats,_=analyze()
    candidates=[Path('/mnt/c/Windows/Fonts/msyh.ttc'),Path('C:/Windows/Fonts/msyh.ttc'),Path('/usr/share/fonts/truetype/wqy/wqy-microhei.ttc')]
    font=next((p for p in candidates if p.exists()),None)
    if font:
        fontManager.addfont(str(font));plt.rcParams['font.family']=FontProperties(fname=str(font)).get_name()
    plt.rcParams.update({'axes.unicode_minus':False,'font.size':11,'savefig.dpi':180})
    out=ROOT/'figures';out.mkdir(exist_ok=True)
    colors=['#3178a8']*4+['#d07a32']*4
    labels=[s['configuration'].replace('-',' ') for s in stats]
    x=list(range(8));means=[s['mean_seconds'] for s in stats];sd=[s['sample_sd_seconds'] for s in stats]
    fig,axes=plt.subplots(1,2,figsize=(13,5),gridspec_kw={'width_ratios':[1.3,1]})
    axes[0].bar(x,means,yerr=sd,capsize=4,color=colors)
    axes[0].set_xticks(x,labels,rotation=40,ha='right');axes[0].set_ylabel('完整程序 wall time（秒）');axes[0].set_title('八配置平均运行时间（全部配置）');axes[0].set_ylim(bottom=0)
    ids=[1,2,3,5,6,7]
    axes[1].bar(range(6),[means[i] for i in ids],yerr=[sd[i] for i in ids],capsize=4,color=[colors[i] for i in ids]);axes[1].set_xticks(range(6),[labels[i] for i in ids],rotation=40,ha='right');axes[1].set_ylabel('wall time（秒）');axes[1].set_title('O1–O3 配置放大');axes[1].set_ylim(bottom=0)
    fig.suptitle('sum_sequence：三轮均值；误差线为样本标准差（n=3）');fig.tight_layout();fig.savefig(out/'runtime-comparison.png');plt.close(fig)
    fig,ax=plt.subplots(figsize=(11,5));ax.bar(x,[s['executable_bytes']/1024 for s in stats],color=colors,label='完整 ELF 文件');ax.scatter(x,[s['text']/1024 for s in stats],color='black',marker='_',s=220,label='GNU size 的 text 汇总')
    ax.set_xticks(x,labels,rotation=25);ax.set_ylabel('大小（KiB，1 KiB=1024 字节）');ax.set_title('八配置可执行文件大小：三轮同配置字节一致');ax.legend();ax.set_ylim(bottom=0);fig.tight_layout();fig.savefig(out/'binary-size-comparison.png');plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(12,5))
    for k,ids in enumerate(([0,4],[1,2,3,5,6,7])):
        for i in ids: axes[k].plot([1,2,3],stats[i]['times_seconds'],marker='o',label=labels[i])
        axes[k].set_xticks([1,2,3],['第1轮','第2轮','第3轮']);axes[k].set_ylabel('完整程序 wall time（秒）');axes[k].set_title('O0 三轮观测' if k==0 else 'O1–O3 三轮观测');axes[k].legend(fontsize=9);axes[k].grid(alpha=.2)
    fig.suptitle('三轮原始运行时间（连线仅便于追踪配置，不代表连续采样）');fig.tight_layout();fig.savefig(out/'runtime-variation.png');plt.close(fig)
    fig,ax=plt.subplots(figsize=(10,6))
    for i,s in enumerate(stats):
        ax.errorbar(s['executable_bytes']/1024,s['mean_seconds'],yerr=s['sample_sd_seconds'],fmt='o',color=colors[i],capsize=3)
        ax.annotate(labels[i],(s['executable_bytes']/1024,s['mean_seconds']),xytext=(5,7 if i%2 else -14),textcoords='offset points',fontsize=10)
    ax.set_xlabel('完整 ELF 文件大小（KiB）');ax.set_ylabel('平均 wall time（秒，对数刻度）');ax.set_yscale('log');ax.set_title('运行时间与文件大小：较小文件不必然更快');ax.grid(alpha=.2);fig.tight_layout();fig.savefig(out/'runtime-size-tradeoff.png');plt.close(fig)
    (out/'figure-provenance.json').write_text(json.dumps({'data':'results/processed/'+BATCH+'/analysis/statistics.json','script':'scripts/plot_final.py','font':str(font),'error_bars':'sample standard deviation, n=3','measurements':24},ensure_ascii=False,indent=2),encoding='utf-8')
if __name__=='__main__':main()
