import json,glob,copy,re,os,sys
os.makedirs('build',exist_ok=True)
T='jedi\\apartment\\textures\\'
TPL={'concrete_smooth':'base\\surfaces\\materials\\concrete\\concrete_smooth\\concrete_smooth_01_300.mltemplate',
 'concrete_smooth_dyed':'base\\surfaces\\materials\\concrete\\concrete_smooth\\concrete_smooth_dyed_01_300.mltemplate',
 'gunmetal':'base\\surfaces\\materials\\metal\\metal_generic_hq\\metal_generic_cast_hq_01_30.mltemplate',
 'galv':'base\\surfaces\\materials\\metal\\steel_galvanized\\steel_galvanized_01_300.mltemplate',
 'foam':'base\\surfaces\\materials\\special\\foam\\foam_01_100.mltemplate',
 'foam_pyr':'base\\surfaces\\materials\\special\\foam\\foam_pyramid_01_100.mltemplate'}
# verify template paths & rough names from extracted files
found={os.path.basename(p):p for p in glob.glob('tp/**/*.mltemplate',recursive=True)}
found.update({os.path.basename(p):p for p in glob.glob('../wall/tp/**/*.mltemplate',recursive=True)})
for k,v in list(TPL.items()):
    b=v.split('\\')[-1]
    real=found[b].split('tp/',1)[1].replace('/','\\')
    if real!=v: print('fix path',k,real); TPL[k]=real
def rough_ok(tpl,name):
    b=TPL[tpl].split('\\')[-1]
    for d in ('tpj','../wall/tpj'):
        f=f'{d}/{b}.json'
        if os.path.exists(f):
            r=json.load(open(f))['Data']['RootChunk']['overrides']
            return name in [c['n']['$value'] for c in r['roughLevelsOut']], name in [c['n']['$value'] for c in r['colorScale']]
    return None
V={'dark_concrete':dict(t='concrete_smooth',c='afe1a9_null',r='74f6b8',k=1),
   'darker_concrete':dict(t='concrete_smooth_dyed',c='86f75b_2fc256',r='74f6b8',k=1),
   'gunmetal':dict(t='gunmetal',c='7486e1_null',r='4e1e95',k=10),
   'dark_steel':dict(t='galv',c='5238a5_null',r='74f6b8',k=1),
   'foam':dict(t='foam',c='86f75b_null',r='null',k=3),
   'foam_pyramid':dict(t='foam_pyr',c='86f75b_null',r='null',k=3)}
for n,v in V.items():
    ok=rough_ok(v['t'],v['r']); 
    if ok and not ok[0]: print('rough missing',n,'-> null'); v['r']='null'
    ok=rough_ok(v['t'],v['c'])
    print(n,TPL[v['t']].split('\\')[-1],'color ok' if ok and ok[1] else 'COLOR?')
# source setups and which layers to replace
SRC={'wall_a':('../wall/mlj/_mb_a_wall_upperfloor_a_a.mlsetup.json',None,'base\\environment\\architecture\\megabuilding\\structural\\wall\\textures\\_mb_a_wall_upperfloor_a_a.mlsetup'),
     'wall_b':('mlj/_mb_a_wall_upperfloor_a_b_no_paint.mlsetup.json',[0,1,3],'base\\environment\\architecture\\megabuilding\\structural\\wall\\textures\\_mb_a_wall_upperfloor_a_b_no_paint.mlsetup'),
     'sr_main':('tpj/ml_sr_main.mlsetup.json',[0,1,2],'base\\environment\\architecture\\megabuilding\\megabuilding_interior\\apartments\\vs_apartment\\textures\\ml_sr_main.mlsetup')}
for s,(f,layers,_) in SRC.items():
    base=json.load(open(f))
    for n,v in V.items():
        d=copy.deepcopy(base)
        for i,L in enumerate(d['Data']['RootChunk']['layers']):
            if layers is not None and i not in layers: continue
            L['material']['DepotPath']['$value']=TPL[v['t']]; L['material']['DepotPath']['$storage']='string'
            L['colorScale']['$value']=v['c']; L['roughLevelsOut']['$value']=v['r']; L['metalLevelsOut']['$value']='null'
            L['matTile']=L['matTile']*v['k']; L['opacity']=1 if i!=4 or s!='wall_b' else L['opacity']
        json.dump(d,open(f'build/{s}_{n}.mlsetup.json','w'))
json.dump({'V':list(V),'SRC':{k:v[2] for k,v in SRC.items()}},open('build/_meta.json','w'))
