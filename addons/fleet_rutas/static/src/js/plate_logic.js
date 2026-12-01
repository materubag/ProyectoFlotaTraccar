/** @odoo-module **/
/** Máscara de la placa ecuatoriana ABC-1234, sin dependencias para poder probarla. */
const letters = (text) => text.replace(/[^A-Z]/g, "");
const digits = (text) => text.replace(/[^0-9]/g, "");

/**
 * Deja solo lo que cabe en cada posición: tres letras en mayúsculas, guion y cuatro números.
 * El guion se pone solo al completar las letras, salvo mientras se está borrando.
 */
export function formatPlate(text, deleting = false) {
  const upper = String(text || "").toUpperCase();
  const dash = upper.indexOf("-");
  let head = "";
  let tail = "";
  if (dash >= 0) {
    // Con guion, cada lado se limpia por separado: borrar una letra no pierde los números.
    head = letters(upper.slice(0, dash)).slice(0, 3);
    tail = digits(upper.slice(dash + 1));
  } else {
    for (const char of upper) {
      if (head.length < 3) head += letters(char);
      else tail += digits(char);
    }
  }
  tail = tail.slice(0, 4);
  if (tail) return `${head}-${tail}`;
  return head.length === 3 && !deleting ? `${head}-` : head;
}
