# Bakes the ice tub's world transform into the scene and renames its facts so it
# runs from our own questphase instead of Native Interactions.
import json, math, copy
SRC='/sessions/rcw-0161jdc3ev8ymgtubpkxwqjg/h10/scene/ice_tub.scene.json'
OUT='/sessions/rcw-0161jdc3ev8ymgtubpkxwqjg/h10/build/h10_ice_tub.scene.json'
P=(-1387.6822737116488, 1263.6572408075504, 123.21418457031)
YAW=85.10180664063
F_SKIP='jedi_h10_icetub_skip'; F_STATE='jedi_h10_icetub_state'

d=json.load(open(SRC)); r=d['Data']['RootChunk']
c=math.cos(math.radians(YAW)); s=math.sin(math.radians(YAW))
qz=(math.sin(math.radians(YAW)/2), math.cos(math.radians(YAW)/2))  # (k, r)

def qmul(a,b):  # (i,j,k,r)
    ai,aj,ak,ar=a; bi,bj,bk,br=b
    return (ar*bi+ai*br+aj*bk-ak*bj, ar*bj-ai*bk+aj*br+ak*bi, ar*bk+ai*bj-aj*bi+ak*br, ar*br-ai*bi-aj*bj-ak*bk)

def bake(t):
    p=t['position']; o=t['orientation']
    x,y,z=p['X'],p['Y'],p['Z']
    p['X']=P[0]+x*c-y*s; p['Y']=P[1]+x*s+y*c; p['Z']=P[2]+z
    q=qmul((0,0,qz[0],qz[1]),(o['i'],o['j'],o['k'],o['r']))
    o['i'],o['j'],o['k'],o['r']=q

n_anim=0
for n in r['sceneGraph']['Data']['graph']:
    nd=n['Data']
    if nd['$type']=='scnSectionNode':
        for e in nd['events']:
            ed=e['Data']
            if ed['$type']=='scnPlaySkAnimEvent' and ed.get('rootMotionData'):
                bake(ed['rootMotionData']['originOffset']); n_anim+=1
for w in r['workspotInstances']:
    bake(w['localTransform'])

maxh=max(int(x) for x in __import__('re').findall(r'"HandleId": "(\d+)"', json.dumps(d)))
for n in r['sceneGraph']['Data']['graph']:
    nd=n['Data']
    if nd['$type']!='scnQuestNode': continue
    q=nd['questNode']['Data']
    if q['$type']=='questFactsDBManagerNodeDefinition':
        t=q['type']['Data']
        if t['factName']=='nif_skip_sit': t['factName']=F_SKIP
        if t['factName']=='nif_scene_active': t['factName']=F_STATE; t['value']=2
    if q['$type']=='questPauseConditionNodeDefinition':
        t=q['condition']['Data']['type']['Data']
        if t['factName']=='nif_skip_sit': t['factName']=F_SKIP
    if q['$type']=='questEventManagerNodeDefinition':
        # NI exit event -> reset our state fact instead
        nid=q['id']
        nd['questNode']={'HandleId':str(maxh+1),'Data':{'$type':'questFactsDBManagerNodeDefinition','id':nid,'sockets':[],
            'type':{'HandleId':str(maxh+2),'Data':{'$type':'questSetVar_NodeType','factName':F_STATE,'setExactValue':1,'value':0}}}}
d['Header']['ArchiveFileName']='jedi\\h10\\scenes\\h10_ice_tub.scene'
json.dump(d,open(OUT,'w'),indent=1)
s2=json.dumps(d); print('anim events baked',n_anim,'| nif refs left:',s2.count('"nif_'))
print(json.dumps(r['workspotInstances'][0]['localTransform']))
