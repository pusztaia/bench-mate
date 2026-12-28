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

// A short message over the page (Shots, Inventory): what went wrong with a tap when the page's own message line cannot be seen. `line` is that line: while
// it is on the screen it says the same, so nothing more is shown. In an open dialog the message stands inside it: the page behind is out of reach.
window.gmToast=function(text,line){
  var dlg=[].slice.call(document.querySelectorAll('dialog[open]')).pop(),r=line&&!dlg&&line.getBoundingClientRect();
  if(r&&r.height&&r.top>=(document.querySelector('.gm-bar')||{offsetHeight:0}).offsetHeight&&r.bottom<=innerHeight)return;
  var box=document.querySelector('.gm-toast')||document.createElement('div');
  box.className='gm-toast'; box.setAttribute('role','alert');
  (dlg||document.body).appendChild(box);
  box.textContent=String(text).replace(/Failed to fetch|Load failed|NetworkError.*/,'BenchMate\'s server does not answer.');
  clearTimeout(box.timer); box.timer=setTimeout(function(){box.remove();},Math.max(4000,box.textContent.length*70));
};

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

// Settings (the gear in the top bar): five parts, each with its state in words under its name in the list — GaggiMate (the address every
// page uses, the machine's own interface), AI, Telegram, BenchMate (the look, currency, home, full backup). On a phone the list comes
// first and a part fills the screen, with Back. Nothing has a Save button: a switch or a choice is saved at once, a text field when it is
// left (or on Enter); the head says Saving… / Saved. Saved by the server (POST /api/settings, POST /api/telegram);
// pages listen for `gm-host-saved` / `gm-location-saved` / `gm-currency-saved` / `gm-ai-saved`.
(function(){
  var btn=document.getElementById('settingsBtn');
  if(!btn)return;
  btn.innerHTML='<svg class="gm-icon" aria-hidden="true"><use href="icons/ui.svg#settings"/></svg>';
  var THEMES=[['light','Light'],['dark','Dark'],['system','Like your device']];
  // the parts: id, name, icon (a symbol of icons/ui.svg)
  var TABS=[
    ['gaggimate','GaggiMate','set-gaggimate'],
    ['ai','AI','set-ai'],
    ['telegram','Telegram','set-telegram'],
    ['app','BenchMate','settings'],
    ['gdrive','Google Drive','upload']];
  var TAB_KEY='gm-settings-tab';
  var dlg=null;
  function q(sel){return dlg.querySelector(sel);}
  function esc(v){return String(v==null?'':v).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
  function setNote(id,text,kind){var n=q(id);n.textContent=text;n.className='gm-settings-note'+(kind?' '+kind:'');}
  // a part's sentence and the line under it, and its state in the list (`lamp`: ok, bad, off or none)
  function setHead(id,title,lead){q('#gmSetPanel-'+id+' h3').textContent=title;q('#gmSetPanel-'+id+' .gm-set-lead').textContent=lead;}
  function setState(id,text,lamp){
    var n=q('#gmSetTab-'+id+' .gm-set-st');n.textContent=text;
    if(lamp)n.insertAdjacentHTML('afterbegin','<i class="gm-set-lamp '+lamp+'" aria-hidden="true"></i>');
  }
  function andList(a){return a.length<2?a.join(''):a.slice(0,-1).join(', ')+' and '+a[a.length-1];}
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

  // -- parts -----------------------------------------------------------------------------------------------------
  function showTab(id,focusTab){
    if(!TABS.some(function(t){return t[0]===id;}))id='gaggimate';
    dlg.querySelectorAll('.gm-set-tab').forEach(function(t){
      var on=t.dataset.tab===id;
      t.setAttribute('aria-selected',String(on));t.tabIndex=on?0:-1;
      if(on){q('.gm-set-one').textContent=t.querySelector('b').textContent;if(focusTab)t.focus();}
    });
    dlg.querySelectorAll('.gm-set-panel').forEach(function(p){p.hidden=p.dataset.panel!==id;});
    q('.gm-set-panels').scrollTop=0;
    try{localStorage.setItem(TAB_KEY,id);}catch(e){}
  }
  function lastTab(){try{return localStorage.getItem(TAB_KEY)||'gaggimate';}catch(e){return 'gaggimate';}}
  // a phone shows the list or one part (theme.css reads data-view there only); the focus follows
  function setView(view){
    dlg.dataset.view=view;
    var to=view==='list'?q('.gm-set-tab[aria-selected="true"]'):q('[data-back]');
    if(to.offsetParent)to.focus();
  }

  // -- BenchMate: the look -----------------------------------------------------------------------------------------
  function renderTheme(){
    var current=window.gmTheme?gmTheme.get():'system';
    dlg.querySelectorAll('[data-theme-choice]').forEach(function(b){b.setAttribute('aria-checked',String(b.dataset.themeChoice===current));});
    appState();
  }
  function appState(){
    var look=THEMES.filter(function(t){return t[0]===(window.gmTheme?gmTheme.get():'system');})[0]||THEMES[2];
    setState('app',[look[1],saved.currency,saved.city||saved.country].filter(Boolean).join(', '));
  }

  // -- GaggiMate: the original interface through BenchMate (GET / POST /api/proxy; off until switched on) -----------
  function proxyShow(st){
    q('#gmProxyOn').checked=!!st.enabled;
    q('#gmProxyOpen').hidden=!st.running;
    if(st.error)setNote('#gmProxyNote','Not started: '+st.error+'.','error');
    else if(st.running)setNote('#gmProxyNote','On, at port '+st.port+', '+st.clients+' browser'+(st.clients===1?'':'s')+' connected. There is no login: anyone on this network who opens it can control the machine.');
    else setNote('#gmProxyNote','');
    if(st.target_error)setNote('#gmProxyNote','The saved machine address would be refused here: '+st.target_error+'.','error');  // (resolved server-side: only the allowed networks)
    document.dispatchEvent(new CustomEvent('gm-proxy-changed',{detail:st}));
  }
  function proxyLoad(){
    fetch('/api/proxy',{cache:'no-store'}).then(function(r){return r.ok?r.json():Promise.reject();}).then(proxyShow).catch(function(){q('#gmProxyOn').disabled=true;});
  }
  function proxySwitch(){
    var box=q('#gmProxyOn'),on=box.checked;
    status('saving');
    post('/api/proxy',{enabled:on}).then(function(st){proxyShow(st);status(st.error?'error':'saved');}).catch(function(e){
      box.checked=!on;setNote('#gmProxyNote','Not changed: '+e.message,'error');status('error');
    });
  }

  // -- GaggiMate: the address (saved when the field is left or on Enter; the server checks it) ----------------
  var ONE_LINK='Every page, the shot sync and the Telegram bot share one connection to it.';
  function hostHead(title,lead,state,lamp){
    setHead('gaggimate',title,lead);setState('gaggimate',state,lamp);q('.gm-set-path').dataset.state=lamp;
  }
  function showState(){
    fetch('/api/machine/state',{cache:'no-store'}).then(function(r){return r.ok?r.json():Promise.reject();}).then(function(st){
      if(st.reachable)hostHead('Connected.'+(st.mode_label?' The machine is in '+st.mode_label+' mode.':''),ONE_LINK,st.mode_label?'In '+st.mode_label+' mode':'Connected','ok');
      else hostHead('The GaggiMate does not answer.','It is switched off, or at another address.','Does not answer','bad');
    }).catch(function(){});
  }
  var saved={host:null,country:null,city:null,currency:null};  // what the server has, so an unchanged field sends nothing
  var LOCAL_FIELDS=['#gmHost','#gmCountry','#gmCity','#gmCurrency'];
  function load(){
    var input=q('#gmHost');
    delete input.dataset.edited;
    note('');
    fetch('/api/settings',{cache:'no-store'}).then(function(r){return r.ok?r.json():Promise.reject();}).then(function(st){
      LOCAL_FIELDS.forEach(function(sel){q(sel).disabled=false;});
      var home=st.home_location||{};
      saved={host:st.gaggimate_host||'',country:home.country||'',city:home.city||'',currency:st.currency||''};
      if(!input.dataset.edited)input.value=saved.host;  // a late answer must not overwrite typing
      if(!q('#gmCountry').dataset.edited){q('#gmCountry').value=saved.country;q('#gmCity').value=saved.city;}
      if(!q('#gmCurrency').dataset.edited)q('#gmCurrency').value=saved.currency;
      appState();showState();
    }).catch(function(){
      LOCAL_FIELDS.forEach(function(sel){q(sel).disabled=true;});
      hostHead('The local server is not running.','Start server.py to change these settings.','No server','bad');
    });
  }
  var saveHost=saver(function(){
    var input=q('#gmHost'),host=input.value.trim();
    if(saved.host===null||host===saved.host)return null;
    status('saving');
    return post('/api/settings',{gaggimate_host:host}).then(function(b){
      saved.host=b.gaggimate_host;
      if(input.value.trim()===host){input.value=b.gaggimate_host;delete input.dataset.edited;}
      note('Saved. Every page now uses the GaggiMate at '+b.gaggimate_host+'.','ok');
      document.dispatchEvent(new CustomEvent('gm-host-saved',{detail:{host:b.gaggimate_host}}));
      if(window.gmMachineCheck)gmMachineCheck();
      setTimeout(showState,1500);
      return true;
    }).catch(function(e){note('Not saved: '+e.message,'error');return false;});
  });

  // -- BenchMate: your home, a country and a city of places.json (the server checks them and finds the coordinates) ---------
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
      locNote(home?'Saved. Marked on the world maps: '+home.country+' ('+home.city+').':'Removed. No country is marked on the world maps.','ok');
      appState();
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

  // -- BenchMate: the currency of a price that has none (the cost per dose on Beans, a new coffee's default) --------
  var saveCurrency=saver(function(){
    var value=q('#gmCurrency').value.trim();
    if(saved.currency===null||value===saved.currency)return null;
    status('saving');
    return post('/api/settings',{currency:value}).then(function(b){
      saved.currency=b.currency||'';
      if(q('#gmCurrency').value.trim()===value){q('#gmCurrency').value=saved.currency;delete q('#gmCurrency').dataset.edited;}
      curNote(b.currency?'Saved. Prices without a currency are shown in '+b.currency+'.':'Removed. Prices without a currency show none.','ok');
      appState();
      document.dispatchEvent(new CustomEvent('gm-currency-saved',{detail:{currency:b.currency||''}}));
      return true;
    }).catch(function(e){curNote('Not saved: '+e.message,'error');return false;});
  });

  // -- AI: the services asked in this order (the first that answers wins), each on or off, its model and
  // OmniRoute's address; the keys are files on the server, only whether one is there is shown. GET /api/ai,
  // POST /api/settings {ai}, POST /api/ai/test {provider} (one small request to that service only, on the button).
  var ai=null;  // {order, off: {id: true}, models: {id: name}, url, shots, timeout, timeoutDefault, providers: {id: overview row}}
  var aiOpen={};  // the services whose fields are open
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
    var tm=q('#gmAiTimeout');if(tm){var n=parseInt(tm.value,10);ai.timeout=n>=10&&n<=600?n:ai.timeoutDefault;}
    dlg.querySelectorAll('.gm-ai-row').forEach(function(row){
      var id=row.dataset.p,m=row.querySelector('.gm-ai-model'),u=row.querySelector('.gm-ai-url');
      if(m){var v=m.value.trim();if(v)ai.models[id]=v;else delete ai.models[id];}
      if(u)ai.url=u.value.trim();
    });
  }
  function aiHead(){
    var on=ai.order.filter(function(id){return !ai.off[id];}),names=on.filter(function(id){return ai.providers[id].ready;}).map(function(id){return ai.providers[id].label;});
    var sent=' Nothing is sent until you press an AI button or Test.';
    if(names.length>1)setHead('ai',names[0]+' is asked first, then '+andList(names.slice(1))+'.','The first that answers is used.'+sent);
    else if(names.length)setHead('ai',names[0]+' answers your questions.','If it does not answer, no other AI is asked.'+sent);
    else setHead('ai',on.length?'No AI is set up yet.':'No AI is on.',(on.length?'What is on still needs a key or an address.':'Switch one on below.')+' Explain this shot, the AI coach, the profile suggestion and the readings on Beans use it.');
    setState('ai',names.length?names.join(', then '):on.length?'Not set up':'Off');
  }
  function aiSub(p,id){  // what stands under a service's name
    if(!p.ready)return '<span class="gm-set-sub warn">Skipped: '+(id==='omniroute'?'it needs '+(p.missing.length>1?'an address and a model':p.missing[0]==='address'?'an address':'a model')+'.':'no key on the server ('+esc(p.key_file.split(/[\\/]/).pop())+').')+'</span>';
    return '<span class="gm-set-sub">'+esc((ai.models[id]||p.default_model||'')+(id==='omniroute'?', '+ai.url.replace(/^https?:\/\//,''):''))+(p.search?', searches the web':'')+'</span>';
  }
  function aiRender(){
    dlg.querySelectorAll('[data-ai-shots]').forEach(function(b){b.setAttribute('aria-checked',String(+b.dataset.aiShots===ai.shots));});
    var list=q('#gmAiList'),offList=q('#gmAiOff'),act=document.activeElement,keep=null,hit=act&&act.closest('.gm-ai-row');
    if(hit&&dlg.contains(hit)){  // a redraw keeps the focus where it was
      keep={p:hit.dataset.p,sel:['.gm-ai-model','.gm-ai-url','.gm-ai-wait','.gm-switch','[data-ai-up]','[data-ai-down]','[data-ai-edit]','[data-ai-test]'].filter(function(s){return act.matches(s);})[0]};
    }
    var on=ai.order.filter(function(id){return !ai.off[id];}),off=ai.order.filter(function(id){return ai.off[id];});
    var sw1=function(p,isOn){return '<input type="checkbox" role="switch" class="gm-switch gm-ios" data-ai-on aria-label="'+esc(p.label)+' on"'+(isOn?' checked':'')+'>';};
    list.innerHTML=on.map(function(id,i){
      var p=ai.providers[id],name=esc(p.label),open=!!aiOpen[id];
      return '<li class="gm-ai-row" data-p="'+id+'"><span class="gm-ai-rank">'+(i+1)+'</span><div>'
        +'<div class="gm-ai-top"><div class="gm-ai-name"><b>'+name+'</b>'+aiSub(p,id)+'</div>'
        +(on.length>1?'<button type="button" class="gm-confirm-btn gm-ai-step" data-ai-up aria-label="Ask '+name+' earlier" title="Ask earlier"'+(i?'':' disabled')+'>'+icon('up')+'</button>'
          +'<button type="button" class="gm-confirm-btn gm-ai-step" data-ai-down aria-label="Ask '+name+' later" title="Ask later"'+(i<on.length-1?'':' disabled')+'>'+icon('down')+'</button>':'')
        +'<button type="button" class="gm-confirm-btn" data-ai-edit aria-label="Edit '+name+'" aria-expanded="'+open+'">Edit</button>'
        +'<button type="button" class="gm-confirm-btn" data-ai-test aria-label="Test '+name+'" title="Send one small request to '+name+'">Test</button>'+sw1(p,true)+'</div>'
        +'<div class="gm-ai-fields"'+(open?'':' hidden')+'>'
        +(id==='omniroute'?fld('','Address','','<input class="gm-ai-url" value="'+esc(ai.url)+'" placeholder="http://192.168.1.10:20128/v1" spellcheck="false" autocomplete="off" inputmode="url">'):'')
        +fld('','Model','','<input class="gm-ai-model" value="'+esc(ai.models[id]||'')+'" placeholder="'+esc(p.default_model||'model name')+'" spellcheck="false" autocomplete="off">')
        +(id==='omniroute'?fld('','Wait for its answer','10 to 600 seconds, then the next AI is asked.','<input class="gm-ai-wait" id="gmAiTimeout" type="number" min="10" max="600" step="10" inputmode="numeric" value="'+ai.timeout+'">'):'')
        +'</div><p class="gm-settings-note gm-ai-test" role="status"></p></div></li>';
    }).join('');
    offList.innerHTML=off.length?'<h4>Not asked</h4>'+off.map(function(id){
      var p=ai.providers[id];
      return '<div class="gm-set-item gm-ai-row" data-p="'+id+'"><div class="gm-set-text"><span class="gm-set-label">'+esc(p.label)+'</span><span class="gm-set-sub">'
        +(id==='gemini'?'The only one that searches the web.':id==='omniroute'?'Your own AI gateway.':'Quick, without web search.')+(p.ready?'':' Not set up yet.')+'</span></div>'+sw1(p,false)+'</div>';
    }).join(''):'';
    dlg.querySelectorAll('.gm-ai-row').forEach(function(row){
      var id=row.dataset.p,at=function(sel,ev,fn){var el=row.querySelector(sel);if(el)el.addEventListener(ev,fn);};
      at('[data-ai-on]','change',function(e){
        aiCollect();
        if(e.target.checked){delete ai.off[id];if(!ai.providers[id].ready&&id==='omniroute')aiOpen[id]=true;}else ai.off[id]=true;
        aiRender();saveAi();
      });
      at('[data-ai-up]','click',function(){aiMove(id,-1);});
      at('[data-ai-down]','click',function(){aiMove(id,1);});
      at('[data-ai-test]','click',function(){aiTest(id);});
      at('[data-ai-edit]','click',function(e){
        aiOpen[id]=!aiOpen[id];e.currentTarget.setAttribute('aria-expanded',String(aiOpen[id]));row.querySelector('.gm-ai-fields').hidden=!aiOpen[id];
      });
      row.querySelectorAll('input:not([type=checkbox])').forEach(function(inp){
        inp.addEventListener('change',function(){saveAi(inp.type==='number'?500:0);});
        inp.addEventListener('keydown',function(e){if(e.key==='Enter'){e.preventDefault();saveAi();}});
      });
    });
    aiHead();
    if(keep&&keep.sel){
      var el=dlg.querySelector('.gm-ai-row[data-p="'+keep.p+'"] '+keep.sel);
      if(el&&!el.disabled)el.focus();
    }
  }
  function aiMove(id,step){  // changes places with the next one that is on
    aiCollect();
    var on=ai.order.filter(function(x){return !ai.off[x];}),other=on[on.indexOf(id)+step];
    if(!other)return;
    var i=ai.order.indexOf(id),j=ai.order.indexOf(other);
    ai.order[i]=other;ai.order[j]=id;aiRender();saveAi();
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
      aiNote('');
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
        .then(function(res){out.textContent='It answered in '+(res.ms/1000).toFixed(1)+' s ('+res.model+').';out.className='gm-settings-note gm-ai-test ok';})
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
    }).catch(function(){ai=null;q('#gmAiList').innerHTML=q('#gmAiOff').innerHTML='';setHead('ai','The local server is not running.','Start server.py to change these settings.');setState('ai','No server');});
  }

  // -- Telegram: on, the notifications, quiet hours, the digest's day (POST /api/telegram); Test and Reconnect ---
  function tgShow(t){
    var n=dlg.querySelectorAll('[data-tg-notify]:checked').length,all=dlg.querySelectorAll('[data-tg-notify]').length;
    var s=!t.configured?['The bot is not set up.','The '+andList(t.missing)+' file'+(t.missing.length>1?'s are':' is')+' missing on the server.','Not set up','off']
      :t.disabled_by_env?['The bot is switched off on the server.','BENCHMATE_TELEGRAM=0 is set there.','Off on the server','off']
      :!t.on?['The bot is off.','It reads nothing and sends nothing.','Off','off']
      :t.state==='ok'?['Connected. '+n+' of '+all+' messages are on.','Your own bot, in your own chat. It writes to the machine only after you confirm it there.',n+' of '+all+' messages','ok']
      :t.state==='error'||t.error?['The bot cannot connect.',t.error||'','Cannot connect','bad']
      :['The bot is connecting.','This can take a minute.','Connecting','off'];
    setHead('telegram',s[0],s[1]);setState('telegram',s[2],s[3]);
    if(!t.configured)q('#gmTgHelp').open=true;
    setNote('#gmTgState',t.node?'':'Node.js is missing on the server: no diagnosis in the messages.',t.node?'':'warn');
    tgDay();
    clearTimeout(tgTimer);   // just switched on: ask again until it is connected or says why not
    if(t.configured&&!t.disabled_by_env&&t.on&&t.state!=='ok'&&t.state!=='error'&&!t.error)
      tgTimer=setTimeout(function(){if(dlg.open)tgCall('/api/telegram').then(tgShow).catch(function(){});},2000);
  }
  var tgTimer=null;
  // the day with its quiet hours, drawn from the fields as they stand (again when its width changes)
  function tgDay(){
    var box=q('#gmTgDayline'),w=box.clientWidth,from=q('#gmTgQuietFrom').value,to=q('#gmTgQuietTo').value;
    q('#gmTgDigest').hidden=!q('[data-tg-notify="digest"]').checked;
    if(!w||!from||!to)return;
    var mins=function(t){return +t.slice(0,2)*60+ +t.slice(3,5);},x=function(m){return Math.round(m/144*w)/10;};
    var a=mins(from),b=mins(to),parts=a===b?[]:a<b?[[a,b]]:[[0,b],[a,1440]],wide=parts.slice().sort(function(p,r){return r[1]-r[0]-p[1]+p[0];})[0];
    var tick=function(m){return '<path d="M'+x(m)+' 46v12"/>';},svg='';
    if(q('[data-tg-notify="backflush"]').checked)svg+=tick(480)+'<text class="s" x="'+(x(480)+6)+'" y="58">Backflush due</text>';
    var dig=!q('#gmTgDigest').hidden&&q('#gmTgTime').value,low=dig?90:72;
    if(dig){var d=mins(dig);svg+=tick(d)+'<text class="s" x="'+x(d)+'" y="74" text-anchor="'+(d>720?'end':'start')+'">Digest, '+['Mon','Tue','Wed','Thu','Fri','Sat','Sun'][+q('#gmTgDay').value]+'</text>';}
    box.innerHTML='<svg viewBox="0 0 '+w+' '+(low+6)+'" role="img" aria-label="Quiet from '+from+' to '+to+'"><rect class="day" width="'+w+'" height="44" rx="12"/>'
      +'<clipPath id="gmTgClip"><rect width="'+w+'" height="44" rx="12"/></clipPath><g clip-path="url(#gmTgClip)">'
      +parts.map(function(p){return '<rect class="quiet" x="'+x(p[0])+'" width="'+(x(p[1])-x(p[0]))+'" height="44"/>';}).join('')+'</g>'
      +(wide&&x(wide[1]-wide[0])>50?'<text class="on" x="'+x((wide[0]+wide[1])/2)+'" y="27" text-anchor="middle">Quiet</text>':'')+svg
      +[0,6,12,18,24].map(function(h){return '<text x="'+x(h*60)+'" y="'+low+'" text-anchor="'+(h?h<24?'middle':'end':'start')+'">'+(h<10?'0':'')+h+':00</text>';}).join('')+'</svg>';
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
    tgCall('/api/telegram').then(function(t){tgFill(t);tgLoaded=true;}).catch(function(){setHead('telegram','The local server is not running.','Start server.py to change these settings.');setState('telegram','No server');});
  }

  // -- the dialog ------------------------------------------------------------------------------------------------
  function icon(name){return '<svg class="gm-icon" aria-hidden="true"><use href="icons/ui.svg#'+name+'"/></svg>';}
  function sw(attrs,label){return '<input type="checkbox" role="switch" class="gm-switch gm-ios" '+attrs+' aria-label="'+esc(label)+'">';}
  function item(label,sub,control,more){
    return '<div class="gm-set-item"><div class="gm-set-text"><span class="gm-set-label">'+label+'</span>'+(sub?'<span class="gm-set-sub">'+sub+'</span>':'')+(more||'')+'</div>'+control+'</div>';
  }
  function fld(id,label,sub,control){  // a field under its label
    return '<label class="gm-set-fld"'+(id?' for="'+id+'"':'')+'>'+label+control+(sub?'<small>'+sub+'</small>':'')+'</label>';
  }
  function help(id,summary,html){return '<details class="gm-set-help" id="'+id+'"><summary>'+summary+'</summary><p>'+html+'</p></details>';}
  function panel(id,title,side,html){
    return '<section class="gm-set-panel" role="tabpanel" id="gmSetPanel-'+id+'" aria-labelledby="gmSetTab-'+id+'" data-panel="'+id+'" hidden>'
      +'<div class="gm-set-top"><h3>'+title+'</h3>'+side+'</div><p class="gm-set-lead"></p>'+html+'</section>';
  }
  function notify(k){return item(k[1],k[2],sw('data-tg-notify="'+k[0]+'"',k[1]),k[3]);}
  // a small picture of the Dashboard in a theme (theme.css colours it: .gm-look-light, .gm-look-dark)
  function look(kind){
    var draw=function(k,x,w){return '<svg class="gm-look-'+k+'" x="'+x+'" width="'+w+'" height="76" viewBox="'+x+' 0 '+w+' 76"><rect class="p" width="120" height="76"/>'
      +'<rect class="c" x="10" y="12" width="44" height="54" rx="7"/><circle class="a" cx="32" cy="37" r="13" stroke-width="4" stroke-dasharray="60 90" transform="rotate(130 32 37)"/>'
      +'<rect class="c" x="62" y="12" width="48" height="32" rx="7"/><path class="a" stroke-width="2.5" d="M68 38c8 0 8-16 18-16s10 4 18 6"/>'
      +'<rect class="c" x="62" y="50" width="48" height="16" rx="6"/><rect class="t" x="68" y="56" width="24" height="4" rx="2"/></svg>';};
    return '<svg viewBox="0 0 120 76" aria-hidden="true">'+(kind==='system'?draw('light',0,60)+draw('dark',60,60):draw(kind,0,120))+'</svg>';
  }
  var SECRETS='secrets on the server, never typed or shown here (create them with <code>podman secret create</code>): ';
  function build(){
    dlg=document.createElement('dialog');
    dlg.className='gm-settings';
    dlg.setAttribute('aria-labelledby','gmSettingsTitle');
    dlg.innerHTML='<div class="gm-settings-head"><button class="gm-confirm-btn gm-set-back" type="button" data-back>Back</button>'
      +'<h2 id="gmSettingsTitle"><span class="gm-set-all">Settings</span><span class="gm-set-one"></span></h2><span class="gm-set-saved" id="gmSetSaved" role="status" aria-live="polite"></span>'
      +'<button class="gm-close" type="button" data-close aria-label="Close" title="Close">✕</button></div>'
      +'<div class="gm-settings-body"><div class="gm-set-side"><nav class="gm-set-nav" role="tablist" aria-label="Settings" aria-orientation="vertical">'
      +TABS.map(function(t){
        return '<button type="button" role="tab" class="gm-set-tab" id="gmSetTab-'+t[0]+'" aria-controls="gmSetPanel-'+t[0]+'" data-tab="'+t[0]+'" aria-selected="false" tabindex="-1">'
          +'<span class="gm-set-ic">'+icon(t[2])+'</span><b>'+t[1]+'</b><span class="gm-set-st"></span></button>';
      }).join('')+'</nav><p class="gm-settings-foot"><span id="gmSetVersion"></span>What you change is saved at once.</p></div><div class="gm-set-panels">'
      +panel('gaggimate','GaggiMate','',
        '<div class="gm-set-path"><div><span class="gm-set-node">'+icon('area-dashboard')+'</span>Your devices<small>phone, tablet, computer</small></div><span class="gm-set-wire many" aria-hidden="true"><i></i><i></i><i></i></span>'
        +'<div><span class="gm-set-node me">'+icon('plug')+'</span>BenchMate<small>this server</small></div><span class="gm-set-wire" aria-hidden="true"><i></i></span>'
        +'<div><span class="gm-set-node">'+icon('machine')+'</span>GaggiMate<small>one connection</small></div></div>'
        +'<h4>Its address</h4>'+fld('gmHost','','IP address or name. Saved when you leave the field.','<input id="gmHost" aria-label="Address of the GaggiMate" placeholder="gaggimate.local" autocomplete="off" spellcheck="false" inputmode="url">')
        +'<p class="gm-settings-note" id="gmHostNote" role="status"></p>'
        +'<h4>The machine\'s own interface</h4>'
        +item('Open it through BenchMate','It then shares the connection above, so several open pages do not push each other out.',sw('id="gmProxyOn"','The GaggiMate\'s own interface through BenchMate'))
        +'<p class="gm-settings-note" id="gmProxyNote" role="status"></p>'
        +'<div class="gm-set-actions" id="gmProxyOpen" hidden><a class="gm-confirm-btn" data-machine-link href="#" target="_blank" rel="noopener">Open the machine\'s interface</a></div>')
      +panel('ai','AI','',
        '<ol class="gm-ai-list" id="gmAiList"></ol><p class="gm-settings-note" id="gmAiNote" role="status"></p><div id="gmAiOff"></div>'
        +'<h4 id="gmAiShotsTitle">Shots in a profile suggestion</h4><p class="gm-set-sub">How many of the coffee\'s newest shots go with the question. Fewer is quicker.</p>'
        +'<div class="gm-seg" id="gmAiShots" role="radiogroup" aria-labelledby="gmAiShotsTitle">'+[3,4,5,6].map(function(n){return '<button type="button" role="radio" data-ai-shots="'+n+'">'+n+'</button>';}).join('')+'</div>'
        +help('gmAiHelp','Where the keys are','They are '+SECRETS+'<code>benchmate-gemini-api-key</code>, <code>benchmate-groq-api-key</code> and, if OmniRoute asks for one, <code>benchmate-omniroute-api-key</code>.'))
      +panel('telegram','Telegram',sw('id="gmTgOn"','Telegram bot on'),
        '<p class="gm-settings-note" id="gmTgState" role="status"></p><div id="gmTgDayline"></div>'
        +'<div class="gm-set-inline"><span>Quiet from</span><input type="time" id="gmTgQuietFrom" aria-label="Quiet from"><span>to</span><input type="time" id="gmTgQuietTo" aria-label="Quiet to"></div>'
        +'<h4>Sent at any hour</h4>'
        +[['shot','Questionnaire after a shot','Your rating and notes, asked in the chat.'],['ready','Ready after a wake-up','After /wake. When the machine wakes by itself, not in quiet hours.']].map(notify).join('')
        +'<h4>Not in quiet hours</h4>'
        +[['offline','GaggiMate offline','After 1 minute, and when it is back.'],['warn','Water tank and scale battery','When the machine warns for 30 s; once until it clears.'],
          ['backflush','Backflush due','At most once a day, after 08:00.'],['firmware','New firmware','Once per version.'],
          ['digest','Weekly digest','What you brewed in the last week.','<span class="gm-set-inline" id="gmTgDigest"><select id="gmTgDay" aria-label="Digest day">'
            +['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'].map(function(d,i){return '<option value="'+i+'">'+d+'</option>';}).join('')+'</select><input type="time" id="gmTgTime" aria-label="Digest time"></span>']].map(notify).join('')
        +'<div class="gm-set-actions"><button class="gm-confirm-btn" type="button" id="gmTgTest">Send test message</button><button class="gm-confirm-btn" type="button" id="gmTgReconnect">Reconnect</button></div>'
        +help('gmTgHelp','Where the bot\'s token is','The token and the chat id are '+SECRETS+'<code>benchmate-telegram-bot-token</code> and <code>benchmate-telegram-chat-id</code>. Only that chat can use the bot. It writes to the GaggiMate only after you press Yes (Wake, Sleep, a profile) or Save &amp; write to GaggiMate.'))
      +panel('app','How BenchMate looks, and what it keeps.','',
        '<h4 id="gmLookTitle">Look</h4><div class="gm-looks" role="radiogroup" aria-labelledby="gmLookTitle">'
        +THEMES.map(function(t){return '<button type="button" role="radio" data-theme-choice="'+t[0]+'"><span>'+look(t[0])+'</span>'+t[1]+'</button>';}).join('')
        +'</div><p class="gm-set-sub">Only for this browser.</p>'
        +'<h4>Prices and home</h4><div class="gm-set-flds">'
        +fld('gmCurrency','Currency','For a price without one, and for a new coffee.','<input id="gmCurrency" placeholder="HUF" maxlength="8" autocomplete="off" spellcheck="false">')
        +fld('gmCountry','Country','Marked on the coffee world maps, kept on this server only. Empty: no mark.','<input id="gmCountry" list="gmCountries" placeholder="Hungary" autocomplete="off" spellcheck="false">')
        +fld('gmCity','City','Empty: the capital.','<input id="gmCity" list="gmCities" placeholder="City" autocomplete="off" spellcheck="false">')
        +'</div><datalist id="gmCountries"></datalist><datalist id="gmCities"></datalist>'
        +'<p class="gm-settings-note" id="gmCurrencyNote" role="status"></p><p class="gm-settings-note" id="gmLocationNote" role="status"></p>'
        +'<h4>Everything BenchMate keeps</h4><div class="gm-set-big"><div><b id="gmBkFiles">–</b>files</div><div><b id="gmBkSize">–</b>before packing</div></div>'
        +'<p class="gm-set-sub">Shots, ratings, coffees, profiles and settings, never a key.</p>'
        +'<div class="gm-set-actions"><a class="gm-confirm-btn primary" id="gmBkBtn" href="/api/backup/download" download>Download full backup</a></div>'
        +'<p class="gm-settings-note" id="gmBkNote" role="status" aria-live="polite"></p>'
        +help('gmBkHelp','How to restore it','By hand: stop the app, unzip the backup next to the data folder (it holds <code>data/…</code>), give it back to the app’s user (<code>chown -R 1000:1000 data</code>) and start the app. The ZIP is packed on this server and your browser saves it; the download goes nowhere else.')
        )
      +panel('gdrive','A copy of your data in your Google Drive.','',
        '<p class="gm-settings-note" id="gmGdState" role="status" aria-live="polite"></p><p class="gm-settings-note error" id="gmGdError" role="alert"></p>'
        +'<div class="gm-set-actions"><button class="gm-confirm-btn" type="button" id="gmGdConnect" hidden>Connect</button>'
        +'<button class="gm-confirm-btn" type="button" id="gmGdBackup" hidden>Back up now</button>'
        +'<button class="gm-confirm-btn" type="button" id="gmGdDisconnect" hidden>Disconnect</button></div>'
        +help('gmGdHelp','How to set it up','In the Google Cloud console: make a project, enable the <i>Google Drive API</i>, set up the consent screen and <b>publish it to production</b> (in testing the sign-in ends after 7 days), then make an OAuth client of the type <i>TVs and Limited Input devices</i>. Its two values are '+SECRETS+'<code>benchmate-gdrive-client-id</code> and <code>benchmate-gdrive-client-secret</code>. BenchMate sees only the files it put into your Drive.'))
      +'</div></div>';
    document.body.appendChild(dlg);
    q('[data-close]').addEventListener('click',function(){dlg.close();});
    q('[data-back]').addEventListener('click',function(){setView('list');});
    dlg.addEventListener('click',function(e){if(e.target===dlg)dlg.close();});  // a click on the backdrop
    // parts: a click, or the arrow keys / Home / End in the list
    var tabs=Array.prototype.slice.call(dlg.querySelectorAll('.gm-set-tab'));
    tabs.forEach(function(t,i){
      t.addEventListener('click',function(){showTab(t.dataset.tab);setView('part');});
      t.addEventListener('keydown',function(e){
        var j={ArrowDown:i+1,ArrowRight:i+1,ArrowUp:i-1,ArrowLeft:i-1,Home:0,End:tabs.length-1}[e.key];
        if(j===undefined)return;
        e.preventDefault();showTab(tabs[(j+tabs.length)%tabs.length].dataset.tab,true);
      });
    });
    bkWire();
    gdWire();
    dlg.querySelectorAll('[data-theme-choice]').forEach(function(b){
      b.addEventListener('click',function(){if(window.gmTheme)gmTheme.set(b.dataset.themeChoice);renderTheme();status('saved');});
    });
    // a text field: saved when it is left (change) or on Enter
    function onCommit(sel,fn){
      q(sel).addEventListener('change',function(){fn();});
      q(sel).addEventListener('keydown',function(e){if(e.key==='Enter'){e.preventDefault();fn();}});
      q(sel).addEventListener('input',function(){q(sel).dataset.edited='1';});
    }
    dlg.querySelectorAll('[data-ai-shots]').forEach(function(b){b.addEventListener('click',function(){if(!ai)return;aiCollect();ai.shots=+b.dataset.aiShots;aiRender();saveAi();});});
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
    dlg.querySelectorAll('[data-tg-notify]').forEach(function(b){b.addEventListener('change',function(){tgDay();saveTg();});});
    q('#gmTgDay').addEventListener('change',function(){tgDay();saveTg();});
    ['#gmTgQuietFrom','#gmTgQuietTo','#gmTgTime'].forEach(function(sel){q(sel).addEventListener('change',function(){tgDay();saveTg(700);});});
    new ResizeObserver(tgDay).observe(q('#gmTgDayline'));   // also when the part is opened
    q('#gmTgTest').addEventListener('click',function(){
      tgRun(function(){return tgCall('/api/telegram/test',{});},'Not sent.',function(r){setNote('#gmTgState',r.ok?'Test message sent.':(r.error||'Not sent.'),r.ok?'ok':'error');});
    });
    q('#gmTgReconnect').addEventListener('click',function(){tgRun(function(){return tgCall('/api/telegram/reconnect',{});},'Could not reconnect.',tgFill);});
  }
  // BenchMate: what a full backup would hold now; the download itself is the link (GET /api/backup/download, a ZIP)
  var bkTimer=null;
  function bkSize(n){return n>=1048576?(n/1048576).toFixed(1)+' MB':(n?Math.max(1,Math.round(n/1024)):0)+' KB';}
  function bkLoad(){
    fetch('/api/backup/status',{cache:'no-store'}).then(function(r){return r.ok?r.json():Promise.reject();}).then(function(st){
      q('#gmBkFiles').textContent=st.files.toLocaleString('en-US');q('#gmBkSize').textContent=bkSize(st.bytes);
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
  // BenchMate: the daily backup to Google Drive (gdrive.py); asked again every 3 s only while a sign-in or an upload is under way
  var gdTimer=null,gdCode='';
  function gdShow(st){
    var state=q('#gmGdState'),busy=st.state==='waiting'||st.running;
    setHead('gdrive','A copy of your data in your Google Drive.','The full-backup ZIP, uploaded once a day when something changed. The newest 10 are kept. Not encrypted.');
    setState('gdrive',!st.configured?'Not set up':st.state==='waiting'?'Waiting for you':st.state!=='connected'?'Not connected':st.running?'Uploading…':st.last_error?'Last upload failed':st.last_ok?'Backed up '+new Date(st.last_ok*1000).toLocaleDateString():'Connected',
      st.state!=='connected'?'off':st.last_error?'bad':'ok');
    if(!st.configured)state.textContent='Not set up.';
    else if(st.state==='waiting'){
      if(gdCode!==st.user_code){   // drawn once: a redraw would drop a selection or the focus
      gdCode=st.user_code;
      state.innerHTML='Enter the code <b>'+esc(st.user_code)+'</b> at<br><a class="gm-confirm-btn" target="_blank" rel="noopener noreferrer"></a>';
      var a=state.querySelector('a');a.textContent=st.verification_url;
      if(/^https:/.test(st.verification_url))a.href=st.verification_url;
      }
    }else if(st.state!=='connected')state.textContent='Not connected.';
    else state.textContent=st.running?'Uploading…':st.last_ok?'Last backup: '+new Date(st.last_ok*1000).toLocaleString()+'.':'Connected. No backup yet.';
    if(st.state==='connected'&&st.account)state.textContent+=' Account: '+st.account+'.';
    if(st.state!=='waiting')gdCode='';
    setNote('#gmGdError',st.last_error||'','error');
    q('#gmGdConnect').hidden=!st.configured||st.state!=='off';
    q('#gmGdBackup').hidden=!st.configured||st.state!=='connected';
    q('#gmGdBackup').disabled=st.running;
    q('#gmGdDisconnect').hidden=st.state==='off';
    q('#gmGdDisconnect').textContent=st.state==='waiting'?'Cancel':'Disconnect';
    clearTimeout(gdTimer);
    if(busy)gdTimer=setTimeout(function(){if(dlg.open)gdLoad();},3000);
  }
  function gdCall(path,body){
    return (path?post('/api/gdrive/'+path,body||{}):fetch('/api/gdrive',{cache:'no-store'}).then(function(r){return r.ok?r.json():Promise.reject(new Error('Not available.'));}))
      .then(gdShow).catch(function(e){
        setNote('#gmGdError',e&&e.message&&e.message!=='Failed to fetch'?e.message:'The server did not answer.','error');
        q('#gmGdBackup').disabled=false;
        clearTimeout(gdTimer);gdTimer=setTimeout(function(){if(dlg.open)gdLoad();},5000);   // the true state again
      });
  }
  function gdLoad(){return gdCall('');}
  function gdWire(){
    q('#gmGdConnect').addEventListener('click',function(){gdCall('connect');});
    q('#gmGdBackup').addEventListener('click',function(){q('#gmGdBackup').disabled=true;gdCall('backup');});
    q('#gmGdDisconnect').addEventListener('click',function(){
      if(this.textContent.trim()==='Cancel'){gdCall('disconnect');return;}
      gmConfirm({title:'Disconnect Google Drive?',body:'BenchMate forgets the sign-in and makes no more backups there. The files in your Drive stay.',confirm:'Disconnect'})
        .then(function(yes){if(yes)gdCall('disconnect');});
    });
  }
  // the version under the list, only the number (a suffix such as -beta left out)
  function loadVersion(){
    var n=q('#gmSetVersion');
    fetch('/api/status',{cache:'no-store'}).then(function(r){return r.ok?r.json():Promise.reject();}).then(function(st){
      n.textContent='Version '+String(st.version).split('-')[0]+'. ';
      n.title=st.image?'The container image this server runs':'Started by hand (python server.py)';
    }).catch(function(){n.textContent='';n.removeAttribute('title');});
  }
  window.gmOpenSettings=function(focus){
    if(!dlg)build();
    renderTheme();status('');
    delete q('#gmCountry').dataset.edited;delete q('#gmCurrency').dataset.edited;locNote('');curNote('');
    load();proxyLoad();loadAi();tgLoad();loadVersion();bkLoad();gdLoad();
    showTab({host:'gaggimate',location:'app',ai:'ai',telegram:'telegram',gdrive:'gdrive'}[focus]||lastTab());
    dlg.showModal();setView(focus?'part':'list');
    if(!focus)q('.gm-set-tab[aria-selected="true"]').focus();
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
