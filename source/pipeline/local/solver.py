"""Projection-space route solver. Encoded port 2*i enters stroke i at its original tip.
XOR 1 changes direction. Reordering a complete reversed run preserves all inner gaps.
"""
import math
import numpy as np
from numba import njit

@njit(cache=True,inline='always')
def gap(x,y):
    return math.sqrt(x*x+y*y)

@njit(cache=True,inline='always')
def jump(ports,a,b):
    if a<0 or b<0:return 0.
    d=gap(ports[a,0]-ports[b,0],ports[a,1]-ports[b,1])
    offset=gap(ports[a,2]-ports[b,2],ports[a,3]-ports[b,3])
    # Short pen lifts dominate. Penalise the tail and discouragingly large
    # changes of visual focus, even if two long strokes share a tip.
    return d+.0025*d*d+.057*max(0.,d-62.)**2+.19*max(0.,d-93.)**2+.091*offset+.004*max(0.,offset-106.)**2

@njit(cache=True)
def walk(ports,ids,first,last,rounds,window):
    """Orient a chain and improve its open ends with repeated segment exchange."""
    n=len(ids)
    route=np.empty(n,np.int32)
    remain=ids.copy()
    m=n
    for j in range(n):
        best=1e30;use=-1;index=-1
        for h in range(m):
            v=remain[h]*2
            if j==0 and first>=0:
                if (first>>1)!=remain[h]:continue
                index=h;use=first;break
            if (last>>1)==remain[h]:
                if m>1:continue
                index=h;use=last;break
            for p in (v,v+1):
                dist=jump(ports,(route[j-1]^1) if j else -1,p)
                if dist<best:
                    best=dist;use=p;index=h
        route[j]=use
        m-=1;remain[index]=remain[m]
    lo=1 if first>=0 else 0
    hi=n-1 if last>=0 else n
    for r in range(rounds):
        improve=0
        for i in range(lo,hi):
            before=(route[i-1]^1) if i>0 else -1
            old=jump(ports,before,route[i])
            best=-1e-6;slot=-1
            for j in range(i,min(hi,i+window)):
                after=route[j+1] if j+1<n else -1
                change=jump(ports,before,route[j]^1)+jump(ports,route[i],after)-old-jump(ports,route[j]^1,after)
                if change<best:
                    best=change;slot=j
            if slot>=0:
                improve+=1
                for j in range((slot-i+2)//2):
                    a=route[i+j];b=route[slot-j]
                    route[i+j]=b^1;route[slot-j]=a^1
        # Reinsert a single mark with the better orientation. This also
        # resolves late isolated marks left behind by an initial greedy walk.
        for i in range(lo,hi):
            u=route[i]
            a=route[i-1]^1 if i else -1
            b=route[i+1] if i+1<n else -1
            saving=jump(ports,a,u)+jump(ports,u^1,b)-jump(ports,a,b)
            best=1e-6;dest=-1;new=u
            for j in range(max(lo,i-window),min(hi,i+window)+1):
                if j==i or j==i+1:continue
                x=route[j-1]^1 if j else -1
                y=route[j] if j<n else -1
                credit=saving+jump(ports,x,y)
                for flip in range(2):
                    p=u^flip
                    gain=credit-jump(ports,x,p)-jump(ports,p^1,y)
                    if gain>best:best=gain;dest=j;new=p
            if dest>=0:
                improve+=1
                if dest<i:
                    for j in range(i,dest,-1):route[j]=route[j-1]
                    route[dest]=new
                else:
                    for j in range(i,dest-1):route[j]=route[j+1]
                    route[dest-1]=new
        if not improve:break
    return route

@njit(cache=True)
def inside(ports,route):
    result=0.
    for j in range(len(route)-1):
        result+=jump(ports,route[j]^1,route[j+1])
    return result

@njit(cache=True)
def connections(ports,centers,ent,ext,counts,weights):
    # Centroids come from projecting visible 3D geometry and ink onto the
    # front camera. The distance between pen tips is a distinct criterion.
    n,k=ent.shape
    matrix=np.full((n,n,k,k),1e25,np.float32)
    guide=np.full((n,n),1e25)
    for a in range(n):
        for b in range(1,n):
            if a==b:continue
            step=0.
            if a:
                d=gap(centers[b,0]-centers[a,0],centers[b,1]-centers[a,1])
                step=.34*d+.012*d*d+.039*max(d-85.,0.)**2
            for i in range(counts[a]):
                for j in range(counts[b]):
                    cost=jump(ports,ext[a,i],ent[b,j])+step
                    matrix[a,b,i,j]=cost
                    guide[a,b]=min(guide[a,b],cost+.21*(weights[a,i]+weights[b,j]))
    return matrix,guide

@njit(cache=True)
def decode(order,links,cost,counts,parents,choice):
    # Shortest path through ordered packets. Unlike nearest-centroid sorting,
    # both the incoming and outgoing pen tip influence the orientation.
    n=len(order)
    prev=cost[0].copy()
    curr=prev.copy()
    for t in range(1,n):
        a=order[t-1];b=order[t]
        for j in range(counts[b]):
            best=1.e27;ix=0
            for i in range(counts[a]):
                x=prev[i]+links[a,b,i,j]
                if x<best:
                    best=x;ix=i
            curr[j]=best+cost[b,j];parents[t,j]=ix
        prev,curr=curr,prev
    opt=0
    for i in range(counts[order[-1]]):
        if prev[i]<prev[opt]:opt=i
    result=prev[opt]
    for t in range(n-1,0,-1):
        choice[t]=opt;opt=parents[t,opt]
    choice[0]=opt
    return result

@njit(cache=True)
def schedule(links,guide,cost,counts,attempts,seed):
    np.random.seed(seed)
    n=len(counts)
    parents=np.zeros(cost.shape,np.int32)
    choice=np.zeros(n,np.int32)
    route=np.zeros(n,np.int32)
    used=np.zeros(n,np.uint8);used[0]=1
    for i in range(1,n):
        best=1e27;ix=0
        for j in range(1,n):
            if not used[j] and guide[route[i-1],j]<best:
                best=guide[route[i-1],j];ix=j
        route[i]=ix
        used[ix]=1
    score=decode(route,links,cost,counts,parents,choice)
    winner=route.copy()
    best=score
    if n>2:
        # Vary the visit order, never split a spray. Re-solve all entry and
        # exit directions exactly for each proposal, including the last bough.
        for it in range(attempts):
            if it%(attempts//3+1)==0:
                route=winner.copy();score=best
            u=(it*3/attempts)%1
            temp=(25.+min(85,2500/n))*(1.-u)**3+.1
            i=np.random.randint(1,n)
            if np.random.random()<.60:
                j=np.random.randint(max(1,i-10),min(n,i+11))
            else:j=np.random.randint(1,n)
            if i==j:continue
            l=min(i,j);r=max(i,j)
            trial=route.copy()
            kind=np.random.random()
            if kind<.42:
                for k in range(l,r+1):trial[k]=route[l+r-k]
            elif kind<.88:
                if i<j:
                    for k in range(i,j):trial[k]=route[k+1]
                else:
                    for k in range(i,j,-1):trial[k]=route[k-1]
                trial[j]=route[i]
            else:
                trial[i]=route[j];trial[j]=route[i]
            value=decode(trial,links,cost,counts,parents,choice)
            if value<score or (value-score<10*temp and np.random.random()<math.exp((score-value)/temp)):
                route=trial;score=value
                if score<best:best=score;winner=route.copy()
        # Deterministic local polishing after annealing.
        for rep in range(4):
            initial=best
            for i in range(1,n):
                for j in range(1,n):
                    if i==j:continue
                    if n>85 and abs(j-i)>8 and guide[winner[i],winner[j]]>185:continue
                    trial=winner.copy()
                    if i<j:
                        for k in range(i,j):trial[k]=winner[k+1]
                    else:
                        for k in range(i,j,-1):trial[k]=winner[k-1]
                    trial[j]=winner[i]
                    val=decode(trial,links,cost,counts,parents,choice)
                    if val<best-.001:best=val;winner=trial
            if best>=initial-.001:break
    decode(winner,links,cost,counts,parents,choice)
    return winner,choice
