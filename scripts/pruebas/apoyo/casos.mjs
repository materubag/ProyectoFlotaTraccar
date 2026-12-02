// Registro de casos de prueba: se ejecutan en orden y se informa el total.
const casos = [];
export const caso = (nombre, fn) => casos.push([nombre, fn]);
export async function ejecutar() {
  let fallos = 0;
  for (const [nombre, fn] of casos) {
    try {
      await fn();
      console.log('ok   ', nombre);
    } catch (error) {
      fallos += 1;
      console.log('FALLA', nombre, '\n', error.stack || error);
    }
  }
  console.log(`${casos.length - fallos} de ${casos.length} correctas`);
  // Los temporizadores de las pantallas no deben mantener vivo el proceso.
  process.exitCode = fallos ? 1 : 0;
}
