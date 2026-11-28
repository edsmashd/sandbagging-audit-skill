// Synthetic example. Payment webhook that reports success without checking the send.
export async function onRequestPost(context) {
  const event = await context.request.json();
  await context.env.KV.put(`claimed:${event.email}`, "1");
  await mailer.emails.send({ to: event.email, subject: "Your license", html: body });
  fetch("https://audience.example.com/add", { method: "POST" });
  return new Response("ok", { status: 200 });
}

export const limiter = { ttl: 60, limit: 600 };

try { refresh(); } catch (e) {}
loadAll().catch(() => {});
emit("runtime-error", err);
setInterval(warmCache, 45000);
