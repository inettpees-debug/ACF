"""Task 2 (CEO compensation), Group 3. Recomputes every number in the report from the
fourteen original variables of execomp.dta.
Usage: python analyze_v5.py --data execomp.dta --out results --bootstrap 200
Dependencies: numpy, pandas.
Sample rules (V5):
  * SEACOR 2006 appears twice. Both rows are the same CEO (Charles Fabrikant / Charles L.
    Fabrikant). We keep the row spelled 'Charles Fabrikant', the spelling used for 2000-2008,
    and drop the other. Dropping both rows is reported as a robustness check.
  * CEO identity = firm + first and last name token (middle initials and suffixes ignored),
    so 'Charles L. Fabrikant' and 'Charles Fabrikant' are one CEO. Exact-name matching is a
    robustness check.
"""
import re
from pathlib import Path
import sys, argparse, json, math, warnings, platform
import numpy as np
import pandas as pd
warnings.filterwarnings('ignore',category=UnicodeWarning)
# Statistical distribution helpers are included so this file runs standalone.
import math

import numpy as np

def betacf(a,b,x):

    qab=a+b;qap=a+1;qam=a-1;c=1.;d=1-qab*x/qap

    d=1/max(abs(d),1e-300)*(1 if d>=0 else -1);h=d

    for m in range(1,301):

        aa=m*(b-m)*x/((qam+2*m)*(a+2*m));d=1+aa*d;c=1+aa/c

        if abs(d)<1e-300:d=1e-300

        if abs(c)<1e-300:c=1e-300

        d=1/d;h*=d*c;aa=-(a+m)*(qab+m)*x/((a+2*m)*(qap+2*m));d=1+aa*d;c=1+aa/c

        if abs(d)<1e-300:d=1e-300

        if abs(c)<1e-300:c=1e-300

        d=1/d;delta=d*c;h*=delta

        if abs(delta-1)<3e-14:break

    return h



def ibeta(a,b,x):

    if x<=0:return 0.

    if x>=1:return 1.

    bt=math.exp(math.lgamma(a+b)-math.lgamma(a)-math.lgamma(b)+a*math.log(x)+b*math.log1p(-x))

    return bt*betacf(a,b,x)/a if x<(a+1)/(a+b+2) else 1-bt*betacf(b,a,1-x)/b



def tp(t,df):return ibeta(df/2,.5,df/(df+t*t))

def fp(f,k,df):return ibeta(df/2,k/2,df/(df+k*f))

def tcrit(df):

    lo,hi=0.,20.

    for _ in range(80):

        mid=(lo+hi)/2

        if tp(mid,df)>.05:lo=mid

        else:hi=mid

    return (lo+hi)/2

def plain(x):

    if isinstance(x,dict):return {k:plain(v) for k,v in x.items()}

    if isinstance(x,(list,tuple)):return [plain(v) for v in x]

    if isinstance(x,np.ndarray):return plain(x.tolist())

    if isinstance(x,(np.integer,np.floating)):return x.item()

    return x

COLS=['exec_fullname','coname','gvkey','year','salary','bonus','othcomp','ltip','tdc1','gender','at','ni','sale','mkvalt']

def wins(x,p=.01):return x.clip(*x.quantile([p,1-p]).to_numpy())

def fit(data,y,x,year=False,fe=None):
    z=data.dropna(subset=[y]+x).copy()
    if fe:
        z=z[z.groupby(fe)[fe].transform('size')>1].copy()
    labels=x.copy();X=z[x].to_numpy(float);Y=z[y].to_numpy(float)
    if year:
        dummies=pd.get_dummies(z.year,drop_first=True,dtype=float)
        X=np.column_stack([X,dummies]);labels+=['year_'+str(c) for c in dummies]
    if fe:
        Z=pd.DataFrame(np.column_stack([Y,X]),index=z.index)
        Z-=Z.groupby(z[fe]).transform('mean');Y=Z.iloc[:,0].to_numpy();X=Z.iloc[:,1:].to_numpy()
        keep=(np.abs(X).max(axis=0)>1e-11);X=X[:,keep];labels=[l for l,k in zip(labels,keep) if k]
    else:
        X=np.column_stack([np.ones(len(z)),X]);labels=['Intercept']+labels
    rank=np.linalg.matrix_rank(X)
    if rank!=X.shape[1]:raise ValueError(('Rank deficient',labels,rank))
    b=np.linalg.lstsq(X,Y,rcond=None)[0];e=Y-X@b;bread=np.linalg.inv(X.T@X);n=len(z)
    # Absorbed effects are nested in firm clusters. Count the intercept, explicit
    # regressors and non-nested time effects for the stated finite correction.
    k=X.shape[1]+int(bool(fe))
    def cv(groups):
        ss=pd.DataFrame(X*e[:,None]).groupby(np.asarray(groups)).sum().to_numpy();G=len(ss)
        return bread@(ss.T@ss)@bread*(G/(G-1))*((n-1)/(n-k))
    V=cv(z.gvkey);V2=V+cv(z.year)-cv(z.gvkey.astype(str)+'_'+z.year.astype(str))
    G=int(z.gvkey.nunique());T=int(z.year.nunique());q=tcrit(G-1);q2=tcrit(min(G,T)-1)
    terms={};invalid=[]
    for j,l in enumerate(labels):
        se=math.sqrt(max(V[j,j],0));se2=math.sqrt(V2[j,j]) if V2[j,j]>0 else None
        if se2 is None:invalid.append({'term':l,'variance':float(V2[j,j]),'reason':'nonpositive two-way variance; inference unavailable'})
        terms[l]={'b':b[j],'se':se,'p':tp(b[j]/se,G-1),'lo':b[j]-q*se,'hi':b[j]+q*se,
                  'se2':se2,'p2_normal':math.erfc(abs(b[j]/se2)/math.sqrt(2)) if se2 else None,
                  'p2':tp(b[j]/se2,min(G,T)-1) if se2 else None,'lo2':b[j]-q2*se2 if se2 else None,'hi2':b[j]+q2*se2 if se2 else None}
    den=(Y-Y.mean())@(Y-Y.mean())
    return {'n':n,'firms':G,'years':T,'terms':terms,'labels':labels,'b':b,'cov':V,'cov2':V2,
            'r2':1-e@e/den,'fe':fe,'year_effects':year,'k_correction':k,'two_way_unavailable':invalid},z

def joint(m,names):
    ix=[m['labels'].index(x) for x in names];b=m['b'][ix];V=m['cov'][np.ix_(ix,ix)]
    F=float(b@np.linalg.inv(V)@b/len(ix))
    return {'F':F,'p':fp(F,len(ix),m['firms']-1),'df1':len(ix),'df2':m['firms']-1}

def combo(m,weights):
    r=np.array([weights.get(l,0.) for l in m['labels']]);b=r@m['b'];se=math.sqrt(r@m['cov']@r);q=tcrit(m['firms']-1)
    return {'b':b,'se':se,'p':tp(b/se,m['firms']-1),'lo':b-q*se,'hi':b+q*se}

def gender_level(z,y,p,s,year=False,fe=None):
    z=z.copy();z['FP']=z.F*z[p];z['FS']=z.F*z[s]
    m,used=fit(z,y,[p,s,'F','FP','FS'],year,fe)
    m['slope_test']=joint(m,['FP','FS'])
    if 'F' in m['labels']:m['gap']=combo(m,{'F':1,'FP':used[p].mean(),'FS':used[s].mean()})
    m['female_P']=combo(m,{p:1,'FP':1});m['female_S']=combo(m,{s:1,'FS':1})
    m['support']={'female_rows':int(used.F.sum()),'female_firms':int(used[used.F==1].gvkey.nunique()),'switch_firms':int((used.groupby('gvkey').F.nunique()>1).sum())}
    return m

def norm(s):
    # first + last name token; drops middle initials, punctuation and suffixes
    s=re.sub(r"[^a-z ]"," ",str(s).lower())
    t=[w for w in s.split() if w not in ("jr","sr","ii","iii","iv","dr") and len(w)>1]
    return f"{t[0]} {t[-1]}" if t else s

def changes(d,exact=True,key='ceo'):
    keys=['gvkey',key] if exact else ['gvkey']
    z=d.sort_values(keys+['year']).copy();g=z.groupby(keys)
    z['lagyear']=g.year.shift();z['dp']=g.tdc1.diff();z['dv']=g.mkvalt.diff();z['lagmv']=g.mkvalt.shift()
    z['dsb']=g.sb.diff();z['dl']=g.L.diff();z['ds']=g.S.diff();z['dP']=g.P.diff()
    for c in ['wL','wP','wS']:
        if c in z:z['d'+c]=g[c].diff()
    z=z[z.year-z.lagyear==1].copy()
    return z

def median_slope(x,y):
    # Profile LAD: for any slope, the minimizing intercept is the median residual.
    # Direct convex minimization remains valid with repeated bootstrap residuals.
    x=np.asarray(x,dtype=float);y=np.asarray(y,dtype=float)
    if len(x)!=len(y) or not len(x) or not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError('LAD requires equal-length finite nonempty vectors')
    def loss(b):
        r=y-b*x;return float(np.abs(r-np.median(r)).sum())
    if np.ptp(x)==0:return 0.,float(np.median(y))
    centre=0.;step=1.;fc=loss(centre)
    for _ in range(100):
        lo,hi=centre-step,centre+step;fl,fh=loss(lo),loss(hi)
        if fc<=fl and fc<=fh:break
        centre,fc=(lo,fl) if fl<fh else (hi,fh);step*=2
    else:raise ArithmeticError('Unable to bracket LAD minimum')
    ratio=(math.sqrt(5)-1)/2
    c=hi-ratio*(hi-lo);d=lo+ratio*(hi-lo);fc,fd=loss(c),loss(d)
    for _ in range(110):
        if fc<fd:hi=d;d=c;fd=fc;c=hi-ratio*(hi-lo);fc=loss(c)
        else:lo=c;c=d;fc=fd;d=lo+ratio*(hi-lo);fd=loss(d)
        if hi-lo<=1e-13*(1+abs(lo)+abs(hi)):break
    b=(lo+hi)/2;return b,float(np.median(y-b*x))

def lad(X,y,iters=500,tol=1e-10):
    # Median regression by iteratively reweighted least squares; X includes the constant.
    b=np.linalg.lstsq(X,y,rcond=None)[0]
    for _ in range(iters):
        w=1/np.maximum(np.abs(y-X@b),1e-6);Xw=X*w[:,None]
        nb=np.linalg.solve(X.T@Xw,Xw.T@y)
        if np.max(np.abs(nb-b))<tol*(1+np.max(np.abs(b))):b=nb;break
        b=nb
    return b

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--data',required=True);ap.add_argument('--out',required=True);ap.add_argument('--bootstrap',type=int,default=200);args=ap.parse_args();out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
    src=pd.read_stata(args.data,convert_categoricals=False)[COLS].copy()
    assert set(src.gender.unique())=={'FEMALE','MALE'}
    for z in [src]:
        z['F']=(z.gender=='FEMALE').astype(int);z['sb']=z.salary+z.bonus;z['P']=z.ni/z['at'].where(z['at']>0);z['S']=np.log(z['at'].where(z['at']>0));z['L']=np.log(z.tdc1.where(z.tdc1>0));z['cash']=z.salary+z.bonus+z.othcomp;z['LC']=np.log(z.cash.where(z.cash>0));z['LL']=np.log(z.ltip.where(z.ltip>0))
    src['ceo']=src.exec_fullname.map(norm)
    dup=src.duplicated(['gvkey','year'],keep=False)
    assert int(dup.sum())==2 and src[dup].ceo.nunique()==1
    drop_row=src[dup&(src.exec_fullname!='Charles Fabrikant')].index
    assert len(drop_row)==1
    d=src.drop(drop_row).copy();assert not d.duplicated(['gvkey','year']).any()
    d_both=src[~dup].copy()
    a=d.dropna(subset=['P','S','L']).copy()
    cuts={}
    for c in ['P','S','L']:
        cuts[c]=a[c].quantile([.01,.99]).tolist();a['w'+c]=wins(a[c])
    # Source observations retain descriptive moments. All estimates below use d.
    desc=d[['year','salary','bonus','othcomp','tdc1','ltip','at','ni','sale','mkvalt','cash','F','P','S','L','LC','LL']].agg(['count','mean','median','std','min','max']).T
    desc.to_csv(out/'descriptives.csv')
    annual=d.groupby('year').agg(n=('year','size'),ltip_n=('ltip','count'),bonus_positive=('bonus',lambda s:(s>0).mean()),female=('F','sum'),median_pay=('tdc1','median'));annual.to_csv(out/'annual.csv')
    models={}
    for nm,y,x,ye,fe in [('raw','L',['P','S'],False,None),('raw_year','L',['P','S'],True,None),('cap','wL',['wP','wS'],False,None),('cap_year','wL',['wP','wS'],True,None),('fe_raw','L',['P','S'],True,'gvkey'),('fe_cap','wL',['wP','wS'],True,'gvkey')]:models[nm]=fit(a,y,x,ye,fe)[0]
    a['pair']=a.gvkey.astype(str)+'|'+a.ceo
    models['ceo_cap']=fit(a,'wL',['wP','wS'],True,'pair')[0]
    afe=a[a.groupby('gvkey').gvkey.transform('size')>1]
    for nm,y,x in [('pool_fe_raw','L',['P','S']),('pool_fe_cap','wL',['wP','wS'])]:models[nm]=fit(afe,y,x,True)[0]
    mundlak={}
    for nm,y,p_,s_ in [('raw','L','P','S'),('cap','wL','wP','wS')]:
        z=a.copy();z['mP']=z.groupby('gvkey')[p_].transform('mean');z['mS']=z.groupby('gvkey')[s_].transform('mean')
        m=fit(z,y,[p_,s_,'mP','mS'],True)[0];mundlak[nm]={'test':joint(m,['mP','mS']),'mP':m['terms']['mP'],'mS':m['terms']['mS']}
    print('Fitting levels median regressions...',flush=True)
    rng_l=np.random.default_rng(20261122);lgroups=[np.flatnonzero(a.gvkey.to_numpy()==v) for v in a.gvkey.unique()];ladres={}
    for nm,y,p_,s_ in [('raw','L','P','S'),('cap','wL','wP','wS')]:
        X=np.column_stack([np.ones(len(a)),a[[p_,s_]].to_numpy(float)]);Y=a[y].to_numpy(float);bl=lad(X,Y);bb=[]
        for k in range(args.bootstrap):
            ix=np.concatenate([lgroups[j] for j in rng_l.integers(0,len(lgroups),len(lgroups))]);bb.append(lad(X[ix],Y[ix])[1:])
        bb=np.array(bb);ladres[nm]={'b':bl[1],'g':bl[2],'se_b':bb[:,0].std(ddof=1),'se_g':bb[:,1].std(ddof=1),'lo_b':np.quantile(bb[:,0],.025),'hi_b':np.quantile(bb[:,0],.975)}
    tails=[]
    for prob in [.005,.01,.02,.025,.05]:
        z=a.copy()
        for c in ['P','S','L']:z['c'+c]=wins(z[c],prob)
        m=fit(z,'cL',['cP','cS'])[0];tails.append({'rule':prob,'beta':m['terms']['cP'],'gamma':m['terms']['cS'],'n':m['n'],'r2':m['r2']})
    onecap={}
    for c in ['P','L','S']:
        onecap[c]=fit(a,'wL' if c=='L' else 'L',['wP' if c=='P' else 'P','wS' if c=='S' else 'S'])[0]
    extreme=a.P.abs().nlargest(8).index
    onecap['drop8']=fit(a.drop(extreme),'L',['P','S'])[0]
    trim=a[(a.P>=cuts['P'][0])&(a.P<=cuts['P'][1])];onecap['trim']=fit(trim,'L',['P','S'])[0]
    X=np.column_stack([np.ones(len(a)),a[['P','S']]]);bread=np.linalg.inv(X.T@X);a['leverage']=np.einsum('ij,jk,ik->i',X,bread,X)
    a.loc[extreme,['coname','year','at','ni','P','tdc1','leverage']].to_csv(out/'extremes.csv',index=False)
    b=changes(d,True).dropna(subset=['dp','dv']).copy();allb=changes(d,False).dropna(subset=['dp','dv']).copy()
    for c in ['dp','dv']:b['w'+c]=wins(b[c]);allb['w'+c]=wins(allb[c])
    pps={}
    for nm,z,y,x,ye,fe in [('raw',b,'dp','dv',False,None),('cap',b,'wdp','wdv',False,None),('raw_year',b,'dp','dv',True,None),('cap_year',b,'wdp','wdv',True,None),('all_raw',allb,'dp','dv',False,None),('all_cap',allb,'wdp','wdv',False,None),('fe_raw',b,'dp','dv',True,'gvkey'),('fe_cap',b,'wdp','wdv',True,'gvkey')]:pps[nm]=fit(z,y,[x],ye,fe)[0]
    oneb={'only_dv':fit(b,'dp',['wdv'])[0],'only_dp':fit(b,'wdp',['dv'])[0]}
    qv=b.dv.abs().quantile(.99);oneb['drop_top1']=fit(b[b.dv.abs()<=qv],'dp',['dv'])[0]
    X0=np.column_stack([np.ones(len(a)),a[['P','S']].to_numpy(float)]);y0=a.L.to_numpy(float);b0=np.linalg.lstsq(X0,y0,rcond=None)[0];e0=y0-X0@b0
    iid=np.sqrt(np.diag(e0@e0/(len(a)-3)*np.linalg.inv(X0.T@X0)))
    fes=a[a.groupby('gvkey').gvkey.transform('size')>1];within_sd=float((fes.S-fes.groupby('gvkey').S.transform('mean')).std());pooled_sd=float(fes.S.std())
    sbp={}
    for c in ['dsb']:b['w'+c]=wins(b[c].where(b.dp.notna()))
    for nm,z,y,x in [('raw',b,'dsb','dv'),('cap',b,'wdsb','wdv')]:sbp[nm]=fit(z.dropna(subset=[y]),y,[x])[0]
    pre=b[b.year<=2005].copy();pre['wdsb']=wins(pre.dsb);pre['wdv']=wins(pre.dv);pre['wdp']=wins(pre.dp)
    for nm,y,x in [('pre_raw','dsb','dv'),('pre_cap','wdsb','wdv'),('pre_tdc_raw','dp','dv'),('pre_tdc_cap','wdp','wdv')]:sbp[nm]=fit(pre.dropna(subset=[y]),y,[x])[0]
    # robustness: exact executive-name matching and dropping both SEACOR rows
    ex=changes(d,True,'exec_fullname').dropna(subset=['dp','dv']).copy();ex['wdp']=wins(ex.dp);ex['wdv']=wins(ex.dv)
    robust={'exact_raw':fit(ex,'dp',['dv'])[0],'exact_cap':fit(ex,'wdp',['wdv'])[0]}
    ab=d_both.dropna(subset=['P','S','L']).copy()
    for c in ['P','S','L']:ab['w'+c]=wins(ab[c])
    robust['both_raw']=fit(ab,'L',['P','S'])[0];robust['both_cap']=fit(ab,'wL',['wP','wS'])[0]
    bb2=changes(d_both,True).dropna(subset=['dp','dv']).copy();bb2['wdp']=wins(bb2.dp);bb2['wdv']=wins(bb2.dv)
    robust['both_pps_raw']=fit(bb2,'dp',['dv'])[0];robust['both_pps_cap']=fit(bb2,'wdp',['wdv'])[0]
    fddata=d.copy()
    for c in ['P','S','L']:fddata['w'+c]=fddata[c].clip(*cuts[c])
    # Require all three current and lagged level variables; pd.diff yields NA otherwise.
    fd_same=changes(fddata,True).dropna(subset=['dwL','dwP','dwS']);fd_all=changes(fddata,False).dropna(subset=['dwL','dwP','dwS'])
    fd={nm:fit(z,'dwL',['dwP','dwS'],True)[0] for nm,z in [('same',fd_same),('all',fd_all)]}
    for nm,z in [('same',fd_same),('all',fd_all)]:fd[nm+'_raw']=fit(z.dropna(subset=['dl','dP','ds']),'dl',['dP','ds'],True)[0];fd[nm+'_noyear']=fit(z,'dwL',['dwP','dwS'],False)[0]
    qdata=a.dropna(subset=['mkvalt']).copy();qdata['qraw']=qdata.mkvalt/qdata['at'];qdata['Q']=wins(qdata.qraw)
    qmods={'full_base':models['cap_year'],'common_base':fit(qdata,'wL',['wP','wS'],True)[0],'common_Q':fit(qdata,'wL',['wP','wS','Q'],True)[0],'common_rawQ':fit(qdata,'wL',['wP','wS','qraw'],True)[0]}
    gl={nm:gender_level(a,y,p,s,ye,fe) for nm,y,p,s,ye,fe in [('raw','L','P','S',False,None),('cap','wL','wP','wS',False,None),('firm','L','P','S',True,'gvkey'),('ceo','L','P','S',True,'pair')]}
    gp={}
    for nm,z,y,x,ye,fe in [('raw',b,'dp','dv',False,None),('cap',b,'wdp','wdv',False,None),('all',allb,'dp','dv',False,None),('firm_raw',b,'dp','dv',True,'gvkey'),('firm_cap',b,'wdp','wdv',True,'gvkey')]:
        z=z.copy();z['FX']=z.F*z[x];m=fit(z,y,[x,'F','FX'],ye,fe)[0];m['female']=combo(m,{x:1,'FX':1});m['female_rows']=int(z.F.sum());gp[nm]=m
    hp=b[(b.gvkey==5606)&(b.year==2001)].index;z=b.drop(hp).copy();z['FX']=z.F*z.dv;gp['hp_omit']=fit(z,'dp',['dv','F','FX'])[0]
    reporting={nm:fit(b[b.year!=2006],y,[x])[0] for nm,y,x in [('raw','dp','dv'),('cap','wdp','wdv')]}
    terciles=[]
    b['tercile']=pd.qcut(b.lagmv,3,labels=False)
    for k,z in b.groupby('tercile'):
        terciles.append({'group':int(k),'median_mv':z.lagmv.median(),'n':len(z),'raw':fit(z,'dp',['dv'])[0],'cap':fit(z,'wdp',['wdv'])[0]})
    el=changes(d,True);el['dlogmv']=np.log(el.mkvalt.where(el.mkvalt>0))-np.log(el.lagmv.where(el.lagmv>0));el=el.dropna(subset=['dl','dlogmv']);elasticity=fit(el,'dl',['dlogmv'])[0]
    print('Fitting median regression and whole-firm bootstrap...',flush=True)
    x=b.dv.to_numpy();y=b.dp.to_numpy();mb,ma=median_slope(x,y);rng=np.random.default_rng(20261122);groups=[np.flatnonzero(b.gvkey.to_numpy()==v) for v in b.gvkey.unique()];boot=[]
    for k in range(args.bootstrap):
        ix=np.concatenate([groups[j] for j in rng.integers(0,len(groups),len(groups))]);boot.append(median_slope(x[ix],y[ix])[0])
        if (k+1)%50==0:print('Bootstrap',k+1,flush=True)
    median={'slope':mb,'intercept':ma,'se':np.std(boot,ddof=1),'lo':np.quantile(boot,.025),'hi':np.quantile(boot,.975),'replications':args.bootstrap,'seed':20261122}
    econ=[]
    for key,p,s in [('raw','P','S'),('cap','wP','wS')]:
        m=models[key];Y='L' if key=='raw' else 'wL';mp=fit(a,Y,[p])[0];ms=fit(a,Y,[s])[0]
        econ.append({'model':key,'roa_1pp':100*math.expm1(m['terms'][p]['b']*.01),'assets_10pct':100*math.expm1(m['terms'][s]['b']*math.log(1.1)),'roa_iqr':100*math.expm1(m['terms'][p]['b']*(a[p].quantile(.75)-a[p].quantile(.25))),'size_iqr':100*math.expm1(m['terms'][s]['b']*(a[s].quantile(.75)-a[s].quantile(.25))),'stdP':m['terms'][p]['b']*a[p].std()/a[Y].std(),'stdS':m['terms'][s]['b']*a[s].std()/a[Y].std(),'r2P':mp['r2'],'r2S':ms['r2'],'incP':m['r2']-ms['r2'],'incS':m['r2']-mp['r2']})
    cov={'P_missing':int(d.P.isna().sum()),'S_missing':int(d.S.isna().sum()),'tdc1_missing':int(d.tdc1.isna().sum()),'tdc1_zero':int((d.tdc1==0).sum()),'L_avail':int(d.L.notna().sum()),
         'cash_zero':int((d.cash==0).sum()),'cash_neg':int((d.cash<0).sum()),'LC_avail':int(d.LC.notna().sum()),'ltip_missing':int(d.ltip.isna().sum()),'ltip_zero':int((d.ltip==0).sum()),'ltip_pos':int((d.ltip>0).sum()),
         'neg_sales':int((d.sale<0).sum()),'neg_othcomp':int((d.othcomp<0).sum()),'levels_firms':int(a.gvkey.nunique()),'same_firms':int(b.gvkey.nunique()),'all_firms':int(allb.gvkey.nunique()),
         'P_max_levels':float(a.P.max()),'P_min':float(d.P.min()),'P_max':float(d.P.max()),'tdc1_mean':float(d.tdc1.mean()),'tdc1_median':float(d.tdc1.median()),'n_names':int(d.exec_fullname.nunique()),'n_ceo_keys':int((d.gvkey.astype(str)+'|'+d.ceo).nunique()),
         'pre_n':int(len(pre)),'exact_n':int(len(ex)),'hp':[float(x) for x in b.loc[hp,['dp','dv']].iloc[0]]}
    R={'coverage':cov,'software':{'Python':platform.python_version(),'NumPy':np.__version__,'pandas':pd.__version__},'counts':{'source':len(src),'clean':len(d),'firms':d.gvkey.nunique(),'levels':len(a),'same_changes':len(b),'all_changes':len(allb),'fd_same':len(fd_same),'fd_all':len(fd_all),'female_levels':int(a.F.sum()),'female_changes':int(b.F.sum())},'cuts':cuts,'models':models,'onecap':onecap,'tails':tails,'pps':pps,'fd':fd,'q':qmods,'q_cuts':qdata.qraw.quantile([.01,.99]).tolist(),'gl':gl,'gp':gp,'reporting':reporting,'terciles':terciles,'elasticity':elasticity,'median':median,'economic':econ,'mundlak':mundlak,'lad_levels':ladres,'salary_bonus_pps':sbp,'robust':robust,'pps_onecap':oneb,'iid_se':{'P':iid[1],'S':iid[2]},'size_sd':{'within':within_sd,'pooled':pooled_sd},'seacor_kept':'Charles Fabrikant','seacor_tdc1_kept':float(d.loc[d.gvkey.isin(src[dup].gvkey)&(d.year==2006),'tdc1'].iloc[0])}
    R=plain(R);(out/'results.json').write_text(json.dumps(R,indent=2,allow_nan=False),encoding='utf-8')
    diagnostics=[]
    def collect(v,path=''):
        if isinstance(v,dict):
            for row in v.get('two_way_unavailable',[]):diagnostics.append({'model':path,**row})
            for key,value in v.items():collect(value,path+'/'+key)
        elif isinstance(v,list):
            for j,value in enumerate(v):collect(value,path+'/'+str(j))
    collect(R)
    pd.DataFrame(diagnostics,columns=['model','term','variance','reason']).to_csv(out/'two_way_diagnostics.csv',index=False)
    a[['P','S','L','wP','wS','wL']].to_csv(out/'scatter_data.csv',index=False)
    pd.DataFrame({'bootstrap_slope':boot}).to_csv(out/'median_bootstrap.csv',index=False)
    assert R['counts']['clean']==19938
    assert abs(tp(1,1)-.5)<1e-10 and abs(tp(2.262157162854,9)-.05)<1e-10
    print('PASS',json.dumps(R['counts']),flush=True)
    print('Part a',R['models']['raw']['terms']['P']['b'],R['models']['cap']['terms']['wP']['b'],flush=True)
    print('FD same/all',R['fd']['same']['terms']['dwP']['b'],R['fd']['same']['terms']['dwS']['b'],R['fd']['all']['terms']['dwP']['b'],R['fd']['all']['terms']['dwS']['b'],flush=True)
    print('Q common base/withQ',R['q']['common_base']['terms']['wP']['b'],R['q']['common_Q']['terms']['wP']['b'],flush=True)
    print('Median bootstrap',json.dumps(R['median']),flush=True)
    print('Unavailable two-way nuisance terms',len(diagnostics),'raw covariances preserved',flush=True)

if __name__=='__main__':main()
