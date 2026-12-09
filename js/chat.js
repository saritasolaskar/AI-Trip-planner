/* chat.js: AI assistant page and floating button. Answers come from the server (Gemini / OpenAI) after live data is fetched. */
let chatHist=[],chatOn=false,chatBusy=false,chatDiag='';
const DOTS='<span class="dots"><span></span><span></span><span></span></span>';
function boxes(){return[$('#chat'),$('#dmsgs')].filter(Boolean)}
function say(html,cls){return boxes().map(b=>{const m=document.createElement('div');m.className='m '+cls;m.innerHTML=html;b.append(m);b.scrollTop=b.scrollHeight;return m})}
const fill=(els,html)=>els.forEach(e=>{e.innerHTML=html;e.parentNode&&(e.parentNode.scrollTop=e.parentNode.scrollHeight)});
async function checkChat(){const r=await call('GET','/api/health');chatOn=!!(r.ok&&r.data&&r.data.chat_available);chatDiag='';
if(r.ok&&!chatOn){const s=await call('GET','/api/status'),e=s.ok&&s.data&&s.data.env;if(e)chatDiag=` Checked: .env file ${e.file_found?'found':'NOT found'} at ${e.path}; Gemini key ${e.gemini_key_detected?'detected':'not detected'}; OpenAI key ${e.openai_key_detected?'detected':'not detected'}. After editing .env, stop and restart: py api.py`}
updateChatNote()}
function updateChatNote(){const msg=apiUp===false?t('offline_banner'):chatOn?t('chat_on'):t('chat_off')+chatDiag;['#cnote','#dnote'].forEach(s=>{const e=$(s);if(e){e.textContent=msg;e.classList.toggle('demo',!chatOn)}})}
function clearChat(){chatHist=[];boxes().forEach(b=>b.innerHTML='');say(esc(t('chat_welcome')),'b')}
function refreshChatLang(){$('#sug').innerHTML=[1,2,3,4,5,6].map(i=>`<button class="chip" onclick="ask(this.textContent)">${esc(t('sug'+i))}</button>`).join('');updateChatNote();if(!chatHist.length)clearChat()}
const cardsHtml=cs=>cs&&cs.length?`<div class="cards">${cs.map(c=>c.type=='destination'?`<div class="cc" tabindex="0" role="button" onclick="detail('${esc(c.id)}')">${imgTag(c.image,c.name,'cci')}<b>${esc(c.name)}</b><span class="small">${esc(c.blurb||c.state||'')}</span></div>`
:`<div class="cc">${imgTag(c.image,c.name,'cci')}<b>${esc(c.name||'')}</b><span class="small">${esc(kindLbl(c.kind))}</span><a class="small" href="${esc(safeUrl(c.osm_url))}" target="_blank" rel="noopener">OSM</a></div>`).join('')}</div>`:'';
const srcsHtml=ss=>ss&&ss.length?`<p class="src">${esc(t('source'))}: ${ss.map(s=>s.url?`<a href="${esc(safeUrl(s.url))}" target="_blank" rel="noopener">${esc(s.label)}</a>`:esc(s.label)).join(' · ')}</p>`:'';
async function ask(text,fromDrawer){const q=(text||'').trim();if(!q||chatBusy)return;
if(!chatOn){await checkChat();if(!chatOn){say(esc(q),'u');say(esc(t('chat_off')),'b');return}}
say(esc(q),'u');chatHist.push({role:'user',content:q});const els=say(DOTS,'b');chatBusy=true;
const r=await call('POST','/api/chat',{messages:chatHist.slice(-12),lang:LANG});chatBusy=false;
if(r.ok){chatHist.push({role:'assistant',content:r.data.reply});fill(els,md(r.data.reply)+cardsHtml(r.data.cards)+srcsHtml(r.data.sources))}
else{chatHist.pop();const hint=r.data&&['bad_key','no_model','network','provider_down','bad_request','empty'].includes(r.data.code)?' (Run py check_apis.py to test your key and connection.)':'';fill(els,`<p class="err">${esc(r.error==='offline'?t('offline_banner'):r.error+hint)}</p>`);if(r.data&&r.data.code==='not_configured'){chatOn=false;updateChatNote()}}}
function sendChat(e,id){e.preventDefault();const i=$(id);const v=i.value;i.value='';ask(v)}
function toggleDrawer(){const d=$('#drawer');d.hidden=!d.hidden;if(!d.hidden){if(!$('#dmsgs').children.length)clearChat();$('#din').focus()}}
HOOKS.assistant=()=>{checkChat();if(!$('#chat').children.length)clearChat()};
