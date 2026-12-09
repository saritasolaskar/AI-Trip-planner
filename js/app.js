/* app.js: start-up. Loads real destinations, signs the user in if a session exists, and opens the right page. */
(async function init(){
document.documentElement.lang=LANG;$('#lang').value=LANG;
const mopts=MON.map((m,i)=>`<option value="${i+1}">${m}</option>`).join(''),cm=new Date().getMonth()+1;
['#xm','#im'].forEach(s=>{$(s).innerHTML=mopts;$(s).value=cm});
translateDom();buildNav();updateAcct();refreshChatLang();
$('#burger').onclick=()=>$('nav').classList.toggle('open');
document.addEventListener('keydown',e=>{if(e.key=='Escape'&&!$('#drawer').hidden)toggleDrawer()});
const h=await call('GET','/api/health');if(!h.ok){const o=$('#offline');o.hidden=false;o.textContent=t('offline_banner')}
await refreshMe();await loadDestinations();checkChat();
const want=(location.hash||'#home').slice(1);go(PAGES.some(p=>p[0]==want)?want:'home')})();
