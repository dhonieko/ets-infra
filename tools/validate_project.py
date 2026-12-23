#!/usr/bin/env python3
"""Official-schema and wiring checks; this does not run GNS3 or Docker."""
import json
from pathlib import Path
import sys
import zipfile
import jsonschema
ROOT=Path(__file__).resolve().parents[1]

def validate(project):
    checks=[]
    def check(name,condition):
        checks.append({'name':name,'passed':bool(condition)})
        if not condition:raise AssertionError(name)
    schema=json.loads((ROOT/'validation/official_topology_schema.json').read_text())
    jsonschema.Draft4Validator(schema).validate(project);check('official_topology_schema',True)
    cfg=json.loads((ROOT/'implementation/config/topology.json').read_text())
    nodes=project['topology']['nodes'];links=project['topology']['links'];byid={n['node_id']:n for n in nodes}
    check('11_unique_nodes',len(nodes)==11 and len(byid)==11)
    check('20_unique_links',len(links)==20 and len({l['link_id'] for l in links})==20)
    used=set();data=set();oob=set()
    for node in nodes:
        kind='docker' if node['node_type']=='docker' else 'ethernet_switch'
        schema=json.loads((ROOT/('validation/official_'+kind+'_schema.json')).read_text())
        jsonschema.Draft4Validator(schema).validate(dict(node['properties'],name=node['name']))
        check('node_schema_'+node['name'],True)
    for link in links:
        check('two_endpoints_'+link['link_id'],len(link['nodes'])==2)
        connection=[]
        for ep in link['nodes']:
            node=byid[ep['node_id']];port=ep['adapter_number'] if node['node_type']=='docker' else ep['port_number']
            key=(node['name'],port)
            check('exclusive_endpoint_'+node['name']+'_'+str(port),key not in used);used.add(key)
            if node['node_type']=='docker':
                check('adapter_range_'+node['name']+'_'+str(port),0<=port<node['properties']['adapters'] and ep['port_number']==0)
            else:check('switch_adapter_'+str(port),ep['adapter_number']==0 and 0<=port<10)
            connection.append(key)
        if any(name=='OOB-SW' for name,p in connection):
            other=next(x for x in connection if x[0]!='OOB-SW');check('only_eth0_on_oob_'+other[0],other[1]==0);oob.add(other[0])
        else:
            check('no_eth0_in_data_'+link['link_id'],all(port>0 for _,port in connection))
            data.add(frozenset(connection))
    expected={frozenset((('OVS'+str(e['a']),e['a_port']),('OVS'+str(e['b']),e['b_port']))) for e in cfg['links']}
    expected|={frozenset(((h['name'],1),('OVS'+str(h['switch']),h['port']))) for h in cfg['hosts']}
    check('exact_controller_port_mapping',data==expected)
    check('all_10_nodes_have_oob',len(oob)==10)
    check('all_nodes_stopped_on_open',project['auto_start'] is False)
    check('persistent_results_all_containers',all('/var/log/sdn' in n['properties']['extra_volumes'] for n in nodes if n['node_type']=='docker'))
    check('10_automatic_startup_commands',sum(n.get('properties',{}).get('start_command')=='/opt/sdn/bin/node_console.sh' for n in nodes)==10)
    return checks

def main():
    projectfile=ROOT/'project/EnergyAwareSDN_Hybrid_M2/EnergyAwareSDN_Hybrid_M2.gns3'
    project=json.loads(projectfile.read_text());checks=validate(project)
    with zipfile.ZipFile(ROOT/'project/EnergyAwareSDN_Hybrid_M2.gns3project') as archive:
        assert archive.testzip() is None
        assert json.loads(archive.read('project.gns3'))==project
        checks.append({'name':'portable_archive_matches_project','passed':True})
    (ROOT/'validation/project_validation.json').write_text(json.dumps({'checks':checks,'passed':len(checks),'failed':0},indent=2))
    print(str(len(checks))+' structural/schema checks passed. No GNS3 runtime test performed.')
if __name__=='__main__':main()
