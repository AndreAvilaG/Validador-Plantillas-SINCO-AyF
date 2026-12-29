"""Guía interactiva (recorrido guiado) de ADA — 29-dic-2026.

Un motor JavaScript único que resalta elementos de la pantalla, atenúa el resto y explica cada paso. No toca la lógica del validador: solo lee la página (DOM) y guarda en el navegador
(localStorage) si el usuario completó u omitió cada recorrido. Recorridos: inicio (5 pasos), Etapa 1 «Preparación de información» y Etapa 1 «Interpretación de resultados».
Se carga con inyectar(); si este archivo no estuviera en el repositorio, la app sigue funcionando sin guía.
"""
import streamlit as st

VERSION_MOTOR = "1"

# Textos aprobados por Andrea (29-dic-2026). Cada paso: título, descripción.
TEXTOS = {
    "inicio": [
        ("¡Bienvenido a ADA!", "Conoce cómo preparar, validar y conciliar tu información durante la implementación de SINCO A&F."),
        ("Selecciona tu etapa", "Tu director de proyecto te indicará en qué etapa debes trabajar."),
        ("Acceso libre a la Etapa 1", "Prepara y valida tus maestros contables sin necesidad de un código de acceso."),
        ("Código de acceso", "Las etapas 2, 3 y 4 requieren un código. Solicítalo a tu director de proyecto e ingrésalo para continuar."),
        ("Ayuda cuando la necesites", "Puedes repetir este recorrido o consultar la guía rápida en cualquier momento."),
    ],
    "e1_prep": [
        ("Datos de tu empresa", "Ingresa el nombre y NIT de tu compañía. Pulsa Enter en cada campo para registrar la información."),
        ("Modo de trabajo", "Utiliza el asistente para crear tu plan de cuentas o centros de costos. Si ya tienes tus plantillas diligenciadas, selecciona «Ya tengo mis plantillas»."),
        ("Videos y plantillas", "Consulta los videos explicativos y descarga las plantillas y ejemplos que te ayudarán a preparar tu información."),
        ("Manejo de múltiples libros", "Si tu compañía maneja varios libros contables, consulta este video antes de preparar tus plantillas del plan de cuentas."),
        ("Plan de cuentas principal", "Carga la plantilla correspondiente al plan de cuentas principal de tu compañía."),
        ("Otras plantillas maestras", "Carga las plantillas de PUC fiscal, terceros y centros de costos, según corresponda al proceso de implementación de tu compañía."),
    ],
    "e1_res": [
        ("Resultados de la validación", "Revisa las inconsistencias y recomendaciones identificadas. Corrige las inconsistencias en tu plantilla de Excel y vuelve a cargarla. Las recomendaciones te ayudarán a mejorar la calidad de tu información."),
        ("Nueva consulta", "Utiliza esta opción cuando necesites iniciar una validación para otra compañía."),
    ],
}
INVITACIONES = {
    "inicio": "¿Quieres un recorrido rápido por esta pantalla?",
    "e1_prep": "¿Quieres un recorrido rápido por esta pantalla?",
    "e1_res": "¿Quieres conocer cómo interpretar los resultados de tu validación?",
}

_JS = r"""
(function(){
'use strict';
var V='__VERSION__';
var W=window, D=document;
if(W.__adaGuia && W.__adaGuia.v===V){return;}
if(W.__adaGuia && W.__adaGuia.parar){try{W.__adaGuia.parar();}catch(e){}}
var T=__TEXTOS__;
var INV=__INVITACIONES__;
var CLAVES={inicio:'ada_guia_inicio',e1_prep:'ada_guia_e1_prep',e1_res:'ada_guia_e1_res'};
var S={tour:null,paso:0,pasos:[],el:{},inv:null,menu:null,timer:null,foco:null,pant:null,res:false};
var MOV=false; try{MOV=W.matchMedia('(prefers-reduced-motion: reduce)').matches;}catch(e){}

function $(s,r){return (r||D).querySelector(s);}
function $$(s,r){return Array.prototype.slice.call((r||D).querySelectorAll(s));}
function lsGet(k){try{return W.localStorage.getItem(k);}catch(e){return null;}}
function lsSet(k,v){try{W.localStorage.setItem(k,v);}catch(e){}}
function ssGet(k){try{return W.sessionStorage.getItem(k);}catch(e){return null;}}
function ssSet(k,v){try{W.sessionStorage.setItem(k,v);}catch(e){}}
function existe(e){return !!e;}
function porTexto(re){
  var main=$('[data-testid="stMain"]')||D, els=$$('[data-testid="stMarkdownContainer"]',main);
  for(var i=0;i<els.length;i++){ if(re.test(els[i].textContent)){ return els[i].closest('[data-testid="stElementContainer"]')||els[i]; } }
  return null;
}
function lista(a){var o=[];for(var i=0;i<a.length;i++){if(a[i]){o.push(a[i]);}}return o;}

/* ---------- estilos ---------- */
var st=D.getElementById('ada-guia-css');
if(st){st.remove();}
st=D.createElement('style'); st.id='ada-guia-css';
st.textContent=
'.ada-g-capa{position:fixed;inset:0;z-index:1000001;background:transparent;}'+
'.ada-g-marco{position:fixed;z-index:1000002;border:3px solid #4A7FB5;border-radius:14px;box-shadow:0 0 0 9999px rgba(15,23,42,0.45);pointer-events:none;transition:left .25s ease,top .25s ease,width .25s ease,height .25s ease;}'+
'.ada-g-pop{position:fixed;z-index:1000003;width:min(380px,calc(100vw - 24px));min-width:min(320px,calc(100vw - 24px));box-sizing:border-box;background:#FFFFFF;border-radius:16px;box-shadow:0 12px 40px rgba(15,23,42,0.35);padding:20px 22px 18px 22px;font-family:Inter,"Segoe UI",sans-serif;color:#1E293B;}'+
'.ada-g-pop *{font-family:inherit;box-sizing:border-box;}'+
'.ada-g-paso{font-size:12px;font-weight:600;color:#475569;margin-bottom:6px;padding-right:36px;}'+
'.ada-g-barra{height:4px;background:#E2E8F0;border-radius:4px;margin-bottom:12px;}'+
'.ada-g-barra>div{height:4px;background:#1B3A6B;border-radius:4px;transition:width .25s ease;}'+
'.ada-g-tit{font-size:16px;font-weight:600;color:#1B3A6B;line-height:1.3;margin-bottom:6px;}'+
'.ada-g-desc{font-size:14px;line-height:1.5;color:#475569;margin-bottom:16px;}'+
'.ada-g-fila{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;}'+
'.ada-g-der{display:flex;gap:8px;margin-left:auto;}'+
'.ada-g-btn{min-height:40px;padding:8px 18px;border-radius:10px;font-size:14px;font-weight:500;cursor:pointer;border:1px solid #1B3A6B;background:#FFFFFF;color:#1B3A6B;line-height:1.2;}'+
'.ada-g-btn:hover{background:#EFF6FF;}'+
'.ada-g-btn.ada-prim{background:#1B3A6B;color:#FFFFFF;}'+
'.ada-g-btn.ada-prim:hover{background:#16315A;}'+
'.ada-g-omitir{min-height:40px;padding:8px 10px;background:none;border:none;color:#475569;font-size:14px;font-weight:500;text-decoration:underline;cursor:pointer;border-radius:8px;}'+
'.ada-g-omitir:hover{color:#1B3A6B;background:#F1F5F9;}'+
'.ada-g-x{position:absolute;top:10px;right:10px;width:32px;height:32px;border:none;border-radius:8px;background:transparent;color:#475569;font-size:20px;line-height:1;cursor:pointer;}'+
'.ada-g-x:hover{background:#F1F5F9;color:#1B3A6B;}'+
'.ada-g-pop button:focus-visible,.ada-g-inv button:focus-visible,.ada-g-boton:focus-visible,.ada-g-menu button:focus-visible{outline:3px solid #4A7FB5;outline-offset:2px;}'+
'.ada-g-boton{position:fixed;z-index:999990;display:none;align-items:center;gap:6px;min-height:40px;padding:8px 18px;background:#FFFFFF;border:1px solid #1B3A6B;border-radius:12px;color:#1B3A6B;font:600 14px Inter,"Segoe UI",sans-serif;cursor:pointer;box-shadow:0 1px 2px rgba(27,58,107,0.08);white-space:nowrap;}'+
'.ada-g-boton:hover{background:#EFF6FF;}'+
'.ada-g-inv{position:fixed;z-index:999995;right:24px;bottom:24px;width:min(340px,calc(100vw - 32px));background:#FFFFFF;border-radius:16px;border-left:4px solid #4A7FB5;box-shadow:0 12px 40px rgba(15,23,42,0.28);padding:18px 20px;font-family:Inter,"Segoe UI",sans-serif;box-sizing:border-box;}'+
'.ada-g-inv *{font-family:inherit;box-sizing:border-box;}'+
'.ada-g-inv .ada-g-tit{margin-bottom:12px;}'+
'.ada-g-menu{position:fixed;z-index:999996;background:#FFFFFF;border-radius:12px;box-shadow:0 8px 28px rgba(15,23,42,0.28);padding:8px;display:flex;flex-direction:column;gap:4px;min-width:240px;font-family:Inter,"Segoe UI",sans-serif;}'+
'.ada-g-menu button{min-height:40px;text-align:left;padding:8px 12px;border:none;background:#FFFFFF;border-radius:8px;font:500 14px Inter,"Segoe UI",sans-serif;color:#1B3A6B;cursor:pointer;}'+
'.ada-g-menu button:hover{background:#EFF6FF;}'+
'@media (prefers-reduced-motion:reduce){.ada-g-marco,.ada-g-barra>div{transition:none;}}';
D.head.appendChild(st);

/* ---------- definición de los recorridos (los textos vienen de Python) ---------- */
function unirEls(a){return a;}
var DEF={
 inicio:{pasos:[
  function(){return lista([porTexto(/Te damos la bienvenida/)]);},
  function(){var c=$('.st-key-card_e1'); return lista([c&&c.closest('[data-testid="stHorizontalBlock"]')]);},
  function(){return lista([$('.st-key-card_e1')]);},
  function(){return lista([$('.st-key-card_e2 [data-testid="stForm"]')]);},
  function(){return lista([$('.st-key-btn_guia_modal'),$('#ada-g-boton')]);}
 ]},
 e1_prep:{pasos:[
  function(){return lista([$('[class*="st-key-nombre_empresa"]'),$('[class*="st-key-nit_empresa"]')]);},
  function(){return lista([$('[class*="st-key-e1_modo_sel"]')]);},
  function(){var b=$('.st-key-btn_diligenciar_e1'); return lista([b&&b.closest('[data-testid="stHorizontalBlock"]')]);},
  function(){return lista([$('.st-key-side_video_multiples_libros')]);},
  function(){return lista([$('.st-key-side_video_puc_principal'),$('[class*="st-key-puc_principal"]')]);},
  function(){return lista([$('.st-key-side_video_puc_fiscal'),$('[class*="st-key-puc_fiscal"]'),$('.st-key-side_video_terceros'),$('[class*="st-key-terceros_e1"]'),$('.st-key-side_video_centros_costos'),$('[class*="st-key-cc_e1"]')]);}
 ]},
 e1_res:{pasos:[
  function(){var h=porTexto(/Validaci[oó]n completada/); if(!h){return [];} var o=[h],n=h.nextElementSibling,k=0; while(n&&k<2){o.push(n);n=n.nextElementSibling;k++;} return o;},
  function(){return lista([$('.st-key-nueva_consulta_sb')]);}
 ]}
};
function resultadosVisibles(){return !!porTexto(/Validaci[oó]n completada/);}
function pantalla(){
  if($('.st-key-card_e1')){return 'inicio';}
  if($('.st-key-btn_diligenciar_e1')||$('[class*="st-key-e1_modo_sel"]')||($('.st-key-nueva_consulta_sb')&&$('[class*="st-key-nombre_empresa"]')&&$('.st-key-side_video_puc_principal'))){return 'e1';}
  return null;
}
function hayDialogo(){var d=$$('[data-testid="stDialog"],div[role="dialog"]'); for(var i=0;i<d.length;i++){ if(!d[i].closest('.ada-g-pop,.ada-g-inv') && d[i].getBoundingClientRect().width>0){return true;} } return false;}

/* ---------- geometría ---------- */
function rectDe(els){
  var l=1e9,t=1e9,r=-1e9,b=-1e9,n=0;
  els.forEach(function(e){var q=e.getBoundingClientRect(); if(q.width<=0||q.height<=0){return;} n++; l=Math.min(l,q.left);t=Math.min(t,q.top);r=Math.max(r,q.right);b=Math.max(b,q.bottom);});
  return n?{l:l,t:t,r:r,b:b}:null;
}
function solape(a,b){var w=Math.min(a.r,b.r)-Math.max(a.l,b.l),h=Math.min(a.b,b.b)-Math.max(a.t,b.t);return (w>0&&h>0)?w*h:0;}
function enBarra(e){return !!(e&&e.closest&&e.closest('[data-testid="stSidebar"]'));}
function asegurarBarra(els){
  var q=els[0]; if(!q||!enBarra(q)){return;}
  var r=q.getBoundingClientRect();
  if(r.right<=2||r.left>=W.innerWidth){var b=$('[data-testid="stExpandSidebarButton"]')||$('[data-testid="stSidebarCollapsedControl"] button')||$('[data-testid="collapsedControl"] button'); if(b){b.click();}}
}
function colocar(){
  var p=S.pasos[S.paso]; if(!p||!S.el.pop){return;}
  var els=p.els(); if(!els.length){cerrar('omitida');return;}
  var r=rectDe(els); if(!r){return;}
  var vw=W.innerWidth, vh=W.innerHeight, pad=8, m=12, gap=14;
  var hl={l:r.l-pad,t:r.t-pad,r:r.r+pad,b:r.b+pad};
  S.el.marco.style.left=hl.l+'px';S.el.marco.style.top=hl.t+'px';S.el.marco.style.width=(hl.r-hl.l)+'px';S.el.marco.style.height=(hl.b-hl.t)+'px';
  var pw=S.el.pop.offsetWidth, ph=S.el.pop.offsetHeight;
  var vis={l:Math.max(hl.l,0),t:Math.max(hl.t,0),r:Math.min(hl.r,vw),b:Math.min(hl.b,vh)};
  var cx=Math.min(Math.max((vis.l+vis.r)/2-pw/2,m),vw-pw-m), cy=Math.min(Math.max((vis.t+vis.b)/2-ph/2,m),vh-ph-m);
  var c=[
   {l:cx,t:hl.b+gap}, {l:cx,t:hl.t-gap-ph}, {l:hl.r+gap,t:cy}, {l:hl.l-gap-pw,t:cy},
   {l:vw-pw-m,t:vh-ph-m}, {l:m,t:vh-ph-m}, {l:vw-pw-m,t:m}, {l:m,t:m}
  ];
  var mejor=null,min=1e18;
  for(var i=0;i<c.length;i++){
    var q={l:c[i].l,t:c[i].t,r:c[i].l+pw,b:c[i].t+ph};
    var fuera=(q.l<m-1||q.t<m-1||q.r>vw-m+1||q.b>vh-m+1);
    var cost=solape(q,hl)+(fuera?1e9:0);
    if(cost<min){min=cost;mejor=c[i];} if(cost===0){break;}
  }
  var L=Math.min(Math.max(mejor.l,m),Math.max(vw-pw-m,m)), Tp=Math.min(Math.max(mejor.t,m),Math.max(vh-ph-m,m));
  S.el.pop.style.left=L+'px'; S.el.pop.style.top=Tp+'px';
}
function desplazar(els){
  var e=els[0]; if(!e){return;}
  var r=rectDe(els); if(!r){return;}
  var vh=W.innerHeight, alto=r.b-r.t;
  var fuera=(r.t<60||r.b>vh-20);
  if(!fuera){return;}
  try{ e.scrollIntoView({block:(alto>vh*0.6?'start':'center'),inline:'nearest',behavior:MOV?'auto':'smooth'}); }catch(x){ e.scrollIntoView(); }
}

/* ---------- recorrido ---------- */
function pasosActivos(id){
  var o=[], fns=DEF[id].pasos, tx=T[id];
  for(var i=0;i<fns.length;i++){ (function(f,t){ var e=f(); if(e.length){ o.push({t:t[0],d:t[1],els:f}); } })(fns[i],tx[i]); }
  return o;
}
function limpiarUI(){
  ['capa','marco','pop'].forEach(function(k){ if(S.el[k]&&S.el[k].parentNode){S.el[k].parentNode.removeChild(S.el[k]);} });
  S.el={};
  D.removeEventListener('keydown',teclas,true);
  W.removeEventListener('resize',colocar); D.removeEventListener('scroll',colocar,true);
  if(S.timer){clearInterval(S.timer);S.timer=null;}
}
function cerrar(estado){
  if(!S.tour){return;}
  var id=S.tour; S.tour=null;
  if(estado&&!(estado==='omitida'&&lsGet(CLAVES[id])==='completada')){lsSet(CLAVES[id],estado);}
  limpiarUI();
  var f=S.foco; S.foco=null; if(f&&f.focus){try{f.focus();}catch(e){}}
  evaluar();
}
function iniciar(id){
  if(S.tour){return;}
  cerrarInvitacion(); cerrarMenu();
  var pasos=pasosActivos(id); if(!pasos.length){return;}
  S.tour=id; S.pasos=pasos; S.paso=0; S.foco=D.activeElement;
  var capa=D.createElement('div'); capa.className='ada-g-capa';
  var marco=D.createElement('div'); marco.className='ada-g-marco';
  var pop=D.createElement('div'); pop.className='ada-g-pop'; pop.setAttribute('role','dialog'); pop.setAttribute('aria-modal','true'); pop.setAttribute('aria-label','Recorrido guiado');
  D.body.appendChild(capa);D.body.appendChild(marco);D.body.appendChild(pop);
  S.el={capa:capa,marco:marco,pop:pop};
  D.addEventListener('keydown',teclas,true);
  W.addEventListener('resize',colocar); D.addEventListener('scroll',colocar,true);
  S.timer=setInterval(function(){ if(!S.tour){return;} var p=S.pasos[S.paso]; if(!p||!p.els().length){ cerrar('omitida'); } else { colocar(); } },300);
  mostrar(0);
}
function mostrar(i){
  S.paso=i; var p=S.pasos[i], n=S.pasos.length, ult=(i===n-1);
  var pop=S.el.pop;
  pop.innerHTML='@lt@button type="button" class="ada-g-x" aria-label="Cerrar guía">&times;@lt@/button>'+
    '@lt@div class="ada-g-paso" aria-live="polite">Paso '+(i+1)+' de '+n+'@lt@/div>'+
    '@lt@div class="ada-g-barra">@lt@div style="width:'+(100*(i+1)/n)+'%">@lt@/div>@lt@/div>'+
    '@lt@div class="ada-g-tit">@lt@/div>@lt@div class="ada-g-desc">@lt@/div>'+
    '@lt@div class="ada-g-fila">@lt@button type="button" class="ada-g-omitir">Omitir guía@lt@/button>@lt@div class="ada-g-der">'+
    (i>0?'@lt@button type="button" class="ada-g-btn ada-ant">Anterior@lt@/button>':'')+
    '@lt@button type="button" class="ada-g-btn ada-prim ada-sig">'+(ult?'Finalizar':'Siguiente')+'@lt@/button>@lt@/div>@lt@/div>';
  pop.querySelector('.ada-g-tit').textContent=p.t; pop.querySelector('.ada-g-desc').textContent=p.d;
  pop.querySelector('.ada-g-x').onclick=function(){cerrar('omitida');};
  pop.querySelector('.ada-g-omitir').onclick=function(){cerrar('omitida');};
  var ant=pop.querySelector('.ada-ant'); if(ant){ant.onclick=function(){ir(-1);};}
  pop.querySelector('.ada-sig').onclick=function(){ if(ult){cerrar('completada');}else{ir(1);} };
  var els=p.els(); asegurarBarra(els); desplazar(els);
  colocar();
  setTimeout(colocar,120); setTimeout(colocar,400); setTimeout(colocar,800);
  setTimeout(function(){ var s=pop.querySelector('.ada-sig'); if(s&&S.tour){s.focus({preventScroll:true});} },60);
}
function ir(d){ var j=S.paso+d; if(j<0||j>=S.pasos.length){return;} mostrar(j); }
function teclas(ev){
  if(!S.tour){return;}
  var k=ev.key;
  if(k==='Escape'||k==='Esc'){ev.preventDefault();ev.stopPropagation();cerrar('omitida');return;}
  if(k==='ArrowRight'){ev.preventDefault();ev.stopPropagation(); if(S.paso<S.pasos.length-1){ir(1);} return;}
  if(k==='ArrowLeft'){ev.preventDefault();ev.stopPropagation(); ir(-1); return;}
  if(k==='Tab'){
    var f=$$('button',S.el.pop); if(!f.length){return;}
    var a=D.activeElement, i=f.indexOf(a);
    if(ev.shiftKey){ if(i<=0){ev.preventDefault();f[f.length-1].focus();} }
    else { if(i===-1||i===f.length-1){ev.preventDefault();f[0].focus();} }
  }
}

/* ---------- invitación y botón «Recorrido guiado» ---------- */
function cerrarInvitacion(){ if(S.inv&&S.inv.parentNode){S.inv.parentNode.removeChild(S.inv);} S.inv=null; }
function cerrarMenu(){ if(S.menu&&S.menu.parentNode){S.menu.parentNode.removeChild(S.menu);} S.menu=null; }
function invitar(id){
  if(S.inv&&S.inv.getAttribute('data-id')===id){return;}
  cerrarInvitacion();
  ssSet('ada_inv_'+id,'1');
  var d=D.createElement('div'); d.className='ada-g-inv'; d.setAttribute('role','region'); d.setAttribute('aria-label','Invitación al recorrido guiado'); d.setAttribute('data-id',id);
  d.innerHTML='@lt@div class="ada-g-tit">@lt@/div>@lt@div class="ada-g-fila">@lt@button type="button" class="ada-g-omitir ada-no">Ahora no@lt@/button>@lt@div class="ada-g-der">@lt@button type="button" class="ada-g-btn ada-prim ada-si">Iniciar recorrido@lt@/button>@lt@/div>@lt@/div>';
  d.querySelector('.ada-g-tit').textContent=INV[id];
  d.querySelector('.ada-no').onclick=function(){lsSet(CLAVES[id],'omitida');cerrarInvitacion();};
  d.querySelector('.ada-si').onclick=function(){iniciar(id);};
  D.body.appendChild(d); S.inv=d;
}
function boton(){
  var b=D.getElementById('ada-g-boton');
  if(!b){
    b=D.createElement('button'); b.type='button'; b.id='ada-g-boton'; b.className='ada-g-boton'; b.setAttribute('aria-haspopup','true');
    b.innerHTML='@lt@span aria-hidden="true">❓@lt@/span>@lt@span>Recorrido guiado@lt@/span>';
    b.onclick=function(){ onBoton(); };
    D.body.appendChild(b);
  }
  return b;
}
function posBoton(){
  var b=boton(), g=$('.st-key-btn_guia_modal button');
  var gr=g?g.getBoundingClientRect():null;
  if(gr&&gr.width>0){ b.style.top=gr.top+'px'; b.style.right=(W.innerWidth-gr.left+12)+'px'; b.style.height=gr.height+'px'; }
  else { b.style.top='56px'; b.style.right='48px'; b.style.height='40px'; }
}
function onBoton(){
  if(S.tour){return;}
  var p=S.pant;
  if(p==='inicio'){iniciar('inicio');return;}
  if(p==='e1'){
    if(resultadosVisibles()){
      if(S.menu){cerrarMenu();return;}
      var b=boton(), r=b.getBoundingClientRect(), m=D.createElement('div'); m.className='ada-g-menu'; m.setAttribute('role','menu');
      m.innerHTML='@lt@button type="button" role="menuitem" data-t="e1_prep">Preparación de información@lt@/button>@lt@button type="button" role="menuitem" data-t="e1_res">Interpretación de resultados@lt@/button>';
      m.style.top=(r.bottom+6)+'px'; m.style.right=(W.innerWidth-r.right)+'px';
      $$('button',m).forEach(function(x){x.onclick=function(){var id=x.getAttribute('data-t');cerrarMenu();iniciar(id);};});
      D.body.appendChild(m); S.menu=m; $$('button',m)[0].focus();
    } else { iniciar('e1_prep'); }
  }
}
function evaluar(){
  var p=pantalla(); S.pant=p;
  var b=boton();
  if(!p||S.tour){ if(!p){b.style.display='none'; cerrarInvitacion(); cerrarMenu();} return; }
  b.style.display='inline-flex'; posBoton();
  if(hayDialogo()){ cerrarInvitacion(); return; }
  var id=null;
  if(p==='inicio'){ if(!lsGet(CLAVES.inicio)){id='inicio';} }
  else if(p==='e1'){
    var res=resultadosVisibles();
    if(res&&!lsGet(CLAVES.e1_res)){id='e1_res';}
    else if(!res&&!lsGet(CLAVES.e1_prep)){id='e1_prep';}
  }
  if(id&&!ssGet('ada_inv_'+id)){ invitar(id); }
  else if(!id||(S.inv&&S.inv.getAttribute('data-id')!==id)){ if(S.inv&&S.inv.getAttribute('data-id')!==id){cerrarInvitacion();} }
}
var obs=W.setInterval(evaluar,500);
D.addEventListener('keydown',function(ev){ if(ev.key==='Escape'&&S.menu){cerrarMenu();} },true);
W.addEventListener('resize',function(){ if(!S.tour){posBoton();} });
W.__adaGuia={v:V,iniciar:iniciar,cerrar:cerrar,estado:function(){return {tour:S.tour,paso:S.paso,pasos:S.pasos.length,pantalla:S.pant};},
  parar:function(){clearInterval(obs);limpiarUI();cerrarInvitacion();cerrarMenu();var b=D.getElementById('ada-g-boton');if(b){b.remove();}}};
evaluar();
})();
"""


def _js():
    import json
    return (_JS.replace("@lt@", "\\x3c").replace("__VERSION__", VERSION_MOTOR)
               .replace("__TEXTOS__", json.dumps(TEXTOS, ensure_ascii=False))
               .replace("__INVITACIONES__", json.dumps(INVITACIONES, ensure_ascii=False)))


CSS_OCULTAR = "div.st-key-ada_guia_js{display:none!important;}"


def inyectar():
    """Carga el motor de la guía una vez por pasada (el contenido no cambia, así que el navegador no lo vuelve a ejecutar). No dibuja nada visible."""
    try:
        with st.container(key="ada_guia_js"):
            # El código se entrega en base64: el saneador de HTML de Streamlit altera el texto del script si contiene etiquetas/entidades
            import base64
            _b64 = base64.b64encode(_js().encode("utf-8")).decode("ascii")
            st.html("<script>(new Function(decodeURIComponent(escape(atob('" + _b64 + "')))))();</script>",
                    unsafe_allow_javascript=True)
    except Exception:                                    # versiones de Streamlit sin st.html con JavaScript: la app sigue sin guía
        pass
