// Only the browser owns the microphone. No audio reaches the FastAPI server.
let cancelCapture = null;
let stopReading = null;

function stopSpeech() {
  cancelCapture?.();
  stopReading?.();
}

window.addEventListener('pagehide', stopSpeech);
document.addEventListener('visibilitychange', () => {
  if (document.hidden) stopSpeech();
});

function speechButton(parent, text, run, css='outline') {
  const control = el('button', text, parent);
  control.type = 'button';
  control.className = css;
  control.onclick = run;
  return control;
}

function readButton(parent, question) {
  // Some browsers populate the local voice list only after the first call.
  window.speechSynthesis?.getVoices();
  const label = tr('Listen', 'सुनें');
  const speaker = speechButton(parent, '', () => {
    if (stopReading) return stopReading();
    cancelCapture?.();
    const synth = window.speechSynthesis;
    const voice = synth?.getVoices().find(v => v.localService === true &&
      v.lang.toLowerCase().split(/[-_]/)[0] === language);
    if (!voice || !window.SpeechSynthesisUtterance) {
      message.textContent = tr('No local voice for this language. Please read the question.',
        'इस भाषा की आवाज़ डिवाइस पर उपलब्ध नहीं है। कृपया सवाल पढ़ें।');
      return;
    }
    const utterance = new SpeechSynthesisUtterance(question);
    utterance.voice = voice;
    utterance.lang = voice.lang;
    utterance.rate = 0.9;
    message.textContent = '';
    caption.textContent = tr('Stop audio','आवाज़ बंद करें');
    function reset() {
      if (stopReading !== stop) return;
      stopReading = null;
      caption.textContent = label;
    }
    function stop() { reset(); synth.cancel(); }
    stopReading = stop;
    utterance.onend = reset;
    utterance.onerror = () => {
      if (stopReading !== stop) return;
      reset();
      message.textContent = tr('Unable to read aloud.','आवाज़ उपलब्ध नहीं है।');
    };
    try { synth.speak(utterance); } catch { utterance.onerror(); }
  });
  icon('sound',speaker);
  const caption = el('span',label,speaker);
  const message = el('small','',parent);
  message.setAttribute('role','status');
}

// Each recording requires a fresh consent click. The browser's speech service
// receives a live track. Matru Saathi never records a file or uploads audio.
function voiceInput(parent, input) {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const locale = language === 'hi' ? 'hi-IN' : 'en-IN';
  const group = el('div','',parent);
  group.className = 'voice';
  const controls = el('div','',group);
  controls.className = 'voice-buttons';
  const mic = speechButton(controls,'',() => prepare(false),'mic');
  icon('microphone',mic);
  const caption = el('span','',mic);
  const redo = speechButton(controls,tr('Re-record','फिर बोलें'),() => prepare(true));
  const stop = speechButton(controls,tr('Stop','रोकें'),finish);
  const cancel = speechButton(controls,tr('Cancel','रद्द करें'),() => cancelCapture?.());
  const status = el('div',tr('Voice input requires internet.','बोलने के लिए इंटरनेट ज़रूरी है।'),group);
  status.setAttribute('role','status');
  const options = el('div','',group);
  options.className = 'voice-buttons';
  const fallback = tr('Type or choose a symptom below.', 'नीचे लिखें या लक्षण चुनें।');
  const offline = tr('Reconnect to the internet to use voice. ', 'बोलने के लिए इंटरनेट से जुड़ें। ');
  let active = null;
  let last = null;
  let timer;

  function refresh() {
    const busy = !!active;
    mic.hidden = busy;
    redo.hidden = busy || !last || input.value !== last.value;
    stop.hidden = !group.classList.contains('listening');
    cancel.hidden = !busy;
    input.readOnly = busy;
    parent.closest('#panel')?.classList.toggle('capturing',busy);
    caption.textContent = input.value.trim() ? tr('Add by voice','बोलकर जोड़ें') : tr('Speak','बोलें');
  }
  function reset(text) {
    const previous = active;
    active = null;
    cancelCapture = null;
    clearTimeout(timer);
    group.classList.remove('listening');
    options.replaceChildren();
    status.textContent = text;
    previous?.track?.stop();
    refresh();
    return previous;
  }
  function fail(code) {
    if (!active) return;
    const messages = {
      'not-allowed': tr('Microphone permission denied. Allow it in site settings or type below.',
        'माइक की अनुमति नहीं मिली। साइट सेटिंग में अनुमति दें या नीचे लिखें।'),
      'audio-capture': tr('Check your microphone and close other apps using it. ',
        'माइक जाँचें और इसका इस्तेमाल करने वाले दूसरे ऐप बंद करें। ')+fallback,
      'no-speech': tr('No clear words heard. Try somewhere quieter. ',
        'आवाज़ साफ़ नहीं है। शांत जगह में फिर बोलें। ')+fallback,
      'network': navigator.onLine === false ? offline+fallback : tr(
        'The browser lost its speech connection. Your text is unchanged. Try again in Google Chrome or check your connection.',
        'ब्राउज़र की आवाज़ सेवा से कनेक्शन टूट गया। आपका लिखा नहीं बदला। Google Chrome में फिर कोशिश करें या इंटरनेट जाँचें।'),
      'language-not-supported': tr('Voice is unavailable for this language. ', 'इस भाषा में आवाज़ उपलब्ध नहीं है। ')+fallback,
      'service-not-allowed': tr('Speech recognition is blocked or unavailable. ', 'आवाज़ पहचानने की अनुमति या सुविधा नहीं है। ')+fallback
    };
    const attempt = reset(messages[code] || tr('Voice stopped. ', 'माइक बंद हुआ। ')+fallback);
    attempt.engine?.abort();
    if (code === 'network') {
      if (attempt.partial) {
        speechButton(options,tr('Review incomplete words','अधूरे शब्द जाँचें'),() => {
          if (input.value === attempt.original) insert(attempt,attempt.partial,true);
        });
      }
      speechButton(options,tr('Try again online','ऑनलाइन फिर कोशिश करें'),() => prepare(attempt.replace));
    }
  }
  function insert(attempt, words, uncertain) {
    const value = [attempt.prefix,words].filter(Boolean).join(' ');
    if (value.length > input.maxLength) {
      reset(tr('Too many words. Try a shorter recording.','बहुत अधिक शब्द हैं। कम शब्दों में फिर बोलें।'));
      return;
    }
    last = {prefix:attempt.prefix,value};
    input.value = value;
    input.dataset.review = uncertain ? 'uncertain' : 'transcript';
    reset(tr('Check the words below before submitting.','भेजने से पहले नीचे लिखे शब्द जाँचें।'));
    input.dispatchEvent(new Event('transcribed'));
  }
  function finish() {
    if (!active?.engine) return;
    const attempt = active;
    group.classList.remove('listening');
    stop.hidden = true;
    status.textContent = tr('Processing speech…','आवाज़ से शब्द लिख रहे हैं…');
    clearTimeout(timer);
    timer = setTimeout(() => { if (active === attempt) fail('network'); }, 12000);
    try { attempt.engine.stop(); } catch { if (active === attempt) fail('no-speech'); }
    attempt.track?.stop();
  }
  async function recognize(attempt) {
    if (active !== attempt) return;
    if (navigator.onLine === false) return reset(offline+fallback);
    options.replaceChildren();
    status.textContent = tr('Allow microphone access when prompted…','पूछे जाने पर माइक की अनुमति दें…');
    try {
      // Request the selected input explicitly. Some Chrome setups start
      // recognition with no usable audio when the track is omitted.
      const stream = await navigator.mediaDevices.getUserMedia({audio:true});
      const track = stream.getAudioTracks()[0];
      if (active !== attempt) {
        track?.stop();
        return;
      }
      attempt.track = track;
      if (!track || track.readyState !== 'live') return fail('audio-capture');
      if (navigator.onLine === false) return fail('network');
      const engine = new Recognition();
      attempt.engine = engine;
      engine.lang = locale;
      engine.continuous = false;
      engine.interimResults = true;
      if ('processLocally' in engine) engine.processLocally = false;
      let transcript = '', uncertain = false;
      engine.onstart = () => {
        if (active !== attempt) return;
        group.classList.add('listening');
        status.textContent = tr('Listening online…','ऑनलाइन सुन रहे हैं…');
        refresh();
        clearTimeout(timer);
        timer = setTimeout(finish,45000);
      };
      engine.onresult = event => {
        if (active !== attempt) return;
        const results = Array.from(event.results);
        const final = results.filter(r => r.isFinal);
        transcript = final.map(r => r[0].transcript).join(' ').trim();
        uncertain = final.some(r => !(r[0].confidence >= 0.7));
        attempt.partial = results.map(r => r[0].transcript).join(' ').trim();
        status.textContent = attempt.partial || tr('Processing speech…','आवाज़ से शब्द लिख रहे हैं…');
      };
      engine.onnomatch = () => { if (active === attempt) fail('no-speech'); };
      engine.onerror = event => { if (active === attempt) fail(event.error); };
      engine.onend = () => {
        if (active !== attempt) return;
        if (transcript) insert(attempt,transcript,uncertain);
        else if (attempt.partial) insert(attempt,attempt.partial,true);
        else fail('no-speech');
      };
      status.textContent = tr('Connecting to speech recognition…','आवाज़ सेवा से जुड़ रहे हैं…');
      timer = setTimeout(() => { if (active === attempt) fail('network'); },12000);
      engine.start(track);
    } catch (err) {
      if (active !== attempt) return;
      if (['NotAllowedError','SecurityError'].includes(err.name)) fail('not-allowed');
      else if (err.name === 'NetworkError') fail('network');
      else fail(attempt.engine ? 'service-not-allowed' : 'audio-capture');
    }
  }
  function prepare(replace) {
    stopSpeech();
    options.replaceChildren();
    if (navigator.onLine === false) {
      status.textContent = offline + fallback;
      return;
    }
    const attempt = {replace,original:input.value,prefix:replace && last ? last.prefix : input.value.trim()};
    active = attempt;
    cancelCapture = () => {
      const previous = reset(tr('Cancelled. Your text is unchanged.','रद्द किया। आपका लिखा नहीं बदला।'));
      previous?.engine?.abort();
    };
    refresh();
    status.textContent = tr(
      'Online recognition may send this recording, including health details, to your browser’s speech provider. Allow this recording only?',
      'ऑनलाइन सेवा में यह रिकॉर्डिंग और स्वास्थ्य की जानकारी ब्राउज़र की आवाज़ सेवा को भेजी जा सकती है। केवल इस बार अनुमति दें?');
    speechButton(options,tr('Allow online once','एक बार ऑनलाइन अनुमति दें'),
      () => recognize(attempt),'allow-online');
    speechButton(options,tr('Use keyboard','टाइप करें'),() => { cancelCapture?.(); input.focus(); });
  }
  input.addEventListener('input', () => {
    last = null;
    options.replaceChildren();
    refresh();
  });
  refresh();
  if (!Recognition || !window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
    mic.disabled = true;
    status.textContent = tr('Open this app in Chrome on localhost or HTTPS for voice. ',
      'बोलने के लिए Chrome में localhost या HTTPS पर ऐप खोलें। ')+fallback;
  }
}
