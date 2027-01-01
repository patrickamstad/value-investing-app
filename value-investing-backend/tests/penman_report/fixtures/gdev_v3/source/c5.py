from report_charts import plt,BOLD,fmt
X=['2021','2022','2023','2024','2025','Last 12\nmonths','Latest\nquarter × 4']; Y=[13.8,12.2,2.9,5.7,6.2,3.6,-2.5]
fig,ax=plt.subplots(figsize=(6.5,2.15)); INK,BLUE,G='#1c1c1c','#0b3d91','#8a8982'
f=lambda v:('–' if v<0 else '')+f'{abs(v):.1f}%'
ax.plot([-.3,6.3],[0,0],color=INK,lw=.7)
ax.plot([-.3,6.3],[4.5]*2,color=BLUE,lw=1.3,zorder=2); ax.text(6.45,5.3,'Needed for 50%\nmargin of safety\n4.5%',va='center',color=BLUE,fontproperties=BOLD,fontsize=9)
ax.plot([-.3,6.3],[1.0]*2,color=G,lw=.9,ls=(0,(4,3)),zorder=2); ax.text(6.45,.6,'Priced in 1.0%',va='center',color='#6b6b66')
ax.plot(range(6),Y[:6],color='#2874d6',lw=1.4,marker='o',ms=5,zorder=4); ax.plot([5,6],Y[5:],color='#2874d6',lw=1.2,ls=(0,(2,2)),zorder=3); ax.plot(6,Y[6],'o',ms=5,mfc='white',mec='#2874d6',zorder=5)
for x,y in enumerate(Y): 
    up= x not in(2,5,6); ax.text(x-(.12 if x==5 else 0),y+(1.0 if up else -1.0),f(y),ha='right' if x==5 else 'center',va='bottom' if up else 'top',color=INK,zorder=6,bbox=dict(fc='white',ec='none',pad=.6) if x in(2,5) else None)
ax.set_xticks(range(7)); ax.set_xticklabels(X); ax.set_yticks([]); ax.tick_params(length=0,pad=4); ax.set_ylim(-5,16); ax.set_xlim(-.4,8.0)
for q in ax.spines.values(): q.set_visible(False)
fig.savefig('pm5.pdf',bbox_inches='tight')
nn=15.95/317; print(nn,317*(.0364+nn)-1.94,(28.36+1.94)/317-nn,[round(b/a*100-100,1) for a,b in zip((562,449.4,421.6,404,351),(449.4,421.6,404,351,317))])
c=62.4/317;V=lambda b,m:-58.4+((b*(1-c-m)-91.7)*.75-1.94+15.95)/.1
print(V(328,.4657),V(317,.454),V(317,.4657))
