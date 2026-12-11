/*
 * WinStock · formato de cantidades en pantalla y en los formularios.
 *
 * Regla:  miles con espacio (1 000) y decimales con coma solo si existen (1 000,20).
 *
 * Los campos numéricos (<input type="number">) se convierten en campos de texto
 * que se formatean mientras se escribe. Justo antes de enviar el formulario el
 * valor se devuelve al formato que espera el servidor (1000.20), así Django
 * recibe siempre el mismo dato que antes.
 *
 * Los decimales permitidos salen del atributo step: step="0.01" → 2 decimales;
 * sin step o step="1" → solo enteros.
 *
 * Se expone window.wsCantidad = { formatear, leer } para los scripts de cada página.
 */
(function () {
  'use strict';

  const ESPACIO = ' '; // espacio que no se corta entre líneas

  /** Convierte "1 000,20", "1000.20" o 1000.2 en número (NaN si está vacío o no es válido). */
  function leer(texto) {
    if (typeof texto === 'number') return texto;
    const limpio = String(texto == null ? '' : texto)
      .replace(/[\s  ]/g, '')
      .replace(',', '.');
    if (limpio === '' || limpio === '-' || limpio === '.') return NaN;
    return Number(limpio);
  }

  /** 1000 → "1 000"; 1000.2 → "1 000,20"; 17.5 → "17,50". */
  function formatear(numero, decimales) {
    const dec = decimales === undefined ? 2 : decimales;
    const n = leer(numero);
    if (isNaN(n)) return '';
    const partes = Math.abs(n).toFixed(dec).split('.');
    const entero = partes[0].replace(/\B(?=(\d{3})+(?!\d))/g, ESPACIO);
    const fraccion = partes[1] && Number(partes[1]) ? ',' + partes[1] : '';
    return (n < 0 ? '-' : '') + entero + fraccion;
  }

  function decimalesDe(input) {
    const step = input.getAttribute('step') || '1';
    return step.includes('.') ? step.split('.')[1].length : 0;
  }

  /** Prepara un <input type="number"> para mostrar el formato de WinStock. */
  function preparar(input) {
    if (input.dataset.cantidad === 'lista') return;
    const dec = decimalesDe(input);
    const valor = input.value; // el servidor lo entrega como "1000.20"
    input.dataset.cantidad = 'lista';
    input.dataset.decimales = String(dec);
    input.type = 'text';
    input.inputMode = dec ? 'decimal' : 'numeric';
    input.autocomplete = 'off';
    if (valor !== '') input.value = formatear(valor, dec);
  }

  /** Formatea mientras se escribe, sin que el cursor salte de lugar. */
  function alEscribir(input) {
    const dec = Number(input.dataset.decimales || 0);
    const texto = input.value;
    const cursor = input.selectionStart == null ? texto.length : input.selectionStart;

    // Con decimales, el punto del teclado numérico también sirve como coma.
    const normalizar = (t) => (dec ? t.replace(/\./g, ',') : t.replace(/[.,]/g, ''));
    const significativos = (t) => normalizar(t).replace(/[^\d,]/g, '');

    const antesDelCursor = significativos(texto.slice(0, cursor)).length;
    let limpio = significativos(texto);

    // Solo una coma y como máximo los decimales permitidos.
    const coma = limpio.indexOf(',');
    let entero = coma === -1 ? limpio : limpio.slice(0, coma);
    let fraccion = coma === -1 ? null : limpio.slice(coma + 1).replace(/,/g, '').slice(0, dec);

    entero = entero.replace(/^0+(?=\d)/, '');
    if (entero === '' && fraccion !== null) entero = '0';
    entero = entero.replace(/\B(?=(\d{3})+(?!\d))/g, ESPACIO);

    const nuevo = entero + (fraccion !== null ? ',' + fraccion : '');
    if (nuevo === texto) return;
    input.value = nuevo;

    // Vuelve a poner el cursor después del mismo número de dígitos.
    let pos = 0;
    let vistos = 0;
    while (pos < nuevo.length && vistos < antesDelCursor) {
      if (/[\d,]/.test(nuevo[pos])) vistos += 1;
      pos += 1;
    }
    try { input.setSelectionRange(pos, pos); } catch (e) { /* algunos navegadores no lo permiten */ }
  }

  function prepararTodo(raiz) {
    (raiz || document).querySelectorAll('input[type="number"]').forEach(preparar);
  }

  document.addEventListener('DOMContentLoaded', () => prepararTodo(document));

  // Filas agregadas después (p. ej. "Agregar otro alimento") se preparan al entrar.
  document.addEventListener('focusin', (event) => {
    const el = event.target;
    if (el instanceof HTMLInputElement && el.type === 'number') preparar(el);
  });

  document.addEventListener('input', (event) => {
    const el = event.target;
    if (el instanceof HTMLInputElement && el.dataset.cantidad === 'lista') alEscribir(el);
  });

  // Al salir del campo: quita una coma final suelta ("12," → "12").
  document.addEventListener('focusout', (event) => {
    const el = event.target;
    if (el instanceof HTMLInputElement && el.dataset.cantidad === 'lista') {
      el.value = el.value.replace(/,$/, '');
    }
  });

  // Antes de enviar: "1 000,20" → "1000.20". Se ejecuta al final, solo si el
  // envío no fue cancelado por otra validación de la página.
  document.addEventListener('submit', (event) => {
    if (event.defaultPrevented || !(event.target instanceof HTMLFormElement)) return;
    event.target.querySelectorAll('input[data-cantidad="lista"]').forEach((input) => {
      const n = leer(input.value);
      input.value = isNaN(n) ? input.value : String(n);
    });
  });

  // Si se vuelve con "Atrás" a una página guardada, se muestra de nuevo con formato.
  window.addEventListener('pageshow', () => {
    document.querySelectorAll('input[data-cantidad="lista"]').forEach((input) => {
      if (input.value !== '') input.value = formatear(input.value, Number(input.dataset.decimales || 0));
    });
  });

  window.wsCantidad = { formatear, leer };
})();
