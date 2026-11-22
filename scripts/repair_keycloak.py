import json, os, subprocess, sys, urllib.request as u, urllib.parse as p, urllib.error as ue
u.install_opener(u.build_opener(u.ProxyHandler({})))  # ignore company proxy for localhost
KC = 'http://localhost:8080'

def call(m, path, tok=None, form=None, body=None):
    h, data = {}, None
    if tok: h['Authorization'] = 'Bearer ' + tok
    if form is not None: data = p.urlencode(form).encode()
    if body is not None: data = json.dumps(body).encode(); h['Content-Type'] = 'application/json'
    try:
        r = u.urlopen(u.Request(KC + path, data=data, headers=h, method=m)); t = r.read()
        return r.status, (json.loads(t) if t else None)
    except ue.HTTPError as e:
        return e.code, None
    except Exception as e:
        sys.exit('Cannot reach Keycloak at %s: %s' % (KC, e))

s, t = call('POST', '/realms/master/protocol/openid-connect/token', form={
    'client_id': 'admin-cli', 'grant_type': 'password',
    'username': os.environ.get('KEYCLOAK_ADMIN', 'admin'),
    'password': os.environ.get('KEYCLOAK_ADMIN_PASSWORD', 'admin-local-password')})
if not t: sys.exit('Could not sign in to Keycloak admin (HTTP %s). Check KEYCLOAK_ADMIN / KEYCLOAK_ADMIN_PASSWORD in .env' % s)
T = t['access_token']

def um(name, attr, claim, typ='String'):
    return {'name': name, 'protocol': 'openid-connect', 'protocolMapper': 'oidc-usermodel-property-mapper',
            'config': {'user.attribute': attr, 'claim.name': claim, 'jsonType.label': typ,
                       'userinfo.token.claim': 'true', 'id.token.claim': 'true', 'access.token.claim': 'true'}}

SCOPES = {
 'email': (True, [um('email', 'email', 'email'), um('email verified', 'emailVerified', 'email_verified', 'boolean')]),
 'profile': (True, [um('username', 'username', 'preferred_username'), um('given name', 'firstName', 'given_name'),
                    um('family name', 'lastName', 'family_name'),
                    {'name': 'full name', 'protocol': 'openid-connect', 'protocolMapper': 'oidc-full-name-mapper',
                     'config': {'userinfo.token.claim': 'true', 'id.token.claim': 'true', 'access.token.claim': 'true'}}]),
 'basic': (False, [{'name': 'sub', 'protocol': 'openid-connect', 'protocolMapper': 'oidc-sub-mapper',
                    'config': {'access.token.claim': 'true', 'introspection.token.claim': 'true'}}]),
 'roles': (False, [{'name': 'realm roles', 'protocol': 'openid-connect', 'protocolMapper': 'oidc-usermodel-realm-role-mapper',
                    'config': {'claim.name': 'realm_access.roles', 'jsonType.label': 'String', 'multivalued': 'true',
                               'access.token.claim': 'true', 'id.token.claim': 'false', 'introspection.token.claim': 'true',
                               'user.attribute': 'foo'}}]),
 'offline_access': (True, []),
}
def realm_scopes(): return {x['name']: x['id'] for x in (call('GET', '/admin/realms/fdiq/client-scopes', T)[1] or [])}
R = realm_scopes()
for n, (inc, mappers) in SCOPES.items():
    if n not in R:
        c, _ = call('POST', '/admin/realms/fdiq/client-scopes', T, body={
            'name': n, 'protocol': 'openid-connect',
            'attributes': {'include.in.token.scope': str(inc).lower(), 'display.on.consent.screen': str(inc).lower()},
            'protocolMappers': mappers})
        print('created scope %-15s HTTP %s' % (n, c))
R = realm_scopes()

cl = call('GET', '/admin/realms/fdiq/clients?clientId=fdiq-web', T)[1] or []
if not cl: sys.exit('Client fdiq-web not found. Did make bootstrap finish?')
cid = cl[0]['id']
D = {x['name'] for x in (call('GET', '/admin/realms/fdiq/clients/%s/default-client-scopes' % cid, T)[1] or [])}
O = {x['name'] for x in (call('GET', '/admin/realms/fdiq/clients/%s/optional-client-scopes' % cid, T)[1] or [])}
for n, kind in [('email', 'default'), ('profile', 'default'), ('basic', 'default'), ('roles', 'default'), ('offline_access', 'optional')]:
    if n in D or n in O: continue
    c, _ = call('PUT', '/admin/realms/fdiq/clients/%s/%s-client-scopes/%s' % (cid, kind, R[n]), T)
    print('attached %-15s as %-8s HTTP %s' % (n, kind, c))

aud = os.environ.get('KEYCLOAK_AUDIENCE', 'fdiq-api')
ms = call('GET', '/admin/realms/fdiq/clients/%s/protocol-mappers/models' % cid, T)[1] or []
if not any(m['name'] == 'fdiq-api-audience' for m in ms):
    c, _ = call('POST', '/admin/realms/fdiq/clients/%s/protocol-mappers/models' % cid, T, body={
        'name': 'fdiq-api-audience', 'protocol': 'openid-connect', 'protocolMapper': 'oidc-audience-mapper',
        'config': {'included.custom.audience': aud, 'access.token.claim': 'true', 'id.token.claim': 'false', 'introspection.token.claim': 'true'}})
    print('added audience mapper (%s) HTTP %s' % (aud, c))

bad = False
for s in ['openid', 'email', 'profile', 'offline_access']:
    url = KC + '/realms/fdiq/protocol/openid-connect/auth?client_id=fdiq-web&response_type=code&redirect_uri=http://localhost:3000/api/auth/callback/keycloak&scope=' + s
    out = subprocess.run(['curl', '-s', '-D', '-', '-o', '/dev/null', url], capture_output=True, text=True).stdout
    loc = [l for l in out.splitlines() if l.lower().startswith('location')]
    ok = not (loc and 'error=' in loc[0])
    bad = bad or not ok
    print('scope %-15s %s' % (s, 'accepted' if ok else 'STILL REJECTED'))
print('\nALL GOOD. Open http://localhost:3000 in a NEW private window and sign in.' if not bad else '\nSomething is still rejected. Paste this output here.')