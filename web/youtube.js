'use strict';
const yt = {jobs:[],current:null,timer:null,busy:false,seenJob:null,seenTracks:new Set(),partnerMatches:{},partnerQueue:[],partnerActive:0};
const ytLabels = {running:'Ищем треки',completed:'Разбор завершён',failed:'Не удалось завершить',cancelled:'Разбор отменён',interrupted:'Разбор прерван'};
function youtubeVideoId(value){
  try{
    const url=new URL(value.trim());
    if(!['https:','http:'].includes(url.protocol)||url.username||url.password||url.port)return null;
    const parts=url.pathname.replace(/^\/|\/$/g,'').split('/');
    let id=null;
    if(url.hostname==='youtu.be'&&parts.length===1)id=parts[0];
    else if(['youtube.com','www.youtube.com','m.youtube.com','music.youtube.com'].includes(url.hostname)){
      if(url.pathname==='/watch')id=url.searchParams.get('v');
      else if(parts.length===2&&['live','shorts','embed'].includes(parts[0]))id=parts[1];
    }
    return /^[A-Za-z0-9_-]{11}$/.test(id||'')?id:null;
  }catch{return null;}
}
function youtubePreview(){
  const preview=$('#youtube-preview'),id=youtubeVideoId($('#youtube-url').value);
  if(preview.dataset.videoId===(id||''))return;
  preview.dataset.videoId=id||'';
  preview.replaceChildren();preview.hidden=!id;
  if(!id)return;
  const image=document.createElement('img'),caption=document.createElement('figcaption');
  image.alt='Обложка DJ-сета на YouTube';image.referrerPolicy='no-referrer';
  caption.textContent='Загружаем обложку…';
  image.onload=()=>{if(preview.dataset.videoId!==id)return;if(image.naturalWidth<=120){image.hidden=true;caption.textContent='Обложка недоступна. Можно запустить анализ ссылки.';}else caption.textContent='Обложка видео · YouTube';};
  image.onerror=()=>{if(preview.dataset.videoId!==id)return;image.hidden=true;caption.textContent='Не удалось загрузить обложку. Можно запустить анализ ссылки.';};
  preview.append(image,caption);
  image.src='https://i.ytimg.com/vi/'+id+'/hqdefault.jpg';
}
$('#youtube-url').addEventListener('input',youtubePreview);
$('#youtube-url').addEventListener('change',youtubePreview);
youtubePreview();
function youtubeRender(){
  const job=yt.current, running=job?.status==='running';
  $('#youtube-start').disabled=yt.busy||running||state.demo;
  if(!job){$('#youtube-current').innerHTML=`<div class="yt-placeholder">${icon('wave')}<p>${state.demo?'Открой приложение из чата бота, чтобы распознать сет.':'Добавь ссылку — найденные треки появятся здесь по мере анализа.'}</p></div>`;}
  else{
    const match=job.progress.match(/Проверено (\d+)\/(\d+)/), percent=match&&Number(match[2])?Math.min(100,Math.round(100*Number(match[1])/Number(match[2]))):null;
    const tracks=job.tracks||[];
    const partnerDownloadCount=tracks.reduce((count,_track,index)=>count+(['found','sending'].includes(yt.partnerMatches[`${job.id}:${index}`]?.status)?1:0),0);
    const partnerSending=tracks.some((_track,index)=>yt.partnerMatches[`${job.id}:${index}`]?.status==='sending');
    if(yt.seenJob!==job.id){yt.seenJob=job.id;yt.seenTracks=new Set();}
    tracks.forEach((track,index)=>{
      const key=`${job.id}:${index}`,saved=track.partner_search;
      if(['found','sending','sent'].includes(saved?.status)&&saved.result?.id){
        yt.partnerMatches[key]={status:saved.status,result:saved.result,deliveryJobId:saved.delivery_job_id,track};
        if(saved.status==='sending'&&saved.delivery_job_id)youtubeResumePartnerDelivery(job.id,index,yt.partnerMatches[key],track);
      }else if(saved?.status==='missing')
        yt.partnerMatches[key]={status:'missing',track};
    });
    youtubeQueuePartnerSearch(job,tracks);
    let discoveryIndex=0;
    const renderedTracks=tracks.map((track,i)=>{
      const key=JSON.stringify([track.artist.trim().toLowerCase(),track.title.trim().toLowerCase()]);
      const fresh=!yt.seenTracks.has(key);yt.seenTracks.add(key);
      const partner=yt.partnerMatches[`${job.id}:${i}`];
      const partnerAction=partner?.status==='found'
        ?`<button class="secondary yt-partner-deliver" data-yt-partner-deliver="${i}">${icon('download')}<span>Скачать</span></button>`:partner?.status==='sending'?'<span class="yt-partner-match">Отправляем…</span>':partner?.status==='sent'?'<span class="yt-partner-match">Отправлено в чат</span>':'';
      const partnerInfo=['found','sending','sent'].includes(partner?.status)?`<small class="yt-partner-match">Найдено у партнёра: ${escapeHtml(partner.result.title||partner.result.name||track.title)} · ${escapeHtml(partner.result.artists||track.artist)}</small>`:partner?.status==='missing'?'<small class="yt-partner-match is-missing">У партнёра не найдено</small>':partner?.status==='searching'?'<small class="yt-partner-match">Ищем у партнёра…</small>':partner?.status==='queued'?'<small class="yt-partner-match">В очереди на поиск у партнёра…</small>':partner?.status==='error'?'<small class="yt-partner-match is-missing">Поиск у партнёра временно недоступен</small>':'';
      return `<li class="${fresh?'yt-new-track':''}" style="--discovery-delay:${fresh?Math.min(discoveryIndex++*.12,1.2):0}s"><span class="yt-track-number">${String(i+1).padStart(2,'0')}</span><span><strong>${escapeHtml(track.title)}</strong><small>${escapeHtml(track.artist)}</small>${partnerInfo}</span>${track.timestamp?`<time>${escapeHtml(track.timestamp)}</time>`:''}${partnerAction}</li>`;
    }).join('');
    const sourceNote=(job.report||'').split('\n').find(line=>line.includes('аудио не проверялось')||line.includes('Распознавание аудио не завершено'))||'';
    $('#youtube-current').innerHTML=`<article class="yt-result"><div class="yt-result-head"><span class="yt-status ${running?'is-running':''}">${running?icon('wave'):icon('check')}${escapeHtml(ytLabels[job.status]||job.status)}</span><strong>${tracks.length} треков в списке</strong></div><h2>${escapeHtml(job.title)}</h2><p class="yt-progress-message">${escapeHtml(job.progress.split('\n\n')[0].replace(/Найдено треков: (\d+)/,'Распознано аудиофрагментов: $1'))}</p>${sourceNote?`<p class="yt-hint">${escapeHtml(sourceNote)}</p>`:''}${running?`<div class="yt-scanner"><div class="yt-scanner-orbit"></div><div class="yt-scanner-wave">${[0,1,2,3,4,5,6].map(i=>`<i style="--bar:${i}"></i>`).join('')}</div><div><strong>Поиск треков продолжается</strong><span>Новые находки появятся в списке ниже</span></div></div><div class="yt-progress ${percent===null?'is-indeterminate':''}" ${percent!==null?`role="progressbar" aria-valuenow="${percent}" aria-valuemin="0" aria-valuemax="100"`:''}><span style="width:${percent??30}%"></span></div><p class="yt-hint">${percent!==null?percent+'% фрагментов проверено · ':''}Можно перейти в другой раздел. Анализ продолжится, пока приложение работает на компьютере.</p><button class="secondary" data-yt-cancel="${job.id}">${icon('stop')}Остановить</button>`:''}
    ${tracks.length?`<div class="yt-found-heading"><h3>Треки из анализа</h3><span>${running?'<i class="live-dot"></i> ':''}${tracks.length}</span></div><p class="yt-hint">Это список треков, найденных анализом сета. Совпадения ищутся у партнёра отдельно: сейчас проверяется ${yt.partnerActive}, в очереди ${yt.partnerQueue.length}. Кнопка скачивания появится только для совпадений у партнёра.</p><ol class="yt-tracks">${renderedTracks}</ol>`:''}
    ${job.report?`<div class="set-actions"><button class="secondary" data-yt-download>${icon('download')}Скачать TXT</button>${!state.local&&partnerDownloadCount?`<button class="primary" data-yt-send-found="${job.id}" ${partnerSending?'disabled':''}>${icon('download')}${partnerSending?'Отправляем ·':'Скачать найденные треки ·'} ${partnerDownloadCount}</button>`:''}</div><p class="yt-hint">Список может быть неполным. Источники и примечания доступны в отчёте.</p><details class="yt-report"><summary>Полный отчёт и источники</summary><pre>${escapeHtml(job.report)}</pre></details>`:''}</article>`;
  }
  $('#youtube-history').innerHTML=yt.jobs.length?`<div class="section-heading"><h2>Твои разборы</h2></div><div class="yt-history">${yt.jobs.map(row=>`<button class="yt-history-item ${row.id===job?.id?'selected':''}" data-yt-job="${row.id}">${icon('youtube')}<span><strong>${escapeHtml(row.title)}</strong><small>${escapeHtml(ytLabels[row.status]||row.status)} · ${(row.tracks||[]).length} треков</small></span>${icon('arrow-right')}</button>`).join('')}</div>`:'';
}
function youtubeQueuePartnerSearch(job,tracks){
  if(state.demo||!job?.id)return;
  tracks.forEach((track,index)=>{
    const key=`${job.id}:${index}`;
    if(yt.partnerMatches[key])return;
    yt.partnerMatches[key]={status:'queued'};
    yt.partnerQueue.push({jobId:job.id,index,key,track});
  });
  youtubePumpPartnerSearches();
}
async function youtubeSearchPartnerTrack(track){
  const search=async(trackName,artists)=>api('/spotify/search-track',{method:'POST',timeoutMs:90000,body:JSON.stringify({track_name:trackName,artists})});
  const first=await search(track.title,track.artist);
  const hasTrackId=payload=>/^[A-Za-z0-9]{22}$/.test(String(payload?.result?.id||''));
  if(hasTrackId(first))return first;
  const title=track.title.trim(),artist=track.artist.trim();
  if(!title||!artist||title.toLocaleLowerCase()===artist.toLocaleLowerCase())return first;
  const reversed=await search(artist,title);
  return hasTrackId(reversed)?reversed:first;
}
function youtubePumpPartnerSearches(){
  while(yt.partnerActive<3&&yt.partnerQueue.length){
    const item=yt.partnerQueue.shift();yt.partnerActive++;yt.partnerMatches[item.key]={status:'searching'};
    youtubeSearchPartnerTrack(item.track)
      .then(payload=>{
        const result=payload?.result;
        yt.partnerMatches[item.key]=result&&/^[A-Za-z0-9]{22}$/.test(String(result.id||''))
          ?{status:'found',result}:{status:'missing'};
        youtubePersistPartnerSearch(item.jobId,item.index,yt.partnerMatches[item.key],item.track);
      })
      .catch(error=>{yt.partnerMatches[item.key]={status:'error'};console.warn('Partner track search failed:',error.message);})
      .finally(()=>{yt.partnerActive--;if(yt.current?.id===item.jobId)youtubeRender();youtubePumpPartnerSearches();});
  }
}
function youtubePersistPartnerSearch(jobId,index,match,track){
  api(`/youtube/jobs/${encodeURIComponent(jobId)}/tracks/${index}/partner-search`,{
    method:'PUT',body:JSON.stringify({status:match.status,result:['found','sending','sent'].includes(match.status)?match.result:undefined,delivery_job_id:match.deliveryJobId,track_title:track?.title,track_artist:track?.artist})
  }).catch(error=>console.warn('Could not persist partner search result:',error.message));
}
async function youtubeResumePartnerDelivery(jobId,index,match,track){
  if(match.resuming)return;match.resuming=true;
  try{
    const status=await api(`/spotify/deliver/${encodeURIComponent(match.deliveryJobId)}`);
    const delivered=(status.sent_track_ids||[]).includes(String(match.result?.id));
    if(delivered){match.status='sent';youtubePersistPartnerSearch(jobId,index,match,track);}
    else if(['partial','failed','interrupted','completed'].includes(status.status)){match.status='found';match.deliveryJobId=null;youtubePersistPartnerSearch(jobId,index,match,track);}
    else{setTimeout(()=>youtubeResumePartnerDelivery(jobId,index,match,track),5000);return;}
  }catch(error){console.warn('Could not restore partner delivery progress:',error.message);}
  finally{match.resuming=false;if(yt.current?.id===jobId)youtubeRender();}
}
function youtubeSchedule(){clearTimeout(yt.timer);if(yt.current?.status==='running')yt.timer=setTimeout(youtubePoll,2500);}
async function youtubePoll(){
  const id=yt.current?.id;if(!id)return;
  try{const job=await api('/youtube/jobs/'+id);if(yt.current?.id!==id)return;yt.current=job;yt.jobs=yt.jobs.map(row=>row.id===id?job:row);youtubeRender();}
  catch(error){$('#youtube-current .yt-hint')?.replaceChildren(document.createTextNode('Соединение прервалось. Повторяем подключение…'));}
  youtubeSchedule();
}
async function youtubeLoad(){
  if(state.demo){youtubeRender();return;}
  try{yt.jobs=await api('/youtube/jobs');const active=yt.jobs.find(row=>row.status==='running');yt.current=active||yt.jobs.find(row=>row.id===yt.current?.id)||yt.jobs[0]||null;youtubeRender();youtubeSchedule();}
  catch(error){$('#youtube-current').innerHTML=`<div class="yt-placeholder"><p>${escapeHtml(error.message)}</p><button class="secondary" data-yt-retry>Повторить подключение</button></div>`;}
}
$('#youtube-form').addEventListener('submit',async event=>{
  event.preventDefault();if(yt.busy||yt.current?.status==='running'||state.demo)return;
  yt.busy=true;youtubeRender();haptic();
  try{const job=await api('/youtube/jobs',{method:'POST',body:JSON.stringify({url:$('#youtube-url').value.trim()})});yt.current=job;yt.jobs=[job,...yt.jobs.filter(row=>row.id!==job.id)];youtubeRender();youtubeSchedule();}
  catch(error){toast(error.message);}
  finally{yt.busy=false;youtubeRender();}
});
$('#page-youtube').addEventListener('click',async event=>{
  const button=event.target.closest('button');if(!button)return;
  if(button.hasAttribute('data-yt-retry'))return youtubeLoad();
  if(button.dataset.ytSendFound){
    const job=yt.current;
    if(!job||job.id!==button.dataset.ytSendFound)return;
    // Use the analyzer's list order, not the order in which concurrent partner
    // searches happened to finish.
    const batch=(job.tracks||[]).map((track,index)=>({track,index,match:yt.partnerMatches[`${job.id}:${index}`]}))
      .filter(item=>item.match?.status==='found'&&item.match.result?.id);
    if(!batch.length)return;
    button.disabled=true;
    batch.forEach(({match})=>{match.status='sending';});youtubeRender();
    try{
      const response=await api('/spotify/deliver',{method:'POST',body:JSON.stringify({mode:'tracks',tracks:batch.map(({track,match})=>({track_id:String(match.result.id),title:String(match.result.name||match.result.title||track.title),performer:String(match.result.artists||track.artist||'')}))})});
      batch.forEach(({track,index,match})=>{match.deliveryJobId=response.job_id;youtubePersistPartnerSearch(job.id,index,match,track);});
      let status;
      while(true){
        status=await api(`/spotify/deliver/${encodeURIComponent(response.job_id)}`);
        const sent=new Set(status.sent_track_ids||[]);
        batch.forEach(({track,index,match})=>{
          if(sent.has(String(match.result.id))){match.status='sent';youtubePersistPartnerSearch(job.id,index,match,track);}
        });
        if(['completed','partial','failed','interrupted'].includes(status.status))break;
        if(yt.current?.id===job.id)youtubeRender();
        await new Promise(resolve=>setTimeout(resolve,1500));
      }
      const sent=new Set(status?.sent_track_ids||[]);
      batch.forEach(({track,index,match})=>{
        if(sent.has(String(match.result.id))){match.status='sent';}
        else{match.status='found';match.deliveryJobId=null;}
        youtubePersistPartnerSearch(job.id,index,match,track);
      });
      const delivered=batch.filter(({match})=>sent.has(String(match.result.id))).length;
      toast(delivered===batch.length?`В чат отправлено треков: ${delivered}.`:delivered?`Отправлено ${delivered} из ${batch.length}. Неотправленные остались доступны для повторной отправки.`:status?.message||'Не удалось отправить треки.');
    }catch(error){
      batch.forEach(({track,index,match})=>{match.status='found';match.deliveryJobId=null;youtubePersistPartnerSearch(job.id,index,match,track);});
      toast(error.message);
    }
    youtubeRender();return;
  }
  if(button.dataset.ytPartnerDeliver!==undefined){
    const index=Number(button.dataset.ytPartnerDeliver),key=`${yt.current?.id}:${index}`,match=yt.partnerMatches[key];
    if(!match?.result)return;
    const result=match.result;match.sending=true;youtubeRender();
    try{
      const response=await api('/spotify/deliver',{method:'POST',body:JSON.stringify({mode:'tracks',tracks:[{track_id:String(result.id),title:String(result.name||result.title||'Трек'),performer:String(result.artists||'')}]})});
      match.status='sending';match.deliveryJobId=response.job_id;youtubePersistPartnerSearch(yt.current.id,index,match,yt.current.tracks[index]);
      let status;
      for(let attempt=0;attempt<75;attempt++){
        status=await api(`/spotify/deliver/${encodeURIComponent(response.job_id)}`);
        if(['completed','partial','failed','interrupted'].includes(status.status))break;
        await new Promise(resolve=>setTimeout(resolve,1200));
      }
      if(status?.status==='completed'){match.status='sent';youtubePersistPartnerSearch(yt.current.id,index,match,yt.current.tracks[index]);toast('Трек отправлен в чат с ботом.');}
      else{match.status='found';match.deliveryJobId=null;youtubePersistPartnerSearch(yt.current.id,index,match,yt.current.tracks[index]);toast(status?.message||'Не удалось отправить трек.');}
    }catch(error){match.status=match.deliveryJobId?'sending':'found';toast(error.message);}
    youtubeRender();return;
  }
  if(button.dataset.ytJob){yt.current=yt.jobs.find(row=>row.id===button.dataset.ytJob);youtubeRender();youtubeSchedule();return;}
  if(button.hasAttribute('data-yt-download')){const blob=new Blob([yt.current.report],{type:'text/plain;charset=utf-8'}),url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;link.download='youtube-tracklist.txt';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);return;}
  button.disabled=true;
  try{
    if(button.dataset.ytCancel){await api('/youtube/jobs/'+button.dataset.ytCancel+'/cancel',{method:'POST'});await youtubePoll();}
    if(button.dataset.ytSend){await api('/youtube/jobs/'+button.dataset.ytSend+'/send',{method:'POST'});toast('Треклист отправлен в чат бота');}
  }catch(error){toast(error.message);}
  finally{button.disabled=false;}
});
if(state.page==='youtube')youtubeLoad();
