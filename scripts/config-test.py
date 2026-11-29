"""Real HTTP configuration and business verification, with finally restoration."""
import base64
import json
import re
import sys
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from nacos_config import Nacos, ENV

BASE=ENV.get('GATEWAY_URL','http://127.0.0.1:8080').rstrip('/')
ACTIVE=ENV.get('APP_ENV','dev')
if ACTIVE not in ('dev','test'): raise SystemExit('FAIL config-test only accepts dev/test, never prod')
OTHER='test' if ACTIVE=='dev' else 'dev'

def check(condition,message):
    if not condition: raise RuntimeError(message)

def call(method,path,body=None,token=None,expected=200):
    headers={'Content-Type':'application/json'}
    if token: headers['Authorization']='Bearer '+token
    req=Request(BASE+path,data=json.dumps(body).encode() if body is not None else None,headers=headers,method=method)
    try:
        with urlopen(req,timeout=12) as r: status,raw=r.status,r.read()
    except HTTPError as e: status,raw=e.code,e.read()
    except (URLError,TimeoutError,OSError):
        raise RuntimeError(f'{method} {path}: transport failed; write outcome may be unknown, not retried') from None
    check(status==expected,f'{method} {path}: expected {expected}, got {status}')
    return json.loads(raw) if raw else None

def login(username,key):
    body=call('POST','/api/auth/login',{'username':username,'password':ENV[key]})
    check(isinstance(body,dict) and isinstance(body.get('token'),str),'Login did not return JWT')
    return body

def change(content,key,value):
    replacement=str(value).lower() if isinstance(value,bool) else str(value)
    updated,count=re.subn(r'(?m)^(\s*'+re.escape(key)+r':\s*)[^\r\n#]+',lambda m:m.group(1)+replacement,content)
    check(count==1,f'Expected exactly one {key} configuration entry')
    return updated

def scalar(content,key,kind):
    match=re.search(r'(?m)^\s*'+re.escape(key)+r':\s*([^\s#]+)',content)
    check(match is not None,f'Missing {key}')
    val=match.group(1)
    if kind is bool:
        check(val in ('true','false'),'Expected YAML boolean')
        return val=='true'
    return int(val)

def configs(token,ttl=None,enabled=None,timeout=45):
    deadline=time.monotonic()+timeout
    seen={}; order=None
    while time.monotonic()<deadline:
        u=call('GET','/api/users/config',token=token)
        o=call('GET','/api/orders/config',token=token)
        for service,row in [('user-service',u),('order-service',o)]:
            check(row.get('environment')==ACTIVE and row.get('group')=='PERSONAL_CONFIG_'+ACTIVE
                  and row.get('dataId')==f'{service}-{ACTIVE}.yaml','Wrong environment imported')
            check(isinstance(row.get('processStartedAt'),int),'Missing process start time')
        if ttl is None or u.get('jwtExpirationSeconds')==ttl: seen[u['instanceId']]=u
        else: seen.pop(u['instanceId'],None)
        if enabled is None or o.get('ordersEnabled') is enabled: order=o
        else: order=None
        if {'user-service-1','user-service-2'} <= seen.keys() and order:
            return seen,order
        time.sleep(0.5)
    raise RuntimeError('Timed out waiting for both user instances and order configuration')

def same_process(before,after):
    bu,bo=before;au,ao=after
    check(bo['processStartedAt']==ao['processStartedAt'],'Order service restarted')
    for key in bu: check(bu[key]['processStartedAt']==au[key]['processStartedAt'],key+' restarted')

def show(label,state):
    print(label,flush=True)
    for row in [*state[0].values(),state[1]]: print(json.dumps(row,ensure_ascii=False),flush=True)

def main():
    n=Nacos();n.login()
    # Capture all original documents before any modifications. Missing examples fail clearly.
    originals={(service,e):n.get(service,e) for e in (ACTIVE,OTHER) for service in ('user-service','order-service')}
    ttl=scalar(originals['user-service',ACTIVE],'expiration-seconds',int)
    enabled=scalar(originals['order-service',ACTIVE],'enabled',bool)
    check(enabled,'Start with orders enabled; no baseline configuration overwritten')
    admin=login('admin','ADMIN_PASSWORD')['token']
    buyer=login('buyer','BUYER_PASSWORD');bt=buyer['token']
    call('GET','/api/orders/config',expected=401)
    call('GET','/api/orders/config',token=bt,expected=403)
    baseline=configs(admin,ttl,enabled);show('BEFORE: effective configuration read from services',baseline)
    touched=[]
    def publish(service,e,content):
        if (service,e) not in touched:touched.append((service,e))
        n.put(service,e,content)
    try:
        # Change the inactive environment to prove its values do not reach active services.
        ot=scalar(originals['user-service',OTHER],'expiration-seconds',int)
        publish('user-service',OTHER,change(originals['user-service',OTHER],'expiration-seconds',ot+60 if ot<86000 else ot-60))
        publish('order-service',OTHER,change(originals['order-service',OTHER],'enabled',False))
        for _ in range(3):
            state=configs(admin,ttl,True);same_process(baseline,state);time.sleep(1)
        print(f'PASS environment isolation: changing {OTHER} does not alter running {ACTIVE}',flush=True)
        newttl=900 if ttl!=900 else 1200
        publish('user-service',ACTIVE,change(originals['user-service',ACTIVE],'expiration-seconds',newttl))
        publish('order-service',ACTIVE,change(originals['order-service',ACTIVE],'enabled',False))
        changed=configs(admin,newttl,False);same_process(baseline,changed);show('AFTER: refreshed values',changed)
        for _ in range(4):
            result=login('buyer','BUYER_PASSWORD')
            payload=result['token'].split('.')[1]
            claims=json.loads(base64.urlsafe_b64decode(payload+'='*(-len(payload)%4)))
            check(result.get('expiresIn')==newttl and claims['exp']-claims['iat']==newttl,'New JWT lifetime did not change')
            call('GET','/api/products',token=result['token']) # gateway verifies actual signature
        print(f'PASS new signed JWT lifetime: {ttl} -> {newttl}; accepted by gateway (Token not printed)',flush=True)
        product=call('POST','/api/products',{'title':'Config-test-'+uuid.uuid4().hex[:8],'description':'Week10 repeatable configuration verification','price':25.5},admin,201)
        pid=product['id'];body={'buyerId':buyer['buyerId'],'productId':pid}
        before=call('GET','/api/orders',token=admin);check(isinstance(before,list),'Orders must be JSON array')
        error=call('POST','/api/orders',body,bt,503)
        check('disabled by configuration' in json.dumps(error),'503 was not produced by business switch')
        after=call('GET','/api/orders',token=admin);check(isinstance(after,list),'Orders must be JSON array')
        check(len(before)==len(after) and not any(o.get('productId')==pid for o in after),'Disabled order was saved')
        check(call('GET','/api/products/'+pid,token=bt)['status']=='AVAILABLE','Disabled order reserved product')
        print(f'PASS orders disabled -> HTTP 503; order count {len(before)} -> {len(after)}; product AVAILABLE',flush=True)
        publish('order-service',ACTIVE,originals['order-service',ACTIVE])
        recovered=configs(admin,newttl,True);same_process(baseline,recovered)
        order=call('POST','/api/orders',body,bt,201)
        check(order.get('buyerId')==buyer['buyerId'] and order.get('productId')==pid and order.get('status')=='PENDING_PAYMENT','Wrong created order')
        check(call('GET','/api/products/'+pid,token=bt)['status']=='RESERVED','Successful order did not reserve product')
        print('PASS orders re-enabled -> HTTP 201; product RESERVED; no restart/repackage',flush=True)
    finally:
        errors=[]
        for service,e in reversed(touched):
            try:n.put(service,e,originals[service,e])
            except Exception:errors.append(service+'-'+e)
        if errors:raise RuntimeError('RESTORE FAILED: '+', '.join(errors)+'; restore from Nacos history before normal use')
        restored=configs(admin,ttl,enabled);same_process(baseline,restored)
        for service,e in touched:check(n.get(service,e)==originals[service,e],'Restoration content mismatch')
        print('PASS original Nacos documents and service values restored',flush=True)
    print('PASS ALL: multi-service config, environment isolation, dynamic business effect, no restart',flush=True)

if __name__=='__main__':
    try:main()
    except Exception as e:print(f'FAIL {type(e).__name__}: {e}',file=sys.stderr);sys.exit(1)
