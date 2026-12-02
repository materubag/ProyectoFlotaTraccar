// Entorno mínimo para probar en Node las pantallas de Odoo: carga los módulos reales y
// sustituye OWL y los servicios del cliente web por dobles que registran lo que se les pide.
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';

const RAIZ = new URL('../../../', import.meta.url);

const dobles = {
  '@odoo/owl': `
    export class Component {}
    export const xml = (partes) => partes.join('');
    export const useState = (valor) => valor;
    export const useRef = (nombre) => (globalThis.__odoo.refs[nombre] ||= { el: null });
    const gancho = (tipo) => (fn) => { globalThis.__odoo.ganchos.push({ tipo, fn }); };
    export const onWillStart = gancho('willStart'), onMounted = gancho('mounted'), onPatched = gancho('patched');
    export const onWillUnmount = gancho('willUnmount'), onWillUpdateProps = gancho('willUpdateProps');
    export const useEffect = (fn, dependencias) => { globalThis.__odoo.ganchos.push({ tipo: 'effect', fn, dependencias }); };
  `,
  '@web/core/utils/hooks': `
    export const useService = (nombre) => globalThis.__odoo.servicios[nombre];
    export const useBus = (bus, evento, fn) => { globalThis.__odoo.ganchos.push({ tipo: 'bus', evento, fn }); };
  `,
  '@web/core/registry': `
    export const registry = { category: (grupo) => {
      const tabla = (globalThis.__registro ||= new Map());
      if (!tabla.has(grupo)) tabla.set(grupo, new Map());
      const entradas = tabla.get(grupo);
      return { add: (clave, valor) => { entradas.set(clave, valor); }, get: (clave) => entradas.get(clave),
        contains: (clave) => entradas.has(clave) };
    } };
  `,
  '@web/views/fields/standard_field_props': 'export const standardFieldProps = {};',
  '@web/views/widgets/standard_widget_props': 'export const standardWidgetProps = {};',
  '@web/core/dialog/dialog': 'export class Dialog {}',
  '@web/views/fields/char/char_field': `
    export class CharField { setup() { this.input = globalThis.__odoo.refs.input ||= { el: null }; } }
  `,
};

registerHooks({
  resolve(pedido, contexto, siguiente) {
    if (pedido in dobles) return { url: 'doble:' + pedido, shortCircuit: true };
    const propio = pedido.match(/^@(fleet_\w+)\/(.+)$/);
    if (propio) return { url: new URL(`addons/${propio[1]}/static/src/${propio[2]}.js`, RAIZ).href, shortCircuit: true };
    if (pedido.startsWith('.') && contexto.parentURL?.includes('/addons/') && !pedido.endsWith('.js')) {
      return { url: new URL(pedido + '.js', contexto.parentURL).href, shortCircuit: true };
    }
    return siguiente(pedido, contexto);
  },
  load(url, contexto, siguiente) {
    if (url.startsWith('doble:')) return { format: 'module', source: dobles[url.slice(6)], shortCircuit: true };
    if (url.includes('/addons/') && url.endsWith('.js')) {
      return { format: 'module', source: readFileSync(new URL(url), 'utf8'), shortCircuit: true };
    }
    return siguiente(url, contexto);
  },
});

globalThis.__odoo = { servicios: {}, ganchos: [], refs: {} };

/** Carga un módulo de la aplicación, por ejemplo modulo('fleet_rutas/js/trip_history'). */
export const modulo = (ruta) => import('@' + ruta);

/** Servicio rpc que responde según «modelo.método» y anota cada llamada. */
export function rpc(respuestas = {}) {
  const llamadas = [];
  const servicio = async (_ruta, { model, method, args, kwargs }) => {
    llamadas.push({ model, method, args, kwargs });
    const clave = `${model}.${method}`;
    const r = clave in respuestas ? respuestas[clave] : respuestas['*'];
    if (r instanceof Error) throw r;
    return typeof r === 'function' ? r(args, kwargs) : r === undefined ? [] : structuredClone(r);
  };
  servicio.llamadas = llamadas;
  return servicio;
}
export const falla = (mensaje) => Object.assign(new Error(mensaje || 'fallo'), mensaje ? { data: { message: mensaje } } : {});

/** Servicio de acciones que solo anota lo pedido. */
export function acciones() {
  const hechas = [];
  return { hechas, doAction: async (accion, opciones) => { hechas.push({ accion, opciones }); } };
}

/** Crea el componente con sus propiedades y ejecuta setup, como hace OWL al montarlo. */
export function montar(Clase, props = {}, servicios = {}) {
  globalThis.__odoo.servicios = servicios;
  globalThis.__odoo.ganchos = [];
  globalThis.__odoo.refs = {};
  const c = new Clase();
  c.props = props;
  c.env = { services: servicios };
  c.setup?.();
  const ganchos = globalThis.__odoo.ganchos;
  const ejecutar = async (tipo, ...args) => {
    for (const g of ganchos.filter((x) => x.tipo === tipo)) await g.fn(...args);
  };
  return { c, ganchos, ejecutar, refs: globalThis.__odoo.refs };
}
