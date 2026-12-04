# Builds jedi\h10\quest\h10_cyberden.questphase (WolvenKit JSON).
# Loop: wait for jedi_h10_icetub_start>0 -> reset it -> state=1 -> start ice tub scene
#       (and go straight back to waiting; the scene runs on its own).
import json
OUT='/sessions/rcw-0161jdc3ev8ymgtubpkxwqjg/h10/build/h10_cyberden.questphase.json'
SCENE='jedi\\h10\\scenes\\h10_ice_tub.scene'
ORIGIN='$/nif_origin/#nif_origin_origin'   # TEMP: Native Interactions' world-origin marker; replace with ours at world export

def cn(v): return {'$type':'CName','$storage':'string','$value':v}
class Obj:  # handle-able object
    def __init__(self, data): self.data=data
class Sock(Obj):
    def __init__(self, name, typ): super().__init__({'$type':'questSocketDefinition','connections':[], 'name':cn(name),'type':typ})
class Conn(Obj):
    def __init__(self, src, dst):
        super().__init__({'$type':'graphGraphConnectionDefinition','destination':dst,'source':src})
        src.data['connections'].append(self); dst.data['connections'].append(self)

nodes=[]
def node(typ, nid, extra, ins=('In',), outs=('Out',)):
    s=[Sock('CutDestination','CutDestination')]+[Sock(n,'Input') for n in ins]+[Sock(n,'Output') for n in outs]
    nd=Obj(dict({'$type':typ,'id':nid}, **extra)); nd.data['sockets']=s; nodes.append(nd)
    return nd, {x.data['name']['$value']:x for x in s}

def setvar(fact, val): return Obj({'$type':'questSetVar_NodeType','factName':fact,'setExactValue':1,'value':val})

n_in, s_in = node('questInputNodeDefinition', 0, {'socketName':cn('In1')}, ins=())
n_wait, s_wait = node('questPauseConditionNodeDefinition', 1, {'condition':Obj({'$type':'questFactsDBCondition','type':Obj({
    '$type':'questVarComparison_ConditionType','comparisonType':'Greater','factName':'jedi_h10_icetub_start','value':0})})})
n_rst, s_rst = node('questFactsDBManagerNodeDefinition', 2, {'type':setvar('jedi_h10_icetub_start',0)})
n_st, s_st = node('questFactsDBManagerNodeDefinition', 3, {'type':setvar('jedi_h10_icetub_state',1)})
n_sc, s_sc = node('questSceneNodeDefinition', 4, {'interruptionOperations':[], 'notAllowedToBeFrozen':0,
    'reapplyInterruptionOperationsAfterGameLoad':0,
    'sceneFile':{'DepotPath':{'$type':'ResourcePath','$storage':'string','$value':SCENE},'Flags':'Soft'},
    'sceneLocation':{'$type':'scnWorldMarker','nodeRef':{'$type':'NodeRef','$storage':'string','$value':ORIGIN},'tag':cn('None'),'type':'NodeRef'},
    'syncToMusic':0}, ins=('in_sit',), outs=('out',))

Conn(s_in['Out'], s_wait['In'])
Conn(s_wait['Out'], s_rst['In'])
Conn(s_rst['Out'], s_st['In'])
Conn(s_st['Out'], s_sc['in_sit'])
Conn(s_st['Out'], s_wait['In'])   # loop back to waiting

# serialize with WolvenKit handle semantics (first occurrence = HandleId, later = HandleRefId)
ids={}; counter=[0]
def ser(v):
    if isinstance(v, Obj):
        if id(v) in ids: return {'HandleRefId':ids[id(v)]}
        counter[0]+=1; h=str(counter[0]); ids[id(v)]=h
        return {'HandleId':h,'Data':ser(v.data)}
    if isinstance(v, dict): return {k:ser(x) for k,x in v.items()}
    if isinstance(v, list): return [ser(x) for x in v]
    return v
graph={'HandleId':'0','Data':{'$type':'questGraphDefinition','nodes':[ser(n) for n in nodes]}}
doc={'Header':{'WolvenKitVersion':'8.17.0','WKitJsonVersion':'0.0.9','GameVersion':2310,'ExportedDateTime':'2026-11-17T00:00:00Z','DataType':'CR2W','ArchiveFileName':'jedi\\h10\\quest\\h10_cyberden.questphase'},
     'Data':{'Version':195,'BuildVersion':0,'RootChunk':{'$type':'questQuestPhaseResource','cookingPlatform':'PLATFORM_PC','graph':graph,'inplacePhases':[],'phasePrefabs':[]},'EmbeddedFiles':[]}}
json.dump(doc,open(OUT,'w'),indent=1); print('ok', counter[0], 'handles')
