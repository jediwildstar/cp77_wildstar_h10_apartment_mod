import numpy as np
def decode(data,w,h):
    bw,bh=w//4,h//4
    a=np.frombuffer(data[:bw*bh*8],dtype=np.uint8).reshape(bh,bw,8)
    c0=a[...,0].astype(np.uint16)|(a[...,1].astype(np.uint16)<<8)
    c1=a[...,2].astype(np.uint16)|(a[...,3].astype(np.uint16)<<8)
    def rgb(c): 
        r=(c>>11)&31; g=(c>>5)&63; b=c&31
        return np.stack([(r<<3)|(r>>2),(g<<2)|(g>>4),(b<<3)|(b>>2)],-1).astype(np.int32)
    p0,p1=rgb(c0),rgb(c1)
    gt=(c0>c1)[...,None]
    p2=np.where(gt,(2*p0+p1)//3,(p0+p1)//2); p3=np.where(gt,(p0+2*p1)//3,0)
    pal=np.stack([p0,p1,p2,p3],2)  # bh,bw,4,3
    idx=a[...,4:8].astype(np.uint32); bits=idx[...,0]|(idx[...,1]<<8)|(idx[...,2]<<16)|(idx[...,3]<<24)
    out=np.zeros((h,w,3),np.uint8)
    for py in range(4):
        for px in range(4):
            i=(bits>>(2*(py*4+px)))&3
            col=np.take_along_axis(pal,i[...,None,None].astype(np.int64).repeat(3,-1),2)[:,:,0,:]
            out[py::4,px::4]=col
    return out
def encode(img):
    h,w=img.shape[:2]
    ph,pw=max(4,(h+3)//4*4),max(4,(w+3)//4*4)
    if (ph,pw)!=(h,w):
        img=np.pad(img,((0,ph-h),(0,pw-w),(0,0)),mode='edge'); h,w=ph,pw
    bh,bw=h//4,w//4
    b=img.reshape(bh,4,bw,4,3).transpose(0,2,1,3,4).reshape(bh,bw,16,3).astype(np.int32)
    mx=b.max(2); mn=b.min(2)
    def to565(c): return ((c[...,0]>>3)<<11)|((c[...,1]>>2)<<5)|(c[...,2]>>3)
    c0=to565(mx).astype(np.uint16); c1=to565(mn).astype(np.uint16)
    sw=c0<c1; c0,c1=np.where(sw,c1,c0),np.where(sw,c0,c1)
    def rgb(c):
        r=(c>>11)&31; g=(c>>5)&63; bl=c&31
        return np.stack([(r<<3)|(r>>2),(g<<2)|(g>>4),(bl<<3)|(bl>>2)],-1).astype(np.int32)
    p0,p1=rgb(c0),rgb(c1); eq=(c0==c1)[...,None]
    p2=np.where(eq,p0,(2*p0+p1)//3); p3=np.where(eq,p0,(p0+2*p1)//3)
    pal=np.stack([p0,p1,p2,p3],2)
    d=((b[:,:,:,None,:]-pal[:,:,None,:,:])**2).sum(-1)
    i=d.argmin(-1).astype(np.uint32)
    i=np.where(eq,0,i)
    bits=np.zeros((bh,bw),np.uint32)
    for k in range(16): bits|=i[...,k]<<(2*k)
    out=np.zeros((bh,bw,8),np.uint8)
    out[...,0]=c0&255; out[...,1]=c0>>8; out[...,2]=c1&255; out[...,3]=c1>>8
    for k in range(4): out[...,4+k]=(bits>>(8*k))&255
    return out.tobytes(), bw*8, bw*8*bh
