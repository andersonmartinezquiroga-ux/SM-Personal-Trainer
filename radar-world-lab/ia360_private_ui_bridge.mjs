/* IA360 lab UI integration. Attach to the existing interface only after
 * private host and Supabase UI authentication have been verified.
 * This module never intercepts the anonymous chat endpoint.
 */
import { makeLabTaskClient } from "./ia360_private_task_client.mjs";

export function connectIa360LabOrders({
  gatewayOrigin, getAccessToken, form, receiptView, fetchImpl, recoveryStore = null
}) {
  if (!form || !receiptView || typeof form.addEventListener !== "function") {
    throw new Error("invalid_lab_ui_mount");
  }
  const client = makeLabTaskClient({ gatewayOrigin, getAccessToken, fetchImpl });
  let busy = false;
  let lastAttempt = null;
  // Persist only a task UUID, never the bearer token, request body or user identity.
  const remember = (taskId) => {
    if (!recoveryStore || typeof taskId !== "string") return;
    try { recoveryStore.save(taskId); } catch (_) { /* optional persistence */ }
  };
  const render = (result, operation = "submit") => {
    const label = result.ok
      ? operation === "receipt" ? "Recibo recuperado." : "Orden registrada. Guarde el identificador y consulte el recibo."
      : result.status === 401 ? "Sesión vencida. Inicie sesión; no se reenvió la orden."
      : result.status === 503 ? "Servicio no disponible. Consulte el recibo antes de volver a enviar."
      : "No se pudo procesar la solicitud.";
    const state = operation === "receipt" && typeof result.state === "string"
      ? " Estado: " + result.state.replace(/[^a-zA-Z0-9_-]/g, "").slice(0, 40)
      : "";
    receiptView.textContent = label + state + (result.id ? " ID: " + result.id : "");
    receiptView.dataset.status = String(result.status);
    receiptView.dataset.taskId = result.id || "";
    if (result.ok && result.id) remember(result.id);
  };
  const onSubmit = async (event) => {
    event.preventDefault();
    if (busy) return;
    const intent = form.elements.namedItem("intent")?.value?.trim();
    if (!intent) {
      render({ ok: false, status: 400 });
      return;
    }
    if (lastAttempt?.intent === intent) {
      receiptView.textContent = "Esta orden ya se intentó enviar. Consulte su recibo antes de reenviarla.";
      return;
    }
    const idempotencyKey = globalThis.crypto?.randomUUID?.();
    if (!idempotencyKey) {
      render({ ok: false, status: 503 });
      return;
    }
    lastAttempt = { intent, idempotencyKey };
    busy = true;
    try { render(await client.submit({ specialist: "radar", intent, idempotency_key: idempotencyKey })); }
    catch (_) { render({ ok: false, status: 503 }); }
    finally { busy = false; }
  };
  form.addEventListener("submit", onSubmit);
  return Object.freeze({
    recover: async (taskId) => {
      if (busy) return;
      busy = true;
      try {
        const result = await client.receipt(taskId);
        render(result.ok ? { ...result, id: taskId } : result, "receipt");
      }
      catch (_) { render({ ok: false, status: 503 }); }
      finally { busy = false; }
    },
    recoverLast: async () => {
      if (!recoveryStore || typeof recoveryStore.load !== "function") return;
      let taskId;
      try { taskId = recoveryStore.load(); } catch (_) { return; }
      if (typeof taskId !== "string") return;
      if (busy) return;
      busy = true;
      try {
        const result = await client.receipt(taskId);
        render(result.ok ? { ...result, id: taskId } : result, "receipt");
      }
      catch (_) { render({ ok: false, status: 503 }); }
      finally { busy = false; }
    },
    dispose: () => form.removeEventListener("submit", onSubmit)
  });
}
