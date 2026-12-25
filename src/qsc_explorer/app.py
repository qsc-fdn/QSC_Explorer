# coding=utf-8
# Distributed under the MIT software license, see the accompanying
# file LICENSE or http://www.opensource.org/licenses/mit-license.php.
"""Read-only explorer-style HTML dashboard for QSC node testing."""
import argparse
import base64
import html
import hmac
import json
import grpc
import os
import socket
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote, urlencode
from datetime import datetime, timezone
from pathlib import Path

import yaml

from flask import Flask, Response, jsonify, redirect, request
from waitress import serve

from qsc.core import chainid
from qsc.core.txs.Transaction import Transaction
from qsc.core.txs.StakeTransaction import StakeTransaction
from qsc.core.txs.UnstakeTransaction import UnstakeTransaction
from qsc.core.txs.WithdrawStakeTransaction import WithdrawStakeTransaction
from qsc.crypto.address import address_from_pk as stateless_address_from_pk, \
    address_from_string, address_to_string
from qsc.core.state_commitment import account_primary_from_value
from qsc.core.MultiSigAddressState import MultiSigAddressState
from qsc.core.validator_registry import (entry_is_active, registry_address_at,
                                         registry_from_value)
from qsc.core import pos
from qsc_explorer import i18n
from qsc.generated import qsc_pb2, qsc_pb2_grpc

LOGO_SVG = (
    '<svg viewBox="0 0 64 64" fill="none" aria-hidden="true">'
    '<defs>'
    '<linearGradient id="qsc-logo-shield" x1="12" y1="6" x2="52" y2="58" '
    'gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#F7D98B"/>'
    '<stop offset=".45" stop-color="#E3B24A"/><stop offset="1" stop-color="#A9771F"/>'
    '</linearGradient>'
    '<linearGradient id="qsc-logo-shield-inner" x1="20" y1="12" x2="44" y2="52" '
    'gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#FFF1C6"/>'
    '<stop offset="1" stop-color="#D6A73C"/></linearGradient>'
    '<linearGradient id="qsc-logo-atom" x1="18" y1="20" x2="46" y2="44" '
    'gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#5BE8C6"/>'
    '<stop offset="1" stop-color="#1E9E82"/></linearGradient></defs>'
    '<path d="M32 2.5 59 11v18.4C59 45.6 47.1 56.9 32 61.5 16.9 56.9 5 45.6 5 29.4V11L32 '
    '2.5Z" fill="url(#qsc-logo-shield)" stroke="#7A5514" stroke-width="1.2" '
    'stroke-linejoin="round"/>'
    '<path d="M32 6.4 55 14v15.3c0 13.9-10.2 23.9-23 28.1C19.2 53.2 9 43.2 9 29.3V14l23-7.6Z" '
    'fill="url(#qsc-logo-shield-inner)" opacity=".85"/>'
    '<g stroke="url(#qsc-logo-atom)" stroke-width="2.1">'
    '<ellipse cx="32" cy="32" rx="14.5" ry="5.7"/>'
    '<ellipse cx="32" cy="32" rx="14.5" ry="5.7" transform="rotate(60 32 32)"/>'
    '<ellipse cx="32" cy="32" rx="14.5" ry="5.7" transform="rotate(120 32 32)"/></g>'
    '<circle cx="32" cy="32" r="3.4" fill="#1E9E82"/>'
    '<circle cx="32" cy="32" r="1.5" fill="#DFFBF2"/></svg>'
)

STYLE = """:root{
  --bg:#0a0f1c;--bg-soft:#0d1524;--sidebar:#0b1220;--panel:#101a2c;--panel-2:#0d1626;
  --border:#1d2a40;--border-strong:#2a3d5c;--text:#e8eef9;--muted:#8fa1bd;
  --accent:#4c8dff;--accent-2:#7db0ff;--success:#2fbf71;--danger:#ff6b7a;--warning:#f7b955;
  --shadow:0 18px 50px rgba(0,0,0,.35);--radius:16px;--radius-sm:10px;
  --font:ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,Inter,sans-serif;
  --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace;
  color-scheme:dark;
}
html[data-theme="light"]{
  --bg:#f3f6fb;--bg-soft:#eef3fa;--sidebar:#ffffff;--panel:#ffffff;--panel-2:#f7fafc;
  --border:#e1e8f2;--border-strong:#cbd7e8;--text:#0f1a2b;--muted:#5b6b84;
  --accent:#2563eb;--accent-2:#1d4ed8;--success:#14814a;--danger:#d92d45;--warning:#b7791f;
  --shadow:0 16px 40px rgba(15,35,60,.10);color-scheme:light;
}
*{box-sizing:border-box}
html,body{margin:0;min-height:100%}
body{
  background:
    radial-gradient(1100px 560px at 10% -12%,rgba(76,141,255,.12),transparent 60%),
    radial-gradient(900px 480px at 102% -4%,rgba(124,58,237,.10),transparent 55%),
    var(--bg);
  color:var(--text);font-family:var(--font);font-size:14px;line-height:1.55;
  -webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility;
}
a{color:var(--accent);text-decoration:none}
a:hover{color:var(--accent-2)}
h1,h2,h3{margin:0;line-height:1.25;letter-spacing:-.2px}
.app{display:grid;grid-template-columns:248px minmax(0,1fr);min-height:100vh}
.sidebar{
  position:sticky;top:0;height:100vh;display:flex;flex-direction:column;gap:22px;
  padding:22px 16px;background:linear-gradient(180deg,var(--sidebar),var(--panel-2));
  border-right:1px solid var(--border);
}
.brand{display:flex;align-items:center;gap:11px;padding:4px 6px;color:var(--text)}
.brand:hover{color:var(--text)}
.logo{width:40px;height:40px;flex:none;display:grid;place-items:center}
.logo svg{width:100%;height:100%;filter:drop-shadow(0 6px 14px rgba(232,189,99,.25))}
.brand-text{display:flex;flex-direction:column;line-height:1.1}
.brand-text strong{font-size:15px;letter-spacing:.4px}
.brand-text small{color:var(--muted);font-size:10.5px;letter-spacing:.14em;text-transform:uppercase;margin-top:3px}
.nav{display:flex;flex-direction:column;gap:4px}
.nav-link{
  display:flex;align-items:center;gap:10px;padding:10px 12px;border-radius:10px;
  color:var(--muted);font-weight:600;font-size:13px;border:1px solid transparent;
}
.nav-link svg{flex:none;opacity:.85}
.nav-link:hover{color:var(--text);background:rgba(255,255,255,.04)}
.nav-link.active{
  color:var(--text);
  background:linear-gradient(90deg,rgba(76,141,255,.18),rgba(76,141,255,.04));
  border-color:rgba(76,141,255,.25);
}
.nav-link.active svg{opacity:1;color:var(--accent)}
.sidebar-foot{margin-top:auto;display:flex;flex-direction:column;gap:9px;padding:4px 6px}
.sidebar-foot small{color:var(--muted);font-size:10.5px}
.pill{
  display:inline-flex;align-items:center;gap:7px;padding:6px 10px;border:1px solid var(--border);
  border-radius:999px;background:rgba(255,255,255,.03);color:var(--muted);font-size:11px;font-weight:600;
}
.dot,.live-dot{width:7px;height:7px;border-radius:50%;background:var(--success);box-shadow:0 0 0 4px rgba(47,191,113,.12)}
.dot.bad{background:var(--danger);box-shadow:0 0 0 4px rgba(255,107,122,.12)}
.main{min-width:0;display:flex;flex-direction:column}
.topbar{
  position:sticky;top:0;z-index:5;display:flex;align-items:center;justify-content:space-between;
  gap:18px;padding:16px 28px;border-bottom:1px solid var(--border);
  background:rgba(10,15,28,.62);backdrop-filter:blur(10px);
}
html[data-theme="light"] .topbar{background:rgba(255,255,255,.78)}
.page-title .eyebrow,.eyebrow{
  color:var(--muted);font-size:10.5px;font-weight:700;text-transform:uppercase;letter-spacing:.14em;
}
.page-title h1{font-size:20px;margin-top:3px}
.tools{display:flex;align-items:center;justify-content:flex-end;gap:10px;flex-wrap:wrap}
.search{
  display:flex;align-items:center;gap:8px;min-width:240px;padding:8px 11px;
  border:1px solid var(--border);border-radius:var(--radius-sm);background:var(--panel);
}
.search svg{color:var(--muted);flex:none}
.search input{width:100%;border:0;outline:0;background:transparent;color:var(--text);font:inherit;font-size:13px}
.search input::placeholder{color:var(--muted)}
.refresh-badge{
  display:inline-flex;align-items:center;gap:7px;padding:7px 10px;border:1px solid var(--border);
  border-radius:999px;background:var(--panel);color:var(--muted);font-size:11px;font-weight:600;
}
.icon-btn{
  display:grid;place-items:center;width:36px;height:36px;border:1px solid var(--border);
  border-radius:var(--radius-sm);background:var(--panel);color:var(--muted);cursor:pointer;
}
.icon-btn:hover{color:var(--text);border-color:var(--border-strong)}
.lang-switch{width:auto;padding:0 10px;font-size:12px;font-weight:600;text-decoration:none}
.icon-sun,.icon-moon{width:18px;height:18px}
.icon-moon{display:none}
html[data-theme="light"] .icon-sun{display:none}
html[data-theme="light"] .icon-moon{display:block}
.content{width:100%;max-width:1440px;margin:0 auto;padding:26px 28px 36px;flex:1}
.content>h2:first-child{display:none}
.content h2{font-size:16px;margin:24px 0 6px}
.content h3{font-size:12px;margin:18px 0 6px;color:var(--muted);text-transform:uppercase;letter-spacing:.08em}
.footer{
  display:flex;justify-content:space-between;gap:18px;padding:15px 28px;border-top:1px solid var(--border);
  color:var(--muted);font-size:11px;
}
.eyebrow{margin-bottom:6px}
.hero{display:grid;grid-template-columns:minmax(0,1.65fr) minmax(280px,1fr);gap:16px;margin:6px 0 20px}
.hero-card,.panel,.metric,.chart{
  background:linear-gradient(180deg,var(--panel),var(--panel-2));
  border:1px solid var(--border);border-radius:var(--radius);box-shadow:var(--shadow);
}
.hero-card{padding:22px 24px;display:flex;align-items:center;justify-content:space-between;gap:18px}
.hero h2{font-size:24px}
.sub{margin:7px 0 0;color:var(--muted);font-size:12.5px;word-break:break-word}
.state{
  font-size:11.5px;font-weight:700;padding:7px 12px;border-radius:999px;white-space:nowrap;
  color:var(--success);border:1px solid rgba(47,191,113,.35);background:rgba(47,191,113,.10);
}
.state.bad{color:var(--danger);border-color:rgba(255,107,122,.35);background:rgba(255,107,122,.10)}
.mini{padding:18px 20px}
.mini .row{display:flex;justify-content:space-between;gap:12px;padding:9px 0;border-bottom:1px solid var(--border);font-size:12.5px}
.mini .row:last-child{border-bottom:0}
.mini .row span:first-child{color:var(--muted)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(188px,1fr));gap:13px;margin:16px 0}
.metric{padding:16px 17px;position:relative;overflow:hidden}
.metric:after{
  content:"";position:absolute;inset:auto -20% -60% auto;width:120px;height:120px;border-radius:50%;
  background:radial-gradient(circle,rgba(76,141,255,.12),transparent 65%);pointer-events:none;
}
.metric .label{color:var(--muted);font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.1em}
.metric .value{font-size:22px;font-weight:750;margin-top:6px;letter-spacing:-.4px;overflow-wrap:anywhere}
.metric .hint{color:var(--muted);font-size:11px;margin-top:3px}
.charts{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:16px}
.chart{padding:16px 18px}
.chart-head{display:flex;align-items:baseline;justify-content:space-between;gap:10px}
.chart h2{font-size:10.5px;text-transform:uppercase;letter-spacing:.1em;color:var(--muted);font-weight:700;margin:0}
.chart strong{font-size:13px}
.chart svg{
  width:100%;height:120px;display:block;margin-top:10px;border-radius:8px;
  background:linear-gradient(var(--border) 1px,transparent 1px);background-size:100% 28px;
}
table{
  width:100%;border-collapse:separate;border-spacing:0;margin-top:16px;font-size:12.5px;
  background:var(--panel);border:1px solid var(--border);border-radius:14px;overflow:hidden;
  box-shadow:var(--shadow);
}
th,td{padding:11px 14px;border-bottom:1px solid var(--border);text-align:left;vertical-align:top}
th{
  color:var(--muted);font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.09em;
  background:var(--panel-2);
}
tr:last-child td{border-bottom:0}
table tr:not(:first-child):hover td{background:rgba(76,141,255,.05)}
td:first-child{color:var(--text)}
td a{font-weight:600}
.hash{font-family:var(--mono);font-size:11px!important;font-weight:500!important;color:var(--muted);word-break:break-all;line-height:1.45}
.banner{
  border:1px solid rgba(255,107,122,.35);background:rgba(255,107,122,.08);color:var(--danger);
  padding:12px 14px;border-radius:12px;margin:14px 0;font-size:12.5px;
}
.muted{color:var(--muted)}
.empty{padding:22px;color:var(--muted);font-size:12.5px}
form.lookup{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin:14px 0}
form.lookup input,form.lookup select,input[type="file"]{
  background:var(--panel);border:1px solid var(--border);color:var(--text);
  border-radius:var(--radius-sm);padding:10px 12px;font:inherit;font-size:13px;min-width:170px;
}
form.lookup input:focus,form.lookup select:focus{
  outline:0;border-color:var(--accent);box-shadow:0 0 0 3px rgba(76,141,255,.15);
}
form.lookup button,.btn{
  background:linear-gradient(180deg,var(--accent),#2f6fe0);color:#fff;border:0;
  border-radius:var(--radius-sm);padding:10px 16px;font:inherit;font-weight:700;cursor:pointer;
}
html[data-theme="light"] form.lookup button,html[data-theme="light"] .btn{background:linear-gradient(180deg,#2563eb,#1d4ed8)}
form.lookup button:hover,.btn:hover{filter:brightness(1.06)}
input[type="file"]{padding:8px 10px;cursor:pointer;max-width:100%}
@media(max-width:1100px){.hero{grid-template-columns:1fr}.charts{grid-template-columns:1fr}}
@media(max-width:900px){
  .app{grid-template-columns:1fr}
  .sidebar{
    position:static;height:auto;flex-direction:row;align-items:center;gap:14px;
    padding:12px 16px;border-right:0;border-bottom:1px solid var(--border);overflow-x:auto;
  }
  .brand{padding:0}
  .brand-text small{display:none}
  .nav{flex-direction:row;gap:4px}
  .nav-link{white-space:nowrap;padding:8px 10px;font-size:12px}
  .sidebar-foot{margin:0 0 0 auto;flex-direction:row;align-items:center;padding:0}
  .sidebar-foot small{display:none}
  .topbar{position:static;padding:14px 16px;flex-wrap:wrap}
  .content{padding:18px 16px 28px}
  .footer{padding:13px 16px}
}
@media(max-width:640px){
  .grid{grid-template-columns:repeat(2,minmax(0,1fr))}
  .metric .value{font-size:18px}
  .page-title h1{font-size:18px}
  .tools{width:100%}
  .search{flex:1;min-width:0}
  .hero-card{padding:18px}
  .hero h2{font-size:20px}
  form.lookup input,form.lookup select{min-width:0;flex:1 1 100%}
  form.lookup button{width:100%}
  th,td{padding:9px 10px}
}

.wallet-tabs{display:flex;flex-wrap:wrap;gap:2px;border-bottom:1px solid var(--border);margin:0 0 16px;overflow-x:auto}
.wallet-tab{
  appearance:none;border:0;background:transparent;color:var(--muted);padding:10px 14px;
  font:inherit;font-weight:700;font-size:13px;cursor:pointer;border-bottom:2px solid transparent;
  margin-bottom:-1px;white-space:nowrap;
}
.wallet-tab:hover{color:var(--text)}
.wallet-tab.active{color:var(--text);border-bottom-color:var(--accent)}
.wallet-panes{min-width:0}
.wallet-pane{display:none}
.wallet-pane.active{display:block}
.card{
  background:linear-gradient(180deg,var(--panel),var(--panel-2));border:1px solid var(--border);
  border-radius:var(--radius);box-shadow:var(--shadow);padding:20px 22px;
}
.section-head{margin-bottom:14px}
.section-head h2{font-size:16px;margin:0}
.section-head p{margin:4px 0 0;color:var(--muted);font-size:12px}
.wallet-pane form.lookup.form-grid{
  display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin:0;
}
.field{display:flex;flex-direction:column;gap:6px;min-width:0}
.field.full{grid-column:1/-1}
.field label{
  color:var(--muted);font-size:10.5px;font-weight:700;text-transform:uppercase;letter-spacing:.08em;
}
.field input,.field select{width:100%;min-width:0}
.wallet-pane form.lookup.form-grid button{grid-column:1/-1;width:100%}
.file-drop{
  display:flex;align-items:center;justify-content:center;gap:9px;min-height:56px;padding:14px;
  border:1.5px dashed var(--border-strong);border-radius:12px;background:var(--panel-2);
  color:var(--muted);cursor:pointer;font-size:12px;font-weight:600;text-align:center;
}
.file-drop:hover{border-color:var(--accent);color:var(--text)}
.file-drop input{position:absolute;width:1px;height:1px;opacity:0;pointer-events:none}
.card table{margin-top:14px;box-shadow:none}
.card .banner{margin-bottom:0}
#wallet-import-result h2{
  font-size:11px;text-transform:uppercase;letter-spacing:.09em;color:var(--muted);margin:16px 0 4px;
}

.or-divider{
  display:flex;align-items:center;gap:10px;margin:16px 0 12px;color:var(--muted);
  font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.12em;
}
.or-divider:before,.or-divider:after{content:"";height:1px;background:var(--border);flex:1}
textarea{
  width:100%;min-height:72px;resize:vertical;background:var(--panel);border:1px solid var(--border);
  color:var(--text);border-radius:var(--radius-sm);padding:10px 12px;font-family:var(--mono);
  font-size:11px;line-height:1.5;
}
textarea:focus{outline:0;border-color:var(--accent);box-shadow:0 0 0 3px rgba(76,141,255,.15)}
#wallet-private-key-import{width:100%;margin-top:8px}
#wallet-private-key-result{margin:8px 0 0;font-size:12px}
.link-btn{
  background:transparent;border:1px solid var(--border);color:var(--accent);
  border-radius:8px;padding:4px 10px;font:inherit;font-size:11px;font-weight:700;cursor:pointer;
}
.link-btn:hover{border-color:var(--accent);background:rgba(76,141,255,.08)}


@media(max-width:900px){.wallet-tab{padding:9px 11px}}
@media(max-width:640px){.wallet-pane form.lookup.form-grid{grid-template-columns:1fr}}
"""



STAKING_JS = r"""(function(){
  var form=document.getElementById('staking-form');
  if(!form){return;}
  var out=document.getElementById('staking-result');
  var keyEl=document.getElementById('staking-key');
  var hintEl=document.getElementById('staking-hint');
  var key={pk:'',sk:'',scheme:''};
  function updateHint(){
    if(!hintEl){return;}
    var finality=window.QSC_FINALITY;
    var sel=document.getElementById('staking-node');
    var action=document.getElementById('staking-action').value;
    var amt=parseFloat(document.getElementById('staking-amount').value||'0');
    hintEl.textContent='';
    if(!finality||action!=='unstake'||!(amt>0)||!sel||!sel.options.length){return;}
    var opt=sel.options[sel.selectedIndex];
    var staked=parseFloat(opt.getAttribute('data-staked')||'0');
    var minStake=parseFloat(finality.min_stake||'0');
    if(!(staked>0)){return;}
    if(staked-amt>=minStake){return;}
    var name=opt.getAttribute('data-name')||'';
    var after=Math.max(0,(finality.active||0)-1);
    var quorum=Math.max(1,Math.floor((2*after+2)/3));
    var localList=finality.local||[];
    var localAfter=Math.max(0,localList.indexOf(name)>=0?localList.length-1:localList.length);
    var remote=Math.max(0,after-localAfter);
    hintEl.textContent='After this unstake the validator falls below the minimum stake: '+after+
      ' active validator'+(after===1?'':'s')+
      ', '+quorum+' vote'+(quorum===1?'':'s')+' needed, '+localAfter+' on this machine, '+
      remote+' remote. '+(remote>=quorum?
        'Quorum would still be reachable without this machine.':
        'Quorum would depend on this machine staying online.');
  }
  ['staking-node','staking-action','staking-amount'].forEach(function(id){
    var el=document.getElementById(id);
    if(!el){return;}
    el.addEventListener('change',updateHint);
    el.addEventListener('input',updateHint);
  });
  function msg(e){return e && e.message ? e.message : String(e);}
  function schemeOf(alg){
    var a=String(alg||'').toLowerCase();
    if(a.indexOf('slh')===0){return 'slh_dsa_sha2_256s';}
    if(a==='ml_dsa_44'||a==='ml_dsa_65'||a==='ml_dsa_87'){return a;}
    return a;
  }
  function hexToBytes(h){
    var s=String(h||'').replace(/^0x/i,''); var o=new Uint8Array(s.length/2);
    for(var i=0;i<o.length;i++){o[i]=parseInt(s.substr(i*2,2),16);} return o;
  }
  function bytesToHex(b){
    var s=''; for(var i=0;i<b.length;i++){s+=('0'+b[i].toString(16)).slice(-2);} return s;
  }
  keyEl.addEventListener('change',async function(){
    var f=keyEl.files[0]; if(!f){return;}
    out.textContent='';
    try{
      var data=JSON.parse(await f.text());
      var pk=String(data.public_key||data.pk||'').replace(/^0x/i,'');
      var sk=String(data.secret_key||data.hexseed||'').replace(/^0x/i,'');
      if(!pk||!sk){throw new Error('not a validator key file (expected public_key and secret_key)');}
      var scheme=schemeOf(data.algorithm||data.hashFunction||'');
      var res=await fetch('/api/address-from-pk',{method:'POST',
        headers:{'Content-Type':'application/json'},body:JSON.stringify({pk:pk})});
      var d=await res.json();
      if(!res.ok||d.error){throw new Error(d.error||('address derivation failed ('+res.status+')'));}
      key={pk:pk,sk:sk,scheme:scheme};
      var sel=document.getElementById('staking-node');
      if(sel){
        for(var i=0;i<sel.options.length;i++){
          if(String(sel.options[i].value).toLowerCase()===String(d.address).toLowerCase()){sel.selectedIndex=i;}
        }
      }
      out.textContent='Loaded key '+(data.key_id?(data.key_id+' '):'')+'for '+d.address+' ('+scheme+').';
    }catch(e){ key={pk:'',sk:'',scheme:''}; out.textContent='Key load failed: '+msg(e); }
  });
  form.addEventListener('submit',async function(ev){
    ev.preventDefault(); out.textContent='';
    try{
      if(!key.pk||!key.sk){throw new Error('Choose the validator key file (pos-*.json) first.');}
      var sel=document.getElementById('staking-node');
      var from=sel?String(sel.value||''):'';
      var action=document.getElementById('staking-action').value;
      var amountQ=parseFloat(document.getElementById('staking-amount').value);
      var feeQ=parseFloat(document.getElementById('staking-fee').value||'0');
      if(!(amountQ>0)){throw new Error('Enter an amount greater than 0.');}
      if(!(feeQ>=0)){throw new Error('Fee must be >= 0.');}
      var amount=Math.round(amountQ*1e9), fee=Math.round(feeQ*1e9);
      var prep=await fetch('/api/staking/prepare',{method:'POST',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify({action:action,pk:key.pk,from:from,amount:amount,fee:fee})});
      var p=await prep.json();
      if(!prep.ok||p.error){throw new Error(p.error||('prepare failed ('+prep.status+')'));}
      var sig;
      if(key.scheme==='slh_dsa_sha2_256s'){
        if(!window.sphincs||typeof window.sphincs.signDetached!=='function'){
          throw new Error('SLH-DSA signer not loaded; refresh the page.');
        }
        var full=await window.sphincs.signDetached(hexToBytes(p.hash),hexToBytes(key.sk));
        if(full.length===29794){full=full.subarray(2);}
        sig=bytesToHex(full);
      }else{
        if(!window.QSCPQ){throw new Error('Signer not loaded; refresh the page.');}
        sig=QSCPQ.sign(key.scheme,p.hash,key.sk);
      }
      var sub=await fetch('/api/staking/submit',{method:'POST',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify({tx:p.tx,signature:sig})});
      var r=await sub.json();
      if(!sub.ok||r.error){throw new Error(r.error||('submit failed ('+sub.status+')'));}
      out.textContent='Submitted: '+r.code+(r.description?(' - '+r.description):'')+
        (r.txhash?(' | '+r.txhash):'')+'. It confirms in the next block.';
    }catch(e){ out.textContent='Staking failed: '+msg(e); }
  });
})();"""



TABS = (('status', '/', 'Status'), ('blocks', '/blocks', 'Blocks'),
        ('transactions', '/transactions', 'Transactions'),
        ('unconfirmed', '/unconfirmed', 'Unconfirmed'),
        ('richlist', '/richlist', 'Rich list'), ('peers', '/peers', 'Peers'),
        ('staking', '/staking', 'Staking'), ('address', '/address', 'Address'))


def _escape(value):
    return html.escape(str(value))


def _request_language():
    """The page language: ?lang= wins, then the stored choice, then the browser."""
    forced = str(request.args.get('lang') or '').lower()[:2]
    if forced in i18n.LANGUAGES:
        return forced
    stored = str(request.cookies.get('qsc-lang') or '').lower()[:2]
    if stored in i18n.LANGUAGES:
        return stored
    return request.accept_languages.best_match(list(i18n.LANGUAGES)) or 'en'


def _language_href(lang):
    """The same page in another language, keeping the current query string."""
    query = [(key, value) for key, value in request.args.items() if key != 'lang']
    query.append(('lang', lang))
    return request.path + '?' + urlencode(query)


TAB_ICONS = {
    'status': ('<svg viewBox="0 0 24 24" width="18" height="18" fill="none" '
               'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
               'stroke-linejoin="round"><path d="M3 12h4l2 6 4-14 2 8h6"/></svg>'),
    'blocks': ('<svg viewBox="0 0 24 24" width="18" height="18" fill="none" '
               'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
               'stroke-linejoin="round"><path d="M12 3l8 4.5v9L12 21l-8-4.5v-9L12 3z"/>'
               '<path d="M4 7.5l8 4.5 8-4.5M12 12v9"/></svg>'),
    'transactions': ('<svg viewBox="0 0 24 24" width="18" height="18" fill="none" '
                     'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
                     'stroke-linejoin="round"><path d="M4 7h13m0 0l-3-3m3 3l-3 3"/>'
                     '<path d="M20 17H7m0 0l3-3m-3 3l3 3"/></svg>'),
    'unconfirmed': ('<svg viewBox="0 0 24 24" width="18" height="18" fill="none" '
                    'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
                    'stroke-linejoin="round"><circle cx="12" cy="12" r="8.5"/>'
                    '<path d="M12 7.5v5l3 2"/></svg>'),
    'richlist': ('<svg viewBox="0 0 24 24" width="18" height="18" fill="none" '
                 'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
                 'stroke-linejoin="round"><path d="M4 6h16M4 12h16M4 18h10"/>'
                 '<circle cx="19" cy="18" r="2.2"/></svg>'),
    'peers': ('<svg viewBox="0 0 24 24" width="18" height="18" fill="none" '
              'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
              'stroke-linejoin="round"><circle cx="9" cy="8.5" r="3"/>'
              '<path d="M3.5 19.5c0-3 2.5-5 5.5-5s5.5 2 5.5 5"/>'
              '<circle cx="17" cy="8" r="2.2"/>'
              '<path d="M17 12.5c2 0 3.5 1.3 3.5 3.2"/></svg>'),
    'staking': ('<svg viewBox="0 0 24 24" width="18" height="18" fill="none" '
                'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
                'stroke-linejoin="round"><path d="M12 3l7 4v6c0 4-3 6.5-7 8-4-1.5-7-4-7-8V7l7-4z"/>'
                '<path d="M9 11.5l2.2 2.2L15.5 9"/></svg>'),
    'address': ('<svg viewBox="0 0 24 24" width="18" height="18" fill="none" '
               'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
               'stroke-linejoin="round"><rect x="3" y="6" width="18" height="13" rx="2.5"/>'
               '<path d="M3 10.5h18"/><circle cx="17" cy="14.5" r="1.2"/></svg>'),
}

# Auto-refresh used to be a <meta http-equiv="refresh">, which reloads the whole
# document every few seconds: the page flashes, scroll position and table hover
# are lost, and the charts are rebuilt from scratch. Live pages now carry
# data-refresh="N" and this script re-fetches the same URL and swaps only the
# content region, leaving the shell (logo, nav, theme, scroll) untouched. A
# hidden tab does not poll, and one refresh runs at a time.
AUTO_REFRESH_JS = (
    '<script>(function(){'
    'var seconds=parseInt(document.body.getAttribute("data-refresh")||"0",10);'
    'var main=document.querySelector("main.content");'
    'if(!seconds||!main){return;}'
    'var busy=false;'
    'function refresh(){'
    'if(busy||document.hidden){return;}'
    'busy=true;'
    'fetch(location.pathname+location.search,{cache:"no-store"})'
    '.then(function(response){return response.ok?response.text():"";})'
    '.then(function(markup){'
    'if(!markup){return;}'
    'var next=new DOMParser().parseFromString(markup,"text/html")'
    '.querySelector("main.content");'
    'if(next&&next.innerHTML!==main.innerHTML){main.innerHTML=next.innerHTML;}'
    '})'
    '.catch(function(){})'
    '.then(function(){busy=false;});'
    '}'
    'setInterval(refresh,seconds*1000);'
    'document.addEventListener("visibilitychange",function(){'
    'if(!document.hidden){refresh();}});'
    '})();</script>'
)


def _layout(active, refresh, body):
    lang = _request_language()
    refresh_attr = (' data-refresh="%d"' % refresh) if refresh > 0 else ''
    nav = ''.join(
        '<a class="nav-link%s" href="%s">%s<span>%s</span></a>' % (
            ' active' if key == active else '', href,
            TAB_ICONS.get(key, ''), _escape(label))
        for key, href, label in TABS)
    title = next((label for key, _, label in TABS if key == active), 'Explorer')
    refresh_badge = ('<span class="refresh-badge"><span class="live-dot"></span>%ds</span>'
                     % refresh) if refresh > 0 else ''
    refresh_text = ('Auto-refresh %ds' % refresh) if refresh > 0 else 'Manual refresh'
    parts = [
        '<!doctype html><html lang="%s" data-theme="dark"><head><meta charset="utf-8">'
        % i18n.LANGUAGE_HTML[lang],
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<title>', _escape(title), ' · QSC Explorer</title>',
        '<style>', STYLE, '</style>',
        '<script>(function(){try{var t=localStorage.getItem("qsc-theme");'
        'if(t){document.documentElement.dataset.theme=t;}}catch(e){}})();</script>',
        '</head><body%s><div class="app">' % refresh_attr,
        '<aside class="sidebar"><a class="brand" href="/">',
        '<span class="logo">', LOGO_SVG, '</span>',
        '<span class="brand-text"><strong>QSC</strong><small>Explorer</small></span></a>',
        '<nav class="nav">', nav, '</nav>',
        '<div class="sidebar-foot"><span class="pill"><span class="dot"></span>'
        'Bonded Draw Proof-of-Stake (BDPoS)</span>',
        '<small>Read-only · Quantum Safe Coin</small></div></aside>',
        '<div class="main"><header class="topbar"><div class="page-title">',
        '<span class="eyebrow">Network</span><h1>', _escape(title), '</h1></div>',
        '<div class="tools"><form class="search" action="/search" method="get">',
        '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" '
        'stroke-width="1.8" stroke-linecap="round"><circle cx="11" cy="11" r="7"/>'
        '<path d="M20 20l-3.5-3.5"/></svg>',
        '<input name="q" placeholder="Search block, tx or address" autocomplete="off" '
        'aria-label="Search block, transaction or address"></form>',
        refresh_badge,
        '<a class="icon-btn lang-switch" href="%s" title="Switch language">%s</a>' % (
            _escape(_language_href('en' if lang == 'zh' else 'zh')),
            'EN' if lang == 'zh' else '中文'),
        '<button class="icon-btn" id="theme-toggle" type="button" aria-label="Toggle theme">',
        '<svg class="icon-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="12" r="4"/>'
        '<path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4'
        'M19.1 4.9l-1.4 1.4M6.3 17.7l-1.4 1.4"/></svg>',
        '<svg class="icon-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M21 13.2A8.5 8.5 0 1 1 10.8 3 7 7 0 0 0 21 13.2z"/></svg>',
        '</button></div></header><main class="content">', body, '</main>',
        '<footer class="footer"><span>QSC Explorer · read-only dashboard</span>',
        '<span>', refresh_text, '</span></footer></div></div>',
        '<script>(function(){var root=document.documentElement;'
        'var btn=document.getElementById("theme-toggle");if(!btn){return;}'
        'btn.addEventListener("click",function(){var next='
        'root.getAttribute("data-theme")==="light"?"dark":"light";'
        'root.setAttribute("data-theme",next);'
        'try{localStorage.setItem("qsc-theme",next);}catch(e){}});})();</script>',
        AUTO_REFRESH_JS,
        '</body></html>',
    ]
    return ''.join(parts)


def _table(headers, rows, empty='No data'):
    if not rows:
        return '<div class="panel empty">%s</div>' % _escape(empty)
    head = ''.join('<th>%s</th>' % _escape(value) for value in headers)
    body = ''.join('<tr>%s</tr>' % ''.join('<td>%s</td>' % cell for cell in row)
                   for row in rows)
    return '<table><tr>%s</tr>%s</table>' % (head, body)


def _sparkline(values, width=600, height=110):
    numbers = []
    for value in values:
        try:
            numbers.append(float(value))
        except (TypeError, ValueError):
            numbers.append(0.0)
    if len(numbers) < 2:
        return ''
    low, high = min(numbers), max(numbers)
    span = high - low or 1.0
    return ' '.join('%.1f,%.1f' % (index * width / (len(numbers) - 1),
                                   height - (value - low) / span * height)
                    for index, value in enumerate(numbers))


def _hash_rate(value):
    try:
        rate = float(value)
    except (TypeError, ValueError):
        return '-'
    for suffix in ('H/s', 'kH/s', 'MH/s', 'GH/s', 'TH/s'):
        if abs(rate) < 1000 or suffix == 'TH/s':
            return '%.2f %s' % (rate, suffix)
        rate /= 1000
    return '-'


def _qsc(value):
    try:
        return '%.4f QSC' % (int(value) / 1e9)
    except (TypeError, ValueError):
        return str(value)


def _hex(value):
    return bytes(value).hex()


def _hash_bytes(text, sizes=(32, 64)):
    """Decode a hex hash or address, rejecting anything that is not one."""
    raw = str(text).strip().lower()
    if raw.startswith('0x'):
        raw = raw[2:]
    value = bytes.fromhex(raw)
    if len(value) not in sizes:
        raise ValueError('expected %s bytes of hex' % ' or '.join(str(size) for size in sizes))
    return value


def _utc(seconds):
    try:
        return datetime.fromtimestamp(int(seconds), timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')
    except (TypeError, ValueError, OverflowError, OSError):
        return '-'


def _address_text(raw):
    """A Q address for a raw account address, falling back to hex."""
    data = bytes(raw)
    if not data:
        return ''
    try:
        return address_to_string(data)
    except Exception:
        return data.hex()


def _short_text(text, head=10, tail=6):
    """Shorten a long hash or address for display, keeping both ends."""
    text = str(text or '')
    if len(text) <= head + tail + 4:
        return text
    return '%s…%s' % (text[:head], text[-tail:])


def _hash_span(text):
    """A hash or address in short form; the full value shows on hover."""
    text = str(text or '')
    if not text or text == '-':
        return '-'
    return '<span class="hash" title="%s">%s</span>' % (
        _escape(text), _escape(_short_text(text)))


def _block_link(number, text=None):
    return '<a href="/block/%d">%s</a>' % (int(number), _escape(text if text is not None else number))


def _tx_link(tx_hash, text=None):
    shown = text if text is not None else _short_text(tx_hash)
    return '<a class="hash" href="/tx/%s" title="%s">%s</a>' % (
        _escape(tx_hash), _escape(tx_hash), _escape(shown))


def _address_link(address):
    text = str(address or '')
    if not text:
        return '-'
    if text[:1].lower() != 'q':
        # A public key that has no address yet: show it, but nothing to link to.
        return _hash_span(text)
    return '<a class="hash" href="/address?address=%s" title="%s">%s</a>' % (
        _escape(quote(text, safe='')), _escape(text), _escape(_short_text(text)))



def fetch_tps(stub, quantity=30):
    try:
        response = stub.GetLatestData(qsc_pb2.GetLatestDataReq(
            filter=qsc_pb2.GetLatestDataReq.BLOCKHEADERS, quantity=quantity), timeout=RPC_TIMEOUT)
        blocks = list(response.blockheaders)
    except Exception:
        return '-', '', '-'
    if len(blocks) < 2:
        return '0.00', '', '0.00'
    txs = 0
    rates = []
    last_tps = 0.0
    previous = blocks[0].header.timestamp_seconds
    for index, block in enumerate(blocks):
        timestamp = block.header.timestamp_seconds
        count = sum(block.transaction_count.count.values())
        # One transaction is the coinbase; report user-transaction throughput.
        count = max(0, count - 1)
        txs += count
        if index:
            delta = timestamp - previous
            rate = count / delta if delta > 0 else 0.0
            rates.append(rate)
            if count:
                last_tps = rate
        previous = timestamp
    elapsed = blocks[-1].header.timestamp_seconds - blocks[0].header.timestamp_seconds
    tps = txs / elapsed if elapsed > 0 else 0.0
    return '%.2f' % tps, _sparkline(rates[-120:]), '%.2f' % last_tps

def fetch_stats(stub, consensus_mode='unknown'):
    info = rpc_call(stub.GetNodeState, qsc_pb2.GetNodeStateReq()).info
    stats = rpc_call(stub.GetStats, qsc_pb2.GetStatsReq(include_timeseries=True))
    chain = rpc_call(stub.GetChainStats, qsc_pb2.GetChainStatsReq())
    cert = rpc_call(stub.GetFinalityCertificate, qsc_pb2.GetFinalityCertificateReq())
    tps, tps_points, tps_last = fetch_tps(stub)
    is_pos = str(consensus_mode).startswith('BDPoS')
    state = qsc_pb2.NodeInfo.State.Name(info.state)
    series = list(stats.block_timeseries)[-120:]
    last = series[-1] if series else None
    finalized = max(info.finalized_height, cert.finalized_height)
    return {
        'updated': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'),
        'version': info.version, 'network_id': info.network_id, 'state': state,
        'consensus': consensus_mode,
        'synced': info.state == qsc_pb2.NodeInfo.SYNCED,
        'height': info.block_height, 'finalized_height': finalized,
        'finality_lag': max(0, info.block_height - finalized),
        'connections': info.num_connections, 'known_peers': info.num_known_peers,
        'uptime': '%ds' % info.uptime, 'block_reward': _qsc(stats.block_last_reward),
        'base_fee': info.base_fee, 'tx_pool': 'n/a', 'state_size': '%d MB' % int(round(float(chain.state_size_mb))),
        'difficulty': 'n/a (BDPoS)' if is_pos else (last.difficulty if last is not None else '-'),
        'hash_rate': 'n/a (BDPoS)' if is_pos else (_hash_rate(last.hash_power) if last is not None else '-'),
        'last_block_hash': _hex(info.block_last_hash) if info.block_last_hash else '-',
        'height_points': _sparkline([p.number for p in series]),
        'difficulty_points': '' if is_pos else _sparkline([p.difficulty for p in series]),
        'hash_points': '' if is_pos else _sparkline([p.hash_power for p in series]),
        'time_points': _sparkline([p.time_movavg or p.time_last for p in series]),
        'block_time_mean': stats.block_time_mean, 'block_time_sd': stats.block_time_sd,
        'total_supply': '%.4f QSC' % float(stats.coins_total_supply),
        'emitted': _qsc(stats.coins_emitted), 'epoch': stats.epoch,
        'network_uptime': stats.uptime_network, 'tps': tps, 'tps_points': tps_points, 'tps_last': tps_last,
        'error': '',
    }


# One dashboard refresh costs six RPCs, each retried up to RPC_RETRIES times with
# RPC_TIMEOUT per attempt. When the node's API is busy (a state-snapshot request
# can hold it for minutes on the small cloud host) that chain ran for far longer
# than a browser waits, and every concurrent viewer queued another chain behind
# it, so the explorer looked down while it was only waiting. Keep the last good
# result and let exactly one request refresh it: the page answers immediately,
# callers get slightly older numbers instead of a timeout, and a refresh that
# outlives its usefulness cannot pile up.
STATS_TTL = float(os.environ.get('QSC_EXPLORER_STATS_TTL', '10'))
_stats_cache = {'value': None, 'ts': 0.0}
_stats_refresh = threading.Lock()


# The node's own API stops answering for tens of seconds at a time on the small
# cloud host, and every read used to wait it out (pages took 15-33 s). Pages now
# render from their last good result while one background refresh replaces it, so
# a node hiccup costs freshness instead of seconds.
PAGE_TTL = float(os.environ.get('QSC_EXPLORER_PAGE_TTL', '10'))
_page_cache = {}
_page_locks = {}
_page_lock = threading.Lock()


def cached_page(key, producer, ttl=None):
    """Last good result for key, refreshed at most once per (ttl) seconds."""
    ttl = PAGE_TTL if ttl is None else ttl
    with _page_lock:
        entry = _page_cache.get(key)
        lock = _page_locks.setdefault(key, threading.Lock())
    if entry is None:
        value = producer()
        with _page_lock:
            _page_cache[key] = (time.time(), value)
        return value
    if time.time() - entry[0] >= ttl and lock.acquire(blocking=False):
        def refresh():
            try:
                value = producer()
            except Exception:
                pass
            else:
                with _page_lock:
                    _page_cache[key] = (time.time(), value)
            finally:
                lock.release()
        threading.Thread(target=refresh, daemon=True).start()
    return entry[1]


def _refresh_stats(stub, consensus_mode):
    """Fetch once and publish, holding the lock so refreshes cannot overlap."""
    with _stats_refresh:
        value = fetch_stats(stub, consensus_mode)
        _stats_cache['value'] = value
        _stats_cache['ts'] = time.time()
        return value


def _safe_refresh(stub, consensus_mode):
    try:
        _refresh_stats(stub, consensus_mode)
    except Exception:
        pass


def fetch_stats_cached(stub, consensus_mode):
    """Return cached stats and refresh in the background; never block on the node."""
    cached = _stats_cache['value']
    if cached is not None and time.time() - _stats_cache['ts'] < STATS_TTL:
        return cached
    # Start a refresh unless one is already running (the worker takes the lock
    # itself, so this only decides whether a new thread is worth starting).
    if _stats_refresh.acquire(blocking=False):
        _stats_refresh.release()
        threading.Thread(target=_safe_refresh, args=(stub, consensus_mode), daemon=True).start()
    if cached is not None:
        return cached
    # Nothing has been collected yet: let the page render its "waiting for the
    # node" state instead of holding the request open for minutes.
    raise RuntimeError('stats are still loading')


def _tx_body(info):
    targets = info['targets'] or ['-']
    if info['pending']:
        status = '<span class="state bad">pending</span>'
    else:
        status = '<span class="state">confirmed</span>'
    block = (_block_link(info['block_number'], '#%d' % info['block_number'])
             if info['block_number'] else '-')
    rows = (('Hash', _hash_span(info['hash'])),
            ('Status', status),
            ('Block', block),
            ('Confirmations', _escape(info['confirmations'])),
            ('Type', _escape(info['type'])),
            ('From', _address_link(info['from'])),
            ('To', '<br>'.join(_address_link(item) for item in targets)),
            ('Amount', _escape(info['amount'])),
            ('Fee', _escape(info['fee'])),
            ('Nonce', _escape(info['nonce'])),
            ('Size', _escape('%d bytes' % info['size'])))
    return ('<div class="section-head"><h2>Transaction</h2>'
            '<p>Signed %s transaction, %s</p></div>'
            % (_escape(info['type']),
               'waiting in the mempool' if info['pending'] else 'included in a block') +
            _table(('Field', 'Value'), rows))


def _block_body(info):
    number = info['number']
    older = (_block_link(number - 1, '#%d' % (number - 1)) + ' '
             if number > 0 else '')
    nav = ('<p class="sub">%s %s <a class="link-btn" href="/blocks">'
           'All blocks</a></p>' % (older, _block_link(number + 1, '#%d' % (number + 1))))
    rows = (('Hash', _hash_span(info['hash'])),
            ('Parent block', _block_link(number - 1) if number > 0 else '-'),
            ('Timestamp', _escape(info['timestamp'])),
            ('Transactions', _escape(len(info['transactions']))),
            ('Block reward', _escape(info['reward'])),
            ('Fees rewarded', _escape(info['fee_reward'])),
            ('Base fee', _escape(info['base_fee'])),
            ('Proposer', _address_link(info['proposer'])),
            ('Merkle root', _hash_span(info['merkle_root'])),
            ('State root', _hash_span(info['state_root'])))
    tx_rows = [(_tx_link(item['hash']), _escape(item['type']), _address_link(item['from']),
                _escape(item['amount']),
                '<br>'.join(_address_link(target) for target in item['targets']) or '-',
                _escape(item['fee'])) for item in info['transactions']]
    return ('<div class="section-head"><h2>Block #%d</h2></div>%s' % (number, nav) +
            _table(('Field', 'Value'), rows) +
            '<div class="section-head"><h2>Transactions in this block</h2></div>' +
            _table(('Hash', 'Type', 'From', 'Amount', 'To', 'Fee'), tx_rows,
                   empty='This block holds no transactions.'))


def _status_body(data):
    if data['error']:
        banner = '<div class="banner">%s</div>' % _escape(data['error'])
    else:
        banner = ''
    charts = ''
    if data['height_points']:
        chart_specs = [
            ('Height', data['height'], data['height_points'], '#4ea1ff'),
            ('Block time', '%ss avg' % data['block_time_mean'], data['time_points'], '#f7b955'),
            ('TPS', data['tps'], data['tps_points'], '#ff8f70'),
        ]
        for title, value, points, color in chart_specs:
            charts += ('<div class="chart"><div class="chart-head"><h2>%s</h2>'
                       '<strong>%s</strong></div><svg viewBox="0 0 600 120" '
                       'preserveAspectRatio="none"><polyline fill="none" stroke="%s" '
                       'stroke-width="2.4" points="%s"/></svg></div>' %
                       (_escape(title), _escape(value), color, points))
    else:
        charts = '<div class="chart empty" style="grid-column:1/-1">No block timeseries yet.</div>'
    cards = (
        ('Height', data['height'], 'mainchain tip'),
        ('Finalized', data['finalized_height'], 'signed / quorum'),
        ('Block reward', data['block_reward'], 'last block'),
        ('Base fee', data['base_fee'], 'shor / byte'),
        ('Peers', data['connections'], '%s known' % data['known_peers']),
        ('State size', data['state_size'], 'LevelDB'),
        ('Total supply', data['total_supply'], 'cap'),
        ('Emitted', data['emitted'], 'rewards + genesis'),
        ('Epoch', data['epoch'], 'network uptime %ss' % data['network_uptime']),
        ('TPS', data['tps'], 'user tx/s, last 30 blocks'),
        ('TPS (last block)', data['tps_last'], 'user tx/s'),
        ('Consensus', data['consensus'], 'active block-production mode'),
    )
    card_html = ''.join('<div class="metric"><div class="label">%s</div>'
                        '<div class="value">%s</div><div class="hint">%s</div></div>' %
                        tuple(_escape(item) for item in card) for card in cards)
    card_html += ('<div class="metric"><div class="label">Last block</div>'
                  '<div class="value hash" title="%s">%s</div></div>'
                  % (_escape(data['last_block_hash']),
                     _escape(_short_text(data['last_block_hash']))))
    return banner + (
        '<section class="hero"><div class="hero-card"><div><div class="eyebrow">Network</div>'
        '<h2>%s</h2><p class="sub">%s · updated %s</p></div><div class="state %s">%s</div></div>'
        '<div class="hero-card mini"><div style="width:100%%">'
        '<div class="row"><span>Height</span><b>#%s</b></div>'
        '<div class="row"><span>Finalized</span><b>#%s</b></div>'
        '<div class="row"><span>Finality lag</span><b>%s blocks</b></div>'
        '<div class="row"><span>Peers</span><b>%s connected / %s known</b></div>'
        '<div class="row"><span>Uptime</span><b>%s</b></div></div></div></section>'
        '<section class="grid">%s</section><section class="charts">%s</section>'
        '<table><tr><th>Metric</th><th>Value</th></tr>'
        '<tr><td>Block time mean</td><td>%ss</td></tr>'
        '<tr><td>Block time deviation</td><td>%ss</td></tr>'
        '<tr><td>Last block hash</td><td class="hash" title="%s">%s</td></tr></table>' % (
            _escape(data['network_id']), _escape(data['version']), _escape(data['updated']),
            '' if data['synced'] else 'bad', _escape(data['state']), data['height'],
            data['finalized_height'], data['finality_lag'], data['connections'],
            data['known_peers'], _escape(data['uptime']), card_html, charts,
            data['block_time_mean'], data['block_time_sd'],
            _escape(data['last_block_hash']), _escape(_short_text(data['last_block_hash']))))


def fetch_blocks(stub, quantity=30):
    response = stub.GetLatestData(qsc_pb2.GetLatestDataReq(
        filter=qsc_pb2.GetLatestDataReq.BLOCKHEADERS, quantity=quantity), timeout=RPC_TIMEOUT)
    rows = []
    for block in response.blockheaders:
        header = block.header
        tx_count = sum(block.transaction_count.count.values())
        rows.append((_block_link(header.block_number), _hash_span(_hex(header.hash_header)),
                     _escape(_utc(header.timestamp_seconds)), _escape(tx_count)))
    return rows


def _tx_amount(tx):
    kind = tx.WhichOneof('transactionType')
    if kind == 'transfer':
        return sum(int(value) for value in tx.transfer.amounts)
    if kind == 'transfer_token':
        return sum(int(value) for value in tx.transfer_token.amounts)
    if kind in ('coinbase', 'stake', 'unstake', 'withdraw_stake'):
        return int(getattr(tx, kind).amount)
    return 0


def _tx_targets(tx):
    """The recipient addresses a transaction pays, when it names any."""
    kind = tx.WhichOneof('transactionType')
    if kind == 'transfer':
        return [_address_text(raw) for raw in tx.transfer.addrs_to]
    if kind in ('coinbase', 'message'):
        return [_address_text(getattr(tx, kind).addr_to)]
    return []


def _tx_summary(tx):
    return {'hash': _hex(tx.transaction_hash),
            'type': tx.WhichOneof('transactionType') or '-',
            'from': _address_text(tx.master_addr),
            'targets': _tx_targets(tx),
            'amount': _qsc(_tx_amount(tx)),
            'fee': _qsc(tx.fee)}


def fetch_block(stub, number):
    """One block from the node, header fields and transactions included."""
    resp = rpc_call(stub.GetBlockByNumber,
                    qsc_pb2.GetBlockByNumberReq(block_number=int(number)))
    header = resp.block.header
    if not header.hash_header:
        raise LookupError('Block %s is not on this node' % number)
    proposer = '-'
    if header.proposer_public_key:
        raw = bytes(header.proposer_public_key)
        try:
            proposer = address_to_string(stateless_address_from_pk(raw))
        except Exception:
            proposer = raw.hex()
    transactions = [_tx_summary(tx) for tx in resp.block.transactions]
    return {'number': int(header.block_number), 'hash': _hex(header.hash_header),
            'previous': _hex(header.hash_header_prev),
            'timestamp': _utc(header.timestamp_seconds),
            'reward': _qsc(header.reward_block), 'fee_reward': _qsc(header.reward_fee),
            'base_fee': int(header.base_fee),
            'merkle_root': _hex(header.merkle_root), 'state_root': _hex(header.state_root),
            'proposer': proposer, 'transactions': transactions}


def fetch_transaction(stub, tx_hash):
    """One transaction, confirmed or still in the pool."""
    raw = _hash_bytes(tx_hash, sizes=(32,))
    resp = rpc_call(stub.GetTransaction, qsc_pb2.GetTransactionReq(tx_hash=raw))
    tx = resp.tx
    if not tx.transaction_hash:
        raise LookupError('Transaction %s is not known to this node' % tx_hash)
    size = len(tx.SerializeToString())
    return {'hash': _hex(tx.transaction_hash),
            'type': tx.WhichOneof('transactionType') or '-',
            'from': _address_text(tx.master_addr), 'targets': _tx_targets(tx),
            'amount': _qsc(_tx_amount(tx)), 'fee': _qsc(tx.fee),
            'nonce': int(tx.nonce), 'size': size,
            'block_number': int(resp.block_number),
            'block_hash': _hex(resp.block_header_hash),
            'confirmations': int(resp.confirmations),
            'pending': resp.confirmations <= 0}


def resolve_search(stub, query):
    """The page that shows whatever the reader typed, or None."""
    text = str(query or '').strip()
    if not text:
        return None
    # A height is short; a 64-character hex hash can be all digits, so length
    # decides between the two readings.
    if text.isdigit() and len(text) <= 10:
        return '/block/%d' % int(text)
    if text[:1].lower() == 'q':
        return '/address?address=' + quote(text, safe='')
    hexed = text.lower()
    if hexed.startswith('0x'):
        hexed = hexed[2:]
    try:
        value = bytes.fromhex(hexed)
    except ValueError:
        return None
    if len(value) == 32:
        try:
            fetch_transaction(stub, hexed)
            return '/tx/' + hexed
        except Exception:
            pass
        try:
            block = rpc_call(stub.GetBlock, qsc_pb2.GetBlockReq(header_hash=value)).block
            if block.header.hash_header:
                return '/block/%d' % int(block.header.block_number)
        except Exception:
            pass
    if len(value) in (32, 64):
        return '/address?address=' + quote(text, safe='')
    return None


def _tx_rows(stub, confirmed, quantity=30):
    response = stub.GetLatestData(qsc_pb2.GetLatestDataReq(
        filter=(qsc_pb2.GetLatestDataReq.TRANSACTIONS if confirmed else
                qsc_pb2.GetLatestDataReq.TRANSACTIONS_UNCONFIRMED),
        quantity=quantity), timeout=RPC_TIMEOUT)
    items = response.transactions if confirmed else response.transactions_unconfirmed
    rows = []
    for item in items:
        tx = item.tx
        height = item.header.block_number if item.header is not None else 'pending'
        tx_type = tx.WhichOneof('transactionType') or '-'
        rows.append((_block_link(height) if item.header is not None else _escape(height),
                     _escape(tx_type), _tx_link(_hex(tx.transaction_hash)),
                     _address_link(_address_text(item.addr_from)),
                     _escape(_qsc(tx.fee)), _escape(item.size)))
    return rows


def _peer_label(address, aliases, default_alias):
    if address in aliases:
        return aliases[address]
    if address.startswith('127.0.0.1') and default_alias:
        return default_alias
    return address


def collect_push_nodes(nodes):
    """Read every node's public API so a tunnel-less peer can display it."""
    from qsc.core.misc.grpc_config import channel as grpc_channel
    out = {}
    for node in nodes or []:
        name = node.get('name')
        api = node.get('api')
        if not name or not api:
            continue
        try:
            node_channel = grpc_channel(api)
            try:
                info = rpc_call(qsc_pb2_grpc.PublicAPIStub(node_channel).GetNodeState,
                                qsc_pb2.GetNodeStateReq()).info
            finally:
                node_channel.close()
            out[name] = {'height': info.block_height, 'hash': _hex(info.block_last_hash),
                         'version': info.version, 'state': 'local feed'}
        except Exception:
            out[name] = {'height': '-', 'hash': '-', 'version': '-', 'state': 'unreachable'}
    return out


def start_publisher(url, token, interval, nodes):
    """Push this machine's node states to another explorer's /api/nodes/status."""
    target = url.rstrip('/') + '/api/nodes/status'

    def loop():
        while True:
            try:
                body = json.dumps({'token': token, 'nodes': collect_push_nodes(nodes)})
                req = urllib.request.Request(target, data=body.encode('utf-8'),
                                             headers={'Content-Type': 'application/json'})
                urllib.request.urlopen(req, timeout=10).read()
            except Exception:
                pass
            time.sleep(max(5, int(interval)))

    thread = threading.Thread(target=loop, name='qsc-status-publisher', daemon=True)
    thread.start()
    return thread


def fetch_peers(stub, aliases=None, default_alias=None, nodes=None, roles=None):
    """Live peers, keyed by the connections that actually exist.

    A node remembers the address a peer *advertised*, which for a node behind
    NAT is a private one (127.0.0.1:19001) while the connection itself arrives
    from the public address with an ephemeral port. Matching only on the exact
    address therefore left real connections unlabelled and unlisted, so stats
    (authoritative) are matched by inventory IP and every stat gets a row. A
    node also lists its own advertised endpoint among its known peers, which is
    not a connection, so that one is skipped.

    The node sends no role for a connection, so a row takes its role from the
    on-chain registry through the inventory name (``roles``): a bonded key is a
    validator, a key that joined as an attester and holds no bond is an
    attester, and a peer with no known name is unidentified.
    """
    aliases = aliases or {}
    roles = roles or {}
    nodes = nodes or []
    self_endpoints = {(node.get('endpoint') or node.get('p2p') or '')
                      for node in nodes if node.get('self')}
    node_ips = {}
    ip_owners, ip_dialer = {}, {}
    for node in nodes:
        endpoint = node.get('endpoint') or node.get('p2p')
        if not endpoint:
            continue
        ip = _node_ip(node)
        node_ips[endpoint] = ip
        if ip:
            ip_owners.setdefault(ip, []).append(node.get('name'))
            if node.get('dials_cloud'):
                ip_dialer[ip] = node.get('name')
    known = stub.GetKnownPeers(qsc_pb2.GetKnownPeersReq(), timeout=RPC_TIMEOUT)
    stats = list(stub.GetPeersStat(qsc_pb2.GetPeersStatReq(), timeout=RPC_TIMEOUT).peers_stat)
    rows, used, named = [], set(), set()

    def emit(label, ip_text, stat, name=None):
        if name:
            named.add(name)
        role = roles.get(name or '', 'node')
        if stat is None:
            rows.append({'label': _escape(label), 'ip': _escape(ip_text),
                         'status': 'known only', 'height': '-', 'hash': '-',
                         'version': '-', 'role': role})
            return
        state = stat.node_chain_state
        rows.append({'label': _escape(label), 'ip': _escape(ip_text),
                     'status': 'connected', 'height': _escape(state.block_number),
                     'hash': _hash_span(_hex(state.header_hash)),
                     'version': _escape(state.version), 'role': role})

    def claim(ip_text, name=None):
        """Pick the live stat for an address, only when it is unambiguous."""
        free = [item for item in stats
                if _stat_ip(item) == ip_text and _stat_key(item) not in used]
        if not free:
            return None
        owners = ip_owners.get(ip_text) or []
        if name is not None:
            if ip_dialer.get(ip_text) == name or owners == [name]:
                used.add(_stat_key(free[0]))
                return free[0]
            return None
        if len(owners) <= 1:
            used.add(_stat_key(free[0]))
            return free[0]
        return None

    def take_by_host(host):
        # PeerStat carries no identity, so a connection accepted on an ephemeral
        # port can only be tied to a remembered address by its host.
        for item in stats:
            if _stat_ip(item) == host and _stat_key(item) not in used:
                used.add(_stat_key(item))
                return item
        return None

    for peer in known.known_peers:
        address = str(peer.ip)
        if address in self_endpoints:
            continue
        name = aliases.get(address)
        ip_text = node_ips.get(address) or _peer_ip(address)
        stat = None
        for item in stats:
            if '%s:%s' % (_stat_ip(item), item.port) == address and _stat_key(item) not in used:
                stat = item
                used.add(_stat_key(item))
                break
        if stat is None:
            stat = claim(ip_text, name)
        if stat is None and ':' in address:
            stat = take_by_host(address.rsplit(':', 1)[0])
        emit(_peer_label(address, aliases, default_alias), ip_text, stat, name)

    # A peer that dials out arrives with its current source address, so a stale
    # inventory address no longer matches it. Name such a peer by elimination,
    # and only when one candidate and one connection are left: guessing on a
    # busy node would put the wrong name on the wrong peer.
    left = [item for item in stats if _stat_key(item) not in used]
    # First name the connections an inventory entry already explains: the
    # observed IP of a NAT dialer, or the only node that owns the peer IP.
    pending = []
    for item in left:
        ip_text = _stat_ip(item)
        owners = ip_owners.get(ip_text) or []
        name = ip_dialer.get(ip_text)
        if not name and len(owners) == 1:
            name = owners[0]
        if name:
            label = ('%s (NAT)' % name if ip_dialer.get(ip_text) == name
                     else name)
            used.add(_stat_key(item))
            emit(label, ip_text, item, name)
        else:
            pending.append(item)

    # The rest can be named only by elimination: one candidate and one
    # connection left. Guessing on a busy node would put the wrong name on the
    # wrong peer.
    free = [node for node in nodes
            if node.get('name') and node.get('name') not in named]
    loop_candidates = [
        node for node in free if not node.get('self') and _is_loopback_host(
            _peer_ip(node.get('endpoint') or node.get('p2p') or ''))]
    dial_candidates = [node for node in free
                       if not node.get('self') and node.get('dials_cloud')]
    pending_loop = [item for item in pending if _is_loopback_host(_stat_ip(item))]
    pending_open = [item for item in pending if not _is_loopback_host(_stat_ip(item))]
    for item in pending:
        ip_text = _stat_ip(item)
        loop = _is_loopback_host(ip_text)
        candidates = loop_candidates if loop else dial_candidates
        count = len(pending_loop) if loop else len(pending_open)
        name = None
        if len(candidates) == 1 and count == 1:
            name = candidates[0]['name']
        if name and not loop:
            label = '%s (NAT)' % name
        elif name:
            label = name
        else:
            label = '%s:%s' % (ip_text, item.port)
        used.add(_stat_key(item))
        emit(label, ip_text, item, name)

    return rows


def _peer_ip(address):
    return address.rsplit(':', 1)[0] if ':' in address else address


def _node_ip(node):
    endpoint = node.get('endpoint') or node.get('p2p') or ''
    return node.get('ip') or node.get('observed_ip') or _peer_ip(endpoint)


def _stat_ip(stat):
    return bytes(stat.peer_ip).decode('utf-8', 'replace')


def _stat_key(stat):
    return (bytes(stat.peer_ip), stat.port)


PUSH_STALE_SECONDS = 180


def _probe_node_api(api, timeout):
    """One bounded state read from a remote node's public API, or None."""
    channel = None
    try:
        channel = grpc.insecure_channel(api)
        return qsc_pb2_grpc.PublicAPIStub(channel).GetNodeState(
            qsc_pb2.GetNodeStateReq(), timeout=timeout).info
    except Exception:
        return None
    finally:
        if channel is not None:
            channel.close()


def fetch_nodes(stub, nodes, aliases=None, pushed=None, timeout=None):
    """Inventory rows, with remote APIs probed side by side.

    Each verdict used to cost a full 3 x RPC_TIMEOUT retry budget in turn, so a
    single unreachable node held the page for 45 s and two held it for 90 s. The
    probes now run together and are given one short attempt: what matters on this
    page is whether the node answers now, not a retry ladder.
    """
    aliases = aliases or {}
    pushed = pushed or {}
    timeout = PEER_PROBE_TIMEOUT if timeout is None else timeout
    stats = stub.GetPeersStat(qsc_pb2.GetPeersStatReq(), timeout=RPC_TIMEOUT)
    by_addr, by_ip = {}, {}
    for item in stats.peers_stat:
        ip = bytes(item.peer_ip).decode('utf-8', 'replace')
        by_addr['%s:%s' % (ip, item.port)] = item
        by_ip.setdefault(ip, item)
    rows = []
    inventory = list(nodes or [])
    probed = {}
    targets = [(index, node['api']) for index, node in enumerate(inventory)
               if node.get('api') and not node.get('status') and not node.get('self')]
    if targets:
        with ThreadPoolExecutor(max_workers=min(8, len(targets))) as pool:
            pending = {pool.submit(_probe_node_api, api, timeout): index
                       for index, api in targets}
            for future in as_completed(pending):
                try:
                    probed[pending[future]] = future.result()
                except Exception:
                    probed[pending[future]] = None
    for index, node in enumerate(inventory):
        name = node.get('name', '?')
        role = node.get('role', '')
        endpoint = node.get('endpoint') or node.get('p2p') or '-'
        ip = _node_ip(node) or '-'
        if node.get('self'):
            info = rpc_call(stub.GetNodeState, qsc_pb2.GetNodeStateReq()).info
            rows.append((name, role, ip, endpoint, 'this node', info.block_height,
                         _hex(info.block_last_hash), info.version))
            continue
        info = probed.get(index)
        if info is not None:
            rows.append((name, role, ip, endpoint, 'connected', info.block_height,
                         _hex(info.block_last_hash), info.version))
            continue
        stat = by_addr.get(endpoint)
        if stat is None and node.get('observed_ip'):
            stat = by_ip.get(node['observed_ip'])
        if stat is None:
            stat = by_ip.get(_peer_ip(endpoint))
        if stat is not None:
            state = stat.node_chain_state
            rows.append((name, role, ip, endpoint, 'connected', state.block_number,
                         _hex(state.header_hash), state.version))
            continue
        # A local node behind NAT is invisible from here; the local explorer can
        # push its live state (see /api/nodes/status) and we show that instead.
        record = pushed.get(name)
        if record and time.time() - float(record.get('ts', 0)) <= PUSH_STALE_SECONDS:
            rows.append((name, role, ip, endpoint, record.get('state', 'local feed'),
                         record.get('height', '-'), record.get('hash', '-'),
                         record.get('version', '-')))
        else:
            rows.append((name, role, ip, endpoint, node.get('status', 'not visible'),
                         '-', '-', ''))
    out = []
    for row in rows:
        cells = [_escape(value) for value in row]
        cells[6] = _hash_span(row[6])
        out.append(tuple(cells))
    return out


def _decode_address(text):
    text = text.strip()
    if text.lower().startswith('q'):
        text = text[1:]
    address = bytes.fromhex(text)
    if len(address) not in (32, 64):
        raise ValueError('address must be 32 or 64 bytes')
    return address


def _is_loopback_host(host):
    return host in ('127.0.0.1', 'localhost', '::1')


def _port_open(host, port, timeout=0.4):
    if not _is_loopback_host(host):
        return False
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


def probe_local_nodes(nodes, timeout=0.4):
    """Names of inventory nodes that run on this machine.

    A node is local when its API (or P2P) endpoint is a loopback address and
    something accepts a TCP connection there. Entries the inventory marks
    unreachable are skipped: a cloud inventory lists NATed nodes on 127.0.0.1
    placeholder ports that actually belong to the cloud node itself.
    """
    found = set()
    for node in nodes or []:
        if node.get('status'):
            continue
        for key in ('api', 'endpoint'):
            host, sep, port = str(node.get(key) or '').rpartition(':')
            if not sep or not port.isdigit():
                continue
            if _port_open(host.strip('[]'), port, timeout):
                found.add(node.get('name') or '')
                break
    return found


def fetch_finality_set(stub, local_names=None):
    """Active validator set, quorum and stake threshold, straight from the chain.

    The registry is committed under a reserved address that moves once when the
    state-tree hash changes (``registry_address_at``), so it is read through
    GetAccountProof rather than a dedicated RPC; stake comes from each entry's
    address state and the threshold from the height-dependent schedule. Both
    move with membership changes, so a join or leave is reflected on the next
    block. Deregistered or slashed keys stay in the registry but not in the
    active set.
    """
    height = int(rpc_call(stub.GetHeight, qsc_pb2.GetHeightReq()).height)
    resp = rpc_call(stub.GetAccountProof,
                    qsc_pb2.GetAccountProofReq(address=registry_address_at(height)))
    registry = registry_from_value(bytes(resp.value)) if resp.found else None
    minimum = int(pos.min_stake_at(height + 1))
    entries = []
    for entry in (registry.entries if registry is not None else []):
        address = bytes(entry.address)
        try:
            state = rpc_call(stub.GetOptimizedAddressState,
                             qsc_pb2.GetAddressStateReq(address=address)).state
            staked = int(state.staked_balance)
        except Exception:
            staked = 0
        active = entry_is_active(entry, height + 1)
        entries.append({'key_id': entry.key_id or address_to_string(address)[:12],
                        'address': address_to_string(address),
                        'staked': staked,
                        'attester_only': bool(entry.attester_only),
                        'eligible': active and staked >= minimum})
    eligible = [entry for entry in entries if entry['eligible']]
    total = sum(entry['staked'] for entry in eligible)
    count = len(eligible)
    names = set(local_names or ())
    local_here = [entry['key_id'] for entry in eligible if entry['key_id'] in names]
    return {
        'entries': entries,
        'active': count,
        'quorum': max(1, (2 * count + 2) // 3),
        'stake_total': total,
        'stake_needed': (2 * total + 2) // 3 if total else 0,
        'min_stake': minimum,
        'local': local_here,
        'height': int(resp.block_number),
    }


def peer_roles(stub):
    """Role of each registered key, from the on-chain registry.

    A key at or above the minimum stake can propose and is a validator, even if
    it joined as an attester. A validator key below the minimum stake is still
    a validator node; only a key that registered as an attester and holds no
    eligible bond is an attester. An empty map (registry unreadable) leaves
    every peer unidentified.
    """
    try:
        finality = fetch_finality_set(stub)
    except Exception:
        return {}
    return {entry['key_id']: ('validator'
                              if entry['eligible'] or not entry['attester_only']
                              else 'attester')
            for entry in finality['entries'] if entry['key_id']}


def fetch_staking(stub, validators, roles=None):
    """Staking state for every validator listed in the node config."""
    rows = []
    for item in validators or []:
        name = item.get('id') or ''
        row = {'name': name or '-', 'role': (roles or {}).get(name, 'validator'),
               'address': item.get('address', ''), 'error': ''}
        try:
            address = _decode_address(item.get('address', ''))
            info = rpc_call(stub.GetStakingInfo,
                            qsc_pb2.GetStakingInfoReq(address=address))
            state = rpc_call(stub.GetOptimizedAddressState,
                             qsc_pb2.GetAddressStateReq(address=address)).state
            staked = int(info.staked_balance)
            minimum = int(info.min_stake)
            row.update({
                'balance': _qsc(state.balance),
                'staked': _qsc(staked),
                'staked_shor': staked,
                'min_stake': _qsc(minimum),
                'unbonding': _qsc(info.unbonding_balance),
                'unbonding_height': int(info.unbonding_height),
                'pending_reward': _qsc(info.pending_reward),
                'unbonding_blocks': int(info.unbonding_blocks),
                'address': address_to_string(address),
            })
            if not info.activated:
                row['status'] = 'staking not active'
            elif staked >= minimum and staked > 0:
                row['status'] = 'bonded'
            elif staked > 0:
                row['status'] = 'below minimum'
            else:
                row['status'] = 'not staked'
            if int(info.unbonding_balance) and int(info.unbonding_height):
                row['status'] += ', %s unbonding' % _qsc(info.unbonding_balance)
        except Exception as exc:
            row['error'] = str(exc)
            for key in ('balance', 'staked', 'min_stake', 'unbonding',
                        'unbonding_height', 'pending_reward', 'status'):
                row.setdefault(key, '-')
        rows.append(row)
    return rows


def fetch_wallet(stub, address_text):
    address = _decode_address(address_text)
    state = stub.GetOptimizedAddressState(
        qsc_pb2.GetAddressStateReq(address=address), timeout=RPC_TIMEOUT).state
    return {
        'address': 'q' + address.hex(),
        'balance': _qsc(state.balance),
        'nonce': state.nonce,
        'staked': _qsc(state.staked_balance),
        'unbonding': _qsc(state.unbonding_balance),
        'unbonding_height': state.unbonding_height,
        'pending_reward': _qsc(state.pending_reward),
        'tx_count': state.transaction_hash_count,
    }


def fetch_richlist(stub, limit=100, max_accounts=None, timeout=None):
    """Largest holders by spendable balance, stake and unbonding amount.

    The scan must cover every committed account: holders are spread over the
    whole key range, so stopping at a fixed number of accounts drops the
    largest balances. A page of 100 accounts stays well below the gRPC message
    limit even when accounts carry large transaction histories.
    """
    after = b''
    holders = []
    scanned = 0
    while max_accounts is None or scanned < max_accounts:
        # One attempt, not the generic retry ladder: the build already repeats
        # every few minutes, and a page that just took minutes to scan must not
        # be attempted twice more.
        page = rpc_call(stub.GetStateSnapshot,
            qsc_pb2.GetStateSnapshotReq(after=after, limit=100),
            timeout=timeout or RICHLIST_TIMEOUT, retries=1)
        for item in page.accounts:
            scanned += 1
            try:
                address = bytes(item.address)
                if not any(address):
                    # The all-zero address is the node's un-mined mining-pool
                    # account; it is a node sink, not a holder, so it is left
                    # out of the rich list even though it carries a balance.
                    continue
                primary = account_primary_from_value(bytes(item.value), address)
                if primary is None:
                    continue
                if MultiSigAddressState.address_is_valid(address):
                    state = qsc_pb2.MultiSigAddressState()
                    state.ParseFromString(primary)
                    balance = int(state.balance)
                    staked = 0
                    unbonding = 0
                else:
                    state = qsc_pb2.OptimizedAddressState()
                    state.ParseFromString(primary)
                    balance = int(state.balance)
                    staked = int(state.staked_balance)
                    unbonding = int(state.unbonding_balance)
                total = balance + staked + unbonding
                # The table shows 4 decimals, so 0.0001 QSC is the smallest
                # amount a row can show. Smaller dust amounts would display as
                # 0.0000 QSC and crowd out real holders.
                if total >= 100000:
                    holders.append((total, address.hex(), balance, staked,
                                    unbonding))
            except Exception:
                continue
        if page.done:
            break
        if not page.next_after:
            break
        after = bytes(page.next_after)
    holders.sort(key=lambda row: (-row[0], row[1]))
    return [('q' + address, _qsc(balance), _qsc(staked), _qsc(unbonding),
             _qsc(total))
            for total, address, balance, staked, unbonding in holders[:limit]]


RPC_TIMEOUT = int(os.environ.get('QSC_RPC_TIMEOUT', '60'))
# The node serves GetStateSnapshot by scanning the whole state store, so on a
# small validator host the page can take over a minute (600 MB state, ~100 s
# measured on validator-f) and longer when it has to wait behind a block being
# applied (block times there average ~5 min). The rich list is only ever built
# in the background, so it waits that long instead of inheriting the interactive
# timeout, which made every build fail on this node.
RICHLIST_TIMEOUT = int(os.environ.get('QSC_EXPLORER_RICHLIST_TIMEOUT', '300'))
# The rich list scans the whole state store through GetStateSnapshot. On a
# small host with a single public API worker (validator-f has 1) that scan
# holds the node's only RPC thread for minutes and makes the node unhealthy.
# Set QSC_EXPLORER_RICHLIST=0 to turn the background build off on such a host;
# the public explorer keeps it on.
RICHLIST_ENABLED = os.environ.get('QSC_EXPLORER_RICHLIST', '1').strip().lower() not in (
    '0', 'false', 'no', 'off')
# Remote node APIs on the Peers page: probed together, one short attempt each.
PEER_PROBE_TIMEOUT = float(os.environ.get('QSC_EXPLORER_PEER_TIMEOUT', '3'))
RPC_RETRIES = int(os.environ.get('QSC_RPC_RETRIES', '3'))
TRANSIENT_RPC = {grpc.StatusCode.DEADLINE_EXCEEDED, grpc.StatusCode.UNAVAILABLE,
                 grpc.StatusCode.RESOURCE_EXHAUSTED}


def rpc_call(fn, *args, retries=None, **kwargs):
    kwargs.setdefault('timeout', RPC_TIMEOUT)
    attempts = retries or RPC_RETRIES
    last = None
    for attempt in range(attempts):
        try:
            return fn(*args, **kwargs)
        except grpc.RpcError as exc:
            last = exc
            if exc.code() not in TRANSIENT_RPC:
                raise
            if attempt + 1 < attempts:
                time.sleep(0.75 * (attempt + 1))
    raise last


def create_app(stub, refresh_seconds=5, wallet_url=None,
               peer_aliases=None, peer_default_alias=None, consensus_mode='unknown',
               nodes=None, push_token=None, validators=None, local_key_ids=None):
    app = Flask(__name__)

    @app.after_request
    def localize_response(response):
        """Render every HTML page in the language the reader asked for."""
        lang = _request_language()
        if str(request.args.get('lang') or '').lower()[:2] in i18n.LANGUAGES:
            # Keep the choice for the pages that carry no ?lang= (forms, links).
            response.set_cookie('qsc-lang', lang, max_age=31536000, samesite='Lax')
        if response.mimetype == 'text/html' and response.get_data(as_text=False):
            response.set_data(i18n.localize_document(
                response.get_data(as_text=True), lang))
        return response

    pushed_nodes = {}
    pushed_lock = threading.Lock()
    node_aliases = {}
    for node in nodes or []:
        endpoint = node.get('endpoint') or node.get('p2p')
        if endpoint and node.get('name'):
            node_aliases[endpoint] = node['name']
    node_aliases.update(peer_aliases or {})
    peer_aliases = node_aliases
    role_by_name = {}
    for node in nodes or []:
        if node.get('name'):
            role_by_name[node['name']] = node.get('role', 'node')
    # Staking manages the validators that share this machine with the explorer,
    # detected by probing their loopback API ports; remote validators never get
    # a staking form.
    local_cache = {'ts': 0.0, 'names': set()}
    local_lock = threading.Lock()
    # The node config names the validator key running on this host; it may not
    # appear in pos_validators (the new chain seeds the registry instead).
    self_ids = {str(key_id) for key_id in (local_key_ids or ()) if key_id}

    def local_node_names():
        with local_lock:
            if time.time() - local_cache['ts'] > 10.0:
                try:
                    local_cache['names'] = probe_local_nodes(nodes)
                except Exception:
                    local_cache['names'] = set()
                local_cache['ts'] = time.time()
            return set(local_cache['names']) | self_ids

    def managed_validators():
        names = local_node_names()
        extra = set()
        for node in nodes or []:
            if (node.get('name') or '') not in names or not node.get('address'):
                continue
            try:
                extra.add(_decode_address(node['address']).hex())
            except (TypeError, ValueError):
                pass
        managed = []
        for item in validators or []:
            try:
                raw = _decode_address(str(item.get('address', '')))
            except (TypeError, ValueError):
                continue
            if (item.get('id') or '') in names or raw.hex() in extra:
                managed.append({'id': item.get('id') or '',
                                'address': address_to_string(raw)})
        return managed
    wallet_url = (wallet_url or '').rstrip('/') or None
    richlist_cache = {'ts': 0.0, 'rows': []}
    richlist_lock = threading.Lock()

    @app.route('/')
    def index():
        try:
            data = fetch_stats_cached(stub, consensus_mode)
        except Exception as exc:
            data = {'error': 'RPC unavailable: %s' % exc, 'state': 'ERROR', 'synced': False,
                    'network_id': '-', 'version': '-', 'height': '-', 'finalized_height': '-',
                    'finality_lag': '-', 'connections': '-', 'known_peers': '-', 'uptime': '-',
                    'block_reward': '-', 'base_fee': '-', 'tx_pool': '-', 'state_size': '-',
                    'difficulty': '-', 'hash_rate': '-', 'last_block_hash': '-',
                    'height_points': '', 'difficulty_points': '', 'hash_points': '',
                    'time_points': '', 'updated': '-', 'block_time_mean': '-',
                    'block_time_sd': '-', 'total_supply': '-', 'emitted': '-', 'epoch': '-',
                    'network_uptime': '-', 'tps': '-', 'tps_points': '', 'tps_last': '-',
                    'consensus': consensus_mode}
        return _layout('status', refresh_seconds, _status_body(data))

    @app.route('/api/nodes/status', methods=['POST'])
    def api_nodes_status():
        if not push_token:
            return jsonify({'error': 'node status push is disabled'}), 503
        payload = request.get_json(silent=True) or {}
        if not hmac.compare_digest(str(payload.get('token', '')), push_token):
            return jsonify({'error': 'bad token'}), 403
        incoming = payload.get('nodes')
        if not isinstance(incoming, dict):
            return jsonify({'error': 'nodes must be an object'}), 400
        now = time.time()
        with pushed_lock:
            for name, record in incoming.items():
                if isinstance(record, dict) and isinstance(name, str):
                    entry = dict(record)
                    entry['ts'] = now
                    pushed_nodes[name] = entry
        return jsonify({'ok': True, 'accepted': len(incoming)})

    @app.route('/api/stats')
    def api_stats():
        try:
            return jsonify(fetch_stats_cached(stub, consensus_mode))
        except Exception as exc:
            return jsonify({'error': str(exc)}), 503

    @app.route('/blocks')
    def blocks():
        try:
            body = '<h2>Blocks</h2>' + _table(
                ('Height', 'Hash', 'Timestamp', 'Txs'),
                cached_page('blocks', lambda: fetch_blocks(stub)))
        except Exception as exc:
            body = '<div class="banner">%s</div>' % _escape(exc)
        return _layout('blocks', refresh_seconds, body)

    @app.route('/transactions')
    def transactions():
        try:
            body = '<h2>Transactions</h2>' + _table(
                ('Height', 'Type', 'Hash', 'From', 'Fee', 'Size'),
                cached_page('transactions', lambda: _tx_rows(stub, confirmed=True)))
        except Exception as exc:
            body = '<div class="banner">%s</div>' % _escape(exc)
        return _layout('transactions', refresh_seconds, body)

    @app.route('/unconfirmed')
    def unconfirmed():
        try:
            body = '<h2>Unconfirmed transactions</h2>' + _table(
                ('Height', 'Type', 'Hash', 'From', 'Fee', 'Size'),
                cached_page('unconfirmed', lambda: _tx_rows(stub, confirmed=False)))
        except Exception as exc:
            body = '<div class="banner">%s</div>' % _escape(exc)
        return _layout('unconfirmed', refresh_seconds, body)

    @app.route('/peers')
    def peers():
        def snapshot():
            with pushed_lock:
                pushed_snapshot = dict(pushed_nodes)
            roles = peer_roles(stub)
            return (fetch_nodes(stub, nodes, peer_aliases, pushed_snapshot),
                    fetch_peers(stub, peer_aliases, peer_default_alias, nodes, roles))
        try:
            node_rows, peer_rows = cached_page('peers', snapshot)
            sections = []
            if nodes:
                sections.append('<h2>Node inventory</h2>' + _table(
                    ('Node', 'Role', 'IP', 'P2P', 'Status', 'Height', 'Last block', 'Version'),
                    node_rows))
            sections.append('<h2>Peers</h2>')
            for role, heading in (('validator', 'Validators'),
                                  ('attester', 'Attesters'),
                                  ('node', 'Unidentified peers')):
                rows = [row for row in peer_rows if row['role'] == role]
                if not rows:
                    continue
                sections.append('<h3>%s</h3>' % heading + _table(
                    ('Peer', 'IP', 'Status', 'Height', 'Last block', 'Version'),
                    [(row['label'], row['ip'], row['status'], row['height'],
                      row['hash'], row['version']) for row in rows]))
            body = ''.join(sections)
        except Exception as exc:
            body = '<div class="banner">%s</div>' % _escape(exc)
        return _layout('peers', refresh_seconds, body)

    @app.route('/block/<int:number>')
    def block(number):
        try:
            info = fetch_block(stub, number)
        except Exception as exc:
            body = ('<div class="section-head"><h2>Block #%d</h2></div>'
                    '<div class="banner">%s</div>' % (number, _escape(exc)))
        else:
            body = _block_body(info)
        return _layout('blocks', 0, body)

    @app.route('/tx/<tx_hash>')
    def transaction(tx_hash):
        try:
            info = fetch_transaction(stub, tx_hash)
        except Exception as exc:
            body = ('<div class="section-head"><h2>Transaction</h2>'
                    '<p>%s</p></div><div class="banner">%s</div>'
                    % (_escape(tx_hash), _escape(exc)))
        else:
            body = _tx_body(info)
        return _layout('transactions', 0, body)

    @app.route('/search')
    def search():
        query = str(request.args.get('q') or '').strip()
        target = resolve_search(stub, query) if query else None
        if target:
            return redirect(target, code=302)
        body = ('<div class="section-head"><h2>Search</h2>'
                '<p>Enter a block height, block hash, transaction hash or Q address.</p></div>'
                '<div class="banner">Nothing on this node matches %s.</div>'
                % _escape(query or '(empty)'))
        return _layout('status', 0, body)

    @app.route('/richlist')
    def richlist():
        if not RICHLIST_ENABLED:
            body = ('<div class="panel empty">The rich list is turned off on this '
                    'node. Use the public explorer for the rich list.</div>')
            return _layout('richlist', 0, body)
        with richlist_lock:
            rows = list(richlist_cache['rows'])
        if rows:
            body = '<h2>Rich list</h2>' + _table(
                ('Rank', 'Address', 'Balance', 'Staked', 'Unbonding', 'Total'), [
                    (index + 1, _address_link(address), _escape(balance),
                     _escape(staked), _escape(unbonding), _escape(total))
                    for index, (address, balance, staked, unbonding, total)
                    in enumerate(rows)])
            refresh = 0
        else:
            body = ('<div class="panel empty">Building the rich list. '
                    'This page will refresh automatically in a few seconds.</div>')
            refresh = 5
        return _layout('richlist', refresh, body)

    def staking_snapshot():
        rows = fetch_staking(stub, managed_validators(), role_by_name)
        try:
            finality = fetch_finality_set(stub, local_node_names())
        except Exception as exc:
            finality = {'error': str(exc)}
        return rows, finality

    @app.route('/staking')
    def staking():
        rows, finality = cached_page('staking', staking_snapshot)
        if rows:
            table = _table(
                ('Validator', 'Role', 'Address', 'Balance', 'Staked', 'Min stake',
                 'Unbonding', 'Ready at', 'Pending reward', 'Status'), [
                    (_escape(row['name']), _escape(row['role']),
                     _address_link(row['address']),
                     _escape(row['balance']), _escape(row['staked']),
                     _escape(row['min_stake']), _escape(row['unbonding']),
                     _escape(row['unbonding_height']), _escape(row['pending_reward']),
                     '<span class="muted">%s</span>' % _escape(row['error'] or row['status']))
                    for row in rows])
            options = ''.join(
                '<option value="%s" data-name="%s" data-staked="%.4f">%s%s</option>' % (
                    _escape(row['address']), _escape(row['name']),
                    (row.get('staked_shor') or 0) / 1e9, _escape(row['name']),
                    (' - ' + _escape(row['role'])) if row['role'] else '') for row in rows)
            hint = ('Minimum stake %s; an unstaked amount stays unbonding for %d blocks '
                    'before it can be withdrawn.' % (_escape(rows[0].get('min_stake', '-')),
                                                    rows[0].get('unbonding_blocks', 0)))
        else:
            table = ('<div class="panel empty">No node listed in the inventory is '
                     'running on this machine (a loopback API port that answers). '
                     'Start the nodes here, or run the explorer next to them, to '
                     'manage staking.</div>')
            options = ''
            hint = ''
        form = ('<div class="section-head"><h2>Stake, unstake or withdraw</h2>'
                '<p>%s</p></div>'
                '<form class="lookup form-grid" id="staking-form">'
                '<div class="field"><label for="staking-node">Local node</label>'
                '<select id="staking-node">%s</select></div>'
                '<div class="field"><label for="staking-action">Action</label>'
                '<select id="staking-action">'
                '<option value="stake">Stake (bond QSC)</option>'
                '<option value="unstake">Unstake (start unbonding)</option>'
                '<option value="withdraw">Withdraw (after unbonding)</option>'
                '</select></div>'
                '<div class="field full"><label for="staking-key">Validator key (pos-*.json)</label>'
                '<input id="staking-key" type="file" accept=".json,application/json">'
                '<small class="muted">Read in your browser and used to sign here; '
                'it is never uploaded.</small></div>'
                '<div class="field"><label for="staking-amount">Amount (QSC)</label>'
                '<input id="staking-amount" placeholder="10000.00"></div>'
                '<div class="field"><label for="staking-fee">Fee (QSC)</label>'
                '<input id="staking-fee" placeholder="Optional"></div>'
                '<button type="submit">Sign &amp; send</button></form>'
                '<div id="staking-result" class="muted"></div>'
                '<div id="staking-hint" class="muted"></div>' % (hint, options))
        if finality.get('error'):
            health = ('<div class="panel empty">Finality data unavailable: %s</div>'
                      % _escape(finality['error']))
        else:
            remote = finality['active'] - len(finality['local'])
            if remote >= finality['quorum']:
                verdict = 'quorum is still reachable (%d remote of %d needed)' % (
                    remote, finality['quorum'])
            else:
                verdict = ('quorum needs this machine: %d local of %d votes, '
                           '%d remote' % (len(finality['local']), finality['active'], remote))
            health = _table(('Field', 'Value'), [
                ('Active validators', '%d bonded of %d registered' % (
                    finality['active'], len(finality['entries']))),
                ('Votes needed', '%d of %d' % (finality['quorum'], finality['active'])),
                ('Bonded stake', _escape(_qsc(finality['stake_total']))),
                ('Stake needed to finalize', _escape(_qsc(finality['stake_needed']))),
                ('Minimum stake per validator', _escape(_qsc(finality['min_stake']))),
                ('On this machine', '%d (%s)' % (
                    len(finality['local']), _escape(', '.join(finality['local']) or 'none'))),
                ('Without this machine', _escape(verdict)),
                ('Offline validators', 'stop counting after %d blocks without a '
                 'block of their own' % int(pos.LIVE_WINDOW_BLOCKS)),
            ])
        body = ('<div class="section-head"><h2>Finality health</h2>'
                '<p>The validator set and quorum come from the on-chain registry, so '
                'they follow validators joining or leaving. Once the live-set rule '
                'is active, a validator that produces no block for the whole '
                'liveness window is left out of the quorum denominator, so the '
                'running validators can keep finalizing while it is down.</p></div>' +
                health +
                '<div class="section-head"><h2>Local nodes</h2>'
                '<p>Staking state of the nodes on this machine. Remote validators '
                'are listed on the Peers page only.</p></div>' +
                table)
        if rows:
            set_json = json.dumps({'active': finality.get('active', 0),
                                   'quorum': finality.get('quorum', 0),
                                   'min_stake': finality.get('min_stake', 0) / 1e9,
                                   'local': finality.get('local', [])})
            body += ('<div class="section-head"><h2>Bonded vs minimum</h2>'
                     '<p>Only addresses at or above the minimum stake are counted for '
                     'finality.</p></div>'
                     '<div class="card">' + form + '</div>'
                     '<script>window.QSC_FINALITY=' + set_json + ';</script>'
                     '<script src="/assets/qsc_pq.js"></script>'
                     '<script src="/assets/sphincs.js"></script>'
                     '<script>' + STAKING_JS + '</script>')
        return _layout('staking', 0, body)

    @app.route('/api/staking/prepare', methods=['POST'])
    def staking_prepare():
        try:
            data = request.get_json(force=True) or {}
            action = str(data.get('action', 'stake')).strip().lower()
            tx_class = {'stake': StakeTransaction, 'unstake': UnstakeTransaction,
                        'withdraw': WithdrawStakeTransaction}.get(action)
            if tx_class is None:
                raise ValueError('unknown staking action: %s' % action)
            pk = bytes.fromhex(str(data.get('pk', '')))
            if len(pk) not in (1312, 1952, 2592):
                raise ValueError('unsupported public key size')
            amount = int(data.get('amount', 0))
            fee = int(data.get('fee', 0))
            if amount <= 0:
                raise ValueError('amount must be positive')
            if fee < 0:
                raise ValueError('fee must be >= 0')
            from_addr = stateless_address_from_pk(pk)
            if address_to_string(from_addr) not in {item['address']
                                                    for item in managed_validators()}:
                raise ValueError('that validator does not run on this machine')
            given_from = data.get('from')
            if given_from and address_from_string(str(given_from)) != from_addr:
                raise ValueError('selected validator does not match the loaded key')
            state = rpc_call(stub.GetOptimizedAddressState,
                             qsc_pb2.GetAddressStateReq(address=from_addr)).state
            info = stub.GetNodeState(qsc_pb2.GetNodeStateReq(), timeout=RPC_TIMEOUT).info
            base_fee = int(getattr(info, 'base_fee', 0) or 0)

            def build(fee_amount):
                if action == 'stake':
                    return tx_class.create(pk, amount, fee_amount,
                                           pending_flush=int(state.pending_reward))
                return tx_class.create(pk, amount, fee_amount)

            tx = build(fee)
            if base_fee and int(tx.fee) < base_fee * int(tx.size):
                tx = build(base_fee * int(tx.size))
            tx._data.nonce = int(state.nonce) + 1
            height = int(info.block_height) + 1
            chain_id = chainid.signing_chain_id(height)
            signable = tx.get_signable_hash(chain_id)
            return jsonify({
                'tx': base64.b64encode(tx.pbdata.SerializeToString()).decode('ascii'),
                'hash': signable.hex(),
                'action': action,
                'from': address_to_string(from_addr),
                'nonce': int(tx.nonce),
                'fee': int(tx.fee),
                'size': int(tx.size),
                'base_fee': base_fee,
                'balance': int(state.balance),
                'staked': int(state.staked_balance),
                'unbonding': int(state.unbonding_balance),
                'unbonding_height': int(state.unbonding_height),
            })
        except Exception as exc:
            return jsonify({'error': str(exc)}), 400

    @app.route('/api/staking/submit', methods=['POST'])
    def staking_submit():
        try:
            data = request.get_json(force=True) or {}
            pb = qsc_pb2.Transaction()
            pb.ParseFromString(base64.b64decode(str(data.get('tx', ''))))
            tx = Transaction.from_pbdata(pb)
            tx._data.signature = bytes.fromhex(str(data.get('signature', '')))
            info = stub.GetNodeState(qsc_pb2.GetNodeStateReq(), timeout=RPC_TIMEOUT).info
            height = int(info.block_height) + 1
            chain_id = chainid.signing_chain_id(height)
            tx._data.transaction_hash = tx.generate_txhash(chain_id)
            resp = rpc_call(stub.PushTransaction,
                            qsc_pb2.PushTransactionReq(transaction_signed=tx.pbdata))
            code = qsc_pb2.PushTransactionResp.ResponseCode.Name(resp.error_code)
            return jsonify({'code': code, 'description': resp.error_description,
                            'txhash': bytes(resp.tx_hash).hex(),
                            'amount': int(tx.amount)})
        except Exception as exc:
            return jsonify({'error': str(exc)}), 400

    @app.route('/address')
    def address_page():
        address = request.args.get('address', '')
        lookup = ('<div class="section-head"><h2>Look up an address</h2>'
                  '<p>Check balance, stake and transaction activity. Keys and transfers '
                  'live in the separate QSC wallet app.</p></div>'
                  '<form class="lookup form-grid" method="get" action="/address">'
                  '<div class="field full"><label for="address-input">'
                  'Q address or hex</label>'
                  '<input id="address-input" name="address" placeholder="Q..." '
                  'value="%s"></div>'
                  '<button type="submit">Look up</button></form>' % _escape(address))
        if address:
            try:
                info = fetch_wallet(stub, address)
                lookup += _table(('Field', 'Value'), [
                    ('Address', _hash_span(info['address'])),
                    ('Balance', _escape(info['balance'])),
                    ('Nonce', _escape(info['nonce'])),
                    ('Staked', _escape(info['staked'])),
                    ('Unbonding', _escape(info['unbonding'])),
                    ('Unbonding height', _escape(info['unbonding_height'])),
                    ('Pending reward', _escape(info['pending_reward'])),
                    ('Transaction count', _escape(info['tx_count'])),
                ])
                if wallet_url:
                    target = '%s?address=%s' % (wallet_url.rstrip('/'),
                                                quote(info['address'], safe=''))
                    lookup += ('<p class="muted"><a class="btn" href="%s">'
                               'Open in wallet</a></p>' % _escape(target))
            except Exception as exc:
                lookup += '<div class="banner">%s</div>' % _escape(exc)
        return _layout('address', 0, lookup)

    @app.route('/wallet')
    def wallet_redirect():
        """Old wallet URLs keep working; the keys moved to the QSC wallet app."""
        address = request.args.get('address', '')
        if address:
            return redirect('/address?' + urlencode({'address': address}))
        return redirect('/address')

    @app.route('/favicon.ico')
    def favicon():
        return Response(status=204)


    @app.route('/assets/qsc_pq.js')
    def qsc_pq_js():
        asset = Path(__file__).resolve().with_name('assets') / 'qsc_pq.js'
        if not asset.is_file():
            return Response('/* missing qsc_pq.js */', status=404,
                            mimetype='application/javascript')
        return Response(asset.read_bytes(), mimetype='application/javascript',
                        headers={'Cache-Control': 'public, max-age=86400'})


    @app.route('/assets/sphincs.js')
    def sphincs_js():
        asset = Path(__file__).resolve().with_name('assets') / 'sphincs.js'
        if not asset.is_file():
            return Response('/* missing sphincs.js */', status=404,
                            mimetype='application/javascript')
        return Response(asset.read_bytes(), mimetype='application/javascript',
                        headers={'Cache-Control': 'public, max-age=86400'})


    @app.route('/api/address-from-pk', methods=['POST'])
    def address_from_public_key():
        try:
            data = request.get_json(force=True) or {}
            pk = bytes.fromhex(str(data.get('pk', '')))
            if len(pk) not in (64, 1312, 1952, 2592):
                raise ValueError('unsupported public-key length')
            return jsonify({'address': address_to_string(stateless_address_from_pk(pk))})
        except Exception as exc:
            return jsonify({'error': str(exc)}), 400


    def _warm_richlist():
        while True:
            delay = 300
            try:
                rows = fetch_richlist(stub)
                with richlist_lock:
                    richlist_cache['rows'] = rows
                    richlist_cache['ts'] = time.time()
            except Exception as exc:
                # Silence here hid a rich list that could never build: say why,
                # once per cycle, in the container log, and try again soon.
                print('rich list build failed: %s' % exc, flush=True)
                delay = 60
            time.sleep(delay)

    def _warm_stats():
        # Keep the dashboard's cache warm so the first page view after a restart
        # never waits on six RPCs against a busy node.
        while True:
            try:
                _refresh_stats(stub, consensus_mode)
            except Exception:
                pass
            time.sleep(STATS_TTL)

    if RICHLIST_ENABLED:
        threading.Thread(target=_warm_richlist, daemon=True).start()
    threading.Thread(target=_warm_stats, daemon=True).start()

    return app


def parse_arguments():
    parser = argparse.ArgumentParser(description='QSC read-only node dashboard')
    parser.add_argument('--rpc-host', default='127.0.0.1')
    parser.add_argument('--rpc-port', type=int, default=19009)
    parser.add_argument('--bind', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8080)
    parser.add_argument('--refresh', type=int, default=5)
    parser.add_argument('--wallet-url', default=os.environ.get('QSC_WALLET_URL'),
                        help='URL of the separate QSC wallet app, linked from an address page')
    parser.add_argument('--peer-alias', action='append', default=[],
                        help='ADDR=LABEL, e.g. 127.0.0.1:20101=local-b 192.168.68.104:20101')
    parser.add_argument('--peer-default-alias', default=None,
                        help='label for unmatched 127.0.0.1 tunnel peers')
    parser.add_argument('--config', default=None,
                        help='node config.yml used to label the consensus mode')
    parser.add_argument('--nodes', default=os.environ.get('QSC_NODES_FILE', '/etc/qsc-nodes.yml'),
                        help='YAML/JSON node inventory to list on the Peers page')
    parser.add_argument('--publish-to', default=None,
                        help='push local node states to this explorer URL, e.g. http://host:8080')
    parser.add_argument('--publish-token', default=os.environ.get('QSC_NODES_PUSH_TOKEN'),
                        help='shared token for POST /api/nodes/status')
    parser.add_argument('--publish-interval', type=int, default=30,
                        help='seconds between pushes (default 30)')
    return parser.parse_args()


def main():
    args = parse_arguments()
    from qsc.core.misc.grpc_config import channel
    channel = channel('%s:%d' % (args.rpc_host, args.rpc_port))
    consensus_mode = 'unknown'
    validators = []
    local_key_ids = []
    if args.config:
        try:
            with open(os.path.expanduser(args.config)) as config_file:
                node_config = yaml.safe_load(config_file) or {}
            if node_config.get('pos_enabled'):
                consensus_mode = 'BDPoS (validator)'
            else:
                consensus_mode = 'BDPoS (follower)'
            proposer_id = str(node_config.get('pos_proposer_id') or '').strip()
            if proposer_id:
                local_key_ids.append(proposer_id)
            for entry in node_config.get('pos_validators') or []:
                if isinstance(entry, dict) and entry.get('address'):
                    validators.append({'id': entry.get('key_id') or '',
                                       'address': entry['address']})
        except (OSError, yaml.YAMLError):
            pass
    nodes = []
    if args.nodes:
        try:
            with open(os.path.expanduser(args.nodes)) as nodes_file:
                loaded = yaml.safe_load(nodes_file) or []
            nodes = loaded.get('nodes', []) if isinstance(loaded, dict) else loaded
        except (OSError, yaml.YAMLError):
            nodes = []
    aliases = {}
    for item in args.peer_alias:
        if '=' in item:
            address, label = item.split('=', 1)
            aliases[address] = label
    app = create_app(qsc_pb2_grpc.PublicAPIStub(channel), args.refresh,
                     wallet_url=args.wallet_url,
                     peer_aliases=aliases,
                     peer_default_alias=args.peer_default_alias,
                     consensus_mode=consensus_mode,
                     nodes=nodes,
                     push_token=args.publish_token,
                     validators=validators,
                     local_key_ids=local_key_ids)
    if args.publish_to:
        if not args.publish_token:
            raise SystemExit('--publish-to needs --publish-token or QSC_NODES_PUSH_TOKEN')
        start_publisher(args.publish_to, args.publish_token, args.publish_interval, nodes)
    serve(app, host=args.bind, port=args.port)


if __name__ == '__main__':
    main()
