#!/usr/bin/env python3
"""faire_catalogue.py : range les zips publiés dans un catalogue que le jeu sait lire.
Pose ici, dans « mods », ce que « Préparer pour publier » a écrit (le .zip, son .json, sa vignette), lance ce script,
puis mets tout le dossier sur n'importe quel hébergement https. L'adresse à donner dans le jeu est celle de catalogue.json."""
import hashlib,json,os,sys
D=os.path.dirname(os.path.abspath(__file__));M=os.path.join(D,'mods');L=[]
for f in sorted(os.listdir(M)):
    if not f.endswith('.json'):continue
    o=json.load(open(os.path.join(M,f),encoding='utf-8'));z=os.path.join(M,o.get('fichier',''))
    if not os.path.isfile(z):print('zip absent :',f);continue
    h=hashlib.sha256(open(z,'rb').read()).hexdigest()
    if h!=o.get('sha256'):print('le zip a changé depuis sa fiche :',f);continue
    o['fichier']='mods/'+o['fichier'];o['octets']=os.path.getsize(z)
    if o.get('vignette'):o['vignette']='mods/'+o['vignette']
    L.append(o)
json.dump({'format':1,'mods':L},open(os.path.join(D,'catalogue.json'),'w',encoding='utf-8'),ensure_ascii=False,indent=1);print(len(L),'mods')
