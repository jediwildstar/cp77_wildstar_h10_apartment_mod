import json,base64,copy,numpy as np
from PIL import Image
import bc1
a=np.asarray(Image.open('17_civil_gold.png')).astype(np.float32)
H,W=a.shape[:2]
GREEN=np.array([55,182,14],np.float32)
def greenify(img,x0,y0,x1,y1,circle=None):
    reg=img[y0:y1,x0:x1]
    lum=reg.max(-1,keepdims=True)/255.0
    g=np.clip(GREEN/GREEN.max()*255*lum*1.05,0,255)
    if circle:
        cx,cy,r=circle; yy,xx=np.mgrid[y0:y1,x0:x1]; m=((xx-cx)**2+(yy-cy)**2<=r*r)[...,None]
        reg[:]=np.where(m,g,reg)
    else: reg[:]=g
cols=[(814,834),(843,865),(873,895),(905,926),(936,956),(966,987)]
rows=[(232,237),(249,254),(266,271),(283,288),(300,305)]
cells=[(0,1),(1,4),(2,0),(3,3),(4,5),(2,2)]
clocks=[(150,188,37),(320,388,37)]
steady_cells=[(0,4),(1,1),(3,0),(4,2)]
steady_clocks=[(235,188,37),(70,388,37)]
tex=a.copy()
blink=np.zeros((H,W),np.uint8)
for r,c in cells:
    x0,x1=cols[c]; y0,y1=rows[r]; x0-=2;x1+=3;y0-=2;y1+=3
    greenify(tex,x0,y0,x1,y1); blink[y0:y1,x0:x1]=255
for cx,cy,rr in clocks:
    greenify(tex,cx-rr,cy-rr,cx+rr,cy+rr,(cx,cy,rr)); yy,xx=np.mgrid[0:H,0:W]; blink[((xx-cx)**2+(yy-cy)**2<=rr*rr)]=255
for r,c in steady_cells:
    x0,x1=cols[c]; y0,y1=rows[r]; x0-=2;x1+=3;y0-=2;y1+=3
    greenify(tex,x0,y0,x1,y1)
for cx,cy,rr in steady_clocks:
    greenify(tex,cx-rr,cy-rr,cx+rr,cy+rr,(cx,cy,rr))
tex=np.clip(tex,0,255).astype(np.uint8)
Image.fromarray(tex).save('jedi_civil_gold_anim.png')
scroll=np.zeros((H,W,3),np.uint8)
scroll[146:293,426:749,0]=255          # R = band 1: wave graph (horizontal)
scroll[490:512,380:641,1]=255          # G = band 2: bottom barcode strip
Image.fromarray(scroll).save('jedi_civil_gold_scroll_mask.png')
bl=np.stack([blink]*3,-1); Image.fromarray(bl).save('jedi_civil_gold_blink_mask.png')
# --- xbm writers
def mipchain(img,levels):
    out=[img]
    for i in range(1,levels):
        p=out[-1]; h,w=p.shape[:2]; nh,nw=max(1,h//2),max(1,w//2)
        out.append(np.asarray(Image.fromarray(p).resize((nw,nh),Image.BOX)))
    return out
def write_xbm(template_json, img, outname, depot, mips=True, gamma=None):
    d=json.load(open(template_json)); r=d['Data']['RootChunk']
    blob=r['renderTextureResource']['renderResourceBlobPC']['Data']; hdr=blob['header']
    h,w=img.shape[:2]; levels=hdr['textureInfo']['mipCount'] if mips else 1
    chain=mipchain(img,levels) if mips else [img]
    data=b''; infos=[]; tmpl_mi=hdr['mipMapInfo'][0]
    for m in chain:
        enc,row,size=bc1.encode(m)
        mi=copy.deepcopy(tmpl_mi); mi['layout']['rowPitch']=row; mi['layout']['slicePitch']=size; mi['placement']['offset']=len(data); mi['placement']['size']=size
        infos.append(mi); data+=enc
    hdr['mipMapInfo']=infos; hdr['sizeInfo']['width']=w; hdr['sizeInfo']['height']=h
    hdr['textureInfo']['mipCount']=len(chain); hdr['textureInfo']['sliceSize']=len(data); hdr['textureInfo']['textureDataSize']=len(data)
    blob['textureData']['Bytes']=base64.b64encode(data).decode()
    r['width']=w; r['height']=h
    r['setup']['hasMipchain']=1 if len(chain)>1 else 0
    if gamma is not None: r['setup']['isGamma']=gamma
    d['Header']['ArchiveFileName']=depot
    json.dump(d,open(outname,'w'))
    print(outname,w,h,len(chain),len(data))
write_xbm('j/17_civil_gold.xbm.json', tex, 'out/jedi_civil_gold_anim_v2.xbm.json','jedi\\apartment\\textures\\jedi_civil_gold_anim.xbm', mips=True)
small=lambda p: np.ascontiguousarray(np.flipud(np.asarray(Image.fromarray(p).resize((512,256),Image.NEAREST))))
write_xbm('/sessions/rcw-0161jdc3ev8ymgtubpkxwqjg/med/build/med_f_hacker_scroll_mask.xbm.json', small(scroll),'out/jedi_civil_gold_scroll_mask_v2.xbm.json','jedi\\apartment\\textures\\jedi_civil_gold_scroll_mask.xbm', mips=False)
write_xbm('/sessions/rcw-0161jdc3ev8ymgtubpkxwqjg/med/build/med_f_hacker_scroll_mask.xbm.json', small(bl),'out/jedi_civil_gold_blink_mask_v2.xbm.json','jedi\\apartment\\textures\\jedi_civil_gold_blink_mask.xbm', mips=False)
