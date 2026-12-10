// Supabase Edge Function: recebe o aviso de pagamento e libera o plano.
// Fontes: RevenueCat (compras na App Store e no Google Play) e pagamento pelo site.
// Variáveis: SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, WEBHOOK_SECRET.
import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

const db = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!);
// id do produto na loja -> plano do Volta Rápida (mesmos ids de config/plans.py)
const PRODUCT_TO_PLAN: Record<string, string> = {
  "vr.pack5": "pacote5", "vr_pack5": "pacote5", "vr.pack10": "pacote10", "vr_pack10": "pacote10",
  "vr.pack15": "pacote15", "vr_pack15": "pacote15", "vr.weekly": "semanal", "vr_weekly": "semanal",
  "vr.monthly": "mensal", "vr_monthly": "mensal", "vr.yearly": "anual", "vr_yearly": "anual",
};

Deno.serve(async (req) => {
  if (req.headers.get("authorization") !== `Bearer ${Deno.env.get("WEBHOOK_SECRET")}`) {
    return new Response("unauthorized", { status: 401 });
  }
  const body = await req.json();
  // RevenueCat: { event: { type, app_user_id, product_id, transaction_id, price_in_purchased_currency } }
  const ev = body.event ?? body;
  const okTypes = ["INITIAL_PURCHASE", "RENEWAL", "NON_RENEWING_PURCHASE", "PAYMENT_APPROVED"];
  if (!okTypes.includes(ev.type)) return new Response("ignored");
  const plan = PRODUCT_TO_PLAN[ev.product_id] ?? ev.plan;
  if (!plan) return new Response("unknown product", { status: 400 });
  const { error } = await db.rpc("grant_plan", {
    p_user: ev.app_user_id, p_plan: plan, p_provider: body.provider ?? "revenuecat",
    p_ref: String(ev.transaction_id ?? ev.id), p_amount: Math.round((ev.price_in_purchased_currency ?? 0) * 100),
    p_raw: body,
  });
  // transação repetida (unique) = já liberada antes: responde 200 para o provedor não reenviar
  if (error && !String(error.message).includes("duplicate")) return new Response(error.message, { status: 500 });
  return new Response("ok");
});
