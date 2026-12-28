/* Review iteration only: all records and uploads remain in preview memory. */
'use strict';
const v2Categories = [
  {id:'identity',name:'身份与出行',icon:'id',builtin:true},
  {id:'education',name:'学习与学历',icon:'school',builtin:true},
  {id:'driving',name:'驾驶与交通',icon:'car',builtin:true},
  {id:'career',name:'资格与技能',icon:'award',builtin:true},
  {id:'other',name:'其他',icon:'folder',builtin:true}
];
const v2Seed = initialSnapshot.certs.map(c => ({...c,
  category: c.category==='travel'?'identity':c.category==='health'?'other':c.category,
  attachments:c.attachments.map(a=>({...a}))
}));
let v2Scenario = 'empty';
const reviewBar = document.createElement('section');
reviewBar.className='review-bar';
reviewBar.setAttribute('aria-label','设计评审工具，仅影响虚构示例');
reviewBar.innerHTML=`<div class="review-label"><span class="review-version">V2</span><strong>证件管家 · 视觉精修</strong><span>交互设计预览</span></div>
  <div class="review-datasets" role="group" aria-label="切换示例数据量">${[['empty','空资料库'],['one','1 条记录'],['five','5 条记录'],['many','20 条记录']].map(([id,name])=>`<button type="button" data-scenario="${id}" aria-pressed="${id==='empty'}">${name}</button>`).join('')}</div>
  <a class="font-note" href="fonts/LICENSE.txt" target="_blank" rel="noopener">使用 HarmonyOS Sans · 字体许可 ↗</a>`;
document.body.prepend(reviewBar);
document.title='证件管家 · V2 鸿蒙字体与视觉精修';
$('.window-title').innerHTML=`${icon('app')}<span>证件管家</span><span class="muted">· 设计预览</span>`;
$('.crumb').innerHTML=`${icon('shield')}<span>个人资料库</span><span id="crumb-current" hidden></span>`;
$('.statusbar').innerHTML=`<span>${icon('info')}虚构示例 · 操作仅在预览内存中生效</span><span>HarmonyOS Sans · 参考日期 ${fmt(REF)}</span>`;
$('.local-note').innerHTML=`${icon('shield')}<div><strong>本机存储</strong>资料保存在程序文件夹</div>`;
$('.profile-hint').textContent='仅供界面预览';
const previewEntry=$('#preview-entry');
if(previewEntry){previewEntry.innerHTML=`${icon('eye')}<span>登录与流程预览</span>`;previewEntry.setAttribute('aria-label','登录与流程预览');}

function v2Empty(title,description,actions='',symbol='wallet',headingTag='h2'){
  return `<div class="v2-empty"><div class="empty-emblem">${icon(symbol)}</div><${headingTag}>${esc(title)}</${headingTag}><p>${esc(description)}</p>${actions?`<div class="empty-actions">${actions}</div>`:''}</div>`;
}
function v2PageHeading(title,subtitle,action='add-cert',text='添加证件'){
  return `<header class="page-heading"><div><h1>${title}</h1><p>${subtitle}</p></div>${action?btn(action,text,'plus','primary'):''}</header>`;
}
function v2FilterField(labelText,id,content){return `<div class="filter-field"><label for="${id}">${labelText}</label>${content}</div>`;}
function v2CertificateFilters(){return `<div class="v2-filterbar" data-od-id="certificate-filters">
  ${v2FilterField('搜索证件','search',`<div class="search">${icon('search')}<input id="search" aria-label="搜索证件" placeholder="名称、编号、类型或签发机构" value="${esc(state.query)}" autocomplete="off">${btn('clear-search','','close','text-btn icon-btn clear-search',`aria-label="清空搜索" ${state.query?'':'hidden'}`)}</div>`)}
  ${v2FilterField('证件分类','category-filter',selectWrap('category-filter',[['all','全部分类'],...categories.map(c=>[c.id,c.name])],state.category,'证件分类'))}
  ${v2FilterField('有效期状态','status-filter',selectWrap('status-filter',[['all','全部状态'],['upcoming','90 天内到期'],['urgent','紧急 · 0–30 天'],['soon','即将到期 · 31–90 天'],['expired','已过期'],['normal','正常'],['long','长期有效'],['unknown','有效期待确认']],state.status,'有效期状态'))}
</div>`;}

overviewPage = function(){
  const soon=upcoming(),expired=certs.filter(c=>status(c).key==='expired').length;
  const stats=[['全部证件',certs.length,'已收录','wallet',''],['90 天内到期',soon.length,'需留意','clock',soon.length?'warning-stat':''],['已过期',expired,'待更新','calendar',expired?'danger-stat':''],['电子附件',certs.reduce((n,c)=>n+countAttachments(c),0),'已添加','paperclip','']];
  let recent='';
  if(!certs.length)recent=v2Empty('重要资料，从这里收好','添加证件后，可以在这里查看有效期，让下一次查找更从容。',btn('add-cert','添加第一份证件','plus','primary'),'wallet','h3');
  else if(!soon.length)recent=v2Empty('未来 90 天暂无到期证件','证件的有效期有变化时，这里会同步更新。',btn('all-certificates','查看全部证件','right','ghost'),'calendar','h3');
  else recent=`<div class="due-list">${soon.slice(0,4).map(c=>`<button class="due-row" data-action="details" data-id="${c.id}"><span class="item-icon">${icon(findCat(c.category)?.icon)}</span><span class="grow"><span class="item-title">${esc(c.name)}</span><span class="item-sub" style="display:block">${esc(catName(c.category))} · ${fmt(c.expiry)}</span></span><span class="due-right">${badge(c)}<span class="days" style="display:block;margin-top:5px">${status(c).days===0?'今天到期':`剩余 ${status(c).days} 天`}</span></span></button>`).join('')}</div>`;
  return v2PageHeading('总览','重要证件，有序收好。',certs.length?'add-cert':null)+
    `<section class="panel stats" aria-label="证件统计">${stats.map(([title,n,unit,symbol,kind])=>`<div class="stat ${kind}"><div class="stat-label">${title}${icon(symbol)}</div><div class="stat-bottom"><span class="stat-value">${n}</span><span class="stat-note">${unit}</span></div></div>`).join('')}</section>
    <div class="overview-grid"><section class="panel"><div class="panel-head"><div><h2>近期到期</h2><p>${certs.length?'未来 90 天 · 按到期时间排序':'每一份证件，都有条理'}</p></div>${soon.length?btn('view-upcoming','查看全部','right','text-btn'):''}</div>${recent}</section>
    <section class="panel"><div class="panel-head"><div><h2>按分类浏览</h2><p>${categories.length} 个分类</p></div>${btn('go-categories','管理分类','','text-btn')}</div><div class="category-quick">${categories.map(c=>`<button type="button" data-action="filter-category" data-id="${c.id}" aria-label="浏览${esc(c.name)}，${certs.filter(x=>x.category===c.id).length}份证件"><span class="quick-icon">${icon(c.icon)}</span><span class="grow">${esc(c.name)}</span><span class="quick-count">${certs.filter(x=>x.category===c.id).length}</span>${icon('right')}</button>`).join('')}</div></section></div>
    ${expired?`<div class="expiry-strip">${icon('alert')}<p><strong>${expired} 份证件已过期</strong>，可核对后更新有效期。</p>${btn('view-expired','查看证件','right','text-btn')}</div>`:''}`;
};

certificatesPage = function(){
  const cleanEmpty=!certs.length&&state.category==='all'&&!state.query&&state.status==='all';
  if(cleanEmpty)return v2PageHeading('我的证件','集中保存证件资料，随时查找。',null)+`<section class="panel welcome-panel">${v2Empty('添加第一份证件','记录基本信息和有效期，电子附件随时补充。你的资料，留在自己手中。',btn('add-cert','添加证件','plus','primary')+btn('nav','备份与恢复','right','text-btn','data-page="data"'))}</section>`;
  return v2PageHeading('我的证件','查找、整理和更新你的证件资料。')+`<section class="panel record-panel">${v2CertificateFilters()}<div class="list-topline"><span id="result-count"></span><span>点击记录查看详情</span></div><div id="table-body">${tableContents()}</div><div class="table-footer"><span>编号默认隐藏 · 进入详情可查看</span><span>共 ${certs.length} 份证件</span></div></section>`;
};

tableContents = function(){
  const rows=filtered();
  setTimeout(()=>{const el=$('#result-count');if(el)el.innerHTML=`找到 <strong>${rows.length}</strong> 份证件${rows.length!==certs.length?` · 共 ${certs.length} 份`:''}`;},0);
  if(!rows.length){
    const categoryOnly=state.category!=='all'&&!state.query&&state.status==='all';
    return categoryOnly?v2Empty('此分类暂无证件',`可以将新的证件添加到“${catName(state.category)}”。`,btn('add-cert','添加此分类证件','plus','primary')+btn('all-certificates','查看全部','','text-btn'),'folder'):
      v2Empty('没有找到匹配的证件','试试其他关键词，或清除筛选条件。',btn('reset-filters','清除筛选','retry','primary'),'search');
  }
  return `<table class="table" aria-label="我的证件清单"><thead><tr><th style="width:31%" scope="col">证件名称 / 编号</th><th class="category-col" style="width:16%" scope="col">分类</th><th class="expiry-col" style="width:16%" scope="col">有效期</th><th class="status-col" style="width:15%" scope="col">状态</th><th class="optional-col" style="width:11%" scope="col">距到期</th><th style="width:6%" scope="col">附件</th><th style="width:5%" scope="col"><span class="sr-only">操作</span></th></tr></thead><tbody>${rows.map(c=>`<tr tabindex="0" data-action="details" data-id="${c.id}" aria-label="查看${esc(c.name)}详情"><td><div class="name-cell"><span class="item-icon">${icon(findCat(c.category)?.icon)}</span><div class="grow"><div class="item-title">${esc(c.name)}</div><div class="item-sub">${esc(masked(c.number))}</div></div></div></td><td class="category-col"><span class="category-tag">${esc(catName(c.category))}</span></td><td class="expiry-col mono">${expiryLabel(c)}</td><td class="status-col">${badge(c)}</td><td class="optional-col mono">${status(c).days===null?'—':status(c).days<0?`逾期 ${-status(c).days} 天`:status(c).days===0?'今天':`${status(c).days} 天`}</td><td><span class="attachment-count">${icon('paperclip')}${countAttachments(c)}</span></td><td><div class="row-actions"><button type="button" class="row-more" data-record-menu="${c.id}" aria-label="${esc(c.name)}的更多操作" aria-haspopup="menu" aria-expanded="false">···</button></div></td></tr>`).join('')}</tbody></table>`;
};

remindersPage = function(){
  const total=eligibleReminders().length;
  return `<header class="page-heading"><div><div class="reminder-title-group"><h1>到期提醒</h1><span class="title-count">当前 ${total} 条</span></div><p>及时查看已进入提醒期的证件。</p></div>${certs.some(c=>status(c).key==='expired')?btn('view-expired','查看已过期证件','right','text-btn'):''}</header>
    <section class="panel record-panel">${certs.length?`<div class="v2-filterbar">${v2FilterField('搜索证件','reminder-search',`<div class="search">${icon('search')}<input id="reminder-search" placeholder="证件名称或类型" value="${esc(reminderFilter.query)}" autocomplete="off"></div>`)}${v2FilterField('证件分类','reminder-category',selectWrap('reminder-category',[['all','全部分类'],...categories.map(c=>[c.id,c.name])],reminderFilter.category,'证件分类'))}${v2FilterField('剩余天数','reminder-within',selectWrap('reminder-within',[['all','全部剩余天数'],['0','今天到期'],['7','7 天内'],['30','30 天内']],reminderFilter.within,'剩余天数'))}</div>`:''}<div id="reminder-results">${reminderRows()}</div></section>
    <div class="rule-note">${icon('info')}<details><summary><span>提醒在应用内查看，不发送系统通知。</span><span>提醒规则说明 ⌄</span></summary><p>仅显示已开启提醒、尚未过期，且进入各自提前提醒天数的证件。总览的“90 天内到期”按另一时间范围统计，不受提醒开关影响。点击证件可查看并调整提醒设置。</p></details></div>`;
};

reminderRows = function(){
  const rows=visibleReminders();
  if(!certs.length)return v2Empty('让重要日期，有迹可循','添加证件后，可设置提前提醒天数，在这里集中查看。',btn('add-cert','添加证件','plus','primary'),'clock');
  if(!rows.length){
    const active=reminderFilter.query||reminderFilter.category!=='all'||reminderFilter.within!=='all';
    return v2Empty(active?'没有符合条件的提醒':'当前没有进入提醒期的证件',active?'调整关键词或筛选条件，看看其他提醒。':'你可以在证件详情中查看和调整提醒设置。',active?btn('reset-reminders','清除筛选','retry','primary'):btn('all-certificates','查看我的证件','right','ghost'),'calendar');
  }
  return `<div class="list-topline"><span>找到 <strong>${rows.length}</strong> 条提醒</span><span>按剩余天数排序</span></div><table class="table reminder-table" aria-label="当前到期提醒"><thead><tr><th scope="col" style="width:33%">证件名称 / 类型</th><th scope="col" class="reminder-category" style="width:20%">分类</th><th scope="col" style="width:18%">截止日期</th><th scope="col" style="width:16%">距到期</th><th scope="col" style="width:13%" title="为此证件设置的提前提醒天数">提前提醒</th></tr></thead><tbody>${rows.map(c=>`<tr tabindex="0" data-action="details" data-id="${c.id}" aria-label="查看${esc(c.name)}提醒设置"><td><div class="item-title">${esc(c.name)}</div><div class="item-sub">${esc(c.type)}</div></td><td class="reminder-category"><span class="category-tag">${esc(catName(c.category))}</span></td><td class="mono">${fmt(c.expiry)}</td><td><span class="badge ${status(c).key}">${status(c).days===0?'今天到期':`${status(c).days} 天`}</span></td><td class="mono">${c.days} 天</td></tr>`).join('')}</tbody></table><div class="table-footer"><span>点击记录查看详情，可编辑提醒设置</span><span>${fmt(REF)}</span></div>`;
};

const v2BaseForm=certificateForm;
certificateForm=function(c){
  let html=v2BaseForm(c);
  if(!c&&state.category!=='all'&&findCat(state.category)){
    const template=document.createElement('template');template.innerHTML=html;
    const select=template.content.querySelector('#cert-category');
    select.querySelectorAll('option').forEach(o=>o.toggleAttribute('selected',o.value===state.category));
    html=template.innerHTML;
  }
  return html;
};

const v2Context=document.createElement('div');v2Context.className='record-context';v2Context.hidden=true;v2Context.setAttribute('role','menu');document.body.append(v2Context);
let v2MenuTrigger=null;
function closeRecordMenu(restore=false){v2Context.hidden=true;if(v2MenuTrigger){v2MenuTrigger.setAttribute('aria-expanded','false');if(restore)v2MenuTrigger.focus();}v2MenuTrigger=null;}
document.addEventListener('click',event=>{
  const trigger=event.target.closest('[data-record-menu]');
  if(trigger){
    event.preventDefault();event.stopImmediatePropagation();
    if(v2MenuTrigger===trigger&&!v2Context.hidden){closeRecordMenu(true);return;}
    closeRecordMenu();v2MenuTrigger=trigger;trigger.setAttribute('aria-expanded','true');
    const id=trigger.dataset.recordMenu;
    v2Context.innerHTML=`<button type="button" role="menuitem" data-action="edit-cert" data-id="${id}">${icon('edit')}编辑证件</button><button type="button" role="menuitem" data-action="delete-cert" data-id="${id}">${icon('trash')}删除证件</button>`;
    const rect=trigger.getBoundingClientRect();v2Context.hidden=false;
    v2Context.style.left=Math.min(innerWidth-165,Math.max(10,rect.right-155))+'px';
    v2Context.style.top=Math.max(10,Math.min(innerHeight-110,rect.bottom+6))+'px';
    v2Context.querySelector('button').focus();return;
  }
  if(!v2Context.contains(event.target))closeRecordMenu();
},true);
v2Context.addEventListener('click',()=>{v2Context.hidden=true;if(v2MenuTrigger)v2MenuTrigger.setAttribute('aria-expanded','false');v2MenuTrigger=null;});
document.addEventListener('keydown',event=>{
  if(event.target.closest('[data-record-menu]')&&['Enter',' '].includes(event.key)){event.preventDefault();event.stopImmediatePropagation();event.target.closest('[data-record-menu]').click();return;}
  if(v2Context.hidden)return;
  if(event.key==='Escape'){event.preventDefault();event.stopImmediatePropagation();closeRecordMenu(true);}
  else if(['ArrowDown','ArrowUp','Home','End'].includes(event.key)){event.preventDefault();event.stopImmediatePropagation();const items=[...v2Context.querySelectorAll('button')],index=items.indexOf(document.activeElement);items[event.key==='Home'?0:event.key==='End'?items.length-1:(index+(event.key==='ArrowDown'?1:-1)+items.length)%items.length].focus();}
  else if(event.key==='Tab')closeRecordMenu();
},true);
$('#page-scroll').addEventListener('scroll',()=>closeRecordMenu(),{passive:true});
window.addEventListener('resize',()=>closeRecordMenu());

function setReviewScenario(name){
  const page=state.page;
  if(modal.open)closeModal();
  closeRecordMenu();
  if(authMode)exitAuth();
  releaseLibrary();
  const size={empty:0,one:1,five:5,many:20}[name]??0;
  categories=v2Categories.map(c=>({...c}));
  certs=Array.from({length:size},(_,i)=>{
    const original=v2Seed[i%v2Seed.length];
    return {...original,id:`v2-${i+1}`,name:original.name+(i>=v2Seed.length?`（资料 ${i-v2Seed.length+2}）`:''),attachments:original.attachments.map((a,k)=>({...a,id:`v2-${i+1}-a${k}`}))};
  });
  demoAccount={username:'本机账户',password:'Demo1234'};
  state={page,query:'',category:'all',status:'all',expanded:null};
  reminderFilter={query:'',category:'all',within:'all'};
  advancedOpen=false;exportFull=false;demoBackups=[];demoExports=[];
  if(size)seedBackups();
  v2Scenario=name;
  reviewBar.querySelectorAll('[data-scenario]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.scenario===name)));
  render();$('#page-scroll').scrollTop=0;
}
reviewBar.addEventListener('click',event=>{const b=event.target.closest('[data-scenario]');if(b)setReviewScenario(b.dataset.scenario);});
resetDemo=function(){setReviewScenario('empty');navigate('overview');toast('已重置为空资料库预览','neutral');};
const v2Render=render;
render=function(){closeRecordMenu();v2Render();};
const v2Params=new URLSearchParams(location.search);
setReviewScenario(['empty','one','five','many'].includes(v2Params.get('scenario'))?v2Params.get('scenario'):'empty');
if(['overview','certificates','reminders','categories','data'].includes(v2Params.get('preview')))navigate(v2Params.get('preview'));
else if(['login','setup'].includes(v2Params.get('preview')))showAuth(v2Params.get('preview'));
document.fonts.ready.then(()=>{
  const loaded=[...document.fonts].some(f=>f.family==='HarmonyPreview'&&f.status==='loaded');
  if(!loaded){const note=reviewBar.querySelector('.font-note');note.textContent='鸿蒙字体未载入 · 当前为系统回退';note.style.color='var(--danger)';}
});
