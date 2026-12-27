'use strict';

const { SESClient, SendEmailCommand } = require('@aws-sdk/client-ses');

let sesClient = null;

function region() {
  return (
    process.env.STATUS_ALERT_AWS_REGION ||
    process.env.CMS_S3_REGION ||
    process.env.AWS_REGION ||
    process.env.AWS_DEFAULT_REGION ||
    'us-east-2'
  );
}

function client() {
  if (!sesClient) sesClient = new SESClient({ region: region() });
  return sesClient;
}

const FROM = 'suporte@leaction.com.br';

async function enviarEmail({ to, subject, text }) {
  if (process.env.OIDC_MAIL_SINK === '1') {
    return { messageId: 'sink', to, from: FROM };
  }
  const cmd = new SendEmailCommand({
    Source: FROM,
    Destination: { ToAddresses: [to] },
    Message: {
      Subject: { Data: subject, Charset: 'UTF-8' },
      Body: { Text: { Data: text, Charset: 'UTF-8' } },
    },
  });
  const result = await client().send(cmd);
  return { messageId: result.MessageId || null, to, from: FROM };
}

async function enviarCodigoAdmin(email, codigo) {
  return enviarEmail({
    to: email,
    subject: 'Código de entrada no Action Hub',
    text:
      `O seu código de entrada é ${codigo}.\n\n` +
      'Ele vale por 10 minutos. Se você não pediu este código, ignore este e-mail.',
  });
}

async function enviarConvite(email, link) {
  return enviarEmail({
    to: email,
    subject: 'Convite para entrar no Chamelleon pelo Action Hub',
    text:
      'Você recebeu acesso ao Chamelleon.\n\n' +
      `Defina a sua senha neste link (vale 48 horas e serve uma vez):\n${link}\n\n` +
      'Se você não esperava este convite, ignore este e-mail.',
  });
}

async function alertarSuporte(assunto, texto) {
  return enviarEmail({
    to: 'suporte@leaction.com.br',
    subject: assunto,
    text: texto,
  });
}

module.exports = { enviarCodigoAdmin, enviarConvite, alertarSuporte, enviarEmail };
