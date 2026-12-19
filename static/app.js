const $ = selector => document.querySelector(selector);
const workspace = $('#workspace');
const landing = $('#landing');
const authChannel = new BroadcastChannel('matru-auth');
let account, expiryTimer, navigation;

// Speech is optional, including when just that script failed to load.
function stopMedia() {
  window.stopSpeech?.();
}

function showEmergency(event) {
  event?.preventDefault();
  stopMedia();
  $('#help').showModal();
}

function showError(message) {
  error.textContent = message;
  error.scrollIntoView({block:'nearest'});
}

function formatDate(value) {
  return new Date(value).toLocaleString('en-IN', {
    dateStyle:'medium', timeStyle:'short', timeZone:'Asia/Kolkata'
  }) + ' IST';
}

async function api(path, data, method=data ? 'POST' : 'GET', extra={}) {
  const signal = navigation.signal;
  const headers = {...extra};
  if (data) headers['Content-Type'] = 'application/json';
  if (account) headers['X-CSRF-Token'] = account.csrf;
  const response = await fetch(path, {method, headers, signal, body:JSON.stringify(data)});
  if (!response.headers.get('content-type')?.includes('application/json')) {
    throw Error('The server did not return app data. For local use, start FastAPI and open http://127.0.0.1:8001/.');
  }
  const result = await response.json();
  signal.throwIfAborted();
  if (!response.ok) {
    if (account && [401,403].includes(response.status)) {
      clearSession();
      throw new DOMException('Session expired', 'AbortError');
    }
    throw Error(result.detail || 'Request failed. Please try again.');
  }
  return result;
}

function setAccount(value) {
  account = value;
  clearTimeout(expiryTimer);
  if (account) {
    expiryTimer = setTimeout(clearSession, Math.max(0,account.expires*1000-Date.now()));
  }
  $('#guest').hidden = !!account;
  $('#member').hidden = !account;
  $('#public-nav').hidden = !!account;
  document.querySelectorAll('#landing a[href="#register"], #landing a[href="#dashboard"]').forEach(link=>{
    link.href = account ? '#dashboard' : '#register';
    link.firstChild.textContent = account ? 'My dashboard ' : 'Get started ';
  });
}

function clearSession() {
  stopMedia();
  setAccount(null);
  panel.replaceChildren();
  historyData = null;
  help.close();
  location.replace('#login');
}

authChannel.onmessage = () => location.reload();
window.addEventListener('pageshow', event => { if (event.persisted) location.reload(); });
document.querySelectorAll('.emergency').forEach(item => item.onclick = showEmergency);

$('#logout').onclick = async () => {
  stopMedia();
  try {
    await api('/api/logout',{});
    authChannel.postMessage('logout');
    setAccount(null);
    location.replace('#home');
  } catch (err) {
    if (err.name !== 'AbortError') window.alert('Logout failed. Check your connection and try again.');
  }
};

function profileForm(page) {
  const editing = page==='profile';
  const login = page==='login';
  screen(editing ? 'Medical Profile' : login ? 'Welcome back' : 'Create your account');
  el('small', login ? 'Log in with your registered mobile number.' :
    'For fictional cases only. This prototype is awaiting clinical review.');
  const form = el('form','');
  form.method = 'post';
  // Static form markup only. Personal values are assigned as DOM properties below.
  form.innerHTML = (login ? '' : `
    <label>Full name<input name="name" autocomplete="name" maxlength="80" required></label>`) + `
    <label>Mobile number (+91)
      <input name="mobile" type="tel" autocomplete="username" maxlength="25"
             placeholder="10-digit Indian mobile number" required ${editing?'readonly':''}>
    </label>` + (editing ? '' : `
    <label for="password">Password</label>
    <div class="password">
      <input name="password" id="password" type="password" required maxlength="128"
        autocomplete="${login?'current':'new'}-password" ${login?'':'minlength="15" aria-describedby="hint"'}>
      <button type="button" class="link" aria-controls="password">Show</button>
    </div>
    ${login?'':'<small id="hint">Use at least 15 characters. A phrase with spaces works well.</small>'}`) +
    (login ? '' : `
    <div class="pair">
      <label>Delivery date<input name="delivery_date" type="date" required></label>
      <label>Delivery type<select name="delivery_type" required>
        <option value="">Select type</option>
        <option>Vaginal</option><option>Assisted vaginal</option>
        <option value="Caesarean">Caesarean (C-section)</option><option>Other / unsure</option>
      </select></label>
    </div>`) + (editing ? `
    <label>Age (optional)<input name="age" type="number" min="1" max="120" inputmode="numeric"></label>
    <label>Medical history<textarea name="medical_history" maxlength="2000"></textarea></label>
    <label>Allergies<textarea name="allergies" maxlength="1000"></textarea></label>
    <label>Existing health conditions<textarea name="conditions" maxlength="1000"></textarea></label>` : '');
  const fields = form.elements;
  if (!login) {
    fields.delivery_date.max = new Date(Date.now()+330*60000).toISOString().slice(0,10);
  }
  if (editing) {
    fields.mobile.value = account.mobile;
    for (const [key,value] of Object.entries(account.profile)) fields.namedItem(key).value = value ?? '';
  } else {
    const toggle = form.querySelector('.link');
    toggle.onclick = () => {
      const reveal = fields.password.type==='password';
      fields.password.type = reveal ? 'text' : 'password';
      toggle.textContent = reveal ? 'Hide' : 'Show';
    };
  }
  const submit = el('button', editing ? 'Save changes' : login ? 'Login' : 'Register',form);
  submit.type = 'submit';
  if (!editing) {
    const prompt = el('p',login ? 'New to Matru Saathi? ' : 'Already have an account? ');
    el('a',login?'Register':'Login',prompt).href = login?'#register':'#login';
  }
  form.onsubmit = async event => {
    event.preventDefault();
    const {mobile,password,...profile} = Object.fromEntries(new FormData(form));
    if (!login && !profile.name.trim()) return showError('Please enter a name.');
    if (editing) profile.age = profile.age ? Number(profile.age) : null;
    submit.disabled = true;
    error.textContent = '';
    try {
      const data = editing ? profile : login ? {mobile,password} : {mobile,password,profile};
      setAccount(await api('/api/'+page,data,editing?'PUT':'POST'));
      authChannel.postMessage('account changed');
      location.replace('#dashboard');
    } catch (err) {
      if (err.name !== 'AbortError') showError(err.message);
    } finally {
      submit.disabled = false;
    }
  };
}

function icon(name,parent) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns,'svg');
  const use = document.createElementNS(ns,'use');
  use.setAttribute('href','#'+name);
  svg.append(use);
  parent.append(svg);
  return svg;
}

function dashboard() {
  const welcome = el('div','');
  welcome.className = 'welcome';
  el('h2','Hello, '+account.profile.name,welcome);
  const date = el('div','',welcome);
  date.className = 'date';
  icon('calendar',date);
  el('span',account.days+' '+(account.days===1?'day':'days')+' since delivery',date);
  const tiles = el('div','');
  tiles.className = 'tiles';
  for (const [path,image,title,description] of [
    ['assessment','heart','Report a Symptom','Describe how you feel.'],
    ['reports','reports','Previous Health Reports','Review completed checks.'],
    ['profile','person','Medical Profile','Update your health details.'],
    ['','phone','Emergency Help','Find help right away.']
  ]) {
    const tile = el(path?'a':'button','',tiles);
    tile.className = 'tile';
    if (path) tile.href = '#'+path;
    else tile.onclick = showEmergency;
    icon(image,el('i','',tile));
    el('h3',title,tile);
    el('p',description,tile);
    icon('arrow',tile);
  }
  el('p','Use fictional cases only. This prototype cannot diagnose a condition or contact a clinician.',panel).className='notice';
}

async function reports() {
  screen('Previous Health Reports');
  const list = await api('/api/reports');
  if (!list.length) el('p','No completed assessments yet. Your reports will appear here.');
  for (const item of list) {
    const row = el('a','');
    row.className = 'row';
    row.href = '#reports/'+item.id;
    const info = el('div','',row);
    el('strong',item.story,info);
    el('small',formatDate(item.created)+' · '+(item.status==='urgent'?'Urgent':'Clinical review'),info);
    icon('arrow',row);
  }
  el('a','Report a Symptom',el('p','')).href = '#assessment';
}

async function route() {
  stopMedia();
  document.querySelector('.subnav .emergency').lastChild.textContent=' Emergency Help';
  panel.removeAttribute('lang');
  panel.classList.remove('interview');
  navigation?.abort();
  navigation = new AbortController();
  const page = location.hash.slice(1) || 'home';
  const publicPage = ['home','features','how','faq'].includes(page);
  const authPage = ['login','register'].includes(page);
  const detail = /^reports\/[0-9]+$/.test(page);
  panel.replaceChildren();
  error.textContent = '';
  historyData = null;
  guide.open = false;
  help.close();
  landing.hidden = !publicPage;
  workspace.hidden = publicPage;
  workspace.classList.toggle('dash',page==='dashboard');
  panel.classList.toggle('paper',page!=='dashboard');
  guide.hidden = !['assessment','dashboard'].includes(page) && !detail;
  const back = $('#back');
  back.href = authPage ? '#home' : detail ? '#reports' : '#dashboard';
  back.textContent = authPage ? '← Home' : detail ? '← Reports' : '← Dashboard';
  window.scrollTo(0,0);
  try {
    if (account === undefined || page==='dashboard') setAccount(await api('/api/session'));
    if (publicPage) {
      document.querySelectorAll('nav a').forEach(a => {
        if (a.hash==='#'+page) a.setAttribute('aria-current','page');
        else a.removeAttribute('aria-current');
      });
      if (page!=='home') document.getElementById(page).scrollIntoView();
      return;
    }
    if (!account && !authPage) return location.replace('#login');
    if (account && authPage) return location.replace('#dashboard');
    if (authPage || page==='profile') profileForm(page);
    else if (page==='dashboard') dashboard();
    else if (page==='assessment') start();
    else if (page==='reports') await reports();
    else if (detail) showReport(await api('/api/'+page));
    else location.replace('#home');
  } catch (err) {
    if (err.name!=='AbortError') {
      workspace.hidden = false;
      showError(err.message+' Check the server and refresh the page.');
    }
  }
}

window.addEventListener('hashchange',route);
if ('serviceWorker' in navigator && window.isSecureContext) {
  navigator.serviceWorker.register('/emergency-worker.js').catch(() => {
    // The emergency dialog in the loaded page works even without a worker.
    console.warn('Emergency instructions on offline reload are unavailable.');
  });
}
route();
