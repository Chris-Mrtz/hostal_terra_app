import "@testing-library/jest-dom/vitest";
import { afterEach, vi } from "vitest";
import { cleanup } from "@testing-library/react";

// jsdom no implementa canvas, URL.createObjectURL ni PointerEvent: se simulan lo justo para los componentes.
HTMLCanvasElement.prototype.getContext = () => ({ scale() {}, fillRect() {}, beginPath() {}, moveTo() {}, lineTo() {}, stroke() {}, drawImage() {} });
HTMLCanvasElement.prototype.toBlob = function (cb) { cb(new Blob(["png"], { type: "image/png" })); };
URL.createObjectURL = () => "blob:simulado";
URL.revokeObjectURL = () => {};
if (!window.PointerEvent) {
  window.PointerEvent = class extends MouseEvent {
    constructor(tipo, init = {}) { super(tipo, init); this.pointerId = init.pointerId ?? 1; }
  };
}
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });
