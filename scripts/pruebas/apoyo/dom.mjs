// DOM mínimo para probar en Node el código que escribe en la página. No dibuja nada:
// conserva el árbol, los atributos, las clases y los manejadores de eventos.
const camel = (s) => s.replace(/-(\w)/g, (_, c) => c.toUpperCase());

export class Elemento {
  constructor(tag = 'div', attrs = {}) {
    this.tagName = tag.toUpperCase();
    this.attrs = new Map();
    this.hijos = [];
    this.padre = null;
    this.oyentes = new Map();
    this.dataset = {};
    this.value = '';
    this.checked = false;
    this.disabled = false;
    this.files = [];
    this.enfocado = 0;
    const propiedades = new Map();
    this.style = { setProperty: (k, v) => propiedades.set(k, v), removeProperty: (k) => propiedades.delete(k),
      getPropertyValue: (k) => propiedades.get(k) || '' };
    const clases = () => new Set((this.attrs.get('class') || '').split(/\s+/).filter(Boolean));
    const guardar = (set) => this.attrs.set('class', [...set].join(' '));
    this.classList = {
      add: (...c) => { const s = clases(); c.forEach((x) => s.add(x)); guardar(s); },
      remove: (...c) => { const s = clases(); c.forEach((x) => s.delete(x)); guardar(s); },
      contains: (c) => clases().has(c),
      toggle: (c, valor) => { const s = clases(); const poner = valor === undefined ? !s.has(c) : !!valor;
        if (poner) s.add(c); else s.delete(c); guardar(s); return poner; },
    };
    for (const [k, v] of Object.entries(attrs)) this.setAttribute(k, v);
  }
  setAttribute(k, v) {
    this.attrs.set(k, String(v));
    if (k.startsWith('data-')) this.dataset[camel(k.slice(5))] = String(v);
  }
  getAttribute(k) {
    if (k.startsWith('data-') && !this.attrs.has(k)) return this.dataset[camel(k.slice(5))] ?? null;
    return this.attrs.get(k) ?? null;
  }
  hasAttribute(k) { return this.getAttribute(k) !== null; }
  removeAttribute(k) { this.attrs.delete(k); }
  toggleAttribute(k, valor) {
    const poner = valor === undefined ? !this.attrs.has(k) : !!valor;
    if (poner) this.attrs.set(k, ''); else this.attrs.delete(k);
    return poner;
  }
  get id() { return this.attrs.get('id') || ''; }
  set id(v) { this.attrs.set('id', v); }
  get className() { return this.attrs.get('class') || ''; }
  set className(v) { this.attrs.set('class', v); }
  get hidden() { return this.attrs.has('hidden'); }
  set hidden(v) { this.toggleAttribute('hidden', v); }
  get href() { return this.attrs.get('href') || ''; }
  set href(v) { this.attrs.set('href', v); }
  get content() { return this.attrs.get('content') || ''; }
  get children() { return this.hijos.filter((h) => h instanceof Elemento); }
  get childNodes() { return this.hijos; }
  get firstChild() { return this.hijos[0] || null; }
  get lastChild() { return this.hijos.at(-1) || null; }
  get isConnected() { return !!this.padre || this.tagName === 'HTML'; }
  get parentElement() { return this.padre; }
  get textContent() { return this.hijos.map((h) => (h instanceof Elemento ? h.textContent : h.texto)).join(''); }
  set textContent(v) { this.hijos = []; if (v !== '' && v !== null && v !== undefined) this.append(String(v)); }
  get innerHTML() { return this.html || this.textContent; }
  set innerHTML(v) { this.html = v; this.hijos = []; }
  append(...nodos) {
    for (const n of nodos) {
      if (n === null || n === undefined) continue;
      if (n instanceof Elemento) { n.remove(); n.padre = this; this.hijos.push(n); } else this.hijos.push({ texto: String(n) });
    }
  }
  appendChild(n) { this.append(n); return n; }
  prepend(...nodos) { const antes = this.hijos; this.hijos = []; this.append(...nodos); this.hijos.push(...antes); }
  replaceChildren(...nodos) { this.children.forEach((h) => { h.padre = null; }); this.hijos = []; this.append(...nodos); }
  insertBefore(nuevo, referencia) {
    nuevo.remove(); nuevo.padre = this;
    const i = this.hijos.indexOf(referencia);
    this.hijos.splice(i < 0 ? this.hijos.length : i, 0, nuevo);
    return nuevo;
  }
  replaceWith(nuevo) { if (this.padre) { this.padre.insertBefore(nuevo, this); this.remove(); } }
  remove() { if (this.padre) { this.padre.hijos = this.padre.hijos.filter((h) => h !== this); this.padre = null; } }
  contains(otro) { return otro === this || this.children.some((h) => h.contains(otro)); }
  todos() { return this.children.flatMap((h) => [h, ...h.todos()]); }
  coincide(simple) {
    const partes = simple.match(/^[a-z0-9]+|#[\w-]+|\.[\w-]+|\[[^\]]+\]|:[\w-]+(\([^)]*\))?/gi) || [];
    return partes.every((p) => {
      if (!p) return true;
      if (p[0] === '#') return this.id === p.slice(1);
      if (p[0] === '.') return this.classList.contains(p.slice(1));
      if (p[0] === '[') {
        const [, k, , v] = p.match(/^\[([\w-]+)(=["']?([^"'\]]*)["']?)?\]$/);
        return v === undefined ? this.hasAttribute(k) : this.getAttribute(k) === v;
      }
      if (p[0] === ':') return p === ':checked' ? this.checked : true;
      return this.tagName === p.toUpperCase();
    });
  }
  matches(selector) {
    return selector.split(',').some((s) => {
      const cadena = s.trim().split(/\s*>\s*|\s+/);
      if (!this.coincide(cadena.pop())) return false;
      let actual = this.padre;
      while (cadena.length && actual) { if (actual.coincide(cadena.at(-1))) cadena.pop(); actual = actual.padre; }
      return !cadena.length;
    });
  }
  querySelectorAll(selector) { return this.todos().filter((e) => e.matches(selector)); }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  closest(selector) { let e = this; while (e && !e.matches(selector)) e = e.padre; return e; }
  addEventListener(tipo, fn) { (this.oyentes.get(tipo) || this.oyentes.set(tipo, new Set()).get(tipo)).add(fn); }
  removeEventListener(tipo, fn) { this.oyentes.get(tipo)?.delete(fn); }
  /** Dispara los manejadores y espera a los asíncronos. */
  async emitir(tipo, extra = {}) {
    const ev = { type: tipo, target: this, currentTarget: this, preventDefault() { ev.cancelado = true; },
      stopPropagation() {}, ...extra };
    const fns = [...(this.oyentes.get(tipo) || [])];
    if (typeof this['on' + tipo] === 'function') fns.push(this['on' + tipo]);
    for (const fn of fns) await fn.call(this, ev);
    return ev;
  }
  dispatchEvent(ev) { for (const fn of this.oyentes.get(ev.type) || []) fn(ev); return true; }
  click() { this.pulsado = (this.pulsado || 0) + 1; return this.emitir('click'); }
  focus() { this.enfocado += 1; if (globalThis.document) globalThis.document.activeElement = this; }
  blur() {}
  select() {}
  scrollIntoView() {}
  reset() { this.todos().forEach((e) => { e.value = ''; }); }
  setSelectionRange(a) { this.selectionStart = a; }
  getBoundingClientRect() { return { top: 0, left: 0, bottom: 46, right: 100, width: 100, height: 46 }; }
  getClientRects() { return [1]; }
  getContext() { return new Proxy({}, { get: () => () => ({}) }); }
}

/** Crea window, document y almacenamientos como variables globales. */
export function instalarDom() {
  const html = new Elemento('html'), head = new Elemento('head'), body = new Elemento('body');
  html.append(head, body);
  const ventana = new Elemento('window');
  const document = Object.assign(new Elemento('document'), {
    documentElement: html, head, body, activeElement: body, hidden: false, visibilityState: 'visible',
    createElement: (t) => new Elemento(t), createElementNS: (_n, t) => new Elemento(t),
    createTextNode: (t) => String(t),
    getElementById: (id) => html.todos().find((e) => e.id === id) || null,
    querySelector: (s) => html.querySelector(s), querySelectorAll: (s) => html.querySelectorAll(s),
  });
  const almacen = () => {
    const datos = new Map();
    return { datos, getItem: (k) => datos.get(k) ?? null, setItem: (k, v) => datos.set(k, String(v)),
      removeItem: (k) => datos.delete(k), clear: () => datos.clear() };
  };
  const eventos = [];
  Object.assign(ventana, {
    document, localStorage: almacen(), sessionStorage: almacen(), eventos,
    location: { protocol: 'https:', hash: '', search: '', pathname: '/', href: 'https://x.test/', destinos: [],
      assign(u) { this.destinos.push(u); }, replace(u) { this.destinos.push(u); }, reload() {} },
    matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
    open: (...a) => eventos.push(['open', ...a]), scrollTo() {}, innerWidth: 1280,
    dispatchEvent(ev) { eventos.push([ev.type, ev.detail]); for (const fn of ventana.oyentes.get(ev.type) || []) fn(ev); return true; },
  });
  const propios = { window: ventana, document, localStorage: ventana.localStorage, sessionStorage: ventana.sessionStorage,
    location: ventana.location, matchMedia: ventana.matchMedia,
    getComputedStyle: (e) => ({ getPropertyValue: (k) => e.style.getPropertyValue(k) }),
    CustomEvent: class { constructor(type, o = {}) { this.type = type; this.detail = o.detail; } } };
  for (const [k, v] of Object.entries(propios)) {
    Object.defineProperty(globalThis, k, { value: v, configurable: true, writable: true });
  }
  return { window: ventana, document, body, head };
}

/** Atajo: elemento con atributos e hijos, ya colgado de un padre. */
export function crear(padre, tag, attrs = {}, texto) {
  const e = new Elemento(tag, attrs);
  if (texto !== undefined) e.textContent = texto;
  padre.append(e);
  return e;
}

const VACIOS = new Set(['meta', 'link', 'input', 'br', 'img', 'hr', 'source']);
/** Monta en «raiz» las etiquetas, atributos y textos de un documento HTML sencillo. */
export function cargarHtml(raiz, html) {
  let actual = raiz;
  const piezas = html.replace(/<!--[\s\S]*?-->|<!doctype[^>]*>/gi, '').replace(/<(script|style)\b[^>]*>[\s\S]*?<\/\1>/gi, '')
    .match(/<\/?[a-zA-Z][^>]*>|[^<]+/g) || [];
  for (const pieza of piezas) {
    if (pieza.startsWith('</')) { if (actual !== raiz) actual = actual.padre; continue; }
    if (!pieza.startsWith('<')) { if (pieza.trim()) actual.append(pieza.trim()); continue; }
    const tag = pieza.match(/^<([a-zA-Z][\w-]*)/)[1].toLowerCase();
    if (['html', 'head', 'body'].includes(tag)) continue;
    const e = new Elemento(tag);
    for (const [, k, v] of pieza.slice(tag.length + 1, -1).matchAll(/([\w:-]+)(?:="([^"]*)")?/g)) e.setAttribute(k, v ?? '');
    if (e.attrs.has('value')) e.value = e.attrs.get('value');
    actual.append(e);
    if (!VACIOS.has(tag) && !pieza.endsWith('/>')) actual = e;
  }
}

/** Doble de Leaflet: cualquier método devuelve otro objeto encadenable y queda anotado. */
export function leaflet() {
  const llamadas = [], manejadores = new Map();
  const objeto = (nombre) => new Proxy(function () {}, {
    get: (_t, k) => {
      if (k === 'then') return undefined;
      if (k === 'getBounds') return () => ({ pad: () => ({ contains: () => false }) });
      return (...args) => {
        llamadas.push(`${nombre}.${String(k)}`);
        if (k === 'on') manejadores.set(args[0], args[1]);
        return objeto(String(k));
      };
    },
  });
  return { L: objeto('L'), llamadas, manejadores };
}
