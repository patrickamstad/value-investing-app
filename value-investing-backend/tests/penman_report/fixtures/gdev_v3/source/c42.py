import report_charts as rc
from report_charts import plt
B,O,G='#2874d6','#eb6834','#8c8c84'
S=[('Reported\nprofit',54.45,None),('Sale of\na game',-5.775,1),('Partly owned\nstudios',-1.9,2),('Old\nprepayments',-33.8,3),('Low\nadvertising',-3.4,4)]
lab=['54.5','–5.8','–1.9','–33.8','–3.4']; end=sum(s[1] for s in S); assert abs(end-9.6)<.06
fig,ax=plt.subplots(figsize=(6.5,2.9)); run=0
for i,(n,v,k) in enumerate(S):
    if k is None: ax.bar(i,v,color=B,width=.6); ax.text(i,v+1,lab[i],ha='center'); run=v; continue
    ax.plot([i-.7,i-.3],[run,run],color='.5',lw=.6); ax.bar(i,v,bottom=run,color=O,width=.6)
    if k==3: ax.text(i,run+v/2,lab[i],ha='center',va='center',color='white')
    else: ax.text(i,run+1,lab[i],ha='center')
    ax.text(i,run+(8.3 if k!=3 else 4.2),str(k),ha='center',va='center',fontsize=8.5,color='white',bbox=dict(boxstyle='circle,pad=.25',fc='#00006e',ec='none')); run+=v
n=len(S); ax.plot([n-.7,n-.3],[run,run],color='.5',lw=.6); ax.bar(n,run,color=B,width=.6); ax.text(n,run/2,'9.6',ha='center',va='center',color='white')
ax.plot([.45,n+.45],[12.4]*2,color='k',ls='--',lw=.8); ax.text(.46,13.6,'Required for 50% margin of safety: 12.4',fontsize=7.6)
ax.set_xticks(range(n+1)); ax.set_xticklabels([s[0] for s in S]+['Lasting\nprofit']); ax.set_ylim(0,63); ax.set_ylabel('NOPAT (USD M)')
ax.grid(axis='y',color='.88',lw=.6); ax.set_axisbelow(True)
for q in('top','right'): ax.spines[q].set_visible(False)
fig.savefig('b42.pdf',bbox_inches='tight'); plt.close()
# revenue vs payments
fig,ax=plt.subplots(figsize=(6.5,1.25))
ax.barh(1,317,color=B,height=.62); ax.barh(1,57.6,left=317,color=O,height=.62); ax.barh(0,317,color=B,height=.62)
ax.text(158,1,'paid by players in these twelve months: 317',ha='center',va='center',color='white',fontsize=8.5); ax.text(345.8,1,'old: 58',ha='center',va='center',color='white',fontsize=8.5)
ax.text(158,0,'317',ha='center',va='center',color='white',fontsize=8.5); ax.text(378,1,'375',va='center'); ax.text(321,0,'317',va='center')
ax.texts[2].remove(); ax.set_yticks([1,0]); ax.set_yticklabels(['Revenue booked','Payments received']); ax.set_xlim(0,398); ax.set_xticks([]); ax.tick_params(left=False)
for q in ax.spines.values(): q.set_visible(False)
fig.savefig('r42.pdf',bbox_inches='tight'); plt.close()
# 100 dollars
c=62.4/317*100;m=143.1/317*100;f=91.7/317*100;p=100-c-m-f; t=p*.25; k=p-t; print(c,m,f,p,t,k)
P=[('App stores',c,'20','#c9d7f2'),('Advertising',m,'45','#9db7e8'),('Fixed costs',f,'29','#7fa1e0'),('',t,'','#b8b8ac'),('',k,'',O)]
fig,ax=plt.subplots(figsize=(6.5,1.0)); x=0
for n,v,l,col in P:
    ax.barh(0,v,left=x,color=col,edgecolor='white',height=.6)
    if n: ax.text(x+v/2,0,f'{n}\n{l}',ha='center',va='center',fontsize=8.3)
    x+=v
ax.annotate('Tax 1.6',(100-k-t/2,-.3),(88,-.72),fontsize=8.3,ha='center',va='center',arrowprops=dict(arrowstyle='-',lw=.6))
ax.annotate('Profit 4.7',(100-k/2,.3),(97.5,.62),fontsize=9,ha='center',va='center',color='#b8501f',arrowprops=dict(arrowstyle='-',lw=.6,color='#b8501f'))
ax.set_xlim(0,101); ax.set_ylim(-.9,.8); ax.axis('off'); fig.savefig('h42.pdf',bbox_inches='tight')
