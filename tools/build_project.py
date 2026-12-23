#!/usr/bin/env python3
"""Build GNS3 2.2 format revision 9, using one source of port mappings."""
import argparse
import json
from pathlib import Path
import uuid
import zipfile

ROOT=Path(__file__).resolve().parents[1]
NAMESPACE=uuid.UUID('0c76e501-ae99-4929-823c-cc3b768af50a')
def ident(name):return str(uuid.uuid5(NAMESPACE,name))
PROJECT_ID='f01ce90a-a993-4b27-9d34-87c4d84781c8'

def make_project(compute='local'):
    cfg=json.loads((ROOT/'implementation/config/topology.json').read_text())
    nodes=[];links=[];mapping={}
    positions={'CTRL':(0,-420),'OOB-SW':(0,-260),'OVS1':(-300,100),'OVS2':(0,-40),
        'OVS3':(0,150),'OVS5':(0,340),'OVS4':(300,100),
        'h1':(-550,30),'h2':(-550,190),'h3':(550,30),'h4':(550,190)}
    order=['CTRL','OVS1','OVS2','OVS3','OVS4','OVS5','h1','h2','h3','h4']
    for name in order:
        role='controller' if name=='CTRL' else ('ovs' if name.startswith('OVS') else 'host')
        number=int(name[3:]) if role=='ovs' else (int(name[1:]) if role=='host' else 0)
        adapters=1 if role=='controller' else (6 if role=='ovs' and number in (1,4) else (3 if role=='ovs' else 2))
        env={'SDN_LAB_ID':'energy-sdn-v05','SDN_PROJECT_ID':PROJECT_ID,'SDN_ROLE':role,
             'SDN_NODE':name,'SDN_DPID':str(number),'SDN_HOST_ID':str(number)}
        props={'image':'sdn-lab/controller:0.5' if role=='controller' else 'sdn-lab/node:0.5',
               'adapters':adapters,'start_command':'/opt/sdn/bin/node_console.sh',
               'environment':'\n'.join(k+'='+v for k,v in env.items()),
               'extra_volumes':['/var/log/sdn']}
        node={'node_id':ident(name),'name':name,'node_type':'docker','compute_id':compute,
              'console_type':'telnet','console_auto_start':False,'properties':props,
              'symbol':':/symbols/docker_guest.svg','x':positions[name][0],'y':positions[name][1],
              'z':1,'label':{'text':name,'x':0,'y':-25,'rotation':0},'port_name_format':'eth{0}'}
        nodes.append(node);mapping[name]=node
    switch={'node_id':ident('OOB-SW'),'name':'OOB-SW','node_type':'ethernet_switch','compute_id':compute,
            'properties':{'ports_mapping':[dict(name='Ethernet%d'%i,port_number=i,type='access',vlan=1) for i in range(10)]},
            'symbol':':/symbols/ethernet_switch.svg','x':0,'y':-260,'z':1,
            'label':{'text':'OOB-SW management only','x':0,'y':-25,'rotation':0}}
    nodes.append(switch);mapping['OOB-SW']=switch
    def cable(name,a,aport,b,bport,oob=False):
        def endpoint(name,port):
            return dict(node_id=ident(name),adapter_number=0 if name=='OOB-SW' else port,
                        port_number=port if name=='OOB-SW' else 0)
        links.append(dict(link_id=ident('link-'+name),nodes=[endpoint(a,aport),endpoint(b,bport)],
                          suspend=False,link_type='ethernet',
                          link_style={'color':'#8b95a5' if oob else '#2670b7','width':1 if oob else 2,'type':2 if oob else 1}))
    for i,name in enumerate(order):cable('OOB-'+name,name,0,'OOB-SW',i,True)
    for e in cfg['links']:cable(e['id'],'OVS'+str(e['a']),e['a_port'],'OVS'+str(e['b']),e['b_port'])
    for h in cfg['hosts']:cable(h['name'],h['name'],1,'OVS'+str(h['switch']),h['port'])
    return dict(project_id=PROJECT_ID,name='EnergyAwareSDN_Hybrid_M2_v05',type='topology',revision=9,
                version='2.2.55',auto_start=False,auto_close=True,auto_open=False,
                scene_width=1600,scene_height=1100,show_interface_labels=False,
                topology=dict(nodes=nodes,links=links,drawings=[],computes=[]))

def main():
    p=argparse.ArgumentParser();p.add_argument('--compute-id',default='local');a=p.parse_args()
    project=make_project(a.compute_id)
    directory=ROOT/'project/EnergyAwareSDN_Hybrid_M2';directory.mkdir(parents=True,exist_ok=True)
    path=directory/'EnergyAwareSDN_Hybrid_M2.gns3';path.write_text(json.dumps(project,indent=2)+'\n')
    (directory/'project-files').mkdir(exist_ok=True)
    archive=ROOT/'project/EnergyAwareSDN_Hybrid_M2.gns3project'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('project.gns3',json.dumps(project,indent=2))
    (ROOT/'project_manifest.json').write_text(json.dumps(dict(project_id=PROJECT_ID,compute_id=a.compute_id,
        docker_images=['sdn-lab/controller:0.5','sdn-lab/node:0.5'],nodes=len(project['topology']['nodes']),
        links=len(project['topology']['links']),official_schema_version='v2.2.55',topology_revision=9),indent=2))
    print(path);print(archive)
if __name__=='__main__':main()
