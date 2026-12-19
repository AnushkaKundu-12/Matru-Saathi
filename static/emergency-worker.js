// Only handle navigation to the app shell. Never cache or intercept patient APIs.
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));
self.addEventListener('fetch', event => {
  const url = new URL(event.request.url);
  if (event.request.mode !== 'navigate' || url.origin !== self.location.origin || url.pathname !== '/') return;
  event.respondWith(fetch(event.request).catch(() => new Response(`<!doctype html>
    <html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Matru Saathi · Emergency Help</title>
    <style>body{font:18px/1.6 system-ui;color:#3D3833;background:#FAF6F0;max-width:640px;margin:auto;padding:24px}
    h1{color:#B83A2D;font-size:1.5rem}a{display:block;padding:14px;color:white;background:#1F5E4B;border-radius:12px;text-align:center}</style>
    <h1>Emergency Help · आपातकालीन सहायता</h1>
    <p>Seek immediate medical care in an emergency. Tell the team you recently gave birth. Outside India call your local emergency number.</p>
    <p lang="hi">आपात स्थिति में तुरंत चिकित्सा सहायता लें। बताएं कि हाल ही में प्रसव हुआ है। भारत के बाहर स्थानीय आपात नंबर पर कॉल करें।</p>
    <a href="tel:112">Call 112 in India · भारत में 112 पर कॉल करें</a>
    <p>The app server is unavailable. This page cannot send alerts or save reports. Reconnect and refresh.</p>
    <p lang="hi">सर्वर उपलब्ध नहीं है। यहाँ से अलर्ट नहीं भेजा जा सकता और रिपोर्ट सहेजी नहीं जा सकती। कनेक्शन आने पर पेज फिर खोलें।</p>
    </html>`, {headers:{'Content-Type':'text/html; charset=UTF-8','Cache-Control':'no-store'}})));
});
