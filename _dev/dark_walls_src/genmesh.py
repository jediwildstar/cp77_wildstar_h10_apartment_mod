import json,glob,copy,re,os
T='jedi\\apartment\\textures\\'
meta=json.load(open('build/_meta.json')); V=meta['V']; SRC={v.lower():k for k,v in meta['SRC'].items()}
SRMI='base\\environment\\architecture\\megabuilding\\megabuilding_interior\\apartments\\vs_apartment\\textures\\ml_sr_main.mi'
meshes=sorted(glob.glob('json/*.mesh.json'))+['../wall/json/common_megabuilding_interior_wall_upperfloor_a_w600.mesh.json']
out=[]
for p in meshes:
    name=os.path.basename(p)[:-10]
    if 'wall_foam' in name: continue
    d=json.load(open(p)); r=d['Data']['RootChunk']
    b=r.get('localMaterialBuffer') or {}
    usebuf=bool(b.get('materials'))
    pre=r.get('preloadLocalMaterialInstances') or []
    mats=b['materials'] if usebuf else [x['Data'] for x in pre]
    files=b['rawData']['Data']['Files'] if usebuf else None
    ents={e['name']['$value']:e for e in r['materialEntries']}
    defapp=r['appearances'][0]; used=[c['$value'] for c in defapp['Data']['chunkMaterials']]
    hid=max(int(x) for x in re.findall(r'"HandleId": "(\d+)"',json.dumps(r)))
    for v in V:
        rename={}
        for mname in dict.fromkeys(used):
            e=ents[mname]
            if not e['isLocalInstance']: continue
            m=mats[e['index']]; src=None; setupval=None
            for val in m['values']:
                if 'MultilayerSetup' in val: src=SRC.get(val['MultilayerSetup']['DepotPath']['$value'].lower()); setupval=val
            if m['baseMaterial']['DepotPath']['$value'].lower()==SRMI.lower(): src='sr_main'
            if not src: continue
            nm=copy.deepcopy(m)
            path=T+f'{src}_{v}.mlsetup'
            sv=[val for val in nm['values'] if 'MultilayerSetup' in val]
            if sv: sv[0]['MultilayerSetup']['DepotPath']['$value']=path; sv[0]['MultilayerSetup']['DepotPath']['$storage']='string'
            else: nm['values'].append({'$type':'rRef:Multilayer_Setup','MultilayerSetup':{'DepotPath':{'$type':'ResourcePath','$storage':'string','$value':path},'Flags':'Default'}})
            if usebuf:
                mats.append(nm); f=copy.deepcopy(files[e['index']]); f['RootChunk']=copy.deepcopy(nm); files.append(f)
                b['rawDataHeaders'].append(copy.deepcopy(b['rawDataHeaders'][e['index']]))
            else:
                hid+=1; pre.append({'HandleId':str(hid),'Data':nm}); mats.append(nm)
            ne=copy.deepcopy(e); ne['index']=len(mats)-1; ne['name']['$value']=f'{mname}__{v}'; r['materialEntries'].append(ne)
            rename[mname]=f'{mname}__{v}'
        a=copy.deepcopy(defapp); hid+=1; a['HandleId']=str(hid); a['Data']['name']['$value']=v
        for c in a['Data']['chunkMaterials']: c['$value']=rename.get(c['$value'],c['$value'])
        r['appearances'].append(a)
    json.dump(d,open(f'build/{name}_dark.mesh.json','w')); out.append(name)
    print(name,[a['Data']['name']['$value'] for a in r['appearances']], 'renamed', list(rename))
