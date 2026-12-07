# Deploy do School

O processo em produção é o gunicorn `inove4us-school` no EC2 do Hub (`/var/www/inove4us-school`), atrás do nginx de `school.inove4us.com.br`. O nginx grava `X-Real-IP` com o IP de quem conectou.

## Gunicorn

Pelo menos 2 workers, sem `--preload`. `--timeout 120` e `--graceful-timeout 150` (maior que a requisição mais longa, que o próprio timeout corta aos 120 s).

```text
wsgi:app --bind 127.0.0.1:5012 --workers 2 --threads 4 --timeout 120 --graceful-timeout 150
```

Antes: `--workers 2 --threads 4 --timeout 120`, sem `--graceful-timeout` e sem `--preload`.

## Recarga

O `HUP` no master reinicia os workers um a um. Com um único upstream, uma requisição ainda pode receber 502 nesse instante. O nginx também tenta de novo (`proxy_next_upstream`), e mesmo assim sobrou uma resposta 502.

A recarga que ficou só em 200 usa um segundo gunicorn já saudável:

1. Subir o mesmo comando em `127.0.0.1:5013`.
2. Colocar `5012` e `5013` no mesmo `upstream` do nginx e recarregar o nginx.
3. `HUP` no master do `5012`.
4. Tirar o `5013` do upstream, recarregar o nginx e encerrar o processo reserva.

Se o `--preload` estiver ligado, não usar `HUP`. Subir um master novo antes de derrubar o velho: `USR2`, esperar o health 200, `WINCH` no master antigo e `QUIT` nele.

## Sonda

Uma requisição a cada 100 ms em `https://school.inove4us.com.br/api/health`, 10 s antes e 10 s depois. Todas têm de ser 200.
