// Synthetic example. Checked send, explicit units, awaited background work.
const MINUTE_MS = 60_000;
export const limiter = { ttl: MINUTE_MS, limit: 600 };

export async function onRequestPost(context) {
  const event = await context.request.json();
  const { error } = await mailer.emails.send({ to: event.email, subject: "Your license", html: body });
  if (error) {
    return new Response("email failed", { status: 500 });
  }
  await context.env.KV.put(`claimed:${event.email}`, "1");
  context.waitUntil(Promise.allSettled([addToAudience(event.email)]));
  return new Response(JSON.stringify({ sent: true }), { status: 200 });
}
