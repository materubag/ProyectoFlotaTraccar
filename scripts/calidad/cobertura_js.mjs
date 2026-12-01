// Cobertura de la lógica JavaScript que ejercitan las pruebas de Node.
// Uso desde la raíz:  node scripts/calidad/cobertura_js.mjs <carpeta de salida>
// Las pruebas cargan cada módulo como URL «data:»; aquí se identifica su archivo y se
// calcula la cobertura de funciones y líneas con los datos que entrega V8.
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, readdirSync, writeFileSync, mkdirSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

const salida = process.argv[2] || 'docs/pruebas';
const PRUEBAS = ['analisis', 'asignaciones', 'dashboard', 'historial', 'monitor', 'movil', 'placa', 'pantallas', 'panel',
  'app_pantallas', 'mapas'];
const CARPETAS = ['addons/fleet_rutas/static/src/js', 'addons/fleet_rutas/static/monitor',
  'addons/fleet_rutas/static/mobile', 'addons/fleet_rutas/static/trazado', 'addons/fleet_reports/static/src/js'];
const sinImportes = (texto) => texto.replace(/\r\n/g, '\n').split('\n')
  .filter((l) => !/^\s*import\b/.test(l) && !/from\s+["'](@|data:|\.)/.test(l)).join('\n');
const fuentes = CARPETAS.flatMap((c) => readdirSync(c).filter((f) => f.endsWith('.js'))
  .map((f) => ({ ruta: `${c}/${f}`, texto: readFileSync(`${c}/${f}`, 'utf8') })));

const datos = mkdtempSync(join(tmpdir(), 'v8-'));
const resultados = PRUEBAS.map((nombre) => {
  const r = spawnSync(process.execPath, [`scripts/pruebas/prueba_${nombre}.mjs`],
    { env: { ...process.env, NODE_V8_COVERAGE: join(datos, nombre) }, encoding: 'utf8' });
  return { prueba: nombre, ok: r.status === 0, resumen: r.stdout.trim().split('\n').at(-1) };
});

// archivo → { líneas: Map(número → ejecutada), funciones: Map(posición → ejecutada) }
const total = new Map();
const identificar = (url) => {
  if (url.startsWith('file:')) {
    const ruta = relative(process.cwd(), fileURLToPath(url)).replaceAll('\\', '/');
    const f = fuentes.find((x) => x.ruta === ruta);
    return f && { f, texto: f.texto };
  }
  if (!url.startsWith('data:text/javascript;base64,')) return null;
  const texto = Buffer.from(url.slice(url.indexOf(',') + 1), 'base64').toString('utf8');
  const limpio = sinImportes(texto);
  const f = fuentes.find((x) => sinImportes(x.texto) === limpio);
  return f && { f, texto };
};
for (const nombre of PRUEBAS) {
  for (const archivo of readdirSync(join(datos, nombre))) {
    for (const script of JSON.parse(readFileSync(join(datos, nombre, archivo), 'utf8')).result) {
      const hallado = identificar(script.url);
      if (!hallado) continue;
      const { f, texto } = hallado;
      // De la función exterior a la interior, el último rango que contiene la posición manda.
      const rangos = script.functions.flatMap((fn) => fn.ranges)
        .sort((a, b) => a.startOffset - b.startOffset || b.endOffset - a.endOffset);
      const cuenta = new Uint8Array(texto.length);
      for (const r of rangos) cuenta.fill(r.count ? 1 : 0, r.startOffset, Math.min(r.endOffset, texto.length));
      const medida = total.get(f.ruta) || { lineas: new Map(), funciones: new Map() };
      let pos = 0;
      texto.split('\n').forEach((linea, i) => {
        const limpio = linea.trim();
        if (limpio && !/^(\/\/|\/\*|\*|[})\];,]+$|import\b)/.test(limpio)) {
          const inicio = pos + linea.length - linea.trimStart().length;
          medida.lineas.set(i + 1, medida.lineas.get(i + 1) || cuenta[inicio] === 1);
        }
        pos += linea.length + 1;
      });
      script.functions.slice(1).forEach((fn) => {
        const clave = texto.slice(0, fn.ranges[0].startOffset).split('\n').length + ':' + fn.functionName;
        medida.funciones.set(clave, medida.funciones.get(clave) || fn.ranges[0].count > 0);
      });
      total.set(f.ruta, medida);
    }
  }
}
rmSync(datos, { recursive: true, force: true });

const contar = (mapa) => [[...mapa.values()].filter(Boolean).length, mapa.size];
const pct = ([a, b]) => (b ? Math.round((a / b) * 1000) / 10 : 100);
const archivos = [...total].sort().map(([ruta, m]) => {
  const lineas = contar(m.lineas), funciones = contar(m.funciones);
  return { ruta, lineas, funciones, pct_lineas: pct(lineas), pct_funciones: pct(funciones) };
});
const suma = (campo) => archivos.reduce(([a, b], x) => [a + x[campo][0], b + x[campo][1]], [0, 0]);
const resumen = {
  pruebas: resultados,
  medidos: { pct_lineas: pct(suma('lineas')), lineas: suma('lineas'), pct_funciones: pct(suma('funciones')) },
  sin_medir: fuentes.map((f) => f.ruta).filter((r) => !total.has(r)),
  archivos,
};
mkdirSync(salida, { recursive: true });
writeFileSync(join(salida, 'cobertura_js.json'), JSON.stringify(resumen, null, 1));
writeFileSync(join(salida, 'cobertura_js.lcov'), [...total].map(([ruta, m]) =>
  `SF:${ruta}\n${[...m.lineas].map(([n, v]) => `DA:${n},${v ? 1 : 0}`).join('\n')}\nend_of_record`).join('\n') + '\n');
for (const a of archivos) console.log(`${a.pct_lineas.toString().padStart(5)} % líneas  ${a.pct_funciones.toString().padStart(5)} % funciones  ${a.ruta}`);
console.log(`Total medido: ${resumen.medidos.pct_lineas} % de líneas, ${resumen.medidos.pct_funciones} % de funciones`);
console.log(`Sin pruebas de Node: ${resumen.sin_medir.join(', ')}`);
console.log(`${resultados.filter((r) => r.ok).length} de ${resultados.length} pruebas de Node correctas`);
process.exit(resultados.every((r) => r.ok) ? 0 : 1);
