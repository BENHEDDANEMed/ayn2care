"""Exploration B2 : que se passe-t-il si le second regard annule seulement quand le tronc est droit ?
Usage (depuis la racine du dépôt) : python scripts/explorer_annulation.py
Lit data/processed/ (prédictions hors-pli, events.csv, squelettes). Ne modifie pas decider.py.
Exploratoire : la règle a été imaginée après avoir vu les erreurs sur ces mêmes données. Résultats : docs/RESULTATS_B.md."""
import sys; sys.path[:0]=['.','scripts']
import numpy as np, itertools
from collections import Counter, defaultdict
from compare_decision import *
P,y,g,t=charger('data/processed/oof_seeds_nano_vit.npz','GRU'); ch=lire_chutes('data/processed/events.csv')
vs=sorted(set(g)); sks=charger_squelettes('data/processed/skeletons',vs); sig={v:signaux(s[0],s[1],Reglages()) for v,s in sks.items()}
idx={v:(lambda i:i[np.argsort(t[i])])(np.where(g==v)[0]) for v in vs}; toutes=set(vs)|set(ch); SC=sorted({scene(v) for v in toutes})
def episodes(p,th):
    out={}
    for v in vs:
        i=idx[v]; tt,pp=t[i],p[i,0]; L=[];cur=[]
        for k in range(len(i)+1):
            if cur and (k==len(i) or pp[k]<th or tt[k]-tt[k-1]>.8): L.append((tt[cur],pp[cur])); cur=[]
            if k<len(i) and pp[k]>=th: cur.append(k)
        out[v]=L
    return out
def dec(p,th,regle,A=45,H=.5):
    out={}
    for v,L in episodes(p,th).items():
        sk,fps,_=sks[v]; yv,ref,tail,ang,imm=sig[v]; d=(yv-ref)/tail; out[v]=[]
        for tc,pc in L:
            t0=tc[0]+1.5; ta=min(t0+1.5,(len(sk)-1)/fps); i=int(ta*fps); m=tc+1.5<=ta+1e-6
            if not m.any(): m[0]=True
            vu=np.isfinite(d[i]); droit=vu and ang[i]<A
            if regle=='droit' and droit: continue
            if regle=='droit_haut' and droit and d[i]<H: continue
            out[v].append(dict(debut_s=np.average(tc[m],weights=pc[m]),confiance=pc.max(),t_alerte_s=ta,statut='confirme'))
    return out
K=['rappel','rappel_date','fausses_par_h','videos_fausse_alarme','delai_s']
def ligne(n,rs): print(f'{n:44s}',' '.join('%s=%.3g±%.2g'%(k[:12],np.mean([r[k] for r in rs]),np.std([r[k] for r in rs])) for k in K))
conf={}
for th in (.3,.5,.7,.9): ligne(f'seuil seul {th}',[evaluer(p,y,g,t,ch,th) for p in P])
for th in (.3,.5,.7,.9):
    ligne(f'temoin: attendre 1,5 s sans annuler {th}',[evaluer(p,y,g,t,ch,th,decisions=dec(p,th,'aucune')) for p in P])
    for A in (30,45,60): ligne(f'annule si tronc droit<{A} {th}',[evaluer(p,y,g,t,ch,th,decisions=dec(p,th,'droit',A)) for p in P])
    ligne(f'annule si droit<45 et bassin haut<.5 {th}',[evaluer(p,y,g,t,ch,th,decisions=dec(p,th,'droit_haut',45)) for p in P])
print('\nIMBRIQUE (choix sur les autres scenes)')
def imb(configs,f,rmin):
    tot=[]
    for p in P:
        D={c:f(p,c) for c in configs}; parts=[]; ch_=[]
        for sc in SC:
            au=[v for v in toutes if scene(v)!=sc]; ici=[v for v in toutes if scene(v)==sc]
            sco={c:evaluer(p,y,g,t,ch,c[0],au,D[c]) for c in configs}
            ok=[c for c in configs if sco[c]['rappel']>=rmin]
            b=min(ok,key=lambda c:(sco[c]['fausses_par_h'],-sco[c]['rappel'])) if ok else max(configs,key=lambda c:(sco[c]['rappel'],-sco[c]['fausses_par_h']))
            parts.append(evaluer(p,y,g,t,ch,b[0],ici,D[b])); ch_.append(b)
        s={k:sum(r[k] for r in parts) for k in ('chutes','detectees','fausses','heures','videos_fausse_alarme')}; tot.append((s['detectees']/s['chutes'],s['fausses']/s['heures'],s['videos_fausse_alarme']))
    a=np.array(tot); print('   rappel %.3f±%.3f FA/h %.1f±%.1f vid %.1f'%(a[:,0].mean(),a[:,0].std(),a[:,1].mean(),a[:,1].std(),a[:,2].mean()),'choix',ch_)
TH=(.3,.4,.5,.6,.7,.8,.9)
for rmin in (.85,.9):
    print('rappel min',rmin); print('  seuil seul'); imb([(x,) for x in TH],lambda p,c:None,rmin)
    print('  tronc droit'); imb([(x,A) for x in TH for A in (30,45,60)],lambda p,c:dec(p,c[0],'droit',c[1]),rmin)
print('\nFAUSSES ALARMES par activite, moyenne 3 graines (videos touchees / videos)')
NOM=CL=['chute','apres','assis','penche','allonge','autre']
for nom,f in (('seuil seul .5',lambda p:None),('tronc droit<45, .5',lambda p:dec(p,.5,'droit',45))):
    c=defaultdict(list)
    for p in P:
        D=f(p)
        for v in toutes:
            if v in ch or chute_non_datee(v,ch): continue
            r=evaluer(p,y,g,t,ch,.5,[v],D); lab=NOM[np.bincount(y[idx[v]]).argmax()] if v in idx else 'sans fenetre'
            c[(source(v) if 0 else ('ur' if scene(v)=='ur' else 'le2i'),lab)].append(r['videos_fausse_alarme'])
    print(nom,{k:f'{sum(x)/3:.1f}/{len(x)//3}' for k,x in sorted(c.items())})
