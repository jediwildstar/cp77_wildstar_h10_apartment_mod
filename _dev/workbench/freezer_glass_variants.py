import json,copy,re,sys
src,dst=sys.argv[1],sys.argv[2]
s=open(src).read(); d=json.loads(s); m=d['Data']['RootChunk']
mx=max(int(x) for x in re.findall(r'"HandleId": "(\d+)"',s))
STEPS={'5':(0.17,0.05,226),'10':(0.19,0.10,224),'50':(0.34,0.50,206)}
def vals(old,mo,bl,t):
    keep=[v for v in old if not any(k in v for k in ('MaskOpacity','BlurRadius','TintColor','Opacity'))]
    return keep+[{"$type":"Float","MaskOpacity":mo},{"$type":"Float","BlurRadius":bl},{"$type":"Color","TintColor":{"$type":"Color","Alpha":255,"Blue":t,"Green":t,"Red":t}}]
ge=[e for e in m['materialEntries'] if e['name']['$value'].endswith('_glass_frozen')][0]
gname=ge['name']['$value']; gi=m['preloadLocalMaterialInstances'][ge['index']]
assert 'glass_frosted' in gi['Data']['baseMaterial']['DepotPath']['$value']
orig=gi['Data']['values']
gi['Data']['values']=vals(orig,*STEPS['5'])
base_app=m['appearances'][0]; assert base_app['Data']['name']['$value']=='default'
entry_for={'5':gname}
for k in ('10','50'):
    mx+=1; inst=copy.deepcopy(gi); inst['HandleId']=str(mx); inst['Data']['values']=vals(orig,*STEPS[k])
    m['preloadLocalMaterialInstances'].append(inst)
    e=copy.deepcopy(ge); e['name']['$value']=f'{gname}_{k}'; e['index']=len(m['preloadLocalMaterialInstances'])-1
    m['materialEntries'].append(e); entry_for[k]=e['name']['$value']
for k in ('5','10','50'):
    mx+=1; app=copy.deepcopy(base_app); app['HandleId']=str(mx); app['Data']['name']['$value']=f'murk_{k}'
    app['Data']['chunkMaterials']=[{**c,'$value':(entry_for[k] if c['$value']==gname else c['$value'])} for c in app['Data']['chunkMaterials']]
    m['appearances'].append(app)
json.dump(d,open(dst,'w'),indent=1)
print(dst.split('/')[-1], [a['Data']['name']['$value'] for a in m['appearances']])
