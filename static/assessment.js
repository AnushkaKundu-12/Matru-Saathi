const panel = document.querySelector('#panel');
const error = document.querySelector('#error');
const help = document.querySelector('#help');
let historyData, assessmentId;
let language = 'en';
const tr = (english,hindi) => language==='hi' ? hindi : english;
const hindiAnswers = {Yes:'हाँ', No:'नहीं', Unsure:'पता नहीं', Today:'आज', Yesterday:'कल', Earlier:'इससे पहले'};
const topicNames = {
  headache:'सिर दर्द', tired:'थकान', wound_pain:'घाव या टाँके', leg:'हाथ या पैर की परेशानी',
  sick:'मतली', bleed:'खून बहना', anaemia:'पीलापन या कमज़ोरी', pain:'पेट या प्रसव के स्थान पर दर्द',
  uti:'पेशाब में जलन', control:'पेशाब या मल पर नियंत्रण नहीं', yellow:'आँखें या त्वचा पीली',
  swelling:'सूजन', breast:'स्तन में दर्द या लालिमा', mood:'उदासी या घबराहट', bp:'बढ़ा हुआ रक्तचाप',
  temp:'बुखार या कंपकंपी', eyes:'नज़र में बदलाव', chest:'सीने में दर्द या धड़कन में बदलाव',
  breath:'साँस लेने में तकलीफ़', vomit:'तेज़ मतली या उल्टी', faint:'बेहोशी या चक्कर',
  loss:'बहुत खून बहना', head:'तेज़ या लगातार सिर दर्द', abd:'पेट में तेज़ दर्द',
  fatigue:'बहुत कमज़ोरी', pressure:'बहुत बढ़ा हुआ रक्तचाप', limb:'हाथ या पैर में दर्द या सूजन',
  wound:'घाव की परेशानी', face:'बहुत सूजन', discharge:'असामान्य स्राव', urine:'पेशाब नहीं होना',
  confusion:'मानसिक उलझन', harm:'चोट पहुँचाने के विचार', fit:'दौरा', stroke:'बोलने या चलने में अचानक बदलाव'
};
// These insert editable words. The same /suggest and /step rules evaluate them.
const examples = [
  ['Headache','सिर दर्द'], ['Weakness','कमज़ोरी'], ['Nausea','मतली'], ['Bleeding','खून बहना'],
  ['Fever','बुखार'], ['Swelling','सूजन'], ['Stomach pain','पेट दर्द'], ['Chest pain','सीने में दर्द'],
  ['Difficulty breathing','साँस लेने में तकलीफ़'], ['Dizziness','चक्कर'], ['Vomiting','उल्टी'],
  ['Breast pain','स्तन में दर्द'], ['Stitches','टाँके'], ['Sad','उदास'], ['Burning urination','पेशाब में जलन']
];

function el(tag,text,parent=panel) {
  const item = document.createElement(tag);
  item.textContent = text;
  parent.append(item);
  return item;
}
function screen(title) {
  stopMedia();
  panel.replaceChildren();
  error.textContent = '';
  const heading=el('h2',title);
  heading.tabIndex=-1;
  heading.focus({preventScroll:true});
  window.scrollTo(0,0);
  return heading;
}
function question(title,rerender) {
  const heading = screen(title);
  panel.classList.add('interview');
  panel.lang = language;
  const bar = el('div','');
  bar.className = 'interview-tools';
  panel.prepend(bar);
  const selector = el('select','',bar);
  selector.setAttribute('aria-label','Language / भाषा');
  for (const [code,name] of [['en','English'],['hi','हिन्दी']]) {
    const opt = el('option',name,selector);
    opt.value = code;
    opt.lang = code;
  }
  selector.value = language;
  const emergency = document.querySelector('.subnav .emergency');
  emergency.lastChild.textContent = tr(' Emergency Help',' आपातकालीन सहायता');
  selector.onchange = () => {
    stopMedia();
    language = selector.value;
    rerender();
  };
  window.readButton?.(bar,heading.textContent);
}
function button(title,run,parent=panel) {
  const item = el('button',title,parent);
  item.type='button';
  item.onclick = async () => {
    if (panel.classList.contains('capturing')) return;
    const controls = panel.querySelectorAll('button:enabled,input:enabled,textarea:enabled,select:enabled');
    controls.forEach(control => control.disabled = true);
    error.textContent = '';
    try {
      await run();
    } catch (err) {
      if(err.name!=='AbortError') {
        showError(tr('Could not confirm this report. Your words are still here. Check the local server and retry. Seek immediate care if urgent. ',
          'रिपोर्ट की पुष्टि नहीं हुई। आपके शब्द यहीं हैं। सर्वर जाँचकर फिर कोशिश करें। आपात स्थिति में तुरंत चिकित्सा सहायता लें। ')+err.message);
      }
    } finally {
      controls.forEach(control => control.disabled = false);
    }
  };
  return item;
}
function field(label,tag) {
  return el(tag,'',el('label',label));
}
function details(result) {
  const box = el('details','');
  el('summary',tr('What the app picked up','ऐप ने क्या समझा'),box);
  const list = el('ul','',box);
  for (const m of result.mentions) {
    const polarity = {reported:'बताया',denied:'नहीं है',possible:'संभव'}[m.polarity];
    const words = [tr(m.label,topicNames[m.id] || m.label),tr(m.polarity,polarity),m.onset,m.duration,
      m.frequency,m.severity,m.progression,...m.modifiers].filter(Boolean);
    if(m.method === 'spelling') words.push(tr('possible spelling of ','संभावित शब्द ')+m.suggestion);
    el('li','“'+m.phrase+'” → '+[...new Set(words)].join(' · '),list);
  }
  for (const reading of result.readings) el('li',reading.raw,list);
  if(!list.children.length) el('p',tr('No clear match. Speak with a health professional.',
    'स्पष्ट जानकारी नहीं मिली। स्वास्थ्यकर्मी से बात करें।'),box);
}

// A language change rebuilds the labels, retaining any unsent draft and review requirement.
function composer(label, limit, draft, submitText, send) {
  const form = el('div','');
  form.className = 'composer';
  const input = document.createElement('textarea');
  input.maxLength = limit;
  input.rows = 3;
  input.value = draft.text;
  input.placeholder = limit===1500 ? tr('Kal se mere sar mein dard hai.','कल से मेरे सिर में दर्द है।') : '';
  input.spellcheck = false;
  input.setAttribute('autocorrect','off');
  if (window.voiceInput) voiceInput(form,input);
  else el('small',tr('Voice unavailable. Type or choose symptoms.','आवाज़ उपलब्ध नहीं है। लिखें या लक्षण चुनें।'),form);
  el('label',label,form).append(input);
  const review = el('label','',form);
  review.className='transcript-check';
  const check = el('input','',review);
  check.type='checkbox';
  const note = el('span','',review);
  function update() {
    draft.text = input.value;
    check.checked = false;
    review.hidden = !draft.review;
    note.textContent = (draft.review==='uncertain' ? tr('Speech was unclear. Correct or re-record first. ',
      'आवाज़ साफ़ नहीं थी। पहले सुधारें या फिर बोलें। ') : '')+
      tr('I checked the transcript and it is correct.','मैंने शब्द जाँच लिए हैं और वे सही हैं।');
    panel.querySelectorAll('.answers button').forEach(b => b.disabled=!!draft.text.trim());
  }
  input.oninput = () => {if (!input.value.trim()) draft.review=null; update();};
  input.addEventListener('transcribed', () => { draft.review=input.dataset.review; update(); });
  update();
  button(submitText, () => {
    if (!input.value.trim()) {
      input.focus();
      return showError(tr('Type, speak or choose an option.','लिखें, बोलें या कोई विकल्प चुनें।'));
    }
    if (draft.review && !check.checked) {
      check.focus();
      return showError(tr('Check and confirm the transcript first.','पहले लिखे शब्दों को जाँचकर पुष्टि करें।'));
    }
    return send(input.value.trim());
  },form);
  const picker = el('details','',form);
  el('summary',tr('Choose symptoms instead','लक्षण चुनें'),picker);
  const choices = el('div','',picker);
  choices.className = 'examples';
  for (const pair of examples) {
    const phrase = tr(...pair);
    const option=el('button',phrase,choices);
    option.className='outline';
    option.onclick=() => {
      if (panel.classList.contains('capturing')) return;
      const value = [input.value.trim(),phrase].filter(Boolean).join(', ');
      if (value.length>limit) return showError(tr('Shorten the text first.','पहले कुछ शब्द हटाएँ।'));
      input.value=value;
      input.dispatchEvent(new Event('input'));
      input.focus();
    };
  }
}

function start(story='', keepReplies=false) {
  if (!keepReplies) {
    historyData={story,selected:null,started:'',replies:[]};
    assessmentId=crypto.randomUUID();
  }
  const draft={text:story};
  function render() {
    question(tr('What has changed since delivery?','प्रसव के बाद क्या बदलाव आया है?'),render);
    el('small',tr('Fictional cases only. Completed reports are saved to your account.',
      'केवल काल्पनिक उदाहरण दें। पूरी रिपोर्ट आपके खाते में सुरक्षित होती है।'));
    composer(tr('Speak or type in English, हिन्दी or Hinglish.','हिन्दी, अंग्रेज़ी या हिंग्लिश में बोलें या लिखें।'),
      1500,draft,tr('Continue','आगे बढ़ें'),async text=>{
        const result=await api('/suggest',{story:text});
        historyData={...historyData,story:text,selected:null,started:''};
        if(result.possible_warning || result.uncertain || !result.topic_ids.length) {
          if(result.possible_warning) showError(tr('Possible warning sign. Seek immediate medical care now.',
            'खतरे का संकेत हो सकता है। तुरंत चिकित्सा सहायता लें।'));
          await next(historyData);
        } else confirmStory(result);
      });
  }
  render();
}

function confirmStory(result) {
  const chosen = new Set(result.topic_ids);
  const visible = new Set(chosen);
  let when=result.onset;
  function render() {
    question(tr('Check what the app understood','ऐप ने जो समझा है उसे जाँचें'),render);
    el('p',historyData.story);
    el('small',tr('Keep all concerns that apply.','सभी लागू परेशानियाँ चुनें।'));
    const boxes = el('div','');
    const labelFor = key => tr(result.choices[key],topicNames[key] || result.choices[key]);
    function addTopic(key) {
      const label = el('label','',boxes);
      const box = el('input','',label);
      box.type='checkbox';
      box.checked=chosen.has(key);
      box.onchange=()=>box.checked?chosen.add(key):chosen.delete(key);
      el('span',labelFor(key),label);
    }
    visible.forEach(addTopic);
    const select = field(tr('Another concern (optional)','अन्य परेशानी (वैकल्पिक)'),'select');
    el('option',tr('Choose another concern…','अन्य परेशानी चुनें…'),select).value='';
    for(const key of Object.keys(result.choices)){
      if(!visible.has(key)) el('option',labelFor(key),select).value=key;
    }
    select.onchange=()=>{
      if(!select.value) return;
      chosen.add(select.value);
      visible.add(select.value);
      addTopic(select.value);
      select.options[select.selectedIndex].remove();
      select.selectedIndex=0;
    };
    const onset=field(when ? tr('Reported onset (editable)','शुरुआत का समय (बदल सकते हैं)') :
      tr('When did the first concern start? (optional)','पहली परेशानी कब शुरू हुई? (वैकल्पिक)'),'input');
    onset.value=when;
    onset.maxLength=100;
    onset.oninput=()=>{when=onset.value;};
    details(result);
    button(tr('Confirm and continue','पुष्टि कर आगे बढ़ें'),()=>next({...historyData,selected:[...chosen],started:when.trim()}));
    button(tr('Edit my words','मेरे शब्द बदलें'),()=>start(historyData.story,true));
  }
  render();
}

async function next(candidate) {
  const replies = candidate.replies.map(({key,text,language})=>({key,text,language}));
  const result=await api('/step',{...candidate,replies,language},'POST',{'Idempotency-Key':assessmentId});
  historyData=candidate;
  if(result.action) return showReport(result,true);
  followup(result);
}

function followup(result) {
  const draft={text:''};
  function render() {
    question(result.prompts[language],render);
    if(result.key!=='started' && historyData.replies.at(-1)?.key===result.key)
      el('small',tr('Your update was added. Please answer the question or choose Unsure.',
        'आपकी बात जोड़ ली गई है। सवाल का जवाब दें या पता नहीं चुनें।'));
    const answer=text=>next({...historyData,replies:[...historyData.replies,
      {key:result.key,text,language,prompts:result.prompts}]});
    const answers=el('div','');
    answers.className='answers';
    for(const choice of result.choices) {
      const value=tr(choice,hindiAnswers[choice]);
      button(value,()=>answer(value),answers);
    }
    composer(tr('Or speak or type a reply. Include any new symptoms.',
      'या बोलकर या लिखकर जवाब दें। कोई नया लक्षण भी बताएँ।'),800,draft,tr('Submit reply','जवाब भेजें'),answer);
    reviewAnswers(render);
    details(result);
  }
  render();
}

function reviewAnswers(render, completed=false) {
  const previous=el('details','');
  const title=completed ? tr('Revise as a new report','नई रिपोर्ट में सुधारें') :
    tr('Review or correct earlier answers','पहले के जवाब जाँचें या सुधारें');
  el('summary',title,previous);
  el('p',historyData.story,previous);
  button(tr('Edit original report','पहली बात बदलें'),()=>{
    if (completed) assessmentId=crypto.randomUUID();
    start(historyData.story,true);
  },previous);
  historyData.replies.forEach((reply,i)=>{
    el('p',reply.prompts[language],previous);
    el('strong',reply.text,previous);
    button(tr('Edit answer ','जवाब बदलें ')+(i+1),()=>edit(i),previous);
  });
  function edit(index) {
    if (completed) assessmentId=crypto.randomUUID();
    const reply=historyData.replies[index];
    const revised={text:reply.text};
    function showEditor() {
      question(reply.prompts[language],showEditor);
      composer(tr('Correct this reply. Other answers will be kept.','यह जवाब सुधारें। बाकी जवाब बने रहेंगे।'),
        800,revised,tr('Save correction','सुधार सहेजें'),text=>{
          const replies=historyData.replies.slice();
          replies[index]={...reply,text,language};
          return next({...historyData,replies});
        });
      button(tr('Cancel edit','सुधार रद्द करें'),render);
    }
    showEditor();
  }
}

function showReport(result,fresh=false) {
  language=result.language || 'en';
  const urgent=result.status==='urgent';
  const title=urgent?tr('Seek care now','तुरंत चिकित्सा सहायता लें'):tr('Clinical review','स्वास्थ्यकर्मी से जाँच कराएँ');
  screen(fresh ? title : tr('Saved assessment','सहेजी गई रिपोर्ट'));
  panel.lang=language;
  if(!fresh) {
    el('small',formatDate(result.created));
    el('h3',tr('Advice at the time of this report','रिपोर्ट के समय की सलाह'));
  }
  const action=el('p',tr(result.action,urgent ?
    'तुरंत चिकित्सा सहायता लें। अस्पताल में हाल के प्रसव की जानकारी दें। ज़रूरत हो तो आपातकालीन सेवा को कॉल करें। आशा कार्यकर्ता के फ़ोन का इंतज़ार न करें।' :
    'बिना देरी किए प्रसूति स्वास्थ्यकर्मी या स्वास्थ्य केंद्र से संपर्क करें। इस डेमो से किसी समस्या की आशंका को नकारा नहीं जा सकता।'));
  if(urgent) {
    action.className='clinical';
    button(tr('Emergency Help','आपातकालीन सहायता'),showEmergency);
  }
  if(fresh) el('small',tr('Saved to your account','खाते में सहेजा गया')+' · '+formatDate(result.created));
  el('small',tr('No report or emergency alert has been sent.','कोई रिपोर्ट या आपात संदेश नहीं भेजा गया है।'));
  el('h3',tr('Assessment history','पूरी बातचीत'));
  const list=el('dl','');
  const labels={'Family’s words':'आपके शब्द', 'Concerns':'परेशानियाँ', 'First reported onset':'शुरुआत',
    'Readings':'माप', 'Possible warning signs':'संभावित खतरे के संकेत', 'Needs clarification':'स्पष्टीकरण ज़रूरी है'};
  for(const [key,value] of Object.entries(result.history)) {
    const codes = key==='Concerns' ? result.topic_ids : key==='Possible warning signs' ? result.warnings : null;
    const translated=codes?.length && codes.every(code=>topicNames[code]) ?
      codes.map(code=>topicNames[code]).join(', ') : value;
    el('dt',tr(key,labels[key] || key),list);
    el('dd',tr(value,translated),list);
  }
  details(result);
  if(fresh) {
    reviewAnswers(()=>showReport(result,true),true);
    button(tr('New assessment','नई जाँच'),()=>start());
  }
  el('a',tr('Previous Health Reports','पिछली रिपोर्ट'),el('p','')).href='#reports';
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

