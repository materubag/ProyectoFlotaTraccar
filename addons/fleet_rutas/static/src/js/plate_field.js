/** @odoo-module **/
import { useEffect } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { CharField } from "@web/views/fields/char/char_field";
import { formatPlate } from "./plate_logic";

/** Campo de placa: corrige cada pulsación; el servidor vuelve a comprobar el formato. */
export class PlateField extends CharField {
  setup() {
    super.setup();
    useEffect(
      (input) => {
        if (!input) return;
        input.setAttribute("autocapitalize", "characters");
        input.setAttribute("spellcheck", "false");
        const mask = (ev) => {
          const deleting = (ev.inputType || "").startsWith("delete");
          const value = formatPlate(input.value, deleting);
          if (value === input.value) return;
          // El cursor queda detrás de lo mismo que tenía delante.
          const caret = formatPlate(input.value.slice(0, input.selectionStart), deleting).length;
          input.value = value;
          input.setSelectionRange(caret, caret);
        };
        input.addEventListener("input", mask);
        return () => input.removeEventListener("input", mask);
      },
      () => [this.input.el]
    );
  }
}

registry.category("fields").add("fleet_placa", PlateField);
