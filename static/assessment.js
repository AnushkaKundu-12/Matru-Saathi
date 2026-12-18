
const panel = document.querySelector('#panel');
const error = document.querySelector('#error');
const help = document.querySelector('#help');
let historyData, assessmentId;

function el(tag,text,parent=panel) {
  const item = document.createElement(tag);
  item.textContent = text;
  parent.append(item);
  return item;
}
function screen(title) {
  panel.replaceChildren();
  error.textContent = '';
  const heading=el('h2',title);
  heading.tabIndex=-1;
  heading.focus({preventScroll:true});
  window.scrollTo(0,0);
}
function button(title,run) {
  const item = el('button',title);
  item.onclick = async () => {
    const controls = panel.querySelectorAll('button,input,textarea,select');
    controls.forEach(control => control.disabled = true);
    error.textContent = '';
    try {
      await run();
    } catch (err) {
      if(err.name!=='AbortError')
        showError('The report could not be confirmed. Contact a maternity professional directly. If urgent, seek immediate medical care. '+err.message);
    } finally {
      controls.forEach(control => control.disabled = false);
    }
  };
}
function field(label,tag) {
  return el(tag,'',el('label',label));
}
function details(result) {
  const box = el('details','');
  el('summary','What the app picked up',box);
  const list = el('ul','',box);
  for (const m of result.mentions) {
    const words = [m.label,m.polarity,m.onset,...m.modifiers].filter(Boolean);
    if(m.method === 'spelling') words.push('possible spelling of “'+m.suggestion+'”');
    el('li','“'+m.phrase+'” → '+words.join(' · '),list);
  }
  for (const reading of result.readings) el('li',reading.raw,list);
  if(!list.children.length) el('p','No clear match. Speak with a health professional about your concern.',box);
}
function start(story='') {
  historyData={story,selected:null,started:'',replies:[]};
  assessmentId=crypto.randomUUID();
  screen('What has changed since delivery?');
  el('small','Use a fictional example. Completed reports are saved automatically to your account.');
  const input=field('Describe it in English or Hindi written in English letters.','textarea');
  input.maxLength=1500;
  input.rows=3;
  input.value=story;
  input.placeholder='Kal se mere sar mein dard hai.';
  button('Continue',async()=>{
    if(!input.value.trim()){error.textContent='Enter a fictional concern first.';return;}
    historyData.story=input.value.trim();
    const result=await api('/suggest',{story:historyData.story});
    if(result.possible_warning || result.uncertain || !result.topic_ids.length) {
      if(result.possible_warning) showError('Possible warning sign. Seek immediate medical care now.');
      await next(historyData);
    } else confirmStory(result);
  });
}
function confirmStory(result) {
  screen('Check what the app understood');
  el('p',historyData.story);
  el('small','Keep all concerns that apply. You can correct the wording below.');
  const chosen = new Set(result.topic_ids);
  const boxes = el('div','');
  function addTopic(key) {
    const label = el('label','',boxes);
    const box = el('input','',label);
    box.type='checkbox';
    box.checked=true;
    box.onchange=()=>box.checked?chosen.add(key):chosen.delete(key);
    el('span',result.choices[key],label);
  }
  result.topic_ids.forEach(addTopic);
  const select = field('Another concern (optional)','select');
  el('option','Choose another concern…',select).value='';
  for(const [key,name] of Object.entries(result.choices)){
    if(!chosen.has(key)) el('option',name,select).value=key;
  }
  select.onchange=()=>{
    if(!select.value) return;
    chosen.add(select.value);
    addTopic(select.value);
    select.options[select.selectedIndex].remove();
    select.selectedIndex=0;
  };
  const onset=field('When did the first concern start? (optional)','input');
  onset.value=result.onset;
  onset.maxLength=100;
  details(result);
  button('Confirm and continue',()=>next({...historyData,selected:[...chosen],started:onset.value.trim()}));
  button('Edit my words',()=>start(historyData.story));
}
async function next(candidate) {
  const result=await api('/step',candidate,'POST',{'Idempotency-Key':assessmentId});
  historyData=candidate;
  if(result.action) {
    showReport(result,true);
    return;
  }
  screen(result.prompt);
  if(result.key!=='started' && historyData.replies.at(-1)?.key===result.key)
    el('small','Your update was added. Please answer the question above or choose Unsure.');
  const answer=text=>next({...historyData,replies:[...historyData.replies,{key:result.key,text}]});
  for(const value of result.choices) button(value,()=>answer(value));
  const reply=field('Or reply in your own words and mention any new symptom','textarea');
  reply.maxLength=800;
  button('Submit reply',()=>{
    if(!reply.value.trim()) {error.textContent='Type a reply or choose an answer above.';return;}
    return answer(reply.value.trim());
  });
  details(result);
  button('Edit original report',()=>start(historyData.story));
}
function showReport(result,fresh=false) {
  const title=result.status==='urgent'?'Seek care now':'Clinical review';
  screen(fresh ? title : 'Saved assessment');
  if(!fresh) {
    el('small',formatDate(result.created));
    el('h3','Advice at the time of this report');
  }
  const action=el('p',result.action);
  if(result.status==='urgent') {
    action.className='clinical';
    button('Emergency Help',()=>help.showModal());
  }
  if(fresh) el('small','Saved to your account · '+formatDate(result.created));
  el('small','No report or emergency alert has been sent.');
  el('h3','Assessment history');
  const list=el('dl','');
  for(const [key,value] of Object.entries(result.history)) {
    el('dt',key,list);el('dd',value,list);
  }
  details(result);
  if(fresh) {
    button('Revise as a new report',()=>start(historyData.story));
    button('New assessment',()=>start());
  }
  el('a','Previous Health Reports',el('p','')).href='#reports';
}

const guide=document.querySelector('#guide');
guide.ontoggle=async()=>{
  const holder=document.querySelector('#entries');
  if(!guide.open || holder.children.length) return;
  try {
    const response=await fetch('/guide');
    const data=await response.json();
    for(const row of data.signs){
      const block=el('details','',holder);
      el('summary',row.title,block);
      el('p',row.sign,block);
      el('p',row.concern,block);
      el('strong',row.level==='now'?'Seek immediate medical care.':'Contact the maternity team without delay.',block);
      for(const ref of row.refs){
        const [title,url]=data.sources[ref-1];
        const link=el('a',title,el('p','',block));
        link.href=url;
        link.target='_blank';
        link.rel='noopener noreferrer';
      }
    }
  } catch {error.textContent='Cannot load the reference. Check the local server.';}
};
