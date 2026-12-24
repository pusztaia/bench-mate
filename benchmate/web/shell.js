// @ts-check
// Shared app-bar behaviour for every page: the theme (light / dark / the system's), applied before
// first paint by the inline <head> snippet; gmTheme.set() changes it and broadcasts `gm-theme-changed`
// so pages that draw with resolved CSS colours (SVG charts) can re-render. It is chosen in Settings.
(function(){
  var BAR={dark:'#17110d',light:'#f3f0ea'};
  var media=window.matchMedia?matchMedia('(prefers-color-scheme: light)'):null;
  function systemTheme(){return media&&media.matches?'light':'dark';}
  function apply(theme, broadcast){
    document.documentElement.dataset.theme=theme;
    var meta=document.querySelector('meta[name="theme-color"]');
    if(meta)meta.setAttribute('content',BAR[theme]||BAR.dark);
    if(broadcast)document.dispatchEvent(new CustomEvent('gm-theme-changed',{detail:{theme:theme}}));
  }
  function choice(){try{return localStorage.getItem('gm-theme')||'system';}catch(e){return 'system';}}
  window.gmTheme={
    get:choice,
    set:function(value){
      try{if(value==='system')localStorage.removeItem('gm-theme');else localStorage.setItem('gm-theme',value);}catch(e){}
      apply(value==='system'?systemTheme():value,true);
    }
  };
  apply(document.documentElement.dataset.theme==='light'?'light':'dark',false);
  if(media&&media.addEventListener)media.addEventListener('change',function(){if(choice()==='system')apply(systemTheme(),true);});
})();

// Telegram lamp in the top bar (1.2, the bot replaced MATEbot): green = the bot polls Telegram, amber = it is
// connecting or Telegram is not reachable, red = an error (token refused, another program reads the bot); hidden
// when the bot is off or not set up.
(function(){
  var end=document.querySelector('.gm-bar-end');
  if(!end||!window.fetch)return;
  var lamp=document.createElement('span');
  lamp.className='gm-lamp gm-lamp-telegram';
  lamp.setAttribute('role','status');
  lamp.tabIndex=0;
  lamp.hidden=true;
  lamp.innerHTML='<i class="gm-lamp-dot" aria-hidden="true"></i><svg class="gm-icon gm-icon-s gm-lamp-icon" aria-hidden="true"><use href="icons/ui.svg#telegram"/></svg>';
  end.insertBefore(lamp,end.firstChild);
  function show(state,text){lamp.hidden=false;lamp.dataset.state=state;lamp.dataset.tip=text;lamp.setAttribute('aria-label',text);}
  function check(){
    fetch('/api/telegram',{cache:'no-store'}).then(function(r){return r.ok?r.json():Promise.reject();}).then(function(t){
      if(!t.configured||!t.on||t.disabled_by_env){lamp.hidden=true;return;}
      if(t.state==='ok')return show('on','Telegram bot: connected');
      if(t.state==='error')return show('off','Telegram bot: '+(t.error||'error'));
      show('warn','Telegram bot: '+(t.error||'connecting…'));
    }).catch(function(){lamp.hidden=true;});
  }
  check();
  setInterval(function(){if(!document.hidden)check();},30000);
  document.addEventListener('visibilitychange',function(){if(!document.hidden)check();});
})();

// gmConfirm({title, body, warning, confirm, cancel, danger}) -> Promise<boolean>: the app's own
// confirmation dialog (every machine write and every delete asks through it). `body` paragraphs are
// separated by a blank line; `icon` names the badge symbol (default by tone); `extra` is trusted HTML (a small picture) under the body; `ready` makes the confirm button green; `warning` is shown highlighted; Esc or Cancel answer false.
(function(){
  var dlg=null, done=null;
  function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
  function build(){
    dlg=document.createElement('dialog');
    dlg.className='gm-confirm';
    dlg.setAttribute('aria-labelledby','gmConfirmTitle');
    dlg.innerHTML='<form method="dialog"><div class="gm-confirm-head"><span class="gm-confirm-ico" aria-hidden="true"><svg class="gm-icon"><use href="icons/ui.svg#ask"/></svg></span><h2 class="gm-confirm-title" id="gmConfirmTitle"></h2></div><div class="gm-confirm-body"></div><div class="gm-confirm-extra" hidden></div>'
      +'<p class="gm-confirm-warn" hidden></p><div class="gm-confirm-actions">'
      +'<button class="gm-confirm-btn" value="cancel" data-cancel></button><button class="gm-confirm-btn primary" value="ok" data-ok></button></div></form>';
    document.body.appendChild(dlg);
    dlg.addEventListener('close',function(){var f=done;done=null;if(f)f(dlg.returnValue==='ok');});
  }
  window.gmConfirm=function(o){
    o=o||{};
    if(typeof HTMLDialogElement==='undefined')
      return Promise.resolve(window.confirm([o.title,o.body,o.warning].filter(Boolean).join('\n\n')));
    if(!dlg)build();
    if(done){var f=done;done=null;f(false);}
    dlg.querySelector('.gm-confirm-title').textContent=o.title||'Are you sure?';
    // the round badge: `icon` is a symbol of icons/ui.svg; else a trash can for a danger, a warning sign for a warning, a question mark
    dlg.querySelector('.gm-confirm-ico use').setAttribute('href','icons/ui.svg#'+(o.icon||(o.danger?'trash':o.warning?'warn':'ask')));
    dlg.dataset.tone=o.danger?'danger':o.warning?'warn':'';
    dlg.querySelector('.gm-confirm-body').innerHTML=String(o.body||'').split(/\n{2,}/).filter(Boolean)
      .map(function(t){return '<p>'+esc(t)+'</p>';}).join('');
    var extra=dlg.querySelector('.gm-confirm-extra');
    extra.hidden=!o.extra; extra.innerHTML=o.extra||'';
    var warn=dlg.querySelector('.gm-confirm-warn');
    warn.hidden=!o.warning; warn.textContent=o.warning||'';
    var ok=dlg.querySelector('[data-ok]'), cancel=dlg.querySelector('[data-cancel]');
    ok.textContent=o.confirm||'OK'; cancel.textContent=o.cancel||'Cancel';
    ok.classList.toggle('danger',!!o.danger); ok.classList.toggle('ready',!!o.ready&&!o.danger);ok.classList.toggle('wait',o.ready===false&&!o.danger);
    dlg.returnValue='';
    return new Promise(function(resolve){done=resolve;dlg.showModal();(o.danger?cancel:ok).focus();});
  };
})();

// The machine is away: an unplugged-plug icon instead of a sentence (Dashboard, Shot Viewer); `tip` is the whole message,
// shown on hover, tap or keyboard focus and read by screen readers.
window.gmOfflineIcon=function(tip){
  var el=document.createElement('span');
  el.className='gm-offline';
  el.tabIndex=0;
  el.setAttribute('role','img');
  el.setAttribute('aria-label',tip);
  el.dataset.tip=tip;
  el.innerHTML='<svg class="gm-icon gm-icon-s" aria-hidden="true"><use href="icons/ui.svg#unplugged"/></svg>';
  return el;
};

// GaggiMate lamp in the top bar: green = reachable,
// red = not reachable; its tooltip says which. GET /api/machine/state is cheap: the shared link's
// state, else a short TCP check (no websocket slot is taken for it).
// The lamp is also the way to the machine's own web interface: a click opens BenchMate's proxy port when it is on
// (Settings -> GaggiMate; it shares BenchMate's one connection), else the machine's own address. Every other link to the
// machine in BenchMate (Diagnose, Firmware, Settings) is an `a[data-machine-link]` with a lamp dot: this code sets its
// address and state, so each of them shows at once whether the machine can be reached.
(function(){
  var end=document.querySelector('.gm-bar-end');
  if(!end||!window.fetch)return;
  var lamp=document.createElement('a');
  lamp.className='gm-lamp gm-lamp-machine';
  lamp.setAttribute('data-machine-link','');
  lamp.target='_blank'; lamp.rel='noopener';
  lamp.hidden=true;
  lamp.innerHTML='<i class="gm-lamp-dot" aria-hidden="true"></i><span class="gm-lamp-mark" aria-hidden="true"></span>';
  end.insertBefore(lamp,end.firstChild);
  var known=null,proxy=null;   // known: the last /api/machine/state; proxy: the last /api/proxy
  function machineUrl(){
    if(proxy&&proxy.running&&proxy.port)return location.protocol+'//'+location.hostname+':'+proxy.port+'/';
    return known&&known.host?(/^https?:\/\//.test(known.host)?known.host:'http://'+known.host)+'/':'';
  }
  function paint(){
    var url=machineUrl(),on=!!(proxy&&proxy.running&&proxy.port);
    var where=known?String(known.host).replace(/^https?:\/\//,''):'';
    var text=!known?'':(known.reachable?'GaggiMate '+where+': reachable'+(known.mode_label?' · mode '+known.mode_label:'')
      :'GaggiMate '+where+': not reachable — switched off, or not on the network. The address is in Settings.')
      +(url?' Click: its own interface'+(on?' through BenchMate.':', straight from the machine.'):'');
    document.querySelectorAll('[data-machine-link]').forEach(function(a){
      a.hidden=!known;
      if(!known)return;
      if(url)a.href=url; else a.removeAttribute('href');
      a.dataset.state=known.reachable?'on':'off';
      a.setAttribute('aria-label',text); a.title=a===lamp?'':text;
      if(a===lamp)a.dataset.tip=text;
    });
  }
  function check(){
    var st=fetch('/api/machine/state',{cache:'no-store'}).then(function(r){return r.ok?r.json():Promise.reject();});
    var px=fetch('/api/proxy',{cache:'no-store'}).then(function(r){return r.ok?r.json():null;}).catch(function(){return null;});
    Promise.all([st,px]).then(function(v){known=v[0];proxy=v[1];paint();})
      .catch(function(){known=null;paint();});  // no server (files opened directly)
  }
  check();
  setInterval(function(){if(!document.hidden)check();},30000);
  document.addEventListener('visibilitychange',function(){if(!document.hidden)check();});
  document.addEventListener('gm-host-saved',check);
  document.addEventListener('gm-proxy-changed',function(e){proxy=e.detail;paint();});
  window.gmMachineCheck=check;
  window.gmMachinePaint=paint;   // a page that adds a machine link later asks for it to be filled in
})();

// Settings (the gear in the top bar): a side bar of six parts — the theme, the GaggiMate address every page uses,
// your location (your country, marked on the world maps), the default currency of a coffee's price, the AI services
// and the Telegram bot. Nothing has a Save button: a switch or a choice is saved at once, a text field when it is
// left (or on Enter); the head says Saving… / Saved. Saved by the server (POST /api/settings, POST /api/telegram);
// pages listen for `gm-host-saved` / `gm-location-saved` / `gm-currency-saved` / `gm-ai-saved`.
(function(){
  var btn=document.getElementById('settingsBtn');
  if(!btn)return;
  btn.innerHTML='<svg class="gm-icon" aria-hidden="true"><use href="icons/ui.svg#settings"/></svg>';
  var THEMES=[['light','Porcelain'],['dark','Espresso'],['system','System']];
  // the side bar: id, name, icon (a symbol of icons/ui.svg)
  var TABS=[
    ['gaggimate','GaggiMate','set-gaggimate'],
    ['coffee','Coffee','set-coffee'],
    ['ai','AI','set-ai'],
    ['telegram','Telegram','set-telegram'],
    ['appearance','Appearance','set-appearance'],
    ['location','Location','set-location'],
    ['data','Data','set-data']];
  // a title before the first tab of each group: [title, index of its first tab]
  var GROUPS=[['Machine',0],['Services',2],['This device',4],['This server',6]];
  var TAB_KEY='gm-settings-tab';
  var dlg=null;
  function q(sel){return dlg.querySelector(sel);}
  function esc(v){return String(v==null?'':v).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
  function setNote(id,text,kind){  // keeps the note's own look (gm-set-state)
    var n=q(id);n.textContent=text;n.className='gm-settings-note'+(n.id==='gmTgState'?' gm-set-state':'')+(kind?' '+kind:'');
  }
  function note(text,kind){setNote('#gmHostNote',text,kind);}
  function locNote(text,kind){setNote('#gmLocationNote',text,kind);}
  function curNote(text,kind){setNote('#gmCurrencyNote',text,kind);}
  function aiNote(text,kind){setNote('#gmAiNote',text,kind);}
  function post(path,body){
    return fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
      .then(function(r){return r.json().catch(function(){return {};}).then(function(b){if(!r.ok)throw new Error(b&&b.error||'The server answered '+r.status+'.');return b;});});
  }

  // -- Saving… / Saved in the head -------------------------------------------------------------------------------
  var savedTimer=null;
  function status(state){
    var s=q('#gmSetSaved');
    clearTimeout(savedTimer);
    s.className='gm-set-saved '+state;
    s.textContent=state==='saving'?'Saving…':state==='saved'?'Saved':state==='error'?'Not saved':'';
    if(state==='saved')savedTimer=setTimeout(function(){s.className='gm-set-saved';s.textContent='';},2400);
  }
  // one setting's saver: called on every change, it waits `delay` ms for more, sends one request at a time and sends
  // again when something changed meanwhile; `run` resolves true (saved), false (failed: its note says why) or null
  // (nothing to save)
  function saver(run){
    var timer=null,busy=false,again=false;
    function go(){
      if(busy){again=true;return;}
      busy=true;
      Promise.resolve().then(run).then(function(/** @type {any} */ ok){if(ok!==null)status(ok===false?'error':'saved');},function(){status('error');})
        .then(function(){busy=false;if(again){again=false;go();}});
    }
    var fn=function(delay){clearTimeout(timer);timer=setTimeout(go,delay||0);};
    fn.pending=function(){return busy||again;};
    return fn;
  }

  // -- tabs ------------------------------------------------------------------------------------------------------
  function showTab(id,focusTab){
    if(!TABS.some(function(t){return t[0]===id;}))id='gaggimate';
    dlg.querySelectorAll('.gm-set-tab').forEach(function(t){
      var on=t.dataset.tab===id;
      t.setAttribute('aria-selected',String(on));t.tabIndex=on?0:-1;
      if(on&&focusTab)t.focus();
      if(on)t.scrollIntoView({block:'nearest',inline:'nearest'});
    });
    dlg.querySelectorAll('.gm-set-panel').forEach(function(p){p.hidden=p.dataset.panel!==id;});
    q('.gm-set-panels').scrollTop=0;
    try{localStorage.setItem(TAB_KEY,id);}catch(e){}
  }
  function lastTab(){try{return localStorage.getItem(TAB_KEY)||'gaggimate';}catch(e){return 'gaggimate';}}

  // -- Appearance ------------------------------------------------------------------------------------------------
  function renderTheme(){
    var current=window.gmTheme?gmTheme.get():'system';
    dlg.querySelectorAll('[data-theme-choice]').forEach(function(b){b.setAttribute('aria-checked',String(b.dataset.themeChoice===current));});
  }

  // -- GaggiMate: the original interface through BenchMate (GET / POST /api/proxy; off until switched on) -----------
  function proxyShow(st){
    var n=q('#gmProxyNote'),url=location.protocol+'//'+location.hostname+':'+st.port+'/';
    q('#gmProxyOn').checked=!!st.enabled;
    if(st.error){n.className='gm-settings-note error';n.textContent='Not started: '+st.error+'.';}
    else if(st.running){
      n.className='gm-settings-note ok';
      n.innerHTML='On · <a class="gm-lamp gm-lamp-machine" data-machine-link href="'+esc(url)+'" target="_blank" rel="noopener" aria-label="GaggiMate\'s own interface" title="'+esc(url)+'"><i class="gm-lamp-dot" aria-hidden="true"></i><span class="gm-lamp-mark" aria-hidden="true"></span></a> · '+st.clients+' browser'+(st.clients===1?'':'s')+' connected. There is no login: anyone on this network who opens it can control the machine.';
    }else{n.className='gm-settings-note';n.textContent='Off.';}
    if(st.target_error){n.className='gm-settings-note error';n.innerHTML+='<br>The proxy would refuse the saved machine address: '+esc(st.target_error)+'.';}  // (resolved server-side: only the allowed networks)
    document.dispatchEvent(new CustomEvent('gm-proxy-changed',{detail:st}));
  }
  function proxyLoad(){
    fetch('/api/proxy',{cache:'no-store'}).then(function(r){return r.ok?r.json():Promise.reject();}).then(proxyShow).catch(function(){q('#gmProxyOn').disabled=true;});
  }
  function proxySwitch(){
    var box=q('#gmProxyOn'),on=box.checked;
    status('saving');
    post('/api/proxy',{enabled:on}).then(function(st){proxyShow(st);status(st.error?'error':'saved');}).catch(function(e){
      box.checked=!on;var n=q('#gmProxyNote');n.className='gm-settings-note error';n.textContent='Not changed: '+e.message;status('error');
    });
  }

  // -- GaggiMate: the address (saved when the field is left or on Enter; the server checks it) ----------------
  function showState(){
    fetch('/api/machine/state',{cache:'no-store'}).then(function(r){return r.ok?r.json():Promise.reject();}).then(function(st){
      if(q('#gmHostNote').dataset.locked)return;
      note(st.reachable?'Reachable'+(st.mode_label?' · mode '+st.mode_label:''):'Not reachable right now (switched off, or another address?)',st.reachable?'ok':'warn');
    }).catch(function(){});
  }
  var saved={host:null,country:null,city:null,currency:null};  // what the server has, so an unchanged field sends nothing
  var LOCAL_FIELDS=['#gmHost','#gmCountry','#gmCity','#gmCurrency'];
  function load(){
    var input=q('#gmHost');
    delete input.dataset.edited;
    note('');
    delete q('#gmHostNote').dataset.locked;
    fetch('/api/settings',{cache:'no-store'}).then(function(r){return r.ok?r.json():Promise.reject();}).then(function(st){
      LOCAL_FIELDS.forEach(function(sel){q(sel).disabled=false;});
      var home=st.home_location||{};
      saved={host:st.gaggimate_host||'',country:home.country||'',city:home.city||'',currency:st.currency||''};
      if(!input.dataset.edited)input.value=saved.host;  // a late answer must not overwrite typing
      if(!q('#gmCountry').dataset.edited){q('#gmCountry').value=saved.country;q('#gmCity').value=saved.city;}
      if(!q('#gmCurrency').dataset.edited)q('#gmCurrency').value=saved.currency;
      showState();
    }).catch(function(){
      LOCAL_FIELDS.forEach(function(sel){q(sel).disabled=true;});
      note('The local server is not running: start server.py to change the address.','error');
    });
  }
  var saveHost=saver(function(){
    var input=q('#gmHost'),host=input.value.trim();
    if(saved.host===null||host===saved.host)return null;
    status('saving');
    q('#gmHostNote').dataset.locked='1';
    return post('/api/settings',{gaggimate_host:host}).then(function(b){
      saved.host=b.gaggimate_host;
      if(input.value.trim()===host){input.value=b.gaggimate_host;delete input.dataset.edited;}
      note('Saved · every page now uses the GaggiMate at '+b.gaggimate_host+'.','ok');
      document.dispatchEvent(new CustomEvent('gm-host-saved',{detail:{host:b.gaggimate_host}}));
      if(window.gmMachineCheck)gmMachineCheck();
      delete q('#gmHostNote').dataset.locked;
      setTimeout(showState,1500);
      return true;
    }).catch(function(e){note('Not saved: '+e.message,'error');delete q('#gmHostNote').dataset.locked;return false;});
  });

  // -- Location: a country and a city of places.json (the server checks them and finds the coordinates) ---------
  var saveLocation=saver(function(){
    var country=q('#gmCountry').value.trim(),city=q('#gmCity').value.trim();
    if(saved.country===null||(country===saved.country&&city===saved.city))return null;
    status('saving');
    return post('/api/settings',{home_location:country?{country:country,city:city}:null}).then(function(b){
      var home=b.home_location;
      saved.country=home?home.country:'';saved.city=home?home.city:'';
      if(q('#gmCountry').value.trim()===country&&q('#gmCity').value.trim()===city){
        q('#gmCountry').value=saved.country;q('#gmCity').value=saved.city;delete q('#gmCountry').dataset.edited;
      }
      locNote(home?'Saved · your country on the world maps: '+home.country+' ('+home.city+').':'Removed · no country is marked on the world maps.','ok');
      document.dispatchEvent(new CustomEvent('gm-location-saved',{detail:{location:home}}));
      return true;
    }).catch(function(e){locNote('Not saved: '+e.message,'error');return false;});
  });
  var places=null;
  function opts(list){return list.map(function(n){return '<option value="'+esc(n)+'">';}).join('');}
  // the suggestions: every country once, then the cities of the country typed (capital first)
  function loadPlaces(){
    if(places)return;
    places={};
    fetch('places.json').then(function(r){return r.ok?r.json():Promise.reject();}).then(function(t){
      places=t.countries;
      q('#gmCountries').innerHTML=opts(Object.keys(places));
      cityList();
    }).catch(function(){places=null;});
  }
  function cityList(){
    var want=q('#gmCountry').value.trim().toLowerCase(),name=null;
    if(places)Object.keys(places).forEach(function(c){if(c.toLowerCase()===want)name=c;});
    q('#gmCities').innerHTML=name?opts(places[name].map(function(r){return r[0];})):'';
    q('#gmCity').placeholder=name&&places[name].length?places[name][0][0]+' (empty: the capital)':'City';
  }

  // -- Coffee: the currency of a price that has none (the cost per dose on Beans, a new coffee's default) --------
  var saveCurrency=saver(function(){
    var value=q('#gmCurrency').value.trim();
    if(saved.currency===null||value===saved.currency)return null;
    status('saving');
    return post('/api/settings',{currency:value}).then(function(b){
      saved.currency=b.currency||'';
      if(q('#gmCurrency').value.trim()===value){q('#gmCurrency').value=saved.currency;delete q('#gmCurrency').dataset.edited;}
      curNote(b.currency?'Saved · prices without a currency are shown in '+b.currency+'.':'Removed · prices without a currency show none.','ok');
      document.dispatchEvent(new CustomEvent('gm-currency-saved',{detail:{currency:b.currency||''}}));
      return true;
    }).catch(function(e){curNote('Not saved: '+e.message,'error');return false;});
  });

  // -- AI: the services asked in this order (the first that answers wins), each on or off, its model and
  // OmniRoute's address; the keys are files on the server, only whether one is there is shown. GET /api/ai,
  // POST /api/settings {ai}, POST /api/ai/test {provider} (one small request to that service only, on the button).
  var ai=null;  // {order, off: {id: true}, models: {id: name}, url, shots, timeout, timeoutDefault, providers: {id: overview row}}
  // how long to wait for OmniRoute is a setting too (omniroute_timeout_s, 10-600 s; the default is not stored)
  function aiBody(){return {ai:{order:ai.order,off:Object.keys(ai.off),models:ai.models,omniroute_url:ai.url,suggest_shots:ai.shots,omniroute_timeout_s:ai.timeout===ai.timeoutDefault?'':ai.timeout}};}
  function aiFromOverview(ov){
    var st={order:ov.order.slice(),off:{},models:{},url:'',shots:ov.suggest_shots||6,timeoutDefault:ov.omniroute_timeout_default||300,providers:{}};
    st.timeout=ov.omniroute_timeout_s||st.timeoutDefault;
    ov.providers.forEach(function(p){
      st.providers[p.id]=p;
      if(!p.on)st.off[p.id]=true;
      if(p.model&&p.model!==p.default_model)st.models[p.id]=p.model;
      if(p.id==='omniroute')st.url=p.url||'';
    });
    return st;
  }
  function aiCollect(){  // what is typed, into the state (before a redraw or a save)
    if(!ai)return;
    var sh=q('#gmAiShots');if(sh)ai.shots=+sh.value||6;
    var tm=q('#gmAiTimeout');if(tm){var n=parseInt(tm.value,10);ai.timeout=n>=10&&n<=600?n:ai.timeoutDefault;}
    dlg.querySelectorAll('.gm-ai-row').forEach(function(row){
      var id=row.dataset.p,m=row.querySelector('.gm-ai-model'),u=row.querySelector('.gm-ai-url');
      if(m){var v=m.value.trim();if(v)ai.models[id]=v;else delete ai.models[id];}
      if(u)ai.url=u.value.trim();
    });
  }
  function aiState(p){
    if(p.id==='omniroute'){
      var miss=p.missing.length?'needs '+p.missing.join(' and '):'ready';
      return {text:miss+' · '+(p.key?'key file found':'no key file (optional)'),cls:p.missing.length?'missing':'ready'};
    }
    return {text:p.key?'key file found · ready':'no key file ('+p.key_file.split('/').pop()+')',cls:p.key?'ready':'missing'};
  }
  function aiRender(){
    var shotsSel=q('#gmAiShots');if(shotsSel&&ai)shotsSel.value=String(ai.shots);
    var waitIn=q('#gmAiTimeout');if(waitIn&&ai)waitIn.value=String(ai.timeout);
    var list=q('#gmAiList'),act=document.activeElement,keep=null;
    if(act&&list.contains(act)){  // a redraw keeps the focus where it was
      var row=act.closest('.gm-ai-row');
      keep={p:row&&row.dataset.p,cls:['gm-ai-model','gm-ai-url','gm-switch'].filter(function(c){return act.classList.contains(c);})[0],
        data:['aiUp','aiDown','aiTest'].filter(function(k){return k in act.dataset;})[0]};
    }
    list.innerHTML=ai.order.map(function(id,i){
      var p=ai.providers[id],on=!ai.off[id],st=aiState(p);
      return '<div class="gm-ai-row'+(on?'':' off')+'" data-p="'+id+'">'
        +'<div class="gm-ai-top"><span class="gm-ai-rank">'+(i+1)+'</span>'
        +'<span class="gm-ai-name"><b>'+esc(p.label)+'</b><span class="gm-ai-state '+st.cls+'">'+esc(st.text)+(p.search?' · web search':'')+'</span></span>'
        +'<span class="gm-ai-btns"><button type="button" data-ai-up aria-label="Ask '+esc(p.label)+' earlier" title="Ask earlier"'+(i?'':' disabled')+'>↑</button>'
        +'<button type="button" data-ai-down aria-label="Ask '+esc(p.label)+' later" title="Ask later"'+(i<ai.order.length-1?'':' disabled')+'>↓</button>'
        +'<button type="button" data-ai-test title="Send one small request to '+esc(p.label)+'">Test</button></span>'
        +'<input type="checkbox" role="switch" class="gm-switch" data-ai-on aria-label="'+esc(p.label)+' on"'+(on?' checked':'')+'></div>'
        +'<div class="gm-ai-fields">'
        +(id==='omniroute'?'<label>Address<input class="gm-ai-url" value="'+esc(ai.url)+'" placeholder="http://192.168.1.10:20128/v1" spellcheck="false" autocomplete="off" inputmode="url"></label>':'')
        +'<label>Model<input class="gm-ai-model" value="'+esc(ai.models[id]||'')+'" placeholder="'+esc(p.default_model||'the model name in OmniRoute')+'" spellcheck="false" autocomplete="off"></label>'
        +'</div><p class="gm-settings-note gm-ai-test" role="status"></p></div>';
    }).join('');
    list.querySelectorAll('.gm-ai-row').forEach(function(row){
      var id=row.dataset.p;
      row.querySelector('[data-ai-on]').addEventListener('change',function(e){aiCollect();if(e.target.checked)delete ai.off[id];else ai.off[id]=true;aiRender();saveAi();});
      row.querySelector('[data-ai-up]').addEventListener('click',function(){aiMove(id,-1);});
      row.querySelector('[data-ai-down]').addEventListener('click',function(){aiMove(id,1);});
      row.querySelector('[data-ai-test]').addEventListener('click',function(){aiTest(id);});
      row.querySelectorAll('input:not([type=checkbox])').forEach(function(inp){
        inp.addEventListener('change',function(){saveAi();});
        inp.addEventListener('keydown',function(e){if(e.key==='Enter'){e.preventDefault();saveAi();}});
      });
    });
    if(keep){
      var r=list.querySelector('.gm-ai-row[data-p="'+keep.p+'"]'),el=null;
      if(r&&keep.cls)el=r.querySelector('.'+keep.cls);
      if(r&&keep.data)el=r.querySelector('[data-'+keep.data.replace(/[A-Z]/g,function(c){return '-'+c.toLowerCase();})+']');
      if(el&&!el.disabled)el.focus();
    }
  }
  function aiMove(id,step){
    aiCollect();
    var i=ai.order.indexOf(id),j=i+step;
    if(j<0||j>=ai.order.length)return;
    ai.order.splice(i,1);ai.order.splice(j,0,id);aiRender();saveAi();
  }
  var aiSent=null;  // the last body the server has, so an unchanged field sends nothing
  var saveAi=saver(function(){
    if(!ai)return null;
    aiCollect();
    var body=aiBody(),key=JSON.stringify(body);
    if(key===aiSent)return null;
    status('saving');
    return post('/api/settings',body).then(function(b){
      aiSent=key;
      var fresh=aiFromOverview(b.ai);
      ai.providers=fresh.providers;  // only the services' state: the order and switches stay as they are shown
      aiRender();
      aiNote(b.ai.usable.length?'Asked in this order: '+b.ai.usable.map(function(id){return ai.providers[id].label;}).join(' → ')+'.':'No service is on and set up: the AI features are off.',b.ai.usable.length?'':'warn');
      document.dispatchEvent(new CustomEvent('gm-ai-saved',{detail:b.ai}));
      return true;
    }).catch(function(e){aiNote('Not saved: '+e.message,'error');return false;});
  });
  // Test: the saved settings are what is tested, so a change still on its way is saved first
  function aiTest(id){
    saveAi();
    var go=function(){
      if(saveAi.pending())return setTimeout(go,150);
      var r=q('.gm-ai-row[data-p="'+id+'"]'),out=r.querySelector('.gm-ai-test'),b=r.querySelector('[data-ai-test]');
      b.disabled=true;out.className='gm-settings-note gm-ai-test';out.textContent='Asking '+ai.providers[id].label+'…';
      post('/api/ai/test',{provider:id})
        .then(function(res){out.textContent='Answered · '+res.model+' · '+(res.ms/1000).toFixed(1)+' s';out.className='gm-settings-note gm-ai-test ok';})
        .catch(function(e){out.textContent=e.message;out.className='gm-settings-note gm-ai-test error';})
        .then(function(){var n=q('.gm-ai-row[data-p="'+id+'"] [data-ai-test]');if(n)n.disabled=false;});
    };
    setTimeout(go,50);
  }
  function loadAi(){
    aiNote('');
    fetch('/api/ai',{cache:'no-store'}).then(function(r){return r.ok?r.json():Promise.reject();}).then(function(ov){
      ai=aiFromOverview(ov);aiSent=null;aiRender();
      aiCollect();aiSent=JSON.stringify(aiBody());
    }).catch(function(){ai=null;q('#gmAiList').innerHTML='';aiNote('The local server is not running: start server.py to change these.','error');});
  }

  // -- Telegram: on, the notifications, quiet hours, the digest's day (POST /api/telegram); Test and Reconnect ---
  function tgShow(t){
    var s=!t.configured?'Not set up: the '+t.missing.join(' and ')+' file'+(t.missing.length>1?'s are':' is')+' missing.':t.disabled_by_env?'Switched off on the server (BENCHMATE_TELEGRAM=0).':
      t.state==='ok'?'Connected.':t.state==='off'?'Off.':(t.error||t.state);
    var kind=!t.configured||t.disabled_by_env?'warn':t.state==='ok'?'ok':t.state==='off'?'':t.state==='error'?'error':'warn';
    setNote('#gmTgState',s+(t.node?'':' Node.js is missing: no diagnosis in the messages.'),kind);
  }
  function tgFill(t){
    q('#gmTgOn').checked=!!t.on;
    dlg.querySelectorAll('[data-tg-notify]').forEach(function(b){b.checked=!!(t.notify&&t.notify[b.dataset.tgNotify]);});
    if(t.quiet){q('#gmTgQuietFrom').value=t.quiet.from;q('#gmTgQuietTo').value=t.quiet.to;}
    if(t.digest_day){q('#gmTgDay').value=String(t.digest_day.weekday);q('#gmTgTime').value=t.digest_day.time;}
    tgShow(t);
  }
  function tgCall(path,body){
    return body?post(path,body):fetch(path,{cache:'no-store'}).then(function(r){return r.ok?r.json():Promise.reject(new Error('Not available.'));});
  }
  function tgBody(){
    var notify={};dlg.querySelectorAll('[data-tg-notify]').forEach(function(b){notify[b.dataset.tgNotify]=b.checked;});
    return {on:q('#gmTgOn').checked,notify:notify,quiet:{from:q('#gmTgQuietFrom').value,to:q('#gmTgQuietTo').value},
      digest_day:{weekday:Number(q('#gmTgDay').value),time:q('#gmTgTime').value}};
  }
  var tgLoaded=false;
  var saveTg=saver(function(){
    if(!tgLoaded)return null;
    status('saving');
    // the answer only updates the state line: the switches stay as shown, a newer change is sent after this one
    return tgCall('/api/telegram',tgBody()).then(function(t){tgShow(t);return true;})
      .catch(function(e){setNote('#gmTgState','Not saved: '+(e&&e.message&&e.message!=='Failed to fetch'?e.message:'the server did not answer.'),'error');return false;});
  });
  function tgRun(work,fail,done){  // Test / Reconnect: one at a time, after a change still on its way is saved
    var btns=['#gmTgTest','#gmTgReconnect'].map(q);
    btns.forEach(function(b){b.disabled=true;});
    var go=function(){
      if(saveTg.pending())return setTimeout(go,150);
      work().then(done).catch(function(e){setNote('#gmTgState',e&&e.message&&e.message!=='Failed to fetch'?e.message:fail,'error');})
        .then(function(){btns.forEach(function(b){b.disabled=false;});});
    };
    go();
  }
  function tgLoad(){
    tgLoaded=false;
    tgCall('/api/telegram').then(function(t){tgFill(t);tgLoaded=true;}).catch(function(){setNote('#gmTgState','Not available.','');});
  }

  // -- the dialog ------------------------------------------------------------------------------------------------
  function sw(attrs,label){return '<input type="checkbox" role="switch" class="gm-switch gm-ios" '+attrs+' aria-label="'+esc(label)+'">';}
  function item(label,sub,control){
    return '<div class="gm-set-item"><div class="gm-set-text"><span class="gm-set-label">'+label+'</span>'+(sub?'<span class="gm-set-sub">'+sub+'</span>':'')+'</div>'+control+'</div>';
  }
  function field(id,label,sub,control){  // a row whose control is a field: the label names it
    return '<div class="gm-set-item"><div class="gm-set-text"><label class="gm-set-label" for="'+id+'">'+label+'</label>'+(sub?'<span class="gm-set-sub">'+sub+'</span>':'')+'</div>'+control+'</div>';
  }
  function help(summary,html){return '<details class="gm-set-help"><summary>'+summary+'</summary><div>'+html+'</div></details>';}
  function panel(id,title,lead,html){
    return '<section class="gm-set-panel" role="tabpanel" id="gmSetPanel-'+id+'" aria-labelledby="gmSetTab-'+id+'" data-panel="'+id+'" hidden>'
      +'<h3>'+title+'</h3>'+(lead?'<p class="gm-set-lead">'+lead+'</p>':'')+html+'</section>';
  }
  var SECRETS='create them with <code>podman secret create</code>';
  function build(){
    dlg=document.createElement('dialog');
    dlg.className='gm-settings';
    dlg.setAttribute('aria-labelledby','gmSettingsTitle');
    dlg.innerHTML='<div class="gm-settings-head"><h2 id="gmSettingsTitle">Settings</h2><span class="gm-set-saved" id="gmSetSaved" role="status" aria-live="polite"></span>'
      +'<button class="gm-close" type="button" data-close aria-label="Close" title="Close">✕</button></div>'
      +'<div class="gm-settings-body"><nav class="gm-set-nav" role="tablist" aria-label="Settings" aria-orientation="vertical">'
      +TABS.map(function(t,i){
        var g=GROUPS.filter(function(x){return x[1]===i;})[0];
        return (g?'<div class="gm-set-grp" role="presentation">'+g[0]+'</div>':'')+'<button type="button" role="tab" class="gm-set-tab" id="gmSetTab-'+t[0]+'" aria-controls="gmSetPanel-'+t[0]+'" data-tab="'+t[0]+'" aria-selected="false" tabindex="-1">'
          +'<svg class="gm-icon" aria-hidden="true"><use href="icons/ui.svg#'+t[2]+'"/></svg>'
          +'<span>'+t[1]+'</span></button>';
      }).join('')+'</nav><div class="gm-set-panels">'
      +panel('gaggimate','GaggiMate','The machine every page, the shot sync and the Telegram bot use.',
        '<h4>Connection</h4><div class="gm-set-group">'
        +field('gmHost','Address','IP or host name. Saved when you leave the field or press Enter.','<input id="gmHost" class="gm-set-wide" placeholder="gaggimate.local" autocomplete="off" spellcheck="false" inputmode="url">')
        +'</div><p class="gm-settings-note" id="gmHostNote" role="status"></p>'
        +'<h4>The machine\'s own interface</h4><div class="gm-set-group">'
        +item('Open it through BenchMate','The GaggiMate\'s original web interface on its own port, sharing the one connection BenchMate keeps to the machine: no dropouts from several open pages.',sw('id="gmProxyOn"','The GaggiMate\'s own interface through BenchMate'))
        +'</div><p class="gm-settings-note" id="gmProxyNote" role="status"></p>')
      +panel('coffee','Coffee','Prices and defaults for your coffees.',
        '<h4>Prices</h4><div class="gm-set-group">'
        +field('gmCurrency','Currency of prices','Used for a coffee whose price has no currency (the cost per shot on Beans) and filled in for a new coffee.','<input id="gmCurrency" placeholder="HUF" maxlength="8" autocomplete="off" spellcheck="false">')
        +'</div><p class="gm-settings-note" id="gmCurrencyNote" role="status"></p>')
      +panel('ai','AI','Explain this shot, the AI coach, the profile suggestion and reading a coffee on Beans ask these in this order; the first that answers is used. Nothing is sent until you press one of those buttons (or Test).',
        '<h4>Order of asking</h4><div class="gm-ai-list" id="gmAiList"></div>'
        +'<h4>Behaviour</h4><div class="gm-set-group">'
        +field('gmAiShots','Shots in a profile suggestion','The newest shots of the coffee that go to the AI (at most this many; fewer is a quicker request).','<select id="gmAiShots"><option>3</option><option>4</option><option>5</option><option>6</option></select>')
        +field('gmAiTimeout','OmniRoute wait','Seconds to wait for its answer before asking the next service (10 to 600).','<input id="gmAiTimeout" type="number" min="10" max="600" step="10" inputmode="numeric">')
        +'</div><p class="gm-settings-note" id="gmAiNote" role="status"></p>'
        +help('How to set up a key','<p>The keys are Podman secrets on the server, never typed here: <code>benchmate-gemini-api-key</code>, <code>benchmate-groq-api-key</code> and (if OmniRoute asks for one) <code>benchmate-omniroute-api-key</code> ('+SECRETS+'). Only Gemini can search the web (Beans).</p>'))
      +panel('telegram','Telegram','Your own bot: the questionnaire after a shot, the machine’s state and notifications.',
        '<p class="gm-settings-note gm-set-state" id="gmTgState" role="status"></p>'
        +'<div class="gm-set-group">'+item('Telegram bot','Reads your chat while on.',sw('id="gmTgOn"','Telegram bot on'))+'</div>'
        +'<h4>Notifications</h4><div class="gm-set-group">'
        +[['shot','Questionnaire after a shot',''],['ready','Ready after a wake-up','After /wake or when the machine wakes by itself. Sent in quiet hours too.'],['offline','GaggiMate offline','After 1 minute, and when it is back.'],['warn','Water tank and scale battery','When the machine warns for 30 s; once until it clears.'],
          ['backflush','Backflush due','At most once a day, after 08:00.'],['firmware','New firmware','Once per version.'],['digest','Weekly digest','']]
          .map(function(k){return item(k[1],k[2],sw('data-tg-notify="'+k[0]+'"',k[1]));}).join('')
        +'</div><h4>Timing</h4><div class="gm-set-group">'
        +item('Quiet hours','Only the questionnaire, answers and Ready are sent then.','<span class="gm-set-inline"><input type="time" id="gmTgQuietFrom" aria-label="Quiet from"><span>–</span><input type="time" id="gmTgQuietTo" aria-label="Quiet to"></span>')
        +item('Weekly digest on','','<span class="gm-set-inline"><select id="gmTgDay" aria-label="Digest day">'+['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'].map(function(d,i){return '<option value="'+i+'">'+d+'</option>';}).join('')+'</select><input type="time" id="gmTgTime" aria-label="Digest time"></span>')
        +'</div><div class="gm-set-actions"><button class="gm-confirm-btn" type="button" id="gmTgTest">Send test message</button><button class="gm-confirm-btn" type="button" id="gmTgReconnect">Reconnect</button></div>'
        +help('How to set it up','<p>The bot token and chat id are Podman secrets on the server, never typed here: <code>benchmate-telegram-bot-token</code> and <code>benchmate-telegram-chat-id</code> ('+SECRETS+'). Only that chat can use the bot; it writes to the GaggiMate only after you press Yes (Wake, Sleep, a profile) or Save &amp; write to GaggiMate.</p>'))
      +panel('appearance','Appearance','How the pages look on this device.',
        '<div class="gm-seg" role="radiogroup" aria-label="Theme">'
        +THEMES.map(function(t){return '<button type="button" role="radio" data-theme-choice="'+t[0]+'">'+t[1]+'</button>';}).join('')
        +'</div><p class="gm-settings-hint">System follows your device’s light or dark setting.</p>')
      +panel('location','Your location','Your country is marked on the coffee world maps (Beans, Shots → Insights). Kept on this server only.',
        '<h4>Home</h4><div class="gm-set-group">'
        +field('gmCountry','Country','','<input id="gmCountry" list="gmCountries" placeholder="Hungary" autocomplete="off" spellcheck="false">')
        +field('gmCity','City','Empty: the capital.','<input id="gmCity" list="gmCities" placeholder="City" autocomplete="off" spellcheck="false">')
        +'</div><datalist id="gmCountries"></datalist><datalist id="gmCities"></datalist>'
        +'<p class="gm-settings-note" id="gmLocationNote" role="status"></p>'
        +help('How it is saved','<p>Saved when you pick one or leave the field. Empty the country to remove it.</p>'))
      +panel('data','Data','Everything BenchMate keeps is a file under data/ on this server.',
        '<h4>Full backup</h4><div class="gm-set-group">'
        +item('In the backup','Shots, ratings, coffees, profiles, settings.','<span class="gm-set-value" id="gmBkFiles">–</span>')
        +item('Size before packing','The ZIP is smaller.','<span class="gm-set-value" id="gmBkSize">–</span>')
        +'</div><div class="gm-set-actions"><a class="gm-confirm-btn primary" id="gmBkBtn" href="/api/backup/download" download>Download full backup</a></div>'
        +'<p class="gm-settings-note" id="gmBkNote" role="status" aria-live="polite"></p>'
        +help('How to restore','<p>By hand: stop the app, unzip the backup next to the data folder (it holds <code>data/…</code>), give it back to the app’s user (<code>chown -R 1000:1000 data</code>) and start the app. Nothing leaves this server: the ZIP is packed here and your browser saves it to this device.</p>'))
      +'</div></div>'
      +'<p class="gm-settings-foot" id="gmSetVersion"></p>';
    document.body.appendChild(dlg);
    q('[data-close]').addEventListener('click',function(){dlg.close();});
    dlg.addEventListener('click',function(e){if(e.target===dlg)dlg.close();});  // a click on the backdrop
    // tabs: a click, or the arrow keys / Home / End in the side bar
    var tabs=Array.prototype.slice.call(dlg.querySelectorAll('.gm-set-tab'));
    tabs.forEach(function(t,i){
      t.addEventListener('click',function(){showTab(t.dataset.tab);});
      t.addEventListener('keydown',function(e){
        var j={ArrowDown:i+1,ArrowRight:i+1,ArrowUp:i-1,ArrowLeft:i-1,Home:0,End:tabs.length-1}[e.key];
        if(j===undefined)return;
        e.preventDefault();showTab(tabs[(j+tabs.length)%tabs.length].dataset.tab,true);
      });
    });
    bkWire();
    dlg.querySelectorAll('[data-theme-choice]').forEach(function(b){
      b.addEventListener('click',function(){if(window.gmTheme)gmTheme.set(b.dataset.themeChoice);renderTheme();status('saved');});
    });
    // a text field: saved when it is left (change) or on Enter
    function onCommit(sel,fn){
      q(sel).addEventListener('change',function(){fn();});
      q(sel).addEventListener('keydown',function(e){if(e.key==='Enter'){e.preventDefault();fn();}});
      q(sel).addEventListener('input',function(){q(sel).dataset.edited='1';});
    }
    q('#gmAiShots').addEventListener('change',function(){saveAi();});
    q('#gmAiTimeout').addEventListener('change',function(){saveAi();});
    q('#gmAiTimeout').addEventListener('keydown',function(e){if(e.key==='Enter'){e.preventDefault();saveAi();}});
    onCommit('#gmHost',saveHost);
    q('#gmProxyOn').addEventListener('change',proxySwitch);
    onCommit('#gmCurrency',saveCurrency);
    q('#gmCountry').addEventListener('input',function(){q('#gmCountry').dataset.edited='1';cityList();});
    q('#gmCity').addEventListener('input',function(){q('#gmCountry').dataset.edited='1';});
    q('#gmCountry').addEventListener('change',function(){cityList();q('#gmCity').value='';saveLocation(400);});  // the city of the old country goes
    q('#gmCity').addEventListener('change',function(){saveLocation(400);});
    ['#gmCountry','#gmCity'].forEach(function(sel){
      q(sel).addEventListener('keydown',function(e){if(e.key==='Enter'){e.preventDefault();saveLocation();}});
      q(sel).addEventListener('focus',loadPlaces);
    });
    // Telegram: a switch or a choice is saved at once; a time a moment later (its spin buttons change it often)
    q('#gmTgOn').addEventListener('change',function(){saveTg();});
    dlg.querySelectorAll('[data-tg-notify]').forEach(function(b){b.addEventListener('change',function(){saveTg();});});
    q('#gmTgDay').addEventListener('change',function(){saveTg();});
    ['#gmTgQuietFrom','#gmTgQuietTo','#gmTgTime'].forEach(function(sel){q(sel).addEventListener('change',function(){saveTg(700);});});
    q('#gmTgTest').addEventListener('click',function(){
      tgRun(function(){return tgCall('/api/telegram/test',{});},'Not sent.',function(r){setNote('#gmTgState',r.ok?'Test message sent.':(r.error||'Not sent.'),r.ok?'ok':'error');});
    });
    q('#gmTgReconnect').addEventListener('click',function(){tgRun(function(){return tgCall('/api/telegram/reconnect',{});},'Could not reconnect.',tgFill);});
  }
  // Data: what a full backup would hold now; the download itself is the link (GET /api/backup/download, a ZIP)
  var bkTimer=null;
  function bkSize(n){return n>=1048576?(n/1048576).toFixed(1)+' MB':(n?Math.max(1,Math.round(n/1024)):0)+' KB';}
  function bkLoad(){
    fetch('/api/backup/status',{cache:'no-store'}).then(function(r){return r.ok?r.json():Promise.reject();}).then(function(st){
      q('#gmBkFiles').textContent=st.files+(st.files===1?' file':' files');q('#gmBkSize').textContent=bkSize(st.bytes);
    }).catch(function(){q('#gmBkFiles').textContent='–';q('#gmBkSize').textContent='–';});
  }
  function bkWire(){
    q('#gmBkBtn').addEventListener('click',function(e){
      var b=q('#gmBkBtn');
      if(b.getAttribute('aria-disabled')==='true'){e.preventDefault();return;}
      b.setAttribute('aria-disabled','true');
      setNote('#gmBkNote','Packing… your browser saves the ZIP as soon as it is ready (a large shot archive takes a little while).','');
      clearTimeout(bkTimer);
      bkTimer=setTimeout(function(){b.removeAttribute('aria-disabled');setNote('#gmBkNote','','');bkLoad();},15000);
    });
  }
  // the version at the foot of the dialog, only the number: v1.3 (a suffix such as -beta left out)
  function loadVersion(){
    var n=q('#gmSetVersion');
    fetch('/api/status',{cache:'no-store'}).then(function(r){return r.ok?r.json():Promise.reject();}).then(function(st){
      n.textContent='v'+String(st.version).split('-')[0];
      n.title=st.image?'The container image this server runs':'Started by hand (python server.py)';
    }).catch(function(){n.textContent='';n.removeAttribute('title');});
  }
  window.gmOpenSettings=function(focus){
    if(!dlg)build();
    renderTheme();status('');
    delete q('#gmCountry').dataset.edited;delete q('#gmCurrency').dataset.edited;locNote('');curNote('');
    load();proxyLoad();loadAi();tgLoad();loadVersion();bkLoad();
    showTab({host:'gaggimate',location:'location',ai:'ai',telegram:'telegram'}[focus]||lastTab());
    dlg.showModal();
    if(focus==='host')q('#gmHost').focus();
    if(focus==='location'){loadPlaces();q('#gmCountry').focus();}
  };
  btn.addEventListener('click',function(){gmOpenSettings();});
})();

// every action button gets its pictogram (btn-icons.js)
(function(){ var s=document.createElement("script"); s.src="btn-icons.js"; s.defer=true; document.head.appendChild(s); })();

// The waiting picture (1.5.4): wherever the app waits for the GaggiMate, an AI or the server, a small Apple-style activity indicator (twelve
// spokes that fade round) stands before the words. A disabled button whose label ends with an ellipsis ("Saving…", "Asking AI…") and a status
// line or note whose text does are marked by themselves (and unmarked when the words change), so a page only has to say what it is doing;
// gmSpinner.html() gives the same picture for markup a page writes itself (the Health check's countdown).
(function(){
  var SPOKES=12;
  function html(){
    var s='<span class="gm-spin" aria-hidden="true"><svg viewBox="0 0 24 24" focusable="false">';
    for(var i=0;i<SPOKES;i++)s+='<line x1="12" y1="2.6" x2="12" y2="7.2" transform="rotate('+(i*30)+' 12 12)" style="animation-delay:'+(i/SPOKES-1).toFixed(3)+'s"/>';
    return s+'</svg></span>';
  }
  window.gmSpinner={html:html};
  var STATUS='[role="status"],.status-line,.select-result,.empty,.hint,.in-word,[class*="msg"],[class*="note"],[id$="Msg"],[id$="Note"],[id$="Meta"],[id$="Status"],[id$="Phase"],[id$="Current"]';
  function waiting(el){
    var t=(el.textContent||'').replace(/\s+/g,' ').trim();
    if(!/…$/.test(t))return false;
    if(el.tagName==='BUTTON')return el.disabled||el.getAttribute('aria-busy')==='true';
    return t.length<=90&&!el.hidden&&!el.closest('[hidden]');   // a short line of its own: a long note that happens to end with an ellipsis is not a wait
  }
  function mark(el){
    if(el.querySelector('.gm-spin'))return;
    var h=document.createElement('span');h.innerHTML=html();
    var sp=h.firstChild;sp.setAttribute('data-auto','');
    el.insertBefore(sp,el.firstChild);
  }
  function sweep(){
    pending=false;
    var autos=document.querySelectorAll('.gm-spin[data-auto]');
    for(var i=0;i<autos.length;i++){var host=autos[i].parentNode;if(!host||!waiting(host))autos[i].remove();}
    var cands=document.querySelectorAll('button:disabled,button[aria-busy="true"],'+STATUS);
    for(var j=0;j<cands.length;j++){var el=cands[j];if(el.querySelector('.gm-spin'))continue;if(waiting(el))mark(el);}
  }
  var pending=false;
  function later(){if(pending)return;pending=true;setTimeout(sweep,250);}   // once after 250 ms of changes: the Dashboard redraws every second and the replay every frame
  if(window.MutationObserver){
    new MutationObserver(function(muts){
      for(var i=0;i<muts.length;i++){var t=muts[i].target;if(!(t.nodeType===1&&t.classList&&t.classList.contains('gm-spin'))&&!(t.parentNode&&t.parentNode.classList&&t.parentNode.classList.contains('gm-spin'))){later();return;}}
    }).observe(document.documentElement,{childList:true,characterData:true,subtree:true,attributes:true,attributeFilter:['disabled','hidden','aria-busy']});
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',later);else later();
})();
// The version under the name in the app bar: the last one seen at once (no flash between pages), then the server's own answer.
(function(){
  var n=document.querySelector('.gm-brand-ver');if(!n)return;
  try{n.textContent=sessionStorage.getItem('gmVersion')||'';}catch(e){}
  fetch('/api/status',{cache:'no-store'}).then(function(r){return r.ok?r.json():Promise.reject();}).then(function(st){
    var v='v'+String(st.version).split('-')[0];n.textContent=v;n.title=st.image?'The container image this server runs':'Started by hand (python server.py)';
    try{sessionStorage.setItem('gmVersion',v);}catch(e){}
  }).catch(function(){});
})();
