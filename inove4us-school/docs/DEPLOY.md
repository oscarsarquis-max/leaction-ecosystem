# Deploy do School

O processo em produção é o gunicorn `inove4us-school` no EC2 do Hub (`/var/www/inove4us-school`), atrás do nginx de `school.inove4us.com.br`. O nginx grava `X-Real-IP` com o IP de quem conectou.

## Gunicorn

Dois processos permanentes, cada um com 2 workers, sem `--preload`. `--timeout 120` e `--graceful-timeout 150`.

```text
wsgi:app --bind 127.0.0.1:5012 --workers 2 --threads 4 --timeout 120 --graceful-timeout 150
wsgi:app --bind 127.0.0.1:5013 --workers 2 --threads 4 --timeout 120 --graceful-timeout 150
```

No PM2: `inove4us-school` (5012) e `inove4us-school-5013` (5013). Os dois entram no `pm2 save`.

## nginx

O upstream fica o tempo todo com as duas portas. `max_fails=0` impede que o nginx tire uma porta da rotação depois de um restart: sem isso, a primeira falha marca o processo como morto por 10 s e o restart do outro encontra os dois fora, respondendo 502 (`no live upstreams`).

```nginx
upstream school_gunicorn {
    server 127.0.0.1:5012 max_fails=0;
    server 127.0.0.1:5013 max_fails=0;
}
```

No `location` do HTTPS:

```nginx
proxy_pass http://school_gunicorn;
proxy_next_upstream error timeout http_502 http_503;
proxy_next_upstream_tries 2;
```

Para passar a usar os dois pela primeira vez: o 5013 já responde `curl 127.0.0.1:5013/api/health` com 200, e só então `nginx -t` e `nginx -s reload`.

## Recarga

Um processo de cada vez. O nginx manda a requisição para o que está de pé.

1. `pm2 restart inove4us-school-5013`
2. Esperar `curl -sf http://127.0.0.1:5013/api/health` responder 200.
3. `pm2 restart inove4us-school`
4. Esperar `curl -sf http://127.0.0.1:5012/api/health` responder 200.

Não reiniciar os dois ao mesmo tempo. Não usar `pm2 restart` sem o nome do processo.

## Sonda

Uma requisição a cada 100 ms em `https://school.inove4us.com.br/api/health`, 10 s antes, durante a recarga e 20 s depois. Todas têm de ser 200.
