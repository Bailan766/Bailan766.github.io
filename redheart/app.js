(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const enc = new TextEncoder();
  const dec = new TextDecoder();
  const STATE_KEY = 'rh_keygen_encrypted_state_v1';
  const CHANNEL = 'rh-keygen-vault-v1';
  const ALLOWED_KEYS = new Set(['rh_keygen_active_key_v1', 'rh_keygen_ledger_v1']);
  let session = null;
  let idleTimer = null;
  let failures = 0;
  let saving = Promise.resolve();
  let saveVersion = 0;
  let blobUrl = null;
  let scriptUrls = [];
  const from64 = text => Uint8Array.from(atob(text), c => c.charCodeAt(0));
  const to64 = bytes => { let s = ''; for (const b of bytes) s += String.fromCharCode(b); return btoa(s); };
  const aad = (purpose, user) => enc.encode('RH-KEYGEN-VAULT-V1|' + purpose + '|' + user);
  async function derive(password, user, salt, iterations) {
    const bytes = enc.encode(password);
    const material = await crypto.subtle.importKey('raw', bytes, 'PBKDF2', false, ['deriveKey']);
    bytes.fill(0);
    const suffix = enc.encode('|RH-KEYGEN|' + user);
    const boundSalt = new Uint8Array(salt.length + suffix.length);
    boundSalt.set(salt); boundSalt.set(suffix, salt.length);
    return crypto.subtle.deriveKey({ name: 'PBKDF2', salt: boundSalt, iterations, hash: 'SHA-256' }, material,
      { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
  }
  function error(message) { $('loginError').textContent = message; $('loginError').hidden = !message; }
  function resetIdle() { clearTimeout(idleTimer); if (session) idleTimer = setTimeout(() => lock(), 15 * 60 * 1000); }
  function readSaved() { try { return JSON.parse(localStorage.getItem(STATE_KEY)); } catch (_) { return null; } }
  function persist(values) {
    if (!session) return;
    const current = session;
    const version = ++saveVersion;
    const snapshot = JSON.stringify(values);
    $('sessionStatus').textContent = '正在保存账本';
    saving = saving.catch(() => {}).then(async () => {
      const iv = crypto.getRandomValues(new Uint8Array(12));
      const encrypted = await crypto.subtle.encrypt({ name: 'AES-GCM', iv, additionalData: aad('state', current.user) }, current.key, enc.encode(snapshot));
      localStorage.setItem(STATE_KEY, JSON.stringify({ version: 1, salt: current.salt, iterations: current.iterations, iv: to64(iv), ciphertext: to64(new Uint8Array(encrypted)) }));
      if (session === current && version === saveVersion) $('sessionStatus').textContent = '账本已加密保存';
    }).catch(() => { if (session === current) $('sessionStatus').textContent = '保存失败，请导出账本备份'; });
  }
  async function lock() {
    if (!session) return;
    $('lockButton').disabled = true;
    await saving;
    session = null;
    clearTimeout(idleTimer);
    $('generatorFrame').removeAttribute('src');
    $('generatorFrame').src = 'about:blank';
    if (blobUrl) URL.revokeObjectURL(blobUrl);
    for (const url of scriptUrls) URL.revokeObjectURL(url);
    scriptUrls = [];
    blobUrl = null;
    $('workbench').hidden = true;
    $('loginScreen').hidden = false;
    $('lockButton').hidden = true;
    $('lockButton').disabled = false;
    $('sessionStatus').textContent = '已锁定';
    $('password').value = '';
    document.title = '红心发卡器 · 管理员登录';
    $('password').focus();
  }
  function mount(html, values) {
    const seed = JSON.stringify(values).replace(/</g, '\\u003c').replace(/>/g, '\\u003e').replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');
    const bridge = `const __vaultValues = ${seed};
      const localStorage = {
        getItem(k) { return Object.prototype.hasOwnProperty.call(__vaultValues,k) ? __vaultValues[k] : null; },
        setItem(k,v) { __vaultValues[k]=String(v); parent.postMessage({channel:'${CHANNEL}',type:'save',values:__vaultValues},location.origin==='null'?'*':location.origin); },
        removeItem(k) { delete __vaultValues[k]; parent.postMessage({channel:'${CHANNEL}',type:'save',values:__vaultValues},location.origin==='null'?'*':location.origin); }
      };
      let __lastActivity=0;
      for(const event of ['pointerdown','keydown','touchstart'])addEventListener(event,()=>{
        if(Date.now()-__lastActivity>4000){__lastActivity=Date.now();parent.postMessage({channel:'${CHANNEL}',type:'activity'},location.origin==='null'?'*':location.origin);}
      },{passive:true});`;
    if (!html.includes("'use strict';")) throw new Error('发卡器文件格式不正确');
    html = html.replace("'use strict';", "'use strict';\n" + bridge);
    html = html.replace(/<script>([\s\S]*?)<\/script>/gi, (_, source) => {
      const url = URL.createObjectURL(new Blob([source], { type: 'application/javascript' }));
      scriptUrls.push(url);
      return '<script src="' + url + '"><\/script>';
    });
    blobUrl = URL.createObjectURL(new Blob([html], { type: 'text/html;charset=utf-8' }));
    $('generatorFrame').src = blobUrl;
    $('loginScreen').hidden = true;
    $('workbench').hidden = false;
    $('lockButton').hidden = false;
    $('sessionStatus').textContent = '已登录';
    document.title = '红心发卡器 · 发卡工作台';
    resetIdle();
  }
  async function unlock(event) {
    event.preventDefault();
    const user = $('username').value.trim();
    const password = $('password').value;
    $('loginButton').disabled = true;
    $('loginButton').firstChild.textContent = '正在解锁…';
    error('');
    try {
      if (!globalThis.crypto?.subtle) throw new Error('请使用支持安全加密的现代浏览器打开此网页');
      if (failures) await new Promise(r => setTimeout(r, Math.min(failures * 700, 5000)));
      const embedded = $('embeddedVault');
      const vault = embedded ? JSON.parse(embedded.textContent) : await fetch('./vault.json', { cache: 'no-store', credentials: 'omit' }).then(r => { if (!r.ok) throw new Error('加载发卡器失败，请稍后重试'); return r.json(); });
      if (vault.version !== 1 || vault.iterations !== 600000) throw new Error('发卡器文件版本不正确');
      const key = await derive(password, user, from64(vault.salt), vault.iterations);
      let plain;
      try { plain = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: from64(vault.iv), additionalData: aad('generator', user) }, key, from64(vault.ciphertext)); }
      catch (_) { failures++; throw new Error('账号或密码不正确'); }
      let values = {};
      const saved = readSaved();
      if (saved) {
        try {
          const stateKey = saved.salt === vault.salt ? key : await derive(password, user, from64(saved.salt), saved.iterations);
          const raw = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: from64(saved.iv), additionalData: aad('state', user) }, stateKey, from64(saved.ciphertext));
          const parsed = JSON.parse(dec.decode(raw));
          for (const [k, v] of Object.entries(parsed)) if (ALLOWED_KEYS.has(k) && typeof v === 'string') values[k] = v;
        } catch (_) { throw new Error('本地账本未能解锁，请核对原密码或使用账本备份'); }
      }
      const html = dec.decode(plain);
      new Uint8Array(plain).fill(0);
      session = { user, key, salt: vault.salt, iterations: vault.iterations };
      failures = 0;
      mount(html, values);
      $('password').value = '';
      persist(values);
    } catch (e) { error(e.message || '登录失败，请重试'); }
    finally { $('loginButton').disabled = false; $('loginButton').firstChild.textContent = '登录并打开算码器'; $('password').value = ''; }
  }
  addEventListener('message', event => {
    if (!session || event.source !== $('generatorFrame').contentWindow || event.origin !== location.origin || event.data?.channel !== CHANNEL) return;
    resetIdle();
    if (event.data.type !== 'save' || !event.data.values || typeof event.data.values !== 'object') return;
    const clean = {};
    for (const [k, v] of Object.entries(event.data.values)) if (ALLOWED_KEYS.has(k) && typeof v === 'string' && v.length < 5000000) clean[k] = v;
    persist(clean);
  });
  $('loginForm').addEventListener('submit', unlock);
  $('lockButton').addEventListener('click', lock);
  $('togglePassword').addEventListener('click', () => {
    const show = $('password').type === 'password';
    $('password').type = show ? 'text' : 'password';
    $('togglePassword').textContent = show ? '隐藏' : '显示';
    $('togglePassword').setAttribute('aria-pressed', String(show));
    $('togglePassword').setAttribute('aria-label', show ? '隐藏密码' : '显示密码');
  });
  for (const name of ['pointerdown', 'keydown']) addEventListener(name, resetIdle, { passive: true });
})();
