# Deploy do School

O processo em produção é o gunicorn `inove4us-school` no EC2 do Hub (`/var/www/inove4us-school`), atrás do nginx de `school.inove4us.com.br`. O nginx grava `X-Real-IP` com o IP de quem conectou.

## Gunicorn

Pelo menos 2 workers, sem `--preload`. `--timeout 120` e `--graceful-timeout 150` (maior que a requisição mais longa, que o próprio timeout corta aos 120 s).

```text
wsgi:app --bind 127.0.0.1:PORT --workers 2 --threads 4 --timeout 120 --graceful-timeout 150
```

## Recarga sem resposta vazia

O `HUP` no master reinicia os workers um a um quando o `--preload` está desligado. Foi o que deixou uma resposta vazia no `/api/health`.

Com `--preload` ligado, não usar `HUP`. Subir um master novo e só então derrubar o antigo:

1. `USR2` no master atual (sobe o master novo e os workers novos).
2. Esperar `GET /api/health` 200 no processo novo.
3. `WINCH` no master antigo (encerra os workers antigos).
4. `QUIT` no master antigo.

## Sonda

Durante a recarga, uma requisição a cada 100 ms em `https://school.inove4us.com.br/api/health`, começando 10 s antes e seguindo 10 s depois. Todas têm de ser 200.
