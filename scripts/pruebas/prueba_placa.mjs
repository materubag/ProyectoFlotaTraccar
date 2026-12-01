// Pruebas de la máscara de la placa.  Uso desde la raíz:  node scripts/pruebas/prueba_placa.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const fuente = readFileSync(new URL('../../addons/fleet_rutas/static/src/js/plate_logic.js', import.meta.url), 'utf8');
const { formatPlate } = await import('data:text/javascript;base64,' + Buffer.from(fuente).toString('base64'));

// Escribe tecla a tecla al final, como lo hace la pantalla.
const teclear = (texto) => [...texto].reduce((valor, tecla) => formatPlate(valor + tecla), '');
const casos = [];
const caso = (nombre, fn) => casos.push([nombre, fn]);

caso('pasa a mayúsculas y pone el guion', () => {
  assert.equal(teclear('ab'), 'AB');
  assert.equal(teclear('abc'), 'ABC-');
  assert.equal(teclear('abc1234'), 'ABC-1234');
});
caso('al principio solo admite letras', () => assert.equal(teclear('1=_ 2a#b3c'), 'ABC-'));
caso('después del guion solo admite cuatro números', () => assert.equal(teclear('abcx1y2z34 5'), 'ABC-1234'));
caso('el guion escrito a mano no se duplica', () => assert.equal(teclear('abc-1234'), 'ABC-1234'));
caso('al borrar no repone el guion', () => {
  assert.equal(formatPlate('ABC', true), 'ABC');
  assert.equal(formatPlate('ABC-', true), 'ABC');
  assert.equal(formatPlate('ABC1'), 'ABC-1');
});
caso('corregir una letra conserva los números', () => {
  assert.equal(formatPlate('AC-1234', true), 'AC-1234');
  assert.equal(formatPlate('AXC-1234'), 'AXC-1234');
});
caso('texto pegado', () => {
  assert.equal(formatPlate(' abc 1234 '), 'ABC-1234');
  assert.equal(formatPlate('=A'), 'A');
  assert.equal(formatPlate(''), '');
});

let fallos = 0;
for (const [nombre, fn] of casos) {
  try { fn(); console.log('ok   ', nombre); } catch (e) { fallos += 1; console.log('FALLA', nombre, '\n', e.message); }
}
console.log(`${casos.length - fallos} de ${casos.length} correctas`);
process.exit(fallos ? 1 : 0);
