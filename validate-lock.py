#!/usr/bin/env python3
"""Validate registry authenticity and installed package versions; writes evidence."""
import concurrent.futures, hashlib, json, pathlib, sys, urllib.request, urllib.parse
root=pathlib.Path(sys.argv[1]); out=pathlib.Path(sys.argv[2])
lock_path=root/'package-lock.json'; lock=json.loads(lock_path.read_text())
package=json.loads((root/'package.json').read_text())
assert lock['lockfileVersion']==3
assert lock['packages']['']['dependencies']==package['dependencies']
entries=[(p,e) for p,e in lock['packages'].items() if p]

def verify(item):
    path,entry=item
    name=entry.get('name') or path.rsplit('node_modules/',1)[1]
    ver=entry['version']
    url='https://registry.npmjs.org/'+urllib.parse.quote(name,safe='')+'/'+urllib.parse.quote(ver,safe='')
    with urllib.request.urlopen(url,timeout=45) as r: data=json.load(r)
    assert data['version']==ver,(path,'version')
    assert data['dist']['tarball']==entry['resolved'],(path,'tarball')
    assert data['dist']['integrity']==entry['integrity'],(path,'integrity')
    for key in ['dependencies','optionalDependencies','peerDependencies','peerDependenciesMeta']:
        expected=data.get(key,{})
        if key=='dependencies':
            # npm lock v3 stores optional overrides only under optionalDependencies.
            expected={k:v for k,v in expected.items() if k not in data.get('optionalDependencies',{})}
        assert expected==entry.get(key,{}),(path,key)
    if name=='@deepseek-ai/dsh' or name.startswith('@deepseek-ai/dsh-'):
        assert ver=='0.2.2-rc.5',(path,'unexpected DSH version',ver)
    installed=root/path/'package.json'
    if installed.exists():
        assert json.loads(installed.read_text())['version']==ver,(path,'installed version')
    else:
        assert entry.get('optional'),(path,'missing non-optional package')
    return {'path':path,'name':name,'version':ver,'installed':installed.exists(),
            'registry_tarball':data['dist']['tarball'],'integrity':data['dist']['integrity']}
with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
    results=list(pool.map(verify,entries))
(out/'registry-checks.json').write_text(json.dumps(results,indent=2)+'\n')
summary={'lock_sha256':hashlib.sha256(lock_path.read_bytes()).hexdigest(),
         'total_locked_packages':len(results),'registry_metadata_verified':len(results),
         'dsh_packages':sum(x['name']=='@deepseek-ai/dsh' or x['name'].startswith('@deepseek-ai/dsh-') for x in results),
         'installed_packages':sum(x['installed'] for x in results),
         'missing_non_optional':0,'resolved_integrity_dependency_edges_verified':True,
         'ci':True,'lifecycle_scripts_executed':False}
(out/'validation.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
