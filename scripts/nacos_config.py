"""Publish non-sensitive examples to Nacos; credentials remain local."""
import argparse
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
ENV = {}
if (ROOT / '.env').exists():
    for line in (ROOT / '.env').read_text(encoding='utf-8-sig').splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            key, value = line.split('=', 1)
            ENV[key.strip()] = value.strip().strip('"').strip("'")
ENV.update(os.environ)

class Nacos:
    def __init__(self):
        self.console = ENV.get('NACOS_CONSOLE_URL', 'http://127.0.0.1:18080').rstrip('/')
        self.auth = ENV.get('NACOS_AUTH_URL', 'http://127.0.0.1:8848').rstrip('/') + '/nacos/v3/auth/user/'
        self.token = None

    def http(self, url, values=None):
        req = Request(url, data=urlencode(values).encode() if values is not None else None,
                      headers={'accessToken': self.token} if self.token else {})
        with urlopen(req, timeout=15) as r:
            return json.load(r)

    def login(self):
        result=self.http(self.auth+'login', {'username':'nacos','password':ENV['NACOS_PASSWORD']})
        self.token=result.get('accessToken') or result.get('data',{}).get('accessToken')
        if not self.token: raise RuntimeError('Nacos login failed')

    def initialize(self):
        try:
            self.login()
        except (HTTPError, RuntimeError):
            self.http(self.auth+'admin', {'password':ENV['NACOS_PASSWORD']})
            self.login()
        print('PASS Nacos administrator login; credentials not displayed')

    @staticmethod
    def params(service, environment):
        if environment not in ('dev','test','prod'): raise ValueError('Environment must be dev/test/prod')
        if service not in ('user-service','order-service'): raise ValueError('Unexpected service')
        return {'dataId':f'{service}-{environment}.yaml', 'groupName':f'PERSONAL_CONFIG_{environment}', 'namespaceId':'public'}

    def get(self, service, environment):
        result=self.http(self.console+'/v3/console/cs/config?'+urlencode(self.params(service,environment)))
        if result.get('code') != 0: raise RuntimeError('Nacos read failed: '+str(result.get('code')))
        data=result.get('data')
        if data is None: raise RuntimeError('Nacos read failed: 30004')
        if not isinstance(data,dict) or not isinstance(data.get('content'),str): raise RuntimeError('Nacos content missing')
        return data['content']

    def put(self, service, environment, content):
        params=self.params(service,environment)
        params.update({'content':content,'type':'yaml'})
        result=self.http(self.console+'/v3/console/cs/config', params)
        if result.get('code') != 0 or result.get('data') is not True: raise RuntimeError('Nacos publication failed')
        print(f'PUBLISH {params["dataId"]} | {params["groupName"]}',flush=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--environment', choices=['dev','test','prod'],default='dev')
    parser.add_argument('--initialize',action='store_true')
    parser.add_argument('--overwrite',action='store_true',help='Explicitly replace existing configuration with examples')
    args=parser.parse_args()
    n=Nacos()
    n.initialize() if args.initialize else n.login()
    for service in ('user-service','order-service'):
        if not args.overwrite:
            try:
                n.get(service,args.environment)
                print(f'KEEP existing {service}-{args.environment}.yaml')
                continue
            except HTTPError as e:
                if e.code != 404: raise
            except RuntimeError as e:
                # Nacos v3 reports CONFIG_NOT_FOUND as code 30004.
                if str(e) not in ('Nacos read failed: 30004','Nacos read failed: 404'): raise
        content=(ROOT/'nacos-config'/args.environment/f'{service}-{args.environment}.yaml').read_text(encoding='utf-8')
        n.put(service,args.environment,content)

if __name__=='__main__':
    try: main()
    except Exception as e:
        print(f'FAIL {type(e).__name__}: {e}',file=sys.stderr);sys.exit(1)
