# mudaedu — publicações

- 2026-12-07 — portal versionado em `mudaedu/portal/site/` (24 arquivos). HTML com md5 `5f4ff5e7`.
- 2026-12-07 — site no ar. Bucket `mudaedu-portal-site` (us-east-2, privado, versionamento ligado). Distribuição CloudFront `E3LPCGHGI20N22` (`d2i9ahma4mgsfl.cloudfront.net`). Certificado `arn:aws:acm:us-east-1:253137917703:certificate/04acdac7-f789-49e4-a360-371d7e64ac97` (apex e www). O certificado de us-east-2 do ALB não foi alterado. OAC `EE4HH5V2988AS`. Função `mudaedu-portal-viewer`. Política de cabeçalhos `1156c606-b44d-4eb6-bab1-22c9924c005a`. Zona `Z0980883GCQKXMRD2S10`, mudança `/change/C0449135I4N71H9WPLNJ`: A e AAAA do apex e do www para a distribuição. O `paneldx-alb` não foi alterado.
- 2026-12-07 — o reload do gateway no Hub teve uma amostra local sem resposta. O `catalog-public.js` anterior foi restaurado. O catálogo público continua respondendo `Access-Control-Allow-Origin: *`.
