// box-mail (spec 046): the one place password emails leave from, so no box has to be set up.
//
// A box posts its site name and secret, and one of three things (`kind`):
//   code     email these six digits (an account made on the box)
//   account  email a code the accounts service makes, if it has an account with this address
//            (spec 049). `sent: false` when it has none: the page says so plainly.
//   signin   is this the password of that account? Answers with the person's own token or null.
// The words are written here: a box cannot send words of its own, so a stolen box secret is no use
// for spam. `box_mail_allow` / `box_try_allow` check the secret and the limits first.
//
// Secrets, set in the dashboard and never in this file: RESEND_API_KEY sends from our own domain,
// so codes stay out of spam (add it only once Resend shows the domain as verified). Without it,
// GMAIL_USER and GMAIL_APP_PASSWORD send from that Gmail account.
// "Verify JWT" must be OFF: the site secret is the credential.
// GET answers {"ready": true} once there is something to send with.
import nodemailer from 'npm:nodemailer@6.9.16';

const MINUTES = 10;
const OUR_ADDRESS = 'no-reply@vision-guard.org';

const answer = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

/** The accounts service, with this project's own key: it is what lets a box ask without the
 *  website's bot check, so nothing it answers goes back to the box as it is. */
async function accounts(path: string, body: unknown) {
  const key = Deno.env.get('SUPABASE_SERVICE_ROLE_KEY') ?? '';
  const reply = await fetch(`${Deno.env.get('SUPABASE_URL')}/auth/v1${path}`, {
    method: 'POST',
    headers: { apikey: key, Authorization: `Bearer ${key}`, 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  const found = await reply.json().catch(() => ({})) as Record<string, unknown>;
  return { status: reply.status, found, why: String(found.error_code ?? '') };
}

function words(kind: string, language: string, code: string) {
  const ar = language === 'ar';
  if (kind === 'code') {
    return ar
      ? { subject: 'رمز استعادة كلمة المرور - VisionGuard',
          text: `رمز استعادة كلمة المرور: ${code}\n\nالرمز صالح لمدة ${MINUTES} دقائق ويعمل مرة واحدة.\nإذا لم تطلب ذلك، تجاهل هذه الرسالة.` }
      : { subject: 'Your VisionGuard password reset code',
          text: `Your password reset code is ${code}\n\nIt works once and expires in ${MINUTES} minutes.\nIf you did not ask for this, ignore this email.` };
  }
  // The accounts service does not tell us the person's language, so both.
  return { subject: 'Your VisionGuard password reset code',
    text: `Your password reset code is ${code}\n\nIt works once. Type it in VisionGuard within ${MINUTES} minutes.\nIf you did not ask for this, ignore this email.\n\nرمز استعادة كلمة المرور: ${code}\n\nيعمل مرة واحدة. اكتبه في VisionGuard خلال ${MINUTES} دقائق.\nإذا لم تطلب ذلك، تجاهل هذه الرسالة.` };
}

Deno.serve(async (request: Request) => {
  const own = (Deno.env.get('RESEND_API_KEY') ?? '').trim();
  const user = own ? 'resend' : Deno.env.get('GMAIL_USER') ?? '';
  const pass = own || (Deno.env.get('GMAIL_APP_PASSWORD') ?? '').replace(/\s+/g, '');
  const ready = !!user && !!pass;
  if (request.method === 'GET') return answer(200, { ready });
  if (request.method !== 'POST') return answer(405, { message: 'POST only.' });
  if (!ready) return answer(503, { message: 'Email is not set up yet.' });

  const raw = await request.text();
  let body: Record<string, unknown> = {};
  try { body = raw.length > 2048 ? {} : JSON.parse(raw) ?? {}; } catch { /* refused below */ }
  const text = (key: string) => (typeof body[key] === 'string' ? body[key] as string : '');
  const [site, secret, kind, to, code] = ['site', 'secret', 'kind', 'to', 'code'].map(text);
  const goodAddress = to.length <= 254 && /^[^\s@,;:<>()"\\]+@[^\s@,;:<>()"\\]+\.[^\s@,;:<>()"\\]+$/.test(to);
  // Not an address at all: nobody's account, whatever the box.
  if (!goodAddress && kind === 'signin') return answer(200, { token: null });
  if (!goodAddress && kind === 'account') return answer(200, { sent: false });
  if (!site || !secret || !goodAddress || !['code', 'account', 'signin'].includes(kind)
      || (kind === 'code' && !/^\d{6}$/.test(code)) || (kind === 'signin' && !text('password'))) {
    return answer(400, { message: 'That request is not right.' });
  }

  const allowed = await fetch(`${Deno.env.get('SUPABASE_URL')}/rest/v1/rpc/${kind === 'signin' ? 'box_try_allow' : 'box_mail_allow'}`, {
    method: 'POST',
    headers: { apikey: request.headers.get('apikey') ?? '', 'Content-Type': 'application/json' },
    body: JSON.stringify({ p_site: site, p_secret: secret }),
  });
  if (!allowed.ok) {
    await allowed.body?.cancel();
    const status = allowed.status === 401 || allowed.status === 429 ? allowed.status : 502;
    return answer(status, { message: status === 429 ? 'Too many tries. Wait a while.' : 'This box was refused.' });
  }

  if (kind === 'signin') {
    const { status, found, why } = await accounts('/token?grant_type=password', { email: to, password: text('password') });
    if (status === 200 && typeof found.access_token === 'string') return answer(200, { token: found.access_token });
    if (why === 'invalid_credentials' || why === 'email_not_confirmed' || why === 'user_banned') return answer(200, { token: null });
    console.error('sign-in not checked:', status, why);
    return answer(status === 429 ? 429 : 502, { message: 'The sign-in could not be checked.' });
  }

  let send = code;
  if (kind === 'account') {
    const { status, found, why } = await accounts('/admin/generate_link', { type: 'recovery', email: to });
    if (status === 404 || why === 'user_not_found') return answer(200, { sent: false });
    send = typeof found.email_otp === 'string' ? found.email_otp : '';
    if (status !== 200 || !send) {
      console.error('no code was made:', status, why);
      return answer(502, { message: 'The email could not be sent.' });
    }
  }

  try {
    // 465: Supabase does not let a function reach ports 25 and 587.
    const post = nodemailer.createTransport({
      host: own ? 'smtp.resend.com' : 'smtp.gmail.com', port: 465, secure: true, auth: { user, pass },
      connectionTimeout: 10000, socketTimeout: 15000,
    });
    await post.sendMail({ from: { name: 'VisionGuard', address: own ? OUR_ADDRESS : user }, to, ...words(kind, text('language'), send) });
    return answer(200, { sent: true });
  } catch (problem) {
    // The kind of failure only: no address and no code in the log.
    console.error('not sent:', (problem as { code?: string }).code ?? 'unknown');
    return answer(502, { message: 'The email could not be sent.' });
  }
});
