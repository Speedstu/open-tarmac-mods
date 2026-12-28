#!/usr/bin/env python3
"""mod.py : tout ce que le depot sait faire d'un mod propose. Un zip recu n'est jamais cru : il est lu en memoire, jamais ouvert sur le disque, et rien de ce qu'il contient n'est lance.
  verifie   une proposition (issue) vient d'arriver ou de changer : controle le zip et ecrit le compte rendu
  accepte   le proprietaire a pose l'etiquette « accepte » : range le mod et refait le catalogue
  retire ID enleve un mod du catalogue
  controle  relit tous les mods du dossier (pull request)
  zip F     essai a la main sur un fichier"""
import hashlib,io,json,os,re,subprocess,sys,time,urllib.request,zipfile
from datetime import datetime,timezone
from pathlib import Path
R=Path(__file__).resolve().parent.parent;M=R/'mods'
MAX=100<<20;PLEIN=800<<20
EXT={'json','glb','png','jpg','jpeg','bmp','bank','cube','ini','txt','md','gpx','lua','wav','csv'}
TYPES={'moto':['moto.json'],'carte':['carte.json'],'look':['look.json'],'tenue':['look.json'],'filtre':[],'script':['script.lua'],'son':['son.json']}
ID=re.compile(r'[a-z0-9][a-z0-9_-]{1,31}');LIEN=re.compile(r'https://github\.com/user-attachments/files/\d+/[A-Za-z0-9._%-]+\.zip')
NON={'CON','PRN','AUX','NUL','CLOCK$',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}
OUI,DEMANDE='accepté','proposition'
class Refus(Exception):pass
def tx(o,k,n,d=''):
    v=o.get(k);v=v if isinstance(v,str) else d
    return ''.join(c if c.isprintable() else ' ' for c in v).strip()[:n]
def sain(n):
    if not n or len(n)>180 or n.startswith('/'):return False
    P=n.split('/')
    return len(P)<=6 and all(p and p[0] not in '. ' and p[-1] not in '. ' and not re.search(r'[\\:*?"<>|\x00-\x1f\x7f]',p) and p.split('.')[0].upper() not in NON for p in P)
def lire(b):
    """Controle un zip (octets). Rend (fiche, vignette ou None, liste des fichiers, remarques) ou leve Refus."""
    if len(b)>MAX:raise Refus('le zip dépasse 100 Mo / the zip is over 100 MB')
    try:Z=zipfile.ZipFile(io.BytesIO(b));L=[i for i in Z.infolist() if not i.is_dir()]
    except Exception:raise Refus('ce fichier n’est pas un zip lisible / not a readable zip')
    if not 1<=len(L)<=3000:raise Refus('zip vide, ou plus de 3000 fichiers / empty zip or over 3000 files')
    vus=set();T=0
    for i in L:
        if not sain(i.filename) or (i.external_attr>>16)&0o170000==0o120000:raise Refus('nom de fichier refusé / file name refused : '+ascii(i.filename)[:80])
        if i.filename.lower() in vus:raise Refus('deux fichiers portent le même nom / duplicate file name')
        vus.add(i.filename.lower())
        if i.flag_bits&1 or i.compress_type not in(0,8):raise Refus('zip protégé ou compression inconnue / locked zip or unknown compression')
        T+=i.file_size
        if i.file_size>300<<20 or T>PLEIN or (i.file_size>1<<20 and i.file_size>max(1,i.compress_size)*400):raise Refus('le zip est trop gros une fois ouvert / too large once unpacked')
        if i.filename.rsplit('.',1)[-1].lower() not in EXT:raise Refus('type de fichier interdit / file type not allowed : '+ascii(i.filename)[:80])
    def prends(i,n):
        try:
            with Z.open(i) as f:d=f.read(n+1)
        except Exception:raise Refus('zip abîmé / damaged zip')
        if len(d)>n:raise Refus('fichier trop gros / file too large : '+i.filename)
        return d
    F=sorted((i for i in L if i.filename.split('/')[-1]=='mod.json'),key=lambda i:len(i.filename))
    if not F:raise Refus('il n’y a pas de mod.json : prépare le zip dans le jeu / no mod.json: prepare the zip in the game')
    base=F[0].filename[:-8];C={i.filename[len(base):]:i for i in L if i.filename.startswith(base)}
    if len(C)!=len(L):raise Refus('des fichiers sont en dehors du dossier du mod / files outside the mod folder')
    def js(n):
        try:o=json.loads(prends(C[n],4_000_000).decode('utf-8-sig'))
        except (ValueError,RecursionError):raise Refus(n+' ne se lit pas / cannot be read')
        if not isinstance(o,dict):raise Refus(n+' ne se lit pas / cannot be read')
        return o
    o=js('mod.json');m={'format':1,'id':tx(o,'id',99).lower(),'nom':tx(o,'nom',48),'auteur':tx(o,'auteur',32),'version':tx(o,'version',12,'1.0') or '1.0','type':tx(o,'type',12).lower(),'description':tx(o,'description',600),'site':tx(o,'site',200)}
    if not ID.fullmatch(m['id']) or not m['nom']:raise Refus('mod.json incomplet : identifiant ou nom / id or name missing')
    if m['type'] not in TYPES:raise Refus('type de mod inconnu / unknown mod type')
    if m['site'] and not m['site'].startswith('https://'):m['site']=''
    for n in TYPES[m['type']]:
        if n not in C:raise Refus(f'il manque {n} / {n} is missing')
        if n.endswith('.json'):js(n)
    rem=[];v=None
    for n,i in C.items():
        e=n.rsplit('.',1)[-1].lower();d=b''
        if e in('jpg','jpeg','png','glb','wav'):
            with Z.open(i) as f:d=f.read(12)
            if not {'png':d[:8]==b'\x89PNG\r\n\x1a\n','glb':d[:4]==b'glTF','wav':d[:4]==b'RIFF'}.get(e,d[:3]==b'\xff\xd8\xff'):raise Refus('le contenu ne correspond pas à son nom / content does not match its name : '+n)
        if e=='lua':rem.append('contient un script Lua / has a Lua script : `'+n.replace('`','')+'`')
    for a in('apercu.jpg','apercu.png'):
        if a in C:v=(a[-4:],prends(C[a],8<<20));break
    if Z.testzip():raise Refus('zip abîmé / damaged zip')
    if not v:rem.append('pas d’image apercu.jpg / no apercu.jpg picture')
    if not m['auteur']:rem.append('pas de nom d’auteur / no author name')
    return m,v,[(n,i.file_size) for n,i in sorted(C.items())],rem
def fiches():
    for f in sorted(M.glob('*.json')):
        try:o=json.loads(f.read_text(encoding='utf-8'))
        except ValueError:continue
        yield f,o
def place(m,qui):
    """Un identifiant deja pris ne se remplace que par son auteur, ou par le proprietaire du depot."""
    for f,o in fiches():
        if o.get('id')==m['id']:
            if qui.lower() not in(str(o.get('propose_par','')).lower(),os.environ.get('PROPRIO','').lower()):raise Refus(f"l’identifiant « {m['id']} » appartient déjà à un autre mod : change-le dans mod.json / this id belongs to another mod: change it in mod.json")
            return o
    return None
def oter(i):
    n=0
    for f,o in list(fiches()):
        if o.get('id')==i:
            for x in(o.get('fichier'),o.get('vignette'),f.name):
                if isinstance(x,str) and x and '/' not in x and (M/x).is_file():(M/x).unlink()
            n+=1
    return n
def ranger(m,v,b,qui):
    M.mkdir(exist_ok=True);oter(m['id']);n=m['id']+'-'+(re.sub(r'[^A-Za-z0-9.]+','_',m['version']).strip('._') or '1')
    o={**m,'fichier':n+'.zip','octets':len(b),'sha256':hashlib.sha256(b).hexdigest(),'date':datetime.now(timezone.utc).strftime('%Y-%m-%d'),'propose_par':qui}
    if v:o['vignette']=n+v[0];(M/(n+v[0])).write_bytes(v[1])
    (M/(n+'.zip')).write_bytes(b);(M/(n+'.json')).write_text(json.dumps(o,ensure_ascii=False,indent=1)+'\n',encoding='utf-8');return n
# ---- GitHub
def api(m,u,d=None):
    q=urllib.request.Request('https://api.github.com/repos/'+os.environ['DEPOT']+u,method=m,data=None if d is None else json.dumps(d).encode(),headers={'Authorization':'Bearer '+os.environ['JETON'],'Accept':'application/vnd.github+json','User-Agent':'open-tarmac-mods'})
    with urllib.request.urlopen(q,timeout=30) as r:s=r.read()
    return json.loads(s) if s else None
def prendre(corps):
    L=sorted(set(LIEN.findall(corps or '')))
    if len(L)!=1:raise Refus('il faut un seul zip, glissé dans le formulaire / exactly one zip must be dropped in the form' if L else 'aucun zip trouvé : glisse-le dans le formulaire et attends la fin de l’envoi / no zip found: drop it in the form and wait for the upload')
    try:
        with urllib.request.urlopen(urllib.request.Request(L[0],headers={'User-Agent':'open-tarmac-mods'}),timeout=60) as r:b=r.read(MAX+1)
    except OSError:raise Refus('le zip n’a pas pu être téléchargé / the zip could not be downloaded')
    return b
def bloc(s):return '```text\n'+s.replace('`',"'").replace('<!--','<! --')+'\n```'
MARQUE=re.compile(r'\n<!-- mod ([0-9a-f]{64}|refus) -->\s*\Z')      # seulement la derniere ligne : un nom de mod pourrait en imiter une plus haut
def rapports(n):
    o=[]
    for p in range(1,20):
        L=api('GET',f'/issues/{n}/comments?per_page=100&page={p}');o+=[(c,MARQUE.search(c['body']).group(1)) for c in L if c['user']['login']=='github-actions[bot]' and MARQUE.search(c['body'])]
        if len(L)<100:break
    return o
def dire(n,s):api('POST',f'/issues/{n}/comments',{'body':s})
def verifie(n):
    I=api('GET',f'/issues/{n}')
    if I['state']!='open':return
    A=rapports(n);qui=I['user']['login'];sha='refus'
    try:
        b=prendre(I['body']);sha=hashlib.sha256(b).hexdigest()
        if A and A[-1][1]==sha:return
        m,v,L,rem=lire(b);ex=place(m,qui)
        t=[f"nom / name      {m['nom']}",f"auteur / author {m['auteur'] or '?'}",f"type            {m['type']}",f"version         {m['version']}"+(f"   (en ligne / online : {ex.get('version')})" if ex else ''),f"id              {m['id']}",f"poids / size    {len(b)/1e6:.1f} Mo",'',m['description']]
        s=f"### {'Mise à jour' if ex else 'Nouveau mod'} : contrôle réussi / checks passed ✅\n\n"+bloc('\n'.join(t))+'\n'+''.join(f'- {r}\n' for r in rem[:12])
        s+=f'\n<details><summary>{len(L)} fichiers / files</summary>\n\n'+bloc('\n'.join(f'{o:>12,}  {x}' for x,o in L[:200]))+'\n</details>\n'
        s+=f"\nLe mod attend maintenant l’accord de @{os.environ['PROPRIO']} (étiquette « {OUI} »). / Now waiting for approval."
    except Refus as e:
        s=f"### Pas encore bon / Not yet ❌\n\n{bloc(str(e))}\nCorrige, puis modifie ta proposition (« Edit ») : le contrôle recommence tout seul. / Fix it, then edit your submission: the check runs again."
        if A and A[-1][1]=='refus' and A[-1][0]['body'].startswith(s):return
        sha='refus'
    dire(n,s+f'\n\n<!-- mod {sha} -->')
def accepte(n):
    I=api('GET',f'/issues/{n}')
    try:
        if I['state']!='open':raise Refus('cette proposition est fermée / this submission is closed')
        b=prendre(I['body']);A=rapports(n);sha=hashlib.sha256(b).hexdigest()
        # on ne publie que le zip qui a ete controle et que le proprietaire a pu voir
        if not A or A[-1][1]!=sha:raise Refus('le zip a changé depuis le dernier contrôle : attends le nouveau compte rendu, puis remets l’étiquette / the zip changed since the last check')
        t=datetime.fromisoformat(A[-1][0]['created_at'].replace('Z','+00:00')).timestamp()
        if len({x for _,x in A})>1 and time.time()-t<120:raise Refus('le zip vient d’être remplacé : relis le nouveau compte rendu, puis remets l’étiquette dans deux minutes / the zip was just replaced')
        m,v,_,_=lire(b);place(m,I['user']['login']);nom=ranger(m,v,b,I['user']['login']);catalogue()
        envoyer(f'Mod {nom} (proposition {n})')
    except Refus as e:
        dire(n,f'### Pas publié / Not published ❌\n\n{bloc(str(e))}')
        try:api('DELETE',f'/issues/{n}/labels/'+urllib.request.quote(OUI))
        except OSError:pass
        return
    dire(n,'### En ligne / Online 🏁\n\nLe mod est dans le catalogue du jeu (Mods, Catalogue, Actualiser). Il peut mettre quelques minutes à apparaître. / The mod is now in the game’s catalogue; it can take a few minutes to show up.');api('PATCH',f'/issues/{n}',{'state':'closed','state_reason':'completed'})
def catalogue():subprocess.run([sys.executable,'-I',str(R/'faire_catalogue.py')],check=True,cwd=R)
def envoyer(msg):
    g=lambda *a,**k:subprocess.run(['git','-C',str(R),*a],check=k.get('c',True))
    g('add','-A','mods','catalogue.json')
    if g('diff','--cached','--quiet',c=False).returncode==0:print('rien de neuf');return
    g('-c','user.name=github-actions[bot]','-c','user.email=41898282+github-actions[bot]@users.noreply.github.com','commit','-q','-m',msg);g('push','-q','origin','HEAD:main')
def main():
    a=sys.argv[1:]or['']
    if a[0]=='verifie':verifie(int(os.environ['NUMERO']))
    elif a[0]=='accepte':accepte(int(os.environ['NUMERO']))
    elif a[0]=='retire':
        i=os.environ.get('MOD','').strip().lower()
        if not ID.fullmatch(i) or not oter(i):sys.exit('aucun mod ne porte cet identifiant')
        catalogue();envoyer('Mod retiré : '+i)
    elif a[0]=='catalogue':catalogue();envoyer('Catalogue refait')
    elif a[0]=='controle':
        ko=0
        for f,o in fiches():
            try:
                z=str(o.get('fichier',''))
                if '/' in z or not (M/z).is_file():raise Refus('zip absent')
                if (M/z).stat().st_size>MAX:raise Refus('trop lourd')
                b=(M/z).read_bytes()
                if hashlib.sha256(b).hexdigest()!=o.get('sha256'):raise Refus('l’empreinte sha256 ne correspond pas')
                m,_,_,r=lire(b)
                if any(m[k]!=o.get(k) for k in('id','type','version')):raise Refus('la fiche et le zip ne disent pas la même chose')
                print('bon  ',f.name,'|',' ; '.join(r))
            except Refus as e:ko+=1;print('REFUS',f.name,'|',e)
        sys.exit(1 if ko else 0)
    elif a[0]=='zip':
        try:m,v,L,r=lire(Path(a[1]).read_bytes());print('bon',m['id'],m['type'],m['version'],len(L),'fichiers','avec image' if v else 'sans image',r)
        except Refus as e:print('REFUS',e);sys.exit(1)
    else:sys.exit(__doc__)
if __name__=='__main__':main()
