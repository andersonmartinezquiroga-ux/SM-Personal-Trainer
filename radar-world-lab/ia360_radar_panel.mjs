/* Mountable Radar Mundial panel for IA360. The host supplies the authenticated
 * session provider and private gateway origin; no anonymous fallback.
 * Not injected into the current Vercel deployment.
 */
import { connectIa360LabOrders } from "./ia360_private_ui_bridge.mjs";

export function mountIa360RadarPanel({
  container, gatewayOrigin, getAccessToken, fetchImpl, recoveryStore
}) {
  if (!container || typeof container.replaceChildren !== "function" ||
      !container.ownerDocument?.createElement) {
    throw new Error("invalid_panel_container");
  }
  const doc = container.ownerDocument;
  const panel = doc.createElement("section");
  panel.setAttribute("aria-label", "Radar Mundial: órdenes y recibos");
  const title = doc.createElement("h2");
  title.textContent = "Radar Mundial · IA 360";
  const form = doc.createElement("form");
  const label = doc.createElement("label");
  label.textContent = "Orden para Radar";
  const input = doc.createElement("textarea");
  input.name = "intent";
  input.required = true;
  input.maxLength = 2000;
  input.rows = 3;
  label.append(input);
  const send = doc.createElement("button");
  send.type = "submit";
  send.textContent = "Enviar orden";
  form.append(label, send);
  const status = doc.createElement("p");
  status.setAttribute("role", "status");
  status.setAttribute("aria-live", "polite");
  const receipt = doc.createElement("button");
  receipt.type = "button";
  receipt.textContent = "Consultar último recibo";
  const idInput = doc.createElement("input");
  idInput.type = "text";
  idInput.placeholder = "Identificador de recibo (UUID)";
  idInput.setAttribute("aria-label", "Identificador de recibo");
  const read = doc.createElement("button");
  read.type = "button";
  read.textContent = "Consultar recibo por ID";
  panel.append(title, form, status, receipt, idInput, read);
  const bridge = connectIa360LabOrders({
    gatewayOrigin, getAccessToken, form, receiptView: status,
    fetchImpl, recoveryStore
  });
  const recoverLast = () => bridge.recoverLast();
  const recoverId = () => bridge.recover(idInput.value.trim());
  receipt.addEventListener("click", recoverLast);
  read.addEventListener("click", recoverId);
  container.replaceChildren(panel);
  return Object.freeze({
    dispose() {
      bridge.dispose();
      receipt.removeEventListener("click", recoverLast);
      read.removeEventListener("click", recoverId);
      if (panel.parentNode === container) container.removeChild(panel);
    }
  });
}
