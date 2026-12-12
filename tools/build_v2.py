#!/usr/bin/env python3
"""Build the v2 dashboard: data + model code are taken from index.html (single source of truth),
events from data/events.json, UI from tools/v2_template.html.  Usage: build_v2.py <out.html>"""
import sys, json, os
root=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src=open(os.path.join(root,'index.html'),encoding='utf8').read()
def cut(a,b):
    i=src.index(a); j=src.index(b,i); return src[i:j]
parts=[cut('/* ---------- Données de départ','let user ='),
       cut('const $ = s =>','/* ---------- Rendu'),
       cut('const DAYS =','function vsWeek'),
       cut('function rankPlan(w){','function renderRank(){'),
       cut('function r3Text(w){','function copyText('),
       cut('function rankText(w){','function applyRank(')]
tpl=open(os.path.join(root,'tools','v2_template.html'),encoding='utf8').read()
ev=json.load(open(os.path.join(root,'data','events.json'),encoding='utf8'))
out=tpl.replace('/*DATA*/','\n'.join(parts[:1]),1).replace('/*MODEL*/','\n'.join(parts[1:]),1)
out=out.replace('/*EVENTS*/[]',json.dumps(ev,ensure_ascii=False,separators=(',',':')).replace('</','<\\/'),1)
import re
sys.path.insert(0,os.path.join(root,'tools')); import dbdocs
EMB=dbdocs.load(root)
for name in ("RAW","BASE_RANKLOG","VS_ADJ","VS_BASE","EXTRA_SNAPS","BASE_IGNORED","EVENTS"):
    k=out.count("const %s = "%name); assert k==1,(name,k)
    i,j=dbdocs.span(out,name)
    out=out[:i]+"(D.%s!==undefined?D.%s:EMB.%s)"%(name,name,name)+out[j+1:]
emb=json.dumps(EMB,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
out=out.replace('/*HASH*/',dbdocs.data_hash(EMB),1).replace('const EMB = {};','const EMB = '+emb+';',1)
open(sys.argv[1],'w',encoding='utf8').write(out); print('ok',len(out))
