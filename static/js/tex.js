/* ============================================================
   均穚 AI —— LaTeX → 可讀 Unicode 轉換器
   把題目資料裡殘留的 LaTeX 標記（\frac、\sqrt、\mathrm…）
   轉成一般文字（分數 → (a)/(b)、上下標 → Unicode、希臘字母…），
   避免在頁面上直接顯示原始 LaTeX 造成「亂碼」。
   ============================================================ */
(function () {
  'use strict';

  const SUP = {
    '0': '⁰', '1': '¹', '2': '²', '3': '³', '4': '⁴', '5': '⁵', '6': '⁶', '7': '⁷', '8': '⁸', '9': '⁹',
    '+': '⁺', '-': '⁻', '−': '⁻', '=': '⁼', '(': '⁽', ')': '⁾', 'n': 'ⁿ', 'i': 'ⁱ',
  };
  const SUB = {
    '0': '₀', '1': '₁', '2': '₂', '3': '₃', '4': '₄', '5': '₅', '6': '₆', '7': '₇', '8': '₈', '9': '₉',
    '+': '₊', '-': '₋', '−': '₋', '=': '₌', '(': '₍', ')': '₎',
    'a': 'ₐ', 'e': 'ₑ', 'h': 'ₕ', 'i': 'ᵢ', 'j': 'ⱼ', 'k': 'ₖ', 'l': 'ₗ', 'm': 'ₘ',
    'n': 'ₙ', 'o': 'ₒ', 'p': 'ₚ', 'r': 'ᵣ', 's': 'ₛ', 't': 'ₜ', 'u': 'ᵤ', 'v': 'ᵥ', 'x': 'ₓ',
  };

  const SYMBOLS = {
    alpha: 'α', beta: 'β', gamma: 'γ', delta: 'δ', epsilon: 'ε', varepsilon: 'ε',
    zeta: 'ζ', eta: 'η', theta: 'θ', vartheta: 'ϑ', iota: 'ι', kappa: 'κ',
    lambda: 'λ', mu: 'μ', nu: 'ν', xi: 'ξ', omicron: 'ο', pi: 'π', rho: 'ρ',
    varrho: 'ϱ', sigma: 'σ', varsigma: 'ς', tau: 'τ', upsilon: 'υ',
    phi: 'φ', varphi: 'φ', chi: 'χ', psi: 'ψ', omega: 'ω',
    Gamma: 'Γ', Delta: 'Δ', Theta: 'Θ', Lambda: 'Λ', Xi: 'Ξ', Pi: 'Π',
    Sigma: 'Σ', Upsilon: 'Υ', Phi: 'Φ', Psi: 'Ψ', Omega: 'Ω',
    times: '×', cdot: '·', div: '÷', pm: '±', mp: '∓', ast: '∗', star: '⋆',
    circ: '°', bullet: '•', oplus: '⊕', ominus: '⊖', otimes: '⊗', odot: '⊙',
    leq: '≤', le: '≤', leqslant: '≤', geq: '≥', ge: '≥', geqslant: '≥',
    neq: '≠', ne: '≠', equiv: '≡', approx: '≈', sim: '∼', simeq: '≃',
    cong: '≅', propto: '∝', doteq: '≐',
    in: '∈', notin: '∉', ni: '∋', subset: '⊂', supset: '⊃', subseteq: '⊆',
    supseteq: '⊇', cup: '∪', cap: '∩', bigcup: '⋃', bigcap: '⋂',
    setminus: '∖', complement: '∁', varnothing: '∅', emptyset: '∅',
    forall: '∀', exists: '∃', neg: '¬', land: '∧', lor: '∨', wedge: '∧', vee: '∨',
    rightarrow: '→', to: '→', leftarrow: '←', leftrightarrow: '↔',
    Rightarrow: '⇒', Leftarrow: '⇐', Leftrightarrow: '⇔', iff: '⇔',
    longrightarrow: '⟶', longleftarrow: '⟵', longleftrightarrow: '⟷', Longrightarrow: '⟹',
    uparrow: '↑', downarrow: '↓', updownarrow: '↕', nearrow: '↗', searrow: '↘',
    nwarrow: '↖', swarrow: '↙', rightleftharpoons: '⇌',
    infty: '∞', partial: '∂', nabla: '∇', ell: 'ℓ', hbar: 'ℏ',
    ldots: '…', cdots: '⋯', dots: '…', vdots: '⋮', ddots: '⋱',
    langle: '⟨', rangle: '⟩', lfloor: '⌊', rfloor: '⌋', lceil: '⌈', rceil: '⌉',
    angle: '∠', triangle: '△', triangleq: '△', square: '□', perp: '⊥', parallel: '∥', mid: '∣',
    sum: '∑', prod: '∏', int: '∫', iint: '∬', iiint: '∭', oint: '∮',
    prime: '′', degree: '°', colon: ':', sp: ' ', arrow: '→',
  };

  const FUNCTIONS = { sin: 1, cos: 1, tan: 1, cot: 1, sec: 1, csc: 1, log: 1, ln: 1, lg: 1, exp: 1, min: 1, max: 1, gcd: 1, det: 1, dim: 1, arg: 1, deg: 1, lim: 1 };
  const WRAPPERS = { mathrm: 1, text: 1, mathbf: 1, mathit: 1, mathsf: 1, mathtt: 1, boldsymbol: 1, bm: 1, mathbb: 1, mathcal: 1, mathscr: 1, mathfrak: 1, pmb: 1, underline: 1, overline: 1, bar: 1, vec: 1, hat: 1, widehat: 1, tilde: 1, widetilde: 1, overrightarrow: 1, overleftarrow: 1, dot: 1, ddot: 1, cancel: 1, boxed: 1, big: 1, Big: 1, bigg: 1, Bigg: 1, mbox: 1 };
  const FRACS = { frac: 1, dfrac: 1, tfrac: 1, cfrac: 1 };

  function takeGroup(s, i) {
    let depth = 0, j = i, n = s.length;
    while (j < n) {
      const c = s[j];
      if (c === '{') depth++;
      else if (c === '}') {
        depth--;
        if (depth === 0) return [s.slice(i + 1, j), j + 1];
      }
      j++;
    }
    return [s.slice(i + 1), n];
  }

  function toSuper(txt) {
    let r = '';
    for (let i = 0; i < txt.length; i++) {
      const ch = txt[i];
      r += (SUP[ch] !== undefined) ? SUP[ch] : ch;
    }
    return r;
  }

  function toSub(txt) {
    let r = '';
    for (let i = 0; i < txt.length; i++) {
      const ch = txt[i];
      r += (SUB[ch] !== undefined) ? SUB[ch] : ch;
    }
    return r;
  }

  const BASE = 'A-Za-z0-9';
  const SCRIPT = '₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾₊₋₌₍₎↑↓°℃';
  const TIGHT = [
    new RegExp('([' + BASE + ']) +([' + SCRIPT + '])', 'g'),
    new RegExp('([' + SCRIPT + ']) +([' + BASE + '])', 'g'),
    new RegExp('([' + SCRIPT + ']) +([' + SCRIPT + '])', 'g'),
    /([0-9]) +([0-9])/g,
  ];

  function tighten(s) {
    for (let t = 0; t < 6; t++) {
      const prev = s;
      for (let k = 0; k < TIGHT.length; k++) s = s.replace(TIGHT[k], '$1$2');
      if (s === prev) break;
    }
    return s;
  }

  function scriptify(s) {
    const out = [];
    let i = 0;
    const n = s.length;
    while (i < n) {
      const c = s[i];
      if ((c === '_' || c === '^') && i + 1 < n) {
        let j = i + 1;
        while (j < n && s[j] === ' ') j++;
        let body, end;
        if (j < n && s[j] === '{') {
          let depth = 0, k = j;
          while (k < n) {
            if (s[k] === '{') depth++;
            else if (s[k] === '}') { depth--; if (depth === 0) break; }
            k++;
          }
          body = (k < n) ? s.slice(j + 1, k) : s.slice(j + 1);
          end = (k < n) ? k + 1 : n;
        } else if (c === '^') {
          // 上標：指數/電荷，形式 23、2-、2+、-3、-、+（不含「=」，882 筆是 b^3=b^6 這種等號）
          const m = s.slice(j).match(/^(?:[+\-−]?[0-9]+[+\-−]?|[+\-−])/);
          if (m) { body = m[0]; end = j + body.length; }
          else if (j < n) { body = s[j]; end = j + 1; }
          else { body = ''; end = j; }
        } else {
          // 下標：LaTeX 只取一個 token，\log_525 → 底數 5、真數 25
          if (j < n) { body = s[j]; end = j + 1; }
          else { body = ''; end = j; }
        }
        const stripped = body.replace(/^\s+|\s+$/g, '');
        if (c === '^' && (stripped === '°' || stripped === '′')) {
          out.push(stripped);
          i = end;
          continue;
        }
        const conv = (c === '^') ? toSuper(body) : toSub(body);
        if (conv === body && body !== '') out.push(c + body);
        else out.push(conv);
        i = end;
        continue;
      }
      out.push(c);
      i++;
    }
    return out.join('');
  }

  function texToText(s) {
    if (!s) return '';
    s = String(s);
    s = s.replace(/\$\$/g, '').replace(/\$/g, '');
    s = s.replace(/\\\(/g, '').replace(/\\\)/g, '').replace(/\\\[/g, '').replace(/\\\]/g, '');
    s = s.replace(/\\begin\{[a-zA-Z*]+\}(?:\{[^}]*\})?/g, '');
    s = s.replace(/\\end\{[a-zA-Z*]+\}/g, '');
    s = s.replace(/\\quad/g, '  ').replace(/\\qquad/g, '  ');
    s = s.replace(/\\,/g, ' ').replace(/\\;/g, ' ').replace(/\\:/g, ' ').replace(/\\!/g, '');
    s = s.replace(/\\\\/g, '\n');
    s = s.replace(/\\left(?![a-zA-Z])\s*([()\[\]{}|.])/g, '$1');
    s = s.replace(/\\right(?![a-zA-Z])\s*([()\[\]{}|.])/g, '$1');
    s = s.replace(/\\left(?![a-zA-Z])\s*/g, '');
    s = s.replace(/\\right(?![a-zA-Z])\s*/g, '');

    const out = [];
    let i = 0;
    const n = s.length;
    while (i < n) {
      const c = s[i];
      if (c !== '\\') { out.push(c); i++; continue; }
      const j = i + 1;
      if (j >= n) break;
      if (s[j] === '\\') { i = j; continue; }
      const m = s.slice(j).match(/^[a-zA-Z]+/);
      if (!m) {
        out.push(s[j]);
        i = j + 1;
        continue;
      }
      const name = m[0];
      let k = j + name.length;
      while (k < n && s[k] === ' ') k++;

      if (FRACS[name]) {
        let num, den;
        if (k < n && s[k] === '{') { num = takeGroup(s, k)[0]; k = takeGroup(s, k)[1]; }
        else if (k < n) { num = s[k]; k++; }
        else num = '';
        while (k < n && s[k] === ' ') k++;
        if (k < n && s[k] === '{') { den = takeGroup(s, k)[0]; k = takeGroup(s, k)[1]; }
        else if (k < n) { den = s[k]; k++; }
        else den = '';
        out.push('(' + texToText(num).replace(/^\s+|\s+$/g, '') + ')/(' + texToText(den).replace(/^\s+|\s+$/g, '') + ')');
        i = k;
        continue;
      }

      if (name === 'sqrt') {
        let deg = '';
        if (k < n && s[k] === '[') {
          const e = s.indexOf(']', k);
          if (e !== -1) { deg = texToText(s.slice(k + 1, e)).replace(/^\s+|\s+$/g, ''); k = e + 1; }
        }
        while (k < n && s[k] === ' ') k++;
        let body;
        if (k < n && s[k] === '{') { body = takeGroup(s, k)[0]; k = takeGroup(s, k)[1]; }
        else if (k < n) { body = s[k]; k++; }
        else body = '';
        const b = texToText(body).replace(/^\s+|\s+$/g, '');
        out.push((deg ? toSuper(deg) + '√' : '√') + b);
        i = k;
        continue;
      }

      if (name === 'binom') {
        let a, b;
        if (k < n && s[k] === '{') { a = takeGroup(s, k)[0]; k = takeGroup(s, k)[1]; }
        else a = '';
        while (k < n && s[k] === ' ') k++;
        if (k < n && s[k] === '{') { b = takeGroup(s, k)[0]; k = takeGroup(s, k)[1]; }
        else b = '';
        out.push('C(' + texToText(a).replace(/^\s+|\s+$/g, '') + ',' + texToText(b).replace(/^\s+|\s+$/g, '') + ')');
        i = k;
        continue;
      }

      if (WRAPPERS[name]) {
        if (k < n && s[k] === '{') {
          const g = takeGroup(s, k);
          out.push(texToText(g[0]).replace(/[ \t]/g, ''));
          k = g[1];
        } else if (k < n && s[k] !== ' ') {
          out.push(s[k]); k++;
        }
        i = k;
        continue;
      }

      if (FUNCTIONS[name]) {
        out.push(name);
        i = k;
        continue;
      }

      if (name === 'overset' || name === 'underset' || name === 'stackrel') {
        let a, b;
        if (k < n && s[k] === '{') { a = takeGroup(s, k)[0]; k = takeGroup(s, k)[1]; }
        else a = '';
        while (k < n && s[k] === ' ') k++;
        if (k < n && s[k] === '{') { b = takeGroup(s, k)[0]; k = takeGroup(s, k)[1]; }
        else b = '';
        out.push(texToText(a).replace(/^\s+|\s+$/g, '') + texToText(b).replace(/^\s+|\s+$/g, ''));
        i = k;
        continue;
      }

      if (name === 'xrightarrow' || name === 'xleftarrow' || name === 'xleftrightarrow' || name === 'xlongequal' || name === 'xrightleftharpoons') {
        let above = '';
        if (k < n && s[k] === '{') { above = takeGroup(s, k)[0]; k = takeGroup(s, k)[1]; }
        const arrow = { xrightarrow: '→', xleftarrow: '←', xleftrightarrow: '↔', xlongequal: '=', xrightleftharpoons: '⇌' }[name] || '→';
        if (above) out.push('—' + texToText(above).replace(/^\s+|\s+$/g, '') + '→');
        else out.push(arrow);
        i = k;
        continue;
      }

      if (SYMBOLS[name] !== undefined) {
        out.push(SYMBOLS[name]);
        i = k;
        continue;
      }

      out.push(name);  // 未知指令：去掉反斜線、保留字母
      i = k;
    }

    s = out.join('');
    s = scriptify(s);
    s = s.replace(/~/g, ' ');
    s = tighten(s);
    s = s.replace(/\n{3,}/g, '\n\n');
    s = s.replace(/[ \t]{2,}/g, ' ');
    s = s.replace(/\\/g, '').replace(/{/g, '').replace(/}/g, '');
    return s.trim();
  }

  window.texToText = texToText;
})();
