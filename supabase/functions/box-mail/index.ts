// box-mail (spec 046): the one place password emails leave from, so no box has to be set up.
//
// A box posts its site name and secret, which of two fixed emails, the address, the language and
// (for a reset) the six digits. The words are written here: a box cannot send words of its own, so
// a stolen box secret is no use for spam. `box_mail_allow` checks the secret and the limits first.
//
// Secrets, set in the dashboard and never in this file: GMAIL_USER, GMAIL_APP_PASSWORD.
// "Verify JWT" must be OFF: the site secret is the credential.
// GET answers {"ready": true} once both secrets are set.
import nodemailer from 'npm:nodemailer@6.9.16';

const RESET_PAGE = 'https://vision-guard.org/account/';
const MINUTES = 10;

const answer = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

function words(kind: string, language: string, code: string) {
  const ar = language === 'ar';
  if (kind === 'code') {
    return ar
      ? { subject: 'رمز استعادة كلمة المرور - VisionGuard',
          text: `رمز استعادة كلمة المرور: ${code}\n\nالرمز صالح لمدة ${MINUTES} دقائق ويعمل مرة واحدة.\nإذا لم تطلب ذلك، تجاهل هذه الرسالة.` }
      : { subject: 'Your VisionGuard password reset code',
          text: `Your password reset code is ${code}\n\nIt works once and expires in ${MINUTES} minutes.\nIf you did not ask for this, ignore this email.` };
  }
  return ar
    ? { subject: 'تغيير كلمة مرور VisionGuard',
        text: `كلمة مرور هذا الحساب محفوظة على vision-guard.org. غيّرها من هنا:\n${RESET_PAGE}?forgot=1&lang=ar\n\nإذا لم تطلب ذلك، تجاهل هذه الرسالة.` }
    : { subject: 'Change your VisionGuard password',
        text: `This account's password is kept on vision-guard.org. Change it here:\n${RESET_PAGE}?forgot=1\n\nIf you did not ask for this, ignore this email.` };
}

Deno.serve(async (request: Request) => {
  const user = Deno.env.get('GMAIL_USER') ?? '';
  const pass = (Deno.env.get('GMAIL_APP_PASSWORD') ?? '').replace(/\s+/g, '');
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
  if (!site || !secret || !goodAddress || (kind !== 'code' && kind !== 'website')
      || (kind === 'code' && !/^\d{6}$/.test(code))) {
    return answer(400, { message: 'That request is not right.' });
  }

  const allowed = await fetch(`${Deno.env.get('SUPABASE_URL')}/rest/v1/rpc/box_mail_allow`, {
    method: 'POST',
    headers: { apikey: request.headers.get('apikey') ?? '', 'Content-Type': 'application/json' },
    body: JSON.stringify({ p_site: site, p_secret: secret }),
  });
  if (!allowed.ok) {
    await allowed.body?.cancel();
    const status = allowed.status === 401 || allowed.status === 429 ? allowed.status : 502;
    return answer(status, { message: status === 429 ? 'Too many emails were sent. Try again later.' : 'This box was refused.' });
  }

  try {
    // 465: Supabase does not let a function reach ports 25 and 587.
    const post = nodemailer.createTransport({
      host: 'smtp.gmail.com', port: 465, secure: true, auth: { user, pass },
      connectionTimeout: 10000, socketTimeout: 15000,
    });
    await post.sendMail({ from: { name: 'VisionGuard', address: user }, to, ...words(kind, text('language'), code) });
    return answer(200, { sent: true });
  } catch (problem) {
    // The kind of failure only: no address and no code in the log.
    console.error('not sent:', (problem as { code?: string }).code ?? 'unknown');
    return answer(502, { message: 'The email could not be sent.' });
  }
});
