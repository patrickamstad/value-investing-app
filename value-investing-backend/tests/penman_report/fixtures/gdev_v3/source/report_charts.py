"""Fixed report charts. Data goes in, the layout never changes."""
import matplotlib; matplotlib.use('pdf'); import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
F='/usr/share/texmf/fonts/opentype/public/lm/lmroman10-regular.otf'; fm.fontManager.addfont(F)
plt.rcParams.update({'font.family':fm.FontProperties(fname=F).get_name(),'font.size':9,'mathtext.fontset':'cm'})
STYLE=dict(assets='#2874d6',liabilities='#eb6834',net='#8c8c84',width=6.5)
fmt=lambda v:('–' if v<0 else '')+f'{int(abs(v)+.5+1e-9):,}'
def noa_chart(periods,assets,liabilities,unit,out):
    if not len(periods)==len(assets)==len(liabilities): raise ValueError('series differ in length')
    if min(assets)<0 or min(liabilities)<0: raise ValueError('enter assets and liabilities as positive amounts')
    net=[a-l for a,l in zip(assets,liabilities)]; X=range(len(periods)); w=.36
    fig,(ax,az)=plt.subplots(2,1,figsize=(STYLE['width'],3.9),sharex=True,gridspec_kw={'height_ratios':[2.3,1.15],'hspace':.28})
    top=max(assets+liabilities); d=top*.015
    for vals,off,c,n in((assets,-w/2-.01,STYLE['assets'],'Operating assets'),(liabilities,w/2+.01,STYLE['liabilities'],'Operating liabilities')):
        ax.bar([x+off for x in X],vals,color=c,width=w,label=n)
        for x,v in zip(X,vals): ax.text(x+off,v+d,fmt(v),ha='center')
    ax.set_ylim(0,top*1.2); ax.set_title(f'Operating assets and operating liabilities ({unit})',loc='left',fontsize=9.5)
    ax.legend(loc='upper right',ncol=2,frameon=False,fontsize=8.5,borderaxespad=0)
    m=max(map(abs,net)); az.bar(X,net,color=STYLE['net'],width=.5)
    for x,v in zip(X,net): az.text(x,v+(m*.05 if v>=0 else -m*.05),fmt(v),ha='center',va='bottom' if v>=0 else 'top')
    az.set_ylim(-1.3*m if min(net)<0 else 0,1.3*m if max(net)>0 else 0)
    az.set_title(f'Net operating assets (NOA) = operating assets – operating liabilities ({unit})',loc='left',fontsize=9.5)
    for q in(ax,az):
        q.axhline(0,color='.3',lw=.8); q.set_yticks([]); q.tick_params(bottom=False,labelbottom=q is az)
        for k in q.spines.values(): k.set_visible(False)
    az.set_xticks(list(X)); az.set_xticklabels(periods); fig.savefig(out,bbox_inches='tight'); plt.close(fig)
BOLD=fm.FontProperties(fname=F.replace('regular','bold'))
def _brace(ax,x0,x1,y,h,**k):
    """Curly bracket opening downwards, from x0 to x1, with its tip at y+h."""
    from matplotlib.path import Path; from matplotlib.patches import PathPatch
    m=(x0+x1)/2; r=.07; q=y+h/2; P=Path; v=[(x0,y),(x0,q),(x0+r,q),(m-r,q),(m,q),(m,y+h),(m,q),(m+r,q),(x1-r,q),(x1,q),(x1,y)]
    ax.add_patch(PathPatch(P(v,[P.MOVETO,P.CURVE3,P.CURVE3,P.LINETO,P.CURVE3,P.CURVE3,P.CURVE3,P.CURVE3,P.LINETO,P.CURVE3,P.CURVE3]),fill=False,**k))
def price_split(price,book,reoi_value,cur,out):
    """Penman's building blocks per share with his formula below: P0 = CSE0 + ReOI0/r + speculative growth."""
    nog=book+reoi_value; bet=price-nog; INK,BLUE='#1c1c1c','#0b3d91'; sym={'USD':r'\$'}.get(cur,cur+' ')
    f=lambda v:('–' if v<0 else '')+sym+f'{int(abs(v)*100+.5+1e-6)/100:,.2f}'
    hi,lo=max(0,book,nog,price),min(0,book,nog,price); R=hi-lo; e=[0,1,2,3]; bold=dict(fontproperties=BOLD,fontsize=9)
    fig,ax=plt.subplots(figsize=(6.5,4.4))
    for n,(y0,y1,c,t) in enumerate(((0,book,'#7f7f7b','white'),(book,nog,'#cfcfcb',INK),(nog,price,'#f1f1ee',INK))):
        ax.fill_between([e[n],e[n+1]],min(y0,y1),max(y0,y1),facecolor=c,edgecolor='#3c3c39',lw=.7,zorder=3)
        a,b=sorted((y0,y1)); y=(a+b)/2
        if n==1 and a<price<b: y=(max(a,0)+price)/2 if price-max(a,0)>R*.12 else (price+b)/2
        small=b-a<R*.07
        ax.text(n+.5,y if not small else b+R*.03,f([book,reoi_value,bet][n]),ha='center',va='center',color=t if not small else INK,zorder=6,**bold)
    by=max(nog,book,0)+R*.025; bh=R*.075; clash=by<price<by+bh+R*.12
    ax.plot([0,0],[lo,hi+R*.24],color=INK,lw=.8,zorder=4); ax.plot([0,3.25],[0,0],color=INK,lw=.8,zorder=4)
    ax.plot([-.05,3.25],[price]*2,color=BLUE,lw=1.5,zorder=5)
    ax.text(-.09,price,f(price),ha='right',va='center',color=BLUE,**bold); ax.text(-.09,0,sym+'0',ha='right',va='center',fontsize=9,color=INK)
    ax.text(.5,price+R*.025,'Current price',ha='center',va='bottom',color=BLUE,zorder=6,**bold)
    _brace(ax,.02,1.98,by,bh,edgecolor=INK,lw=.8,zorder=4)
    ax.text(1,by+bh+R*.015,f'No-growth value: {f(nog)}',ha='center',va='bottom',fontsize=9,color=INK)
    yb=lo-R*.05; yf=yb-R*.60; h=R*.105
    for n,t in enumerate(('(1)\nBook value\nper share',"(2)\nValue of\ntoday's ReOI","(3)\nMarket's bet\non "+('decline' if bet<0 else 'growth'))):
        ax.text(n+.5,yb,t,ha='center',va='top',fontsize=9,color=INK,linespacing=1.3)
        ax.annotate('',(n+.5,yf+h*(1.02 if n==1 else .62)),(n+.5,yb-R*.31),arrowprops=dict(arrowstyle='-|>,head_width=.16,head_length=.32',color=INK,lw=.7,shrinkA=0,shrinkB=0),zorder=6)
    ax.plot([-.45,3.25,3.25,-.45,-.45],[yf-h*1.2,yf-h*1.2,yf+h*1.3,yf+h*1.3,yf-h*1.2],color=INK,lw=.7)
    for x,t,z in((-.12,r'$P_0\;=$',11),(.5,r'$CSE_0$',11),(1,'$+$',11),(1.5,r'$\dfrac{ReOI_0}{r}$',11),(2,'$+$',11),(2.5,'Speculative growth',9)): ax.text(x,yf,t,ha='center',va='center',fontsize=z,color=INK)
    ax.set_xlim(-.6,3.35); ax.set_ylim(yf-h*1.35,hi+R*.25); ax.axis('off')
    fig.savefig(out,bbox_inches='tight'); plt.close(fig)
def value_at_risk(names,values,probs,price,target,cur,out):
    """Value per share in each scenario against the price and the target, with probabilities."""
    if sum(probs)!=100: raise ValueError('probabilities must add up to 100')
    INK,BLUE,MUT='#1c1c1c','#0b3d91','#6b6b66'; sym={'USD':r'\$'}.get(cur,cur+' '); bold=dict(fontproperties=BOLD,fontsize=9)
    f=lambda v:sym+f'{int(v*100+.5+1e-6)/100:,.2f}'; hi=max(values+[target])*1.12; n=len(values)
    fig,ax=plt.subplots(figsize=(6.5,2.9))
    for x,v in enumerate(values):
        ax.bar(x,v,width=.58,color=STYLE['liabilities'] if v<price else '#b9b9b3',zorder=3)
        clash=any(v<l<v+hi*.1 for l in(price,target)) and v>hi*.15
        ax.text(x,v-hi*.02 if clash else v+hi*.02,f(v),ha='center',va='top' if clash else 'bottom',color=INK,zorder=6,**bold)
    ax.plot([-.5,n-.45],[price]*2,color=BLUE,lw=1.5,zorder=5); ax.text(n-.4,price,f'Current price\n{f(price)}',va='center',color=BLUE,**bold)
    ax.plot([-.5,n-.45],[target]*2,color=MUT,lw=.9,ls=(0,(4,3)),zorder=4); ax.text(n-.4,target,f'50% margin\nof safety {f(target)}',va='center',color=MUT,fontsize=9)
    ax.plot([-.5,n-.45],[0,0],color=INK,lw=.7,zorder=4)
    ax.set_xticks(range(n)); ax.set_xticklabels([f'{a}\n{b}%' for a,b in zip(names,probs)]); ax.tick_params(length=0); ax.set_yticks([]); ax.set_ylim(0,hi); ax.set_xlim(-.55,n+.75)
    for q in ax.spines.values(): q.set_visible(False)
    fig.savefig(out,bbox_inches='tight'); plt.close(fig)
if __name__=='__main__':
    noa_chart(['2021','2022','2023','2024','2025','June 2026'],[198.6,180.5,160.7,143.3,119.4,115.0],[450.0,429.1,387.7,357.1,303.2,271.1],'USD M','ts.pdf')
    noa_chart(['2022','2023','2024','2025'],[5200,5600,6100,6400],[1900,2100,2150,2300],'USD M','test.pdf')
    price_split(6.215,-58.4/18.119,255.55/18.119,'USD','ps.pdf'); price_split(343.75,35.70,130.96,'USD','ps2.pdf')
    value_at_risk(['1. Severe','2. Latest pace','3. Shrink\nand adjust','4. Today','5. Upside'],[0,9.9/18.119,157.6/18.119,197.2/18.119,345.5/18.119],[10,25,25,20,20],6.215,12.43,'USD','var.pdf')
